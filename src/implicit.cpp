#include "budget_clock.hpp"
// Single-resource strategic separation on partial bit assignments.
#include "game.hpp"
#include <cmath>
#include <ctime>
#include <iostream>
#include <fstream>
using namespace ipg;
using namespace std;
double now(){return ipg::budget_seconds();}
struct Limit {};
struct Solver {
    Game& g;
    char mode;
    double end;
    long nodes=0,changes=0,probes=0,packs=0;
    int fixed=-1;
    Value best=-1;
    Profile ans;
    using Lit=std::tuple<int,int,char>;
    std::vector<std::vector<Lit>> pool;
    long learned=0,hits=0,units=0,support=0,blocked=0;
    Solver(Game& game,char c,double t):g(game),mode(c),end(t){}
    // Project the nonnegative-profit conditions jointly on each touched column.
    bool correlated(Profile& x,bool& changed){
        for(int j=0;j<g.m;j++){
            int one=0,zero=0;
            for(int i=0;i<g.n;i++){
                if(x[i][j]=='1')one|=1<<i;
                if(x[i][j]=='0')zero|=1<<i;
            }
            if(!one)continue;
            int free=((1<<g.n)-1)^(one|zero),yes=0,no=0;
            for(int a=free;;a=(a-1)&free){
                int mask=one|a;bool valid=true;
                for(int i=0;i<g.n&&valid;i++)if(mask>>i&1){
                    Value v=g.base(i,j);
                    for(int k=0;k<g.n;k++)if(k!=i&&(mask>>k&1))v+=g.interaction(i,k,j);
                    valid=v>=0;
                }
                if(valid){yes|=mask;no|=~mask;}
                if(!a||((yes&no&free)==free&&yes))break;
            }
            if(!yes){blocked++;return false;}
            for(int i=0;i<g.n;i++)if((free>>i&1)&&!((yes&no)>>i&1)){
                x[i][j]=(yes>>i&1)?'1':'0';support++;changed=true;
            }
        }
        return true;
    }
    bool propagate(Profile& x,bool& changed){
        for(auto& cut:pool){
            int missing=0;Lit last{};
            for(auto [i,j,b]:cut){
                if(x[i][j]=='?'){last={i,j,b};if(++missing>1)break;}
                else if(x[i][j]!=b){missing=2;break;}
            }
            if(!missing){hits++;return false;}
            if(missing==1){
                auto [i,j,b]=last;x[i][j]=b=='1'?'0':'1';changed=true;units++;
            }
        }
        return true;
    }
    // Drop j or trade it for an excluded item t of no greater weight.
    bool exchange(const Profile& x,int i,const vector<Value>& l,const vector<Value>& h){
        for(int j=0;j<g.m;j++)if(x[i][j]=='1'){
            int t=-1;
            if(h[j]>=0){
                for(int k=0;k<g.m;k++)if(x[i][k]=='0'&&g.weight(i,k)<=g.weight(i,j)&&l[k]>h[j]){t=k;break;}
                if(t<0)continue;
            }
            vector<Lit> cut{{i,j,'1'}};
            Value margin=(t<0?0:l[t])-h[j];
            if(t>=0)cut.emplace_back(i,t,'0');
            vector<pair<Value,Lit>> loss;
            for(int a:{j,t})if(a>=0)for(int k=0;k<g.n;k++)if(k!=i&&x[k][a]!='?'){
                Value c=Value(g.interaction(i,k,a))*(a==j?-1:1);
                Value d=(x[k][a]=='1'?c:0)-min<Value>(0,c);
                if(d)loss.push_back({d,{k,a,x[k][a]}});
            }
            sort(loss.begin(),loss.end());
            for(auto [d,lit]:loss)if(d<margin)margin-=d;else cut.push_back(lit);
            if(pool.size()==512)pool.erase(pool.begin());
            pool.push_back(std::move(cut));learned++;return false;
        }
        return true;
    }
    void check(){if(now()>=end)throw Limit{};}
    void offer(const Profile& x,bool seed=false){
        Score s=g.score(x);check();
        require(!seed||s.regret==0,"invalid seed");
        Value v=accumulate(s.payoff.begin(),s.payoff.end(),Value(0));
        if(!s.regret&&v>best){ans=x;best=v;}
    }
    // The relative replacement keeps optional selections intact.
    bool filter(Profile& x,Value& ub){
        int m=g.m;
        vector<Value> l(m),h(m),v(m);
        vector<int> w(m),positive;
        bool changed;
        do{
            check();changed=false;ub=0;
            bool cuts=mode=='K'||mode=='C';
            if(cuts&&!propagate(x,changed))return false;
            if((mode=='A'||mode=='K')&&!correlated(x,changed))return false;
            for(int i=0;i<g.n;i++){
                Value must=0,possible=0,cost=0;
                positive.clear();
                for(int j=0;j<m;j++){
                    w[j]=g.weight(i,j);l[j]=h[j]=g.base(i,j);
                    for(int k=0;k<g.n;k++)if(k!=i){
                        int c=g.interaction(i,k,j);
                        if(x[k][j]=='1'){l[j]+=c;h[j]+=c;}
                        if(x[k][j]=='?'){l[j]+=min(0,c);h[j]+=max(0,c);}
                    }
                    if(x[i][j]!='0'){possible+=w[j];ub+=max<Value>(0,h[j]);}
                    if(x[i][j]=='1'){must+=w[j];cost+=h[j];if(!cuts&&h[j]<0)return false;}
                    if(l[j]>0&&x[i][j]=='?')positive.push_back(j);
                }
                int cap=g.capacity(i);
                if(cuts&&!exchange(x,i,l,h))return false;
                if(must>cap)return false;
                for(int j=0;j<m;j++){
                    char b=x[i][j];
                    Value need=must+(b=='1'?0:w[j]);
                    bool no=h[j]<0||need>cap;
                    bool yes=l[j]>0&&(possible+(b=='0'?w[j]:0)<=cap);
                    if(mode!='B'&&!no&&b!='0'){
                        // Every strictly better, lighter optional item must fit too.
                        for(int k:positive)if(w[k]<=w[j]&&l[k]>h[j])need+=w[k];
                        no=need>cap;
                    }
                    if((yes&&no)||(no&&b=='1')||(yes&&b=='0'))return false;
                    if(b=='?'&&(yes||no)){
                        x[i][j]=no?'0':'1';changed=true;changes++;
                    }
                }
                if(mode!='B'&&!changed){
                    for(int j=0;j<m;j++)v[j]=x[i][j]=='1'?h[j]:x[i][j]=='0'?l[j]:0;
                    if(must>0){
                        packs++;if(corePack(int(must),w,v)>cost)return false;
                    }
                    Value all=cost;
                    for(int j=0;j<m;j++)if(x[i][j]=='?'){v[j]=max<Value>(0,h[j]);all+=v[j];}
                    packs++;if(corePack(cap,w,v)>all)return false;
                }
                check();
            }
        }while(changed);
        return true;
    }
    struct Frame {int i,j;vector<pair<int,int>> added;};
    void search(Profile& x){
      vector<Frame> path;
      Profile current=x;
      for(;;){
        x=current;
        auto advance=[&]()->bool{
        nodes++;Value ub;
        if(!filter(x,ub)||ub<=best)return false;
        if(path.empty()){
            fixed=g.n*g.m;
            for(auto& s:x)fixed-=count(s.begin(),s.end(),'?');
            if(mode=='P'){
                for(int j=0;j<g.m;j++)for(int i=0;i<g.n;i++)if(x[i][j]=='?'){
                    for(char bit:{'1','0'}){
                        Profile trial=x;trial[i][j]=bit;probes++;
                        Value bound;
                        if(!filter(trial,bound)){
                            x[i][j]=bit=='1'?'0':'1';changes++;
                            if(!filter(x,ub))return false;
                            fixed=g.n*g.m;
                            for(auto& s:x)fixed-=count(s.begin(),s.end(),'?');
                            break;
                        }
                    }
                }
            }
        }
        // Split a single player decision. No column mask is enumerated.
        for(int j=0;j<g.m;j++)for(int i=0;i<g.n;i++)if(x[i][j]=='?'){
            Frame f{i,j,{}};
            for(int k=0;k<g.n;k++)for(int t=0;t<g.m;t++)
                if(x[k][t]!=current[k][t])f.added.emplace_back(k,t);
            current=x;current[i][j]='1';
            path.push_back(std::move(f));
            return true;
        }
        offer(x);return false;
        };
        if(advance())continue;
        while(!path.empty()&&current[path.back().i][path.back().j]=='0'){
            auto& f=path.back();
            current[f.i][f.j]='?';
            for(auto [i,j]:f.added)current[i][j]='?';
            path.pop_back();
        }
        if(path.empty())return;
        current[path.back().i][path.back().j]='0';
      }
    }
};
int main(int argc,char** argv)try{
    double t=now();
    require(argc>=4,"implicit FILE B|D|P|A|C|K SECONDS [start rows]");
    double sec=stod(argv[3]);string c=argv[2];
    require(sec>0&&isfinite(sec)&&(c=="B"||c=="D"||c=="P"||c=="A"||c=="C"||c=="K"),"invalid mode");
    ifstream in(argv[1]);Game g(in);g.use_core=true;
    require(g.n*g.m<=30000,"implicit size guard");
    require((c!="A"&&c!="K")||g.n<=10,"support limited to ten players");
    Solver s{g,c[0],t+sec};
    Profile x(g.n,string(g.m,'?'));bool stop=false;
    try{
        if(argc>4)s.offer(Profile(argv+4,argv+argc),true);
        s.search(x);s.check();
    }catch(Limit&){stop=true;}
    cout<<"{\"status\":\""<<(stop?"limit":s.best<0?"infeasible":"optimal")
        <<"\",\"elapsed\":"<<now()-t<<",\"fixed\":"<<s.fixed<<",\"probes\":"<<s.probes
        <<",\"nodes\":"<<s.nodes<<",\"packs\":"<<s.packs<<",\"welfare\":"<<(s.best<0?"null":to_string(s.best))
        <<",\"learned\":"<<s.learned<<",\"hits\":"<<s.hits<<",\"units\":"<<s.units
        <<",\"support\":"<<s.support<<",\"blocked\":"<<s.blocked<<",\"profile\":[";
    for(int i=0;i<int(s.ans.size());i++)cout<<(i?",\"":"\"")<<s.ans[i]<<'"';
    cout<<"]}\n";
}catch(exception& e){cerr<<e.what()<<endl;return 1;}
