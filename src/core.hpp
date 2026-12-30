#pragma once
#include <algorithm>
#include <cstdint>
#include <string>
#include <vector>
namespace ipg {using Value = std::int64_t;}
namespace ipg {
// Fix bits whose reduced-profit loss exceeds the fractional-to-greedy gap.
// Scaling by the pivot weight keeps all cutoff decisions integral.
inline Value corePack(int b,const std::vector<int>& w,const std::vector<Value>& p,
                      std::string* action=nullptr){
    std::vector<int> ids;
    for(int j=0;j<int(w.size());++j)if(p[j]>0&&w[j]<=b)ids.push_back(j);
    std::sort(ids.begin(),ids.end(),[&](int j,int k){
        Value a=p[j]*w[k],c=p[k]*w[j];return a==c?j<k:a>c;
    });
    if(action)action->assign(w.size(),'0');
    int left=b,pivot=-1;Value greedy=0,slack=0,atbreak=0;
    for(int j:ids){
        if(left<w[j]){
            if(pivot<0){pivot=j;atbreak=greedy;slack=p[j]*left;}
        }else{left-=w[j];greedy+=p[j];}
    }
    if(pivot<0){
        if(action)for(int j:ids)(*action)[j]='1';
        return greedy;
    }
    Value gap=slack-(greedy-atbreak)*w[pivot],base=0;
    std::vector<int> free;
    for(int j:ids){
        Value rc=p[j]*w[pivot]-p[pivot]*w[j];
        if(rc>gap){
            base+=p[j];b-=w[j];
            if(action)(*action)[j]='1';
        }else if(rc>=-gap)free.push_back(j);
    }
    const size_t stride=b+1;
    std::sort(free.begin(),free.end());
    std::vector<Value> f(stride);
    std::vector<bool> take(action?stride*free.size():0);
    for(int k=0;k<int(free.size());k++){
        int j=free[k];
        for(int h=b;h>=w[j];h--){
            Value y=f[h-w[j]]+p[j];
            if(y>f[h]){f[h]=y;if(action)take[k*stride+h]=true;}
        }
    }
    if(action)for(int k=int(free.size())-1,h=b;k>=0;--k)if(take[k*stride+h]){
        int j=free[k];(*action)[j]='1';h-=w[j];
    }
    return base+f[b];
}
}
