    // Penalize changes to a player's current packing. Always evaluate
    // candidates against unrestricted, unpenalized best responses.
    void damped(unsigned seed) {
        std::mt19937 rng(seed);
        std::vector<int> order(g.n);
        std::iota(order.begin(),order.end(),0);
        Profile x=best;
        auto state=incumbent;
        for (int phase=0; !done(); phase=(phase+1)%60) {
            if (phase==0 && sweeps) {
                x = rng()%3 ? best : g.empty();
                state=g.score(x);
            }
            std::shuffle(order.begin(),order.end(),rng);
            // Half-units of utility per changed item.
            int p=phase==0 ? 0 : phase<8 ? 10 : phase<18 ? 6 :
                  phase<30 ? 4 : phase<45 ? 2 : 1;
            for (int i : order) {
                if (done()) return;
                // Prioritize the largest gains measured at the previous sweep.
                if (phase>=10 && state.deviation[i]<state.regret*(phase<35?1:2)/3)
                    continue;
                if (!g.damped(i,x,p) && state.deviation[i]==state.regret && phase>=10)
                    for(int v=p/2; v>=0; --v) if(g.damped(i,x,v)) break;
            }
            ++sweeps;
            state=g.score(x);
            ++evaluated;
            if(done())return;
            if(state.better(incumbent)){incumbent=state;best=x;}
            if(phase>=15 && state.regret>incumbent.regret+3 && rng()%3==0){
                state=incumbent;
                x=best;
            }
        }
    }
