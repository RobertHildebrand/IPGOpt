#include "budget_clock.hpp"
// Exact equilibrium selection by column propagation and conflict-directed search.
#include "game.hpp"
#include <array>
#include <bitset>
#include <cmath>
#include <ctime>
#include <fstream>
#include <iostream>
using namespace ipg;
using namespace std;
constexpr int N=128;
using Mask=unsigned char;
using Box=array<Mask,N>;
using Reason=bitset<N>;
struct Node {Box dom{};array<Reason,N> cause{};};
struct Limit {};
double cpu(){return ipg::budget_seconds();}
struct Entry {int hi=0,lo=0;bool must=false;};
struct Item {int w,v;};
struct Engine {
    ofstream trace;
    const Game& g;
    int n,m,S;
    char mode;
    double end;
    int w[3][N]{},v[3][N][8]{},soc[N][8]{};
    Entry info[3][N][256]{};
    Box support[N][256]{};
    Value best=-1;
    Profile ans;
    long probes=0,dead=0,nodes=0,jumps=0,skipped=0;
    int left=-1,initial=0;
    double presolve=0;
    Engine(const Game& a,char c,double e):g(a),n(a.n),m(a.m),S(1<<n),mode(c),end(e){}
    void check(){if(cpu()>=end)throw Limit{};}
    void offer(const Profile& x,bool seed=false){
        auto a=g.score(x);
        check();
        require(!seed||!a.regret,"start must be an equilibrium");
        Value val=accumulate(a.payoff.begin(),a.payoff.end(),Value(0));
        if(!a.regret&&val>best){best=val;ans=x;}
    }
    void setup(Node& b){
        for(int j=0;j<m;j++){
            b.dom[j]=(1<<S)-1;
            for(int i=0;i<n;i++){
                w[i][j]=g.weight(i,j);
                require(w[i][j]<=100000,"weight out of range");
                for(int a=0;a<S;a++){
                    Value u=g.coefficient(i,j,a);
                    require(abs(u)<=1000000,"unit profit out of range");
                    v[i][j][a]=int(u);
                    if(a>>i&1){
                        if(u<0||w[i][j]>g.capacity(i))b.dom[j]&=~(1<<a);
                        soc[j][a]+=u;
                    }
                }
            }
            initial+=__builtin_popcount(b.dom[j]);
        }
        for(int j=0;j<m;j++){
            check();
            for(int a=0;a<S;a++)for(int k=0;k<m;k++)for(int z=0;z<S;z++){
                bool ok=j!=k||z==a;
                for(int i=0;i<n&&ok;i++){
                    int t=((z>>i)&1)-((a>>i)&1);
                    if(t*(w[i][j]-w[i][k])<=0&&t*(v[i][j][a]-v[i][k][z])>0)ok=false;
                }
                if(ok)support[j][1<<a][k]|=1<<z;
            }
            for(int h=1;h<(1<<S);h++){
                if(h&(h-1))for(int k=0;k<m;k++)
                    support[j][h][k]=support[j][h&(h-1)][k]|support[j][h&-h][k];
                for(int i=0;i<n;i++){
                    auto& t=info[i][j][h];t.must=true;t.lo=1000001;
                    for(int z=h;z;z&=z-1){
                        int a=__builtin_ctz(z);
                        if(a>>i&1){t.hi=max(t.hi,v[i][j][a]);t.lo=0;}
                        else {t.must=false;t.lo=min(t.lo,max(0,v[i][j][a]));}
                    }
                }
            }
        }
    }
    // Replace mandatory columns, or replace the entire packing. For a selected
    // optional item in the absolute test, budget its maximum foregone profit.
    bool improve(Item* a,int len,int cap,int target){
        sort(a,a+len,[](Item x,Item y){return Value(x.v)*y.w>Value(y.v)*x.w;});
        int l=cap,z=0,t=0;
        while(t<len&&a[t].w<=l){l-=a[t].w;z+=a[t++].v;}
        if(z>target)return true;
        if(t==len||Value(l)*a[t].v<Value(target+1-z)*a[t].w)return false;
        for(int k=t+1;k<len;k++)if(a[k].w<=l){
            l-=a[k].w;z+=a[k].v;if(z>target)return true;
        }
        vector<int> f(cap+1);
        for(int k=0;k<len;k++){
            for(int h=cap;h>=a[k].w;--h)f[h]=max(f[h],f[h-a[k].w]+a[k].v);
            if(f[cap]>target)return true;
        }
        return false;
    }
    Reason all(const Node& b)const{
        Reason r;for(int j=0;j<m;j++)r|=b.cause[j];return r;
    }
    bool fail(const Node& b,Reason& why){
        for(int i=0;i<n;i++){
            Item rel[N],absq[N];int nr=0,na=0,c=0,loss=0,lossA=0,extra=0;
            Reason r;
            for(int j=0;j<m;j++){
                auto e=info[i][j][b.dom[j]];int wt=w[i][j];
                if(e.must){
                    c+=wt;loss+=e.hi;rel[nr++]={wt,e.hi};r|=b.cause[j];
                    if(c>g.capacity(i)){why=r;return true;}
                }
                if(e.lo>0){
                    rel[nr++]={wt,e.lo};extra+=e.lo;r|=b.cause[j];
                }
                if(e.hi>0){lossA+=e.hi;absq[na++]={wt,e.hi};}
                else if(e.lo>0)absq[na++]={wt,e.lo};
            }
            if(extra>0){
                if(c&&improve(rel,nr,c,loss)){why=r;return true;}
                if(improve(absq,na,g.capacity(i),lossA)){why=all(b);return true;}
            }
        }
        return false;
    }
    // A column's reason implies every deletion currently recorded there.
    bool reduce(Node& b,int changed,Reason& why,bool test=true){
        Box prev{};
        if(changed>=0){prev=b.dom;prev[changed]=0;}
        bool again=true;
        while(again){
            again=false;
            for(int j=0;j<m;j++)if(prev[j]!=b.dom[j]){
                again=true;
                auto& a=support[j][prev[j]=b.dom[j]];
                for(int k=0;k<m;k++)if((b.dom[k]&a[k])!=b.dom[k]){
                    b.dom[k]&=a[k];b.cause[k]|=b.cause[j];
                    if(!b.dom[k]){why=b.cause[k];return false;}
                }
            }
        }
        return !test||!fail(b,why);
    }
    int count(const Node& b){
        int total=0;for(int j=0;j<m;j++)total+=__builtin_popcount(b.dom[j]);return total;
    }
    bool filter(Node& b,Reason& why,int& branch){
        bool again=true;
        while(again){
            again=false;long score=-1;branch=-1;
            int before=count(b);
            for(int j=0;j<m;j++)if(b.dom[j]&(b.dom[j]-1)){
                int total=0,ct=0,least=N*8;
                for(int h=b.dom[j];h;h&=h-1){
                    if((++probes&31)==0)check();
                    int bit=h&-h;
                    if(!(b.dom[j]&bit))continue;
                    Node tmp=b;tmp.dom[j]=bit;
                    // A probe assumption has no decision level. Discharge it
                    // when deriving that this state cannot occur.
                    tmp.cause[j].reset();
                    Reason r;
                    if(!reduce(tmp,j,r)){
                        if(trace.is_open())trace<<"D "<<j<<" "<<__builtin_ctz(bit)<<"\n";
                        dead++;again=true;
                        b.dom[j]^=bit;b.cause[j]|=r;
                        if(!b.dom[j]){why=b.cause[j];return false;}
                        if(!reduce(b,j,why))return false;
                    }else{
                        int drop=before-count(tmp);total+=drop;least=min(least,drop);ct++;
                    }
                }
                if(ct>1){
                    long v=10000L*total/ct+10000L*least;
                    if(v>score){score=v;branch=j;}
                }
            }
        }
        return true;
    }
    Reason visit(Node& b,Reason path,int level){
        check();nodes++;
        Reason why;int j=-1;
        if(mode=='W'){
            // Control: score each branch by pair propagation without acting
            // on failed probes or running a preliminary response test there.
            long score=-1;
            int before=count(b);
            for(int k=0;k<m;k++)if(b.dom[k]&(b.dom[k]-1)){
                int ct=0,total=0,least=N*8;
                for(int h=b.dom[k];h;h&=h-1){
                    if((++probes&31)==0)check();
                    Node tmp=b;tmp.dom[k]=h&-h;
                    Reason r;
                    int drop=reduce(tmp,k,r,false)?before-count(tmp):before;
                    total+=drop;least=min(least,drop);ct++;
                }
                long v=10000L*total/ct+10000L*least;
                if(v>score){score=v;j=k;}
            }
        }else if(!filter(b,why,j)){
            if(trace.is_open())trace<<"X\n";
            return why;
        }
        if(level==0){left=count(b);presolve=cpu()-begin;}
        Value ub=0;
        for(int k=0;k<m;k++){
            int u=0;
            for(int h=b.dom[k];h;h&=h-1)u=max(u,soc[k][__builtin_ctz(h)]);
            ub+=u;
        }
        if(ub<=best){if(trace.is_open())trace<<"U\n";return all(b);}
        if(j<0){
            auto x=g.empty();
            for(int k=0;k<m;k++)for(int i=0;i<n;i++)x[i][k]+=(__builtin_ctz(b.dom[k])>>i)&1;
            offer(x);if(trace.is_open())trace<<"V\n";return all(b);
        }
        if(trace.is_open())trace<<"B "<<j<<"\n";
        Reason combined=b.cause[j];
        int rem=b.dom[j];
        while(rem){
            int a=__builtin_ctz(rem);rem&=rem-1;
            Node child=b;child.dom[j]=1<<a;
            child.cause[j].reset();child.cause[j].set(level);
            Reason r;
            if(reduce(child,j,r))r=visit(child,path|child.cause[j],level+1);
            else if(trace.is_open())trace<<"X\n";
            if(!r[level]&&mode=='J'){
                if(rem){jumps++;skipped+=__builtin_popcount(rem);}
                return r;
            }
            r.reset(level);combined|=r;
        }
        return combined;
    }
    double begin=0;
    void run(){
        begin=cpu();
        Node b;setup(b);
        Reason r;
        if(reduce(b,-1,r))visit(b,r,0);
        else if(trace.is_open())trace<<"X\n";
        if(left<0){left=0;presolve=cpu()-begin;}
        check();
    }
};
int main(int argc,char**argv)try{
    double t=cpu();
    require(argc>=4,"strategic FILE W|S|J SECONDS [equilibrium rows]");
    double sec=stod(argv[3]);string mode=argv[2];
    require((mode=="J"||mode=="S"||mode=="W")&&isfinite(sec)&&sec>0,"invalid configuration");
    ifstream f(argv[1]);Game g(f);
    require(g.n<=3&&g.m<=N,"at most 3 players and 128 items");
    auto e=new Engine(g,mode[0],t+sec);
    bool limit=false;
    int first=4;
    if(argc>5&&string(argv[4])=="--trace"){
        require(mode=="S","proof traces require S");first=6;
        e->trace.open(argv[5]);require(bool(e->trace),"cannot open trace");
    }
    try{if(argc>first)e->offer(Profile(argv+first,argv+argc),true);e->run();}catch(Limit&){limit=true;}
    cout<<"{\"elapsed\":"<<cpu()-t<<",\"status\":\""<<(limit?"limit":e->best<0?"infeasible":"optimal")
        <<"\",\"welfare\":"<<(e->best<0?"null":to_string(e->best))<<",\"nodes\":"<<e->nodes
        <<",\"probes\":"<<e->probes<<",\"deletions\":"<<e->dead<<",\"jumps\":"<<e->jumps
        <<",\"skipped\":"<<e->skipped<<",\"initial\":"<<e->initial<<",\"left\":"<<e->left
        <<",\"presolve\":"<<e->presolve<<",\"profile\":[";
    for(int i=0;i<int(e->ans.size());i++)cout<<(i?",":"")<<'"'<<e->ans[i]<<'"';
    cout<<"]}\n";delete e;
}catch(exception& e){cerr<<e.what()<<endl;return 1;}
