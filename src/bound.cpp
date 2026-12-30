#include "budget_clock.hpp"
// Lower bound by a cover of possible sets of nearly full players.
#include "game.hpp"
#include <ctime>
#include <fstream>
#include <iostream>
using namespace std;
using namespace ipg;
double cpu(){return ipg::budget_seconds();}
struct Timeout{};
struct Bound{
    const Game& g;
    double end;
    int n,m,N;
    bool lag;
    bool refine=false,dynamic=false;
    ostream* cert=nullptr;
    int target=0;
    vector<int> order;
    // Split on whether a cheap, heavy selected item exists. In its presence
    // no omitted light item can exceed the profit threshold plus target.
    bool group(int B,int depth){
        check();tests++;
        vector<int> p(n),sign(n),choice(m);
        vector<Value> rhs(n),load(n);
        for(int i=0;i<n;i++){
            bool tight=B>>i&1;
            sign[i]=tight?1:-1;
            rhs[i]=tight?g.capacity(i)-W[i]+1:W[i]-g.capacity(i);
            p[i]=tight?1000:0;
        }
        for(int t=0;t<(lag?18:1);t++){
            check();Value margin=0;fill(load.begin(),load.end(),0);
            for(int i=0;i<n;i++)margin+=rhs[i]*p[i];
            for(int j:order){
                int pick=-1;Value high=0;
                for(auto [a,req]:cols[j])if(!(req&~B)){
                    Value val=0;
                    if(lag)for(int b=a;b;b&=b-1){
                        int i=__builtin_ctz(unsigned(b));val+=Value(sign[i])*p[i]*g.weight(i,j);
                    }
                    if(pick<0||val>high){high=val;pick=a;}
                    if(!lag)break;
                }
                if(pick<0){
                    if(cert)*cert<<"E "<<j<<'\n';
                    empty++;return true;
                }
                choice[j]=pick; margin-=high;
                for(int i=0;i<n;i++)if(pick>>i&1)load[i]+=sign[i]*g.weight(i,j);
            }
            if(lag&&margin>0){
                if(cert){*cert<<"D";for(int v:p)*cert<<' '<<v;*cert<<'\n';}
                dual++;return true;
            }
            bool satisfied=true;
            for(int i=0;i<n;i++){
                Value diff=rhs[i]-load[i];if(diff>0)satisfied=false;
                p[i]=int(clamp<Value>(p[i]+6000*diff/(max(1,g.capacity(i))*(1+t/4)),0,10000));
            }
            if(satisfied)break;
        }
        if(!refine||!B||depth>=6*n)return false;
        while(!(B>>(depth%n)&1))depth++;
        if(depth>=6*n)return false;
        const int ws[]={50,25,75,40,65,15},vs[]={32,15,60,65,17,42};
        int i=depth%n,w=ws[depth/n],v=vs[depth/n];
        if(dynamic){
            // A violated exchange in the current support maximizer selects the split.
            Value most=0;
            for(int k=0;k<n;k++)if(B>>k&1){
                vector<int> items(m);iota(items.begin(),items.end(),0);
                sort(items.begin(),items.end(),[&](int a,int b){
                    if(g.weight(k,a)!=g.weight(k,b))return g.weight(k,a)<g.weight(k,b);
                    return ((choice[a]>>k)&1)<((choice[b]>>k)&1);
                });
                int add=-1;Value hi=0;
                for(int j:items){
                    Value profit=g.coefficient(k,j,choice[j]);
                    if(!(choice[j]>>k&1)){
                        if(profit>hi){hi=profit;add=j;}
                    }else if(add>=0&&hi-profit-target>most){
                        most=hi-profit-target;i=k;
                        w=(g.weight(k,add)+g.weight(k,j))/2;
                        v=int(max<Value>(0,(profit+hi-target-1)/2));
                    }
                }
            }
            if(!most)return false;
        }
        if(cert)*cert<<"S "<<i<<' '<<w<<' '<<v<<'\n';
        auto old=cols;
        for(int side=0;side<2;side++){
            for(int j=0;j<m;j++){
                auto& c=cols[j];c.clear();
                for(auto a:old[j])if(!(a.required&~B)){
                    bool on=a.bits>>i&1;
                    Value u=g.coefficient(i,j,a.bits);
                    if(side==0?on&&g.weight(i,j)>=w&&u<=v:
                       !on&&g.weight(i,j)<=w&&u>v+target)continue;
                    c.push_back(a);
                }
            }
            if(!group(B,depth+1))return false;
        }
        cols.swap(old);
        return true;
    }
    long tests=0,empty=0,dual=0;
    vector<int> W;
    struct Pattern{int bits,required;};
    vector<vector<Pattern>> cols;
    Bound(const Game& game,double deadline,bool dualMode):
        g(game),end(deadline),n(g.n),m(g.m),N(1<<n),lag(dualMode),W(n),cols(m){
        for(int i=0;i<n;i++)for(int j=0;j<m;j++)W[i]=max(W[i],g.weight(i,j));
    }
    void check(){if(cpu()>=end)throw Timeout{};}
    bool exclude(int T){
        for(int j=0;j<m;j++){
            check();auto& c=cols[j];c.clear();
            for(int a=0;a<N;a++){
                bool ok=true;int req=0;
                for(int i=0;i<n;i++){
                    Value v=g.coefficient(i,j,a);
                    if(a>>i&1){
                        if(v< -T||g.weight(i,j)>g.capacity(i)){ok=false;break;}
                    }else if(v>T)req|=1<<i;
                }
                if(ok)c.push_back({a,req});
            }
        }
        target=T;order.resize(m);iota(order.begin(),order.end(),0);
        sort(order.begin(),order.end(),[&](int j,int k){return cols[j].size()<cols[k].size();});
        for(int B=N-1;B>=0;--B)if(!group(B,0))return false;
        return true;
    }
};
int main(int argc,char**argv)try{
    double start=cpu();
    require(argc==4||argc==5,"bound FILE local|dual|swap|exchange seconds [target]");
    string mode=argv[2];require(mode=="local"||mode=="dual"||mode=="swap"||mode=="exchange","invalid bound");
    double sec=stod(argv[3]);require(sec>0,"invalid time");
    ifstream f(argv[1]);Game g(f);
    require(g.n<=10&&g.m<=2000,"bound limited to 10 players and 2000 items");
    Bound b(g,start+sec,mode!="local");b.dynamic=mode=="exchange";b.refine=mode=="swap"||b.dynamic;
    if(argc==5){
        b.cert=&cout;int T=stoi(argv[4]);require(T>=0&&T<=65535,"bad target");
        require(b.exclude(T),"unproved target");return 0;
    }
    int lo=0,hi=1;bool stop=false;
    try{
        while(b.exclude(hi-1)){lo=hi;if(hi>=65536)break;hi*=2;}
        while(lo+1<hi){int mid=(lo+hi)/2;if(b.exclude(mid-1))lo=mid;else hi=mid;}
    }catch(Timeout&){stop=true;}
    cout<<"{\"lower\":"<<lo<<",\"subsets\":"<<b.tests<<",\"empty\":"<<b.empty
        <<",\"dual\":"<<b.dual<<",\"elapsed\":"<<cpu()-start<<",\"timeout\":"<<(stop?"true":"false")<<"}\n";
}catch(Timeout&){cerr<<"time"<<endl;return 1;}catch(exception&e){cerr<<e.what()<<endl;return 1;}
