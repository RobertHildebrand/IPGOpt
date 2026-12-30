#include "budget_clock.hpp"
// Prefix replacement, attainable residual loads and reusable deviation conflicts.
#include "game.hpp"
#include <cmath>
#include <ctime>
#include <iostream>
#include <fstream>
using namespace ipg;
using Row=std::vector<Value>;
using Grid=std::vector<Row>;
using Ints=std::vector<int>;
using Conflict=std::vector<std::pair<int,int>>;
constexpr Value none=-(Value(1)<<60);
double cpu(){return ipg::budget_seconds();}
struct Limit {};
struct Player {
    int b,c,stride,h=0,k=0;
    Value pay=0;
    Ints w,z;
    Grid f,u;
    int at(int a,int d)const{return a*stride+d;}
    // Update one capacity rectangle, either at most (response) or exact (suffix).
    void extend(Row& out,const Row& in,int j,Value v)const{
        out=in;
        int delta=at(w[j],z[j]);
        for(int a=w[j];a<=b;++a)
            for(int t=at(a,z[j]);t<=at(a,c);++t)
                if(in[t-delta]!=none)out[t]=std::max(out[t],in[t-delta]+v);
    }
};
struct Search {
    const Game& g;
    const int n,m,M;
    char mode;
    double end;
    std::vector<Player> p;
    Ints order,x,ans;
    std::vector<Ints> states;
    std::vector<std::vector<Conflict>> pool;
    Row rest,lambda,mu;
    Value best=none,root=none;
    long nodes=0,hits=0,learned=0,empty=0,prunes=0;
    void check(){if(cpu()>=end)throw Limit{};}
    Search(const Game& game,char md,double dl):g(game),n(g.n),m(g.m),M(1<<n),
      mode(md),end(dl),p(n),order(m),x(m),states(m),pool(M*m),rest(m+1),lambda(n),mu(n){}
    void read(const std::string& file){
        bool two=file!="-";
        std::ifstream in;
        if(two)in.open(file);
        auto readInt=[&](int l,int h){
            int v;require(bool(in>>v)&&v>=l&&v<=h,"invalid second budget");return v;
        };
        Value cells=0;
        for(int i=0;i<n;i++){
            auto& a=p[i];a.b=g.capacity(i);a.c=two?readInt(0,100000):0;
            a.stride=a.c+1;
            cells+=Value(a.b+1)*a.stride*(m+1);
            require(cells<=12000000,"resource table too large");
            a.w.resize(m);a.z.resize(m);
        }
        for(int j=0;j<m;j++)for(int i=0;i<n;i++){
            p[i].w[j]=std::min(g.weight(i,j),p[i].b+1);
            p[i].z[j]=two?std::min(readInt(0,1000000000),p[i].c+1):0;
        }
        std::string s;
        if(two)require(!(in>>s),"trailing second resource data");
    }
    Value value(int i,int j,int a)const{return g.coefficient(i,j,a);}
    Value price(int j,int a)const{
        Value z=0;
        for(int i=0;i<n;i++)if(a>>i&1)
            z+=16*value(i,j,a)-lambda[i]*p[i].w[j]-mu[i]*p[i].z[j];
        return z;
    }
    // Minimize the separable Lagrangian bound along a grid coordinate.
    void tune(int i,bool second){
        auto& l=second?mu[i]:lambda[i];
        auto& w=second?p[i].z:p[i].w;
        int b=second?p[i].c:p[i].b;
        l=0;
        Row diff(m,none);
        for(int j=0;j<m;j++){
            Value skip=none,take=none;
            for(int a:states[j]){
                auto& q=(a>>i&1)?take:skip;
                q=std::max(q,price(j,a));
            }
            if(take!=none)diff[j]=take-skip;
        }
        auto dual=[&](Value t){
            Value z=t*b;
            for(int j=0;j<m;j++)z+=std::max<Value>(0,diff[j]-t*w[j]);
            return z;
        };
        Value hi=1000000;
        while(l<hi){
            Value mid=(l+hi)/2;
            if(dual(mid+1)<dual(mid))l=mid+1;else hi=mid;
        }
    }
    void warm(){
        // Six strict response sweeps, also used with the second constraint.
        for(int pass=0;pass<6;pass++){
            bool change=false;
            for(int i=0;i<n;i++){
                auto& a=p[i];Value pay=0;
                for(int j=0;j<m;j++){
                    Value v=value(i,j,x[j]);
                    if(x[j]>>i&1)pay+=v;
                    a.extend(a.f[j+1],a.f[j],j,v);
                }
                check();
                int t=a.at(a.b,a.c);
                if(a.f[m][t]<=pay)continue;
                change=true;
                for(int j=m-1;j>=0;j--){
                    x[j]&=~(1<<i);
                    if(a.f[j+1][t]>a.f[j][t]){
                        x[j]|=1<<i;t-=a.at(a.w[j],a.z[j]);
                    }
                }
            }
            if(!change){
                Value v=0;
                for(auto& a:p)v+=a.f[m].back();
                check();best=v;ans=x;break;
            }
        }
    }
    void prepare(bool cold){
        for(auto& a:p){
            int cells=a.at(a.b,a.c)+1;
            a.f=Grid(m+1,Row(cells));a.u=Grid(m+1,Row(cells,none));
            a.u[m][0]=0;check();
        }
        if(!cold)warm();
        std::iota(order.begin(),order.end(),0);
        for(int j=0;j<m;j++)for(int a=0;a<M;a++){
            bool ok=true;
            for(int i=0;i<n;i++)if(a>>i&1)
                if(p[i].w[j]>p[i].b||p[i].z[j]>p[i].c||
                   (mode=='T'&&value(i,j,a)<0))ok=false;
            if(ok)states[j].push_back(a);
        }
        if(mode=='T')for(int round=0;round<4;round++)for(int i=0;i<n;i++){
            tune(i,false);if(p[i].c)tune(i,true);check();
        }
        Row gap(m);
        for(int j=0;j<m;j++){
            auto& s=states[j];
            std::stable_sort(s.begin(),s.end(),[&](int a,int b){return price(j,a)>price(j,b);});
            if(s.size()>1)gap[j]=price(j,s[0])-price(j,s[1]);
        }
        if(mode=='T')std::stable_sort(order.begin(),order.end(),[&](int a,int b){return gap[a]>gap[b];});
        for(int d=m-1;d>=0;d--){
            int j=order[d];
            rest[d]=rest[d+1]+price(j,states[j][0]);
            for(int i=0;i<n;i++){
                auto& a=p[i];Value hi=none;
                for(int s:states[j])if(s>>i&1)hi=std::max(hi,value(i,j,s));
                if(hi==none)a.u[d]=a.u[d+1];
                else a.extend(a.u[d],a.u[d+1],j,hi);
            }
            check();
        }
    }
    // Dropping and adding the changed items is feasible at every matching
    // profile because the traced packing uses no more of either resource.
    void learn(int d,int i){
        auto& a=p[i];int t=a.at(a.h,a.k);
        Conflict clause;
        for(int r=d-1;r>=0;r--){
            int j=order[r];
            bool take=a.f[r+1][t]>a.f[r][t];
            if(take)t-=a.at(a.w[j],a.z[j]);
            if(take!=bool(x[j]>>i&1))clause.emplace_back(j,x[j]);
        }
        auto& v=pool[clause.front().first*M+clause.front().second];
        if(v.size()<48&&clause.size()<=10){v.push_back(std::move(clause));learned++;}
    }
    bool blocked(int j,int s){
        for(auto& clause:pool[j*M+s]){
            bool match=true;
            for(auto [k,t]:clause)if(x[k]!=t){match=false;break;}
            if(match){hits++;return true;}
        }
        return false;
    }
    void visit(int d){
        if((nodes++&15)==0)check();
        Value ub=0,z=rest[d];
        for(int i=0;i<n;i++){
            auto& a=p[i];auto& f=a.f[d];
            if(f[a.at(a.h,a.k)]>a.pay){
                if(mode=='L'||mode=='T')learn(d,i);
                return;
            }
            int r=a.b-a.h,s=a.c-a.k;
            Value u=none;
            for(int k=0;k<=s;k++){
                // Find the first suffix weight blocking every prefix improvement.
                int l=0,h=r;
                if(mode!='P')while(l<h){
                    int mid=(l+h)/2;
                    if(f[a.at(a.b-mid,a.c-k)]>a.pay)l=mid+1;else h=mid;
                }
                for(int q=l;q<=r;q++){
                    if(mode!='P'&&f[a.at(a.b-q,a.c-k)]>a.pay)continue;
                    u=std::max(u,a.u[d][a.at(q,k)]);
                }
            }
            if(u==none){empty++;return;}
            ub+=a.pay+u;z+=16*a.pay+lambda[i]*r+mu[i]*s;
        }
        ub=std::min(ub,z/16);
        if(!d)root=ub;
        if(ub<=best){prunes++;return;}
        if(d==m){
            for(auto& a:p)if(a.f[d].back()>a.pay)return;
            check();best=ub;ans=x;return;
        }
        int j=order[d];
        for(int s:states[j]){
            x[j]=s;
            if((mode=='L'||mode=='T')&&blocked(j,s))continue;
            bool ok=true;
            for(int i=0;i<n;i++)if(s>>i&1){
                auto& a=p[i];
                if(a.h+a.w[j]>a.b||a.k+a.z[j]>a.c)ok=false;
            }
            if(!ok)continue;
            for(int i=0;i<n;i++){
                auto& a=p[i];Value v=value(i,j,s);
                a.extend(a.f[d+1],a.f[d],j,v);
                if(s>>i&1){a.h+=a.w[j];a.k+=a.z[j];a.pay+=v;}
            }
            visit(d+1);
            for(int i=0;i<n;i++)if(s>>i&1){
                auto& a=p[i];a.h-=a.w[j];a.k-=a.z[j];a.pay-=value(i,j,s);
            }
            if(ub<=best)break;
        }
    }
};
int main(int argc,char** argv)try{
    double start=cpu();
    require(argc==5||argc>=6,"resources FILE SECOND|- P|R|L|T SECONDS");
    std::string mode=argv[3];double sec=std::stod(argv[4]);
    require(mode.size()==1&&std::string("PRLT").find(mode)!=std::string::npos&&
            sec>0&&std::isfinite(sec),"invalid settings");
    std::ifstream in(argv[1]);Game g(in);
    require(g.m<=512&&g.n<=8,"resource solver size limit");
    Search s(g,mode[0],start+sec);s.read(argv[2]);
    bool limit=false;
    try{
        if(argc>5){
            require(std::string(argv[5])=="--proof"&&std::string(argv[2])=="-","single budget proof only");
            if(argc>6){
                Profile y(argv+6,argv+argc);
                auto a=g.score(y);
                require(!a.regret,"invalid equilibrium");
                s.check();
                s.best=std::accumulate(a.payoff.begin(),a.payoff.end(),Value(0));
                s.ans.assign(g.m,0);
                for(int j=0;j<g.m;j++)for(int i=0;i<g.n;i++)s.ans[j]|=(y[i][j]-'0')<<i;
            }
        }
        s.prepare(argc>5);s.visit(0);s.check();}catch(Limit&){limit=true;}
    auto number=[](Value a){return a==none?"null":std::to_string(a);};
    std::cout<<"{\"status\":\""<<(limit?"limit":s.ans.empty()?"infeasible":"optimal")
             <<"\",\"elapsed\":"<<cpu()-start<<",\"welfare\":"<<number(s.best)
             <<",\"upper\":"<<number(limit?s.root:s.best)<<",\"nodes\":"<<s.nodes
             <<",\"learned\":"<<s.learned<<",\"hits\":"<<s.hits<<",\"empty\":"<<s.empty
             <<",\"profile\":[";
    if(!s.ans.empty())for(int i=0;i<g.n;i++){
        std::cout<<(i?",\"":"\"");
        for(int v:s.ans)std::cout<<((v>>i)&1);
        std::cout<<'"';
    }
    std::cout<<"]}\n";
}catch(std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
