#include "budget_clock.hpp"
#include <array>
#include <map>
#include "game.hpp"

#include <cmath>
#include <ctime>
#include <fstream>
#include <iostream>
#include <random>

namespace {
using namespace ipg;
double cpu(){return ipg::budget_seconds();}

struct Search {
    const Game& g;
    Profile best;
    Score incumbent;
    double deadline;
    std::uint64_t evaluated = 1, pruned = 0, sweeps = 0;
    bool stopped = false;

    Search(const Game& game, Profile x, double end) :
        g(game), best(std::move(x)), incumbent(g.score(best)), deadline(end) {}

    bool done() {
        if (incumbent.regret == 0) return true;
        if (cpu() >= deadline) stopped = true;
        return stopped;
    }

    void offer(const Profile& x) {
        auto s = g.score(x);
        ++evaluated;
        if (!done() && s.better(incumbent)) {
            incumbent = std::move(s);
            best = x;
        }
    }

    #include "approx.inc"
    #include "components.inc"
    void brd(unsigned int seed, bool uninterrupted=false, bool guard=false,
             bool relax=false,const std::vector<Value>* fitted=nullptr) {
        auto local=guard && !fitted?fit_scales():std::vector<Value>{};
        const auto& a=fitted?*fitted:local;
        std::mt19937 rng(seed);
        std::vector<int> players(g.n), items(g.m);
        std::iota(players.begin(), players.end(), 0);
        std::iota(items.begin(), items.end(), 0);
        Profile x = best;
        while (!done()) {
            for (std::uint64_t t = 0; (uninterrupted || t < 20) && !done(); ++t) {
                std::shuffle(players.begin(), players.end(), rng);
                bool changed = false;
                for (int i : players) {
                    if (done()) return;
                    if (guard ? guarded_move(i,x,a,relax) : g.improve(i, x)) changed = true;
                }
                ++sweeps;
                offer(x);
                if (!changed) { if (!guard || done()) return; ++stalls; break; }
            }
            if (done()) return;
            ++restarts;
            x = g.empty();
            for (int i : players) {
                std::shuffle(items.begin(), items.end(), rng);
                int b = g.capacity(i);
                for (int j : items) if (g.weight(i,j) <= b && rng()%2) {
                    x[i][j] = '1';
                    b -= g.weight(i,j);
                }
            }
            offer(x);
        }
    }

    std::uint64_t neighborhoods = 0;
    // Price the coupling budgets, then repair a rotating block of columns.
    void repair(unsigned seed){
        require(g.n<=10,"repair supports up to ten players");
        double end=deadline;deadline*=.08;brd(seed);deadline=end;stopped=false;
        std::mt19937 rng(seed);
        int n=g.n,m=g.m;
        std::vector<int> order(m),load(n),players(n);
        std::iota(order.begin(),order.end(),0);
        std::iota(players.begin(),players.end(),0);
        std::vector<double> price(n),weight(n);
        auto profit=[&](int i,int j,const Profile& x){
            Value v=g.base(i,j);
            for(int k=0;k<n;k++)if(k!=i&&x[k][j]=='1')v+=g.interaction(i,k,j);
            return v;
        };
        Profile x=best;
        for(int t=0;!done();t++){
            if(t%12==0)x=best;
            std::shuffle(order.begin(),order.end(),rng);
            int size=t%12==0?m:std::min(m,8+int(rng()%49));
            for(int i=0;i<n;i++){
                weight[i]=.5+double(incumbent.deviation[i])/incumbent.regret;
                load[i]=0;
                std::vector<std::pair<double,int>> a;
                for(int j=0;j<m;j++){
                    int w=g.weight(i,j);
                    if(x[i][j]=='1')load[i]+=w;
                    auto p=profit(i,j,x);
                    if(p>0)a.emplace_back(double(p)/w,w);
                }
                std::sort(a.rbegin(),a.rend());
                int b=g.capacity(i);price[i]=0;
                for(auto [r,w]:a)if((b-=w)<0){price[i]=r;break;}
            }
            for(int h=0;h<size;h++){
                if(done())return;
                int j=order[h],pick=0;
                double minimum=1e100;
                // Full pattern evaluation for small games, sampled patterns otherwise.
                for(int a=0;a<std::min(64,1<<n);a++){
                    int mask=n<=6?a:int(rng()%(1<<n));
                    double loss=0;
                    for(int i=0;i<n;i++){
                        double r=g.base(i,j)-price[i]*g.weight(i,j);
                        for(int k=0;k<n;k++)if(k!=i&&(mask>>k&1))r+=g.interaction(i,k,j);
                        loss+=weight[i]*std::max(0.,(mask>>i&1)?-r:r);
                    }
                    if(loss<minimum){minimum=loss;pick=mask;}
                }
                for(int i=0;i<n;i++){
                    load[i]+=((pick>>i&1)-(x[i][j]-'0'))*g.weight(i,j);
                    x[i][j]='0'+(pick>>i&1);
                }
            }
            std::shuffle(players.begin(),players.end(),rng);
            for(int i:players){
                std::vector<std::pair<double,int>> a;
                for(int h=0;h<size;h++){
                    int j=order[h];
                    a.emplace_back(double(profit(i,j,x))/g.weight(i,j),j);
                }
                std::sort(a.begin(),a.end());
                for(auto [r,j]:a)if(x[i][j]=='1'&&(load[i]>g.capacity(i)||r<0)){
                    x[i][j]='0';load[i]-=g.weight(i,j);
                }
                for(auto it=a.rbegin();it!=a.rend();++it){
                    int j=it->second;
                    if(it->first>0&&x[i][j]=='0'&&load[i]+g.weight(i,j)<=g.capacity(i)){
                        x[i][j]='1';load[i]+=g.weight(i,j);
                    }
                }
            }
            ++neighborhoods;offer(x);
        }
    }
    void prices(unsigned seed){
        require(g.n<=10&&g.m<=2000,"prices limited to 10 players and 2000 items");
        double end=deadline;deadline*=.08;brd(seed);deadline=end;stopped=false;
        int n=g.n,m=g.m,N=1<<n;
        std::mt19937 rng(seed);
        std::vector<Value> table(size_t(m)*N*n);
        auto at=[&](int j,int a,int i)->Value&{return table[(size_t(j)*N+a)*n+i];};
        std::vector<int> mask(m),load(n);
        std::vector<double> p(n),cost(n),weight(n),step(n);
        for(int j=0;j<m;j++){
            if(done())return;
            for(int i=0;i<n;i++){
                at(j,0,i)=g.base(i,j);
                for(int a=1;a<N;a++){
                    int k=__builtin_ctz(unsigned(a));
                    at(j,a,i)=at(j,a&(a-1),i)+(k==i?0:g.interaction(i,k,j));
                }
            }
        }
        for(int i=0;i<n;i++){
            std::vector<std::pair<double,int>> ratios;
            for(int j=0;j<m;j++){
                int a=0;
                for(int k=0;k<n;k++)a|=(best[k][j]-'0')<<k;
                ratios.emplace_back(double(at(j,a,i))/g.weight(i,j),g.weight(i,j));
            }
            std::sort(ratios.rbegin(),ratios.rend());
            int b=g.capacity(i);
            for(auto [r,w]:ratios)if((b-=w)<0){p[i]=std::max(0.,r);break;}
            step[i]=.35*(p[i]+.5);
        }
        for(int t=0;!done();t++){
            Profile x=g.empty();
            for(int i=0;i<n;i++){
                load[i]=0;
                weight[i]=.75+.45*incumbent.deviation[i]/incumbent.regret+.001*(rng()%100);
            }
            for(int j=0;j<m;j++){
                if(j%8==0&&done())return;
                for(int i=0;i<n;i++)cost[i]=g.weight(i,j)*p[i];
                double least=1e100;
                for(int a=0;a<N;a++){
                    double loss=0;
                    for(int i=0;i<n;i++){
                        double r=at(j,a,i)-cost[i];
                        loss+=weight[i]*std::max(0.,(a>>i&1)?-r:r);
                        if(loss>=least)break;
                    }
                    if(loss<least){mask[j]=a;least=loss;if(!loss)break;}
                }
                for(int i=0;i<n;i++)if(mask[j]>>i&1){x[i][j]='1';load[i]+=g.weight(i,j);}
            }
            for(int i=0;i<n;i++){
                int b=g.capacity(i);
                std::vector<std::pair<double,int>> ratios;
                for(int j=0;j<m;j++)
                    ratios.emplace_back(double(at(j,mask[j],i))/g.weight(i,j),j);
                std::sort(ratios.begin(),ratios.end());
                int excess=load[i]-b;
                for(auto [r,j]:ratios)if(load[i]>b&&x[i][j]=='1'){
                    x[i][j]='0';load[i]-=g.weight(i,j);mask[j]^=1<<i;
                }
                for(auto it=ratios.rbegin();it!=ratios.rend()&&p[i]>0;++it){
                    int j=it->second;
                    if(x[i][j]=='0'&&it->first>0&&load[i]+g.weight(i,j)<=b){
                        x[i][j]='1';load[i]+=g.weight(i,j);mask[j]^=1<<i;
                    }
                }
                double delta=step[i]/(1+t%100*.2);
                p[i]=std::max(0.,p[i]+delta*((excess>0)-(excess<0)));
            }
            ++neighborhoods;offer(x);
        }
    }
#include "polish.inc"
#include "damped.inc"
#include "joint.inc"
    void local(unsigned int seed, bool batch=false) {
        double end = deadline;
        deadline = end * .25;
        brd(seed);
        deadline = end;
        stopped = false;
        std::mt19937 rng(seed ^ 17713u);
        int radius=2;
        std::vector<int> players(g.n);
        std::iota(players.begin(), players.end(), 0);
        while (!done()) {
            // Sample a small subcube from exact response disagreements.
            auto x=best;
            const auto before=incumbent;
            std::shuffle(players.begin(), players.end(), rng);
            auto worst=std::max_element(players.begin(), players.end(), [&](int i,int k) {
                return before.deviation[i]<before.deviation[k];
            });
            std::iter_swap(players.begin(),worst);
            Profile target=x;
            std::vector<std::pair<int,int>> bits;
            for (int h=0; h<std::min(3,g.n); ++h) {
                if (done()) return;
                int i=players[h];
                g.improve(i,target);
                auto response=target[i];
                target[i]=x[i];
                for (int j=0; j<g.m; ++j)
                    if (x[i][j]!=response[j] || rng()%g.m<3)
                        bits.emplace_back(i,j);
            }
            if (bits.empty()) return;
            std::shuffle(bits.begin(), bits.end(), rng);
            int size=std::min(int(bits.size()),radius+2);
            bits.resize(size);
            ++neighborhoods;
            Game::Block table;
            if(batch) table=g.prepare(x,bits);
            std::vector<int> free(g.n);
            for (int i=0; i<g.n; ++i) {
                free[i]=g.capacity(i);
                for (int j=0; j<g.m; ++j)
                    if (x[i][j]=='1') free[i]-=g.weight(i,j);
            }
            for (int mask=1; mask<(1<<size) && !done(); ++mask) {
                if (__builtin_popcount(unsigned(mask))>radius) continue;
                auto slack=free;
                for (int t=0; t<size; ++t) {
                    auto [i,j]=bits[t];
                    target[i][j]=x[i][j];
                    if ((mask>>t)&1) {
                        bool remove=x[i][j]=='1';
                        target[i][j]=remove?'0':'1';
                        slack[i]+=remove?g.weight(i,j):-g.weight(i,j);
                    }
                }
                if (*std::min_element(slack.begin(),slack.end())>=0)
                    {
                        if(!batch){offer(target);continue;}
                        auto s=g.blockScore(target,table);
#ifdef IPG_CHECK_BLOCK
                        require(s.deviation==g.score(target).deviation,"block score mismatch");
#endif
                        ++evaluated;
                        if(!done() && s.better(incumbent)){incumbent=s;best=target;}
                    }
            }
            radius=incumbent.better(before) || radius==5 ? 2 : radius+1;
        }
    }

    bool memory_limit = false;
    void pareto() {
        require(g.n<=4 && g.redundant(), "pareto requires at most four players and redundant capacities");
        using Cost = std::array<Value,4>;
        struct Entry { Cost cost{}; std::string states; };
        auto dominates=[](const Cost& a, const Cost& b) {
            for (int i=0; i<4; ++i) if (a[i]>b[i]) return false;
            return true;
        };
        const std::size_t limit=std::min<std::size_t>(4096, (8u<<20)/g.m);
        std::vector<Entry> front(1), next;
        for (int j=0; j<g.m; ++j) {
            if (done()) return;
            next.clear();
            for (int state=0; state<(1<<g.n); ++state) {
                Cost delta{};
                for (int i=0; i<g.n; ++i) delta[i]=g.item_regret(i,j,state);
                for (const auto& old : front) {
                    if (done()) return;
                    Cost cost=delta;
                    for (int i=0; i<g.n; ++i) cost[i]+=old.cost[i];
                    bool redundant=false;
                    for (const auto& a : next) {
                        if (dominates(a.cost,cost)) {redundant=true; break;}
                    }
                    if (redundant) continue;
                    next.erase(std::remove_if(next.begin(),next.end(),
                        [&](const Entry& a){return dominates(cost,a.cost);}),next.end());
                    if (next.size()>=limit) {
                        memory_limit=stopped=true;
                        return;
                    }
                    next.push_back({cost,old.states+char(state)});
                }
            }
            front.swap(next);
        }
        auto value=[](const Entry& a){return *std::max_element(a.cost.begin(),a.cost.end());};
        auto it=std::min_element(front.begin(),front.end(),
            [&](const Entry& a,const Entry& b){return value(a)<value(b);});
        Profile witness=g.empty();
        for (int j=0;j<g.m;++j)
            for (int i=0;i<g.n;++i)
                witness[i][j]=char('0'+((it->states[j]>>i)&1));
        offer(witness);
        require(stopped || incumbent.regret==value(*it), "inconsistent Pareto witness");
    }

    void dfs(Profile& x, int i, int j, int left) {
        if (done()) return;
        if (j == g.m) {
            if (i+1 == g.n) offer(x);
            else if (g.cannot_improve(x, i+1, incumbent.regret)) ++pruned;
            else dfs(x, i+1, 0, g.capacity(i+1));
            return;
        }
        x[i][j] = '0';
        dfs(x, i, j+1, left);
        if (left >= g.weight(i,j)) {
            x[i][j] = '1';
            dfs(x, i, j+1, left-g.weight(i,j));
        }
    }
};

template<class T>
void array_json(const std::vector<T>& v) {
    std::cout << '[';
    for (std::size_t i=0; i<v.size(); ++i) {
        if (i) std::cout << ',';
        if constexpr (std::is_same_v<T, std::string>) std::cout << '"' << v[i] << '"';
        else std::cout << v[i];
    }
    std::cout << ']';
}

const char* usage = "ipgopt verify FILE BITS... | ipgopt {brd|joint|damped|polish|sparse|prices|repair|core|weighted-core|approx-core|component-core|adaptive-open|adaptive-potential|open-core|guard20|exact|local|block|auto|pareto} FILE [--seconds S] [--seed N] [--start BITS...]";
} // namespace

int main(int argc, char** argv) try {
    if (argc == 2 && std::string(argv[1]) == "--help") {
        std::cout << usage << std::endl;
        return 0;
    }
    require(argc >= 3, usage);
    const std::string mode = argv[1];
    bool study=mode=="component-core" || mode=="adaptive-open" || mode=="adaptive-potential" || mode=="open-core" || mode=="guard20";
    require(study||mode=="joint"||mode=="damped"||mode=="polish" || mode=="sparse" || mode=="prices" || mode=="repair" || mode == "approx-core" || mode == "weighted-core" || mode == "core" || mode == "verify" || mode == "exact" || mode == "brd" || mode == "block" || mode == "local" || mode == "auto" || mode == "pareto", usage);
    std::ifstream in(argv[2]);
    require(bool(in), "cannot open instance");
    Game g(in); g.use_core=study||(mode=="joint"||mode=="damped"||mode=="polish"||mode=="sparse"||mode=="prices"||mode=="core"||mode=="approx-core"||mode=="weighted-core"||mode=="repair");
    Profile x = g.empty();
    double seconds = 1;
    unsigned int seed = 17;
    if (mode == "verify") x.assign(argv+3, argv+argc);
    else for (int p=3; p<argc; ++p) {
        const std::string key = argv[p];
        require(++p < argc, usage);
        std::string arg = argv[p];
        std::size_t end = 0;
        if (key == "--seconds") {
            seconds = std::stod(arg, &end);
            require(end == arg.size() && std::isfinite(seconds) && seconds >= 0, "invalid seconds");
        } else if (key == "--seed" && mode!="exact") {
            auto value = std::stoull(arg,&end);
            require(end == arg.size() && value <= 4294967295ULL, "invalid seed");
            seed = static_cast<unsigned int>(value);
        } else if (key == "--start") {
            require(argc-p >= g.n, usage);
            x.assign(argv+p, argv+p+g.n);
            p += g.n-1;
        } else throw std::runtime_error(usage);
    }
    Search s(g, x, seconds);
    std::string selected=mode;
    if (mode=="auto") {
        if (g.weighted_potential()) selected="potential";
        else if (g.n*g.m<=16) selected="exact";
        else if (g.n<=3 && g.m<=100) selected="local";
        else selected="brd";
    }
    if (mode=="component-core") selected=s.component_search(seed);
    if (mode=="adaptive-open") selected=s.adaptive_potential(seed,true);
    if (mode=="adaptive-potential") selected=s.adaptive_potential(seed);
    if (mode=="open-core") s.brd(seed,true);
    if (mode=="guard20") s.brd(seed,false,true);
    if (mode=="approx-core") s.brd(seed,true,true);
    if (mode=="weighted-core" && !g.weighted_potential()) selected="core";
    const bool uninterrupted = selected=="potential" || selected=="weighted-core";
    if (selected=="core" || selected=="brd" || uninterrupted) s.brd(seed, uninterrupted);
    if(selected=="polish"||selected=="sparse")s.polish(seed,selected=="sparse");
    if (selected == "joint") s.joint(seed);
    if (selected == "damped") s.damped(seed);
    if (selected == "prices") s.prices(seed);
    if (selected == "repair") s.repair(seed);
    if (selected == "pareto") s.pareto();
    if (selected == "local" || selected == "block") s.local(seed, selected == "block");
    if (selected == "exact") {
        require(g.n*g.m <= 2048, "exact search limited to 2048 binary decisions");
        s.dfs(x, 0, 0, g.capacity(0));
    }
    const auto& a = s.incumbent;
    bool proved = a.regret == 0 || ((selected == "exact" || selected == "pareto") && !s.stopped);
    std::string status = proved ? "optimal" : mode=="verify" ? "verified" : s.memory_limit ? "memory_limit" : "time_limit";
    std::cout << R"({"method":")" << mode << R"(","selected":")" << selected << R"(","status":")" << status
              << R"(","regret":)" << a.regret << R"(,"lower_bound":)" << (proved?a.regret:0)
              << R"(,"profile":)";
    array_json(s.best);
    std::cout << R"(,"player_regrets":)";
    array_json(a.deviation);
    std::cout << R"(,"payoffs":)";
    array_json(a.payoff);
    if(study||mode=="approx-core") std::cout << ",\"accepted\":" << s.accepted << ",\"blocked\":" << s.blocked << ",\"stalls\":" << s.stalls;
    if(mode=="component-core") std::cout << R"(,"fixed_bits":)" << s.fixed_bits << R"(,"parts":)" << s.parts
            << R"(,"largest":)" << s.largest << R"(,"repeats":)" << s.repeats
            << R"(,"enumerations":)" << s.enumerations << R"(,"interventions":)" << s.interventions;
    std::cout << R"(,"restarts":)" << s.restarts;
    if(mode=="adaptive-potential"||mode=="adaptive-open") std::cout << R"(,"discrepancy":)" << s.discrepancy << R"(,"released":)" << s.released;
    std::cout << R"(,"evaluated":)" << s.evaluated << R"(,"pruned":)" << s.pruned
              << R"(,"sweeps":)" << s.sweeps << R"(,"neighborhoods":)" << s.neighborhoods
#ifdef _WIN32
              << R"(,"wall_seconds":)"
#else
              << R"(,"cpu_seconds":)"
#endif
              << cpu() << "}\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr << "ipgopt: " << e.what() << '\n';
    return 2;
}
