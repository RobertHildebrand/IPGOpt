#include "budget_clock.hpp"
// Price boxes for simultaneous knapsack deviations. Integral scaling throughout.
#include "game.hpp"
#include <algorithm>
#include <array>
#include <cassert>
#include <climits>
#include <cmath>
#include <cstdint>
#include <ctime>
#include <fstream>
#include <functional>
#include <iostream>
#include <limits>
#include <numeric>
#include <stdexcept>
#include <string>
#include <tuple>
#include <utility>
#include <vector>
using namespace std;
using namespace ipg;
using ll=long long;
using Vec=array<int,10>;
constexpr int S=1000;
struct Stop{};
double cpu(){return ipg::budget_seconds();}
struct Cover{
 Game& g;int n,m,N;
 double end;
 struct Row{int a;Vec u;};
 vector<vector<Row>> rows;
 Vec W{},H{},L{},U{};
 vector<Vec>w;
 bool extended=false;bool adaptive;bool pack=false,pivot=false,deep=false;long calls=0;
 ostream* trace=nullptr;
 long nodes=0,leaves=0;
 int T;
 void check(){if(cpu()>=end)throw Stop{};}
 Cover(Game& f,double e,bool ad):g(f),n(f.n),m(f.m),N(1<<n),end(e),rows(m),w(m),adaptive(ad){
  for(int j=0;j<m;j++){
   for(int i=0;i<n;i++){
    w[j][i]=g.weight(i,j);W[i]=max(W[i],w[j][i]);
    require(W[i]<=100,"weight guard");
   }
   for(int a=0;a<N;a++){
    Row r{a,{}};
    for(int i=0;i<n;i++){
     auto p=g.coefficient(i,j,a);require(abs(p)<=1000,"profit guard");
     r.u[i]=int(p)*S;
    }
    rows[j].push_back(r);
   }
  }
  for(int i=0;i<n;i++){
   vector<pair<int,int>> d;
   for(int j=0;j<m;j++){
    int h=0;for(auto& r:rows[j])h=max(h,r.u[i]);
    d.emplace_back((h+w[j][i]-1)/w[j][i],w[j][i]);
   }
   sort(d.rbegin(),d.rend());
   int left=g.capacity(i);
   for(auto [p,v]:d)if((left-=v)<0){H[i]=p;break;}
  }
 }
 // Multiple-choice feasibility for necessary per-player loss budgets.
 bool impossible(const vector<vector<int>>&dom,int h=-1,int fee=0){
  vector<vector<Vec>> lists;
  Vec rem{};int allow=0;
  for(int i=0;i<n;i++){
    rem[i]=T*S+U[i]*(W[i]-1);allow+=rem[i];
  }
  if(h>=0)allow-=fee*(g.capacity(h)+1);
  vector<int> floor;
  for(int j=0;j<m;j++){
    vector<Vec> f;
    int minsum=INT_MAX;bool free=false;
    for(int a:dom[j]){
      Vec x{};int sum=0;bool skip=false;
      for(int i=0;i<n;i++){
        int p=rows[j][a].u[i],z=w[j][i];
        x[i]=max(0,(a>>i&1)?L[i]*z-p:p-U[i]*z);
        if(x[i]>rem[i]){skip=true;break;}
        sum+=x[i];
      }
      if(skip)continue;
      if(!sum)free=true;
      if(h>=0){
       x[n]=rows[j][a].u[h]>=L[h]*w[j][h]?-fee*w[j][h]:0;
       sum+=x[n];
      }
      minsum=min(minsum,sum);
      if(h<0&&free)break;
      auto leq=[&](const Vec& u,const Vec& v){
        for(int i=0;i<n+(h>=0);i++)if(u[i]>v[i])return false;
        return true;
      };
      bool dominated=false;for(auto&y:f)if(leq(y,x)){dominated=true;break;}
      if(!dominated){
        f.erase(remove_if(f.begin(),f.end(),[&](auto&y){return leq(x,y);}),f.end());
        f.push_back(x);
      }
    }
    if(minsum==INT_MAX)return true;
    allow-=minsum;if(h<0&&allow<0)return true;
    if(free)continue;
    floor.push_back(minsum);lists.push_back(move(f));
  }
  if(allow<0)return true;
  if(lists.empty())return false;
  vector<int> perm(lists.size());iota(perm.begin(),perm.end(),0);
  sort(perm.begin(),perm.end(),[&](int a,int b){return floor[a]>floor[b];});
  int visits=0;
  function<bool(int,int)> fit=[&](int pos,int surplus){
    if(pos==int(perm.size()))return true;
    if(++visits>(deep?(h>=0?150000:(extended?50000000:5000000)):60000))return true; // unresolved, never prune
    if(visits%1024==0)check();
    int idx=perm[pos];
    for(auto&x:lists[idx]){
      int left=surplus+floor[idx]-(h>=0?x[n]:0);bool ok=true;
      for(int i=0;i<n;i++){
        if(x[i]>rem[i]){ok=false;break;}
        left-=x[i];
      }
      if(!ok||left<0)continue;
      for(int i=0;i<n;i++)rem[i]-=x[i];
      if(fit(pos+1,left))return true;
      for(int i=0;i<n;i++)rem[i]+=x[i];
    }
    return false;
  };
  return !fit(0,allow);
 }
 // For each trial, obtain a supporting bound with integer player and load weights.
 bool tree(const vector<vector<int>>& dom,int depth){
  check();nodes++;
  Vec alpha{},delta{},load{};
  alpha.fill(100);
  vector<int> pick(m);
  ll strongest=LLONG_MIN;
  Vec bestload{};
  int rounds=adaptive?7:1;
  Vec eta{},heavy{};
  for(int t=0;t<rounds;t++){
   check();
   ll total=0;load.fill(0);heavy.fill(0);
   for(int j=0;j<m;j++){
    ll low=LLONG_MAX;
    for(int a:dom[j]){
     const auto& r=rows[j][a];ll s=0;
     for(int i=0;i<n;i++){
      int v=r.u[i],z=w[j][i];
      if(pivot&&v>=L[i]*z)s-=ll(eta[i])*z;
      if(a>>i&1)s+=ll(alpha[i])*max(0,L[i]*z-v)+ll(delta[i])*z;
      else s+=ll(alpha[i])*max(0,v-U[i]*z);
     }
     if(s<low){low=s;pick[j]=a;}
    }
    total+=low;
    int a=pick[j];
    for(int i=0;i<n;i++){
     if(a>>i&1)load[i]+=w[j][i];
     if(pivot&&rows[j][a].u[i]>=L[i]*w[j][i])heavy[i]+=w[j][i];
    }
   }
   for(int i=0;i<n;i++){
    total+=ll(eta[i])*(g.capacity(i)+1);total-=ll(delta[i])*g.capacity(i)+ll(alpha[i])*(T*S+U[i]*(W[i]-1));
   }
   if(total>0){
    if(trace){*trace<<(pivot?"V":"D");for(int i=0;i<n;i++){*trace<<" "<<alpha[i]<<" "<<delta[i];if(pivot)*trace<<" "<<eta[i];}*trace<<'\n';}
    leaves++;return true;
   }
   if(total>strongest){strongest=total;bestload=load;}
   bool again=false;
   for(int i=0;i<n;i++){
    int old=delta[i],diff=load[i]-g.capacity(i);
    int step=clamp(diff*100/max(1,g.capacity(i)),-20,20);
    int scale=max(1,1000/(1+t*t));
    delta[i]=clamp(old+step*scale,-min(1000000,alpha[i]*L[i]),1000000);
    again|=old!=delta[i];
    if(pivot&&L[i]>0){
     int before=eta[i];
     int gap=g.capacity(i)+1-heavy[i];
     int adjust=clamp(gap*100/max(1,g.capacity(i)),-25,25);
     eta[i]=clamp(before+adjust*(t==0?350:scale),0,1000000);
     again|=eta[i]!=before;
    }
   }
   if(!again)break;
  }
  if(pack&&*max_element(U.begin(),U.end())<=(deep?120:40)){
   calls++;
   if(impossible(dom)){if(trace)*trace<<"P\n";leaves++;return true;}
  }
  if(deep&&n<10&&*max_element(U.begin(),U.end())<=100){
    for(int i=0;i<n;i++)if(L[i]>0){
     for(int fee:{25,60,120,10,240}){
      check();
      if(impossible(dom,i,fee)){
       if(trace)*trace<<"F "<<i<<" "<<fee<<'\n';
       leaves++;return true;
      }
     }
    }
  }
  int k=-1;double best=-1;
  for(int i=0;i<n;i++)if(U[i]-L[i]>1){
   double score=double(U[i]-L[i])/(80+L[i]+.02*U[i]);
   if(adaptive)score*=1.+min(1.,abs(double(bestload[i]-g.capacity(i)))/max(1,g.capacity(i)));
   if(score>best){k=i;best=score;}
  }
  if(k<0)return false;
  int l=L[k],h=U[k],mid=(l+h)/2;
  if(adaptive&&h-l>5){
   int q=int(sqrt(double(l+50)*(h+50)))-50;
   mid=clamp(q,l+(h-l)/6,h-(h-l)/6);
  }
  bool zero=pack&&l==0&&h<=55&&h>=10;
  if(zero)mid=0;
  if(trace)*trace<<"B "<<k<<" "<<mid<<'\n';
  U[k]=mid;
  if(!tree(dom,depth+1))return false;
  U[k]=h;L[k]=zero?10:mid;
  if(!tree(dom,depth+1))return false;
  L[k]=l;return true;
 }
 bool exclude(int t){
  T=t;U=H;L.fill(0);
  vector<vector<int>> dom(m);
  for(int j=0;j<m;j++){
   for(auto& r:rows[j]){
    bool ok=true;
    for(int i=0;i<n;i++)if((r.a>>i&1)&&(r.u[i]<-T*S||w[j][i]>g.capacity(i))){ok=false;break;}
    if(ok)dom[j].push_back(r.a);
   }
  }
  return tree(dom,0);
 }
};
int main(int argc,char**argv)try{
 double st=cpu();
 require(argc==4||argc==5,"cover FILE box|adaptive|pack|pivot|deep|long SEC [target]");
 ifstream f(argv[1]);Game g(f);require(g.n<=10&&g.m<=1000,"size guard");
 double sec=stod(argv[3]);string mode=argv[2];
 require(sec>0&&(mode=="box"||mode=="adaptive"||mode=="pack"||mode=="pivot"||mode=="deep"||mode=="long"),"bad mode or budget");
 int lo=0,hi=1;bool stop=false;Cover b(g,st+sec,mode!="box");b.extended=mode=="long";b.deep=mode=="deep"||b.extended;b.pivot=mode=="pivot"||b.deep;b.pack=mode=="pack"||b.pivot;
 if(argc==5){
  b.trace=&cout;int t=stoi(argv[4]);require(t>=0&&t<10000,"target guard");
  require(b.exclude(t),"open");return 0;
 }
 try{
  while(b.exclude(hi-1)){lo=hi;if(hi>=8192)break;hi*=2;}
  while(lo+1<hi){int mid=(lo+hi)/2;if(b.exclude(mid-1))lo=mid;else hi=mid;}
 }catch(Stop&){stop=true;}
 cout<<"{\"lower\":"<<lo<<",\"nodes\":"<<b.nodes<<",\"leaves\":"<<b.leaves<<",\"packs\":"<<b.calls<<",\"timeout\":"<<(stop?"true":"false")<<",\"elapsed\":"<<cpu()-st<<"}\n";
}catch(Stop&){cerr<<"time"<<endl;return 1;}catch(exception&e){cerr<<e.what()<<endl;return 1;}
