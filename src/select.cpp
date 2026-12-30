#include "budget_clock.hpp"
// Welfare selection in diagonal binary knapsack games. All bounds are integral.
#include "game.hpp"
#include <cmath>
#include <ctime>
#include <iostream>
#include <fstream>
using namespace ipg;
using Row = std::vector<Value>;
using Table = std::vector<Row>;
constexpr Value NEG = -(Value(1)<<60);
double cpu(){return ipg::budget_seconds();}
struct Limit {};
struct Tree {
    const Game& g;
    char mode;
    double end;
    int n,m,K;
    Profile x,best;
    Row pay,loose;
    std::vector<int> used;
    std::vector<Table> suffix, prefix;
    std::vector<std::vector<int>> order;
    long nodes=0,objective=0,strategic=0,leaves=0,integrated=0;
    Value incumbent=NEG, open=NEG;
    void check(){if(cpu()>=end) throw Limit{};}
    Tree(const Game& game,char c,double t): g(game),mode(c),end(t),
        n(g.n),m(g.m),K(1<<n),x(g.empty()),pay(n),loose(m+1),
        used(n),suffix(n),prefix(n),order(m) {}
    void accept(const Profile& y){
        auto s=g.score(y);
        check();
        Value v=std::accumulate(s.payoff.begin(),s.payoff.end(),Value(0));
        if(!s.regret && v>incumbent){incumbent=v;best=y;}
    }
    void prepare(){
        auto y=x;
        for(int pass=0;pass<6;pass++){
            bool changed=false;
            for(int i=0;i<n;i++){changed|=g.improve(i,y);check();}
            if(!changed){accept(y);break;}
        }
        for(int i=0;i<n;i++){
            int b=g.capacity(i);
            if(mode>='C') suffix[i]=Table(m+1,Row(b+1,mode=='E'?NEG:0));
            if(mode=='E'){
                suffix[i][m][0]=0;
                prefix[i]=Table(m+1,Row(b+1));
            }
            check();
        }
        for(int j=m-1;j>=0;j--){
            check();
            Row welfare(K), high(n,NEG);
            for(int a=0;a<K;a++) for(int i=0;i<n;i++) if(a>>i&1){
                Value v=g.coefficient(i,j,a);
                welfare[a]+=v;
                high[i]=std::max(high[i],v);
            }
            loose[j]=loose[j+1]+*std::max_element(welfare.begin(),welfare.end());
            auto& o=order[j];o.resize(K);std::iota(o.begin(),o.end(),0);
            std::stable_sort(o.begin(),o.end(),[&](int a,int b){return welfare[a]>welfare[b];});
            if(mode>='C') for(int i=0;i<n;i++){
                auto& d=suffix[i];d[j]=d[j+1];
                int w=g.weight(i,j);
                for(int h=w;h<=g.capacity(i);h++) if(d[j+1][h-w]!=NEG)
                    d[j][h]=std::max(d[j][h],d[j+1][h-w]+high[i]);
            }
        }
    }
    // Rebuild the response on the fixed columns for B and D.
    bool unstable(int j,int i){
        Row f(used[i]+1);
        for(int k=0;k<j;k++){
            int mask=0;
            for(int p=0;p<n;p++) mask|=(x[p][k]-'0')<<p;
            Value v=g.coefficient(i,k,mask);
            int w=g.weight(i,k);
            for(int h=used[i];h>=w;--h) f[h]=std::max(f[h],f[h-w]+v);
        }
        return f.back()>pay[i];
    }
    void visit(int j,Value parent){
        Value total=std::accumulate(pay.begin(),pay.end(),Value(0));
        Value ub=std::min(parent,total+loose[j]);
        try{
            if((nodes++&63)==0) check();
            if(ub<=incumbent){objective++;return;}
            if(mode>='C'){
                Value sum=total;
                for(int i=0;i<n;i++){
                    int b=g.capacity(i),r=b-used[i];
                    if(mode!='E'){sum+=suffix[i][j][r];continue;}
                    // A suffix of weight h leaves b-h for a prefix response.
                    auto& f=prefix[i][j];
                    if(f[used[i]]>pay[i]){strategic++;return;}
                    int first=int(std::upper_bound(f.begin(),f.end(),pay[i])-f.begin());
                    Value u=NEG;
                    for(int h=std::max(0,b-first+1);h<=r;h++)
                        u=std::max(u,suffix[i][j][h]);
                    if(u==NEG){integrated++;return;}
                    sum+=u;
                }
                ub=std::min(ub,sum);
                if(ub<=incumbent){objective++;return;}
            }
            if(j==m){leaves++;accept(x);return;}
            if(mode=='B'||mode=='D') for(int i=0;i<n;i++)
                if(unstable(j,i)){strategic++;return;}
            for(int a:order[j]){
                bool ok=true;
                for(int i=0;i<n;i++) if((a>>i&1)&&used[i]+g.weight(i,j)>g.capacity(i))ok=false;
                if(!ok) continue;
                for(int i=0;i<n;i++){
                    int w=g.weight(i,j);
                    Value v=g.coefficient(i,j,a);
                    x[i][j]='0'+((a>>i)&1);
                    if(a>>i&1){used[i]+=w;pay[i]+=v;}
                    if(mode=='E'){
                        auto& f=prefix[i][j+1];f=prefix[i][j];
                        for(int h=g.capacity(i);h>=w;--h) f[h]=std::max(f[h],f[h-w]+v);
                    }
                }
                visit(j+1,ub);
                for(int i=0;i<n;i++) if(a>>i&1){
                    used[i]-=g.weight(i,j);pay[i]-=g.coefficient(i,j,a);
                }
                if(ub<=incumbent) break;
            }
        }catch(Limit&){open=std::max(open,ub);throw;}
    }
};
int main(int argc,char** argv) try {
    require(argc==4,"select FILE A|B|C|D|E SECONDS");
    double t=cpu(),sec=std::stod(argv[3]);
    std::string c=argv[2];
    require(c.size()==1&&c[0]>='A'&&c[0]<='E'&&sec>0&&std::isfinite(sec),"invalid settings");
    std::ifstream in(argv[1]);Game g(in);
    require(g.n<=8&&g.m<=512,"selection supports at most 8 players and 512 items");
    Value cells=0;
    for(int i=0;i<g.n;i++) cells+=Value(g.m+1)*(g.capacity(i)+1);
    require(cells<=20000000,"selection DP memory limit");
    Tree s(g,c[0],t+sec);
    bool timeout=false;
    try{s.prepare();s.visit(0,INT64_MAX);s.check();}catch(Limit&){timeout=true;}
    double elapsed=cpu()-t;
    auto val=[](Value z){return z==NEG?std::string("null"):std::to_string(z);};
    std::cout<<"{\"config\":\""<<c<<"\",\"status\":\""<<(timeout?"limit":s.best.empty()?"infeasible":"optimal")
        <<"\",\"elapsed\":"<<elapsed<<",\"nodes\":"<<s.nodes<<",\"objective\":"<<s.objective
        <<",\"strategic\":"<<s.strategic<<",\"integrated\":"<<s.integrated<<",\"leaves\":"<<s.leaves
        <<",\"welfare\":"<<val(s.incumbent)<<",\"upper\":"<<val(timeout?s.open:s.incumbent)<<",\"profile\":[";
    for(size_t i=0;i<s.best.size();i++)std::cout<<(i?",":"")<<'"'<<s.best[i]<<'"';
    std::cout<<"]}\n";
} catch(std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
