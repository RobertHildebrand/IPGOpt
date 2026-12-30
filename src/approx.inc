// Fixed positive multipliers. Recover a dominant ratio to player zero
// where one exists. The guard remains valid for any fit.
std::vector<Value> fit_scales() const {
    constexpr Value unit = 2520;
    std::vector<Value> a(g.n,unit);
    for(int i=1;i<g.n;++i) {
        std::map<std::pair<int,int>,int> count;
        for(int j=0;j<g.m;++j) {
            if(g.weight(0,j)>g.capacity(0)||g.weight(i,j)>g.capacity(i)) continue;
            int x=g.interaction(0,i,j), y=g.interaction(i,0,j);
            if(!x||!y||(x<0)!=(y<0)) continue;
            int d=std::gcd(x,y);
            ++count[{std::abs(x)/d,std::abs(y)/d}];
        }
        for(auto [ratio,k]:count) if(2*k>g.m) {
            auto [p,q]=ratio;
            a[i]=std::max<Value>(1,(unit*p+q/2)/q);
        }
    }
    return a;
}

std::uint64_t accepted=0, blocked=0, stalls=0;
bool guarded_move(int i,Profile& x,const std::vector<Value>& a,bool relax) {
    auto old=x[i];
    if(!g.improve(i,x)) return false;
    // Twice the change in the symmetrized potential. Native input
    // bounds can exceed 64 bits after scaling, even for one item.
    __int128 delta=0;
    for(int j=0;j<g.m;++j) if(int d=x[i][j]-old[j]) {
        __int128 v=2*__int128(a[i])*g.base(i,j);
        for(int h=0;h<g.n;++h) if(h!=i && x[h][j]=='1')
            v+=__int128(a[i])*g.interaction(i,h,j)+__int128(a[h])*g.interaction(h,i,j);
        delta+=d*v;
    }
    if(delta>0) { ++accepted; return true; }
    if(relax && (blocked+released+1)%4==0) {
        ++accepted; ++released; return true;
    }
    x[i]=std::move(old);
    ++blocked;
    return false;
}

// Relative L1 discrepancy on feasible products. Common rescaling cancels.
double discrepancy=-1;
std::uint64_t released=0, restarts=0;
double mismatch(const std::vector<Value>& a) const {
    __int128 errors=0, mass=0;
    auto mag=[](__int128 v){return v<0?-v:v;};
    for(int i=0;i<g.n;++i) for(int h=0;h<i;++h)
        for(int j=0;j<g.m;++j) {
            if(g.weight(i,j)>g.capacity(i)||g.weight(h,j)>g.capacity(h)) continue;
            __int128 u=__int128(a[i])*g.interaction(i,h,j);
            __int128 v=__int128(a[h])*g.interaction(h,i,j);
            errors+=mag(u-v);
            mass+=mag(u)+mag(v);
        }
    return mass ? double(errors)/double(mass) : 0;
}
std::string adaptive_potential(unsigned seed,bool simple=false) {
    if(g.weighted_potential()) {
        discrepancy=0;
        brd(seed,true);
        return "exact-potential";
    }
    auto a=fit_scales();
    discrepancy=mismatch(a);
    // Simple policy uses ordinary strict responses, even when Phi falls.
    if(simple && discrepancy<=.15) {
        brd(seed,true);
        return "uninterrupted";
    }
    if(discrepancy<=.01) {
        brd(seed,true,true,false,&a);
        return "strict";
    }
    if(discrepancy<=.15) {
        brd(seed,true,true,true,&a);
        return "relaxed";
    }
    double end=deadline;
    deadline=cpu()+.70*std::max(0.,end-cpu());
    brd(seed,simple);
    deadline=end;
    stopped=false;
    if(!done()) joint_repair(seed);
    return simple ? "open-repair" : "restart-repair";
}
