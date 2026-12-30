    // Run damped sweeps first. Then evaluate joint proposals along a
    // short chain of affected players, with all opponents free to deviate.
    void joint(unsigned seed) {
        const double end=deadline;
        deadline=cpu()+0.65*(end-cpu());
        damped(seed);
        deadline=end;
        stopped=false;
        joint_repair(seed);
    }
    void joint_repair(unsigned seed) {
        std::mt19937 rng(seed+31);
        std::vector<int> order(g.n);
        std::iota(order.begin(),order.end(),0);
        auto energy=[](const Score& s) {
            double z=0;
            for (Value v:s.deviation) z+=double(v)*v;
            return z+double(s.regret)*s.regret;
        };
        Profile x=best;
        Score state=incumbent;
        for (int it=0;!done();it=(it+1)%200) {
            if(it==0) {x=best; state=incumbent;}
            auto y=x;
            auto trial=state;
            std::shuffle(order.begin(),order.end(),rng);
            int k=2+rng()%4;
            // A second player can reduce the current worst player's
            // incentive by changing a coefficient on its deviation support.
            int worst=*std::max_element(order.begin(),order.end(),[&](int a,int b){
                return state.deviation[a]<state.deviation[b];
            });
            auto br=x;
            g.improve(worst,br);
            bool changed=false;
            for(int i:order){
                if(i==worst)continue;
                std::vector<int> items;
                for(int j=0;j<g.m;++j)
                    if((br[worst][j]-x[worst][j])*(x[i][j]=='1'?-1:1)*g.interaction(worst,i,j)<0)
                        items.push_back(j);
                if(items.empty())continue;
                int j=items[rng()%items.size()];
                if(!g.compensate(i,j,y,rng()%4))continue;
                changed=true;
                if(rng()%4)break;
            }
            if(changed){
                trial=g.score(y);++evaluated;
                if(done())return;
                if(trial.better(incumbent)){best=y;incumbent=trial;}
            }
            for(int h=0;h<std::min(k,g.n) && !done();++h){
                // Recompute the next target after each tentative change.
                int t=h;
                for(int a=h+1;a<g.n;++a)
                    if(trial.deviation[order[a]]>trial.deviation[order[t]]) t=a;
                if(rng()%3==0) t=h+rng()%(g.n-h);
                std::swap(order[h],order[t]);
                int i=order[h];
                if(!g.damped(i,y,1+rng()%6) && !g.improve(i,y)) continue;
                trial=g.score(y);
                ++evaluated;
                if(done())return;
                if(trial.better(incumbent)){best=y;incumbent=trial;}
                if (energy(trial)<energy(state)) break;
            }
            double heat=(1.+double(incumbent.regret)*incumbent.regret*.22)*(200-it)/200.;
            double diff=energy(trial)-energy(state);
            if(diff<=0 || rng()/4294967296. < std::exp(-diff/heat)){
                x=y;
                state=trial;
            }
        }
    }
