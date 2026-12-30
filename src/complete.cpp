#include "budget_clock.hpp"
// Finite fallback for a verified incumbent. Keep lexicographic DFS off the call stack.
#include "game.hpp"
#include <iostream>
#include <fstream>
#include <ctime>
using namespace ipg;
using namespace std;
double cpu(){return ipg::budget_seconds();}
int main(int argc,char**argv)try{
 double start=cpu();
 require(argc>3,"complete FILE SEC ROWS");
 double budget=stod(argv[2]);ifstream f(argv[1]);Game g(f);g.use_core=true;
 require(g.n<=10&&g.m<=1000,"size guard");
 Profile best(argv+3,argv+argc);Value upper=g.score(best).regret;
 int depth=0,end=g.n*g.m;long long nodes=0;
 vector<int> next(end),left(g.n);Profile x=g.empty();
 for(int i=0;i<g.n;i++)left[i]=g.capacity(i);
 auto pop=[&](){
  if(!depth){depth=-1;return;}
  --depth;int i=depth/g.m,j=depth%g.m;
  if(x[i][j]=='1')left[i]+=g.weight(i,j);
  x[i][j]='0';
 };
 while(depth>=0&&upper&&cpu()-start<budget){
  ++nodes;
  if(depth==end){
   auto s=g.score(x);
   if(s.regret<upper){upper=s.regret;best=x;}
   pop();continue;
  }
  if(next[depth]==2){next[depth]=0;pop();continue;}
  int i=depth/g.m,j=depth%g.m;
  int bit=1-next[depth]++;
  if(bit&&g.weight(i,j)>left[i])continue;
  x[i][j]='0'+bit;left[i]-=bit*g.weight(i,j);
  ++depth;
  if(j==g.m-1&&i+1<g.n&&g.cannot_improve(x,i+1,upper))pop();
 }
 cout<<"{\"exhausted\":"<<((depth<0||!upper)?"true":"false")<<",\"nodes\":"<<nodes<<",\"profile\":[";
 for(int i=0;i<g.n;i++)cout<<(i?",\"":"\"")<<best[i]<<'"';
 cout<<"]}\n";
}catch(exception&e){cerr<<e.what()<<endl;return 1;}
