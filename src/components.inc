// A zero or one is forced in every equilibrium. '?' denotes a free bit.
// Bounds use only strict signs. No deletion of tied best responses.
int fixed_bits=0, parts=0, largest=0, repeats=0, enumerations=0, interventions=0;
std::string component_search(unsigned seed) {
    std::mt19937 rng(seed);
    Profile pin(g.n,std::string(g.m,'?'));
    std::vector<std::vector<int>> freebits(g.n),edges(g.n);
    Profile x=g.empty();
    for(int i=0;i<g.n;i++){
        if(done())return "screen";
        std::vector<Value> lo(g.m);
        Value mass=0;
        for(int j=0;j<g.m;j++){
            Value hi=lo[j]=g.base(i,j);
            for(int h=0;h<g.n;h++)if(h!=i && g.weight(h,j)<=g.capacity(h)){
                int c=g.interaction(i,h,j);
                hi+=std::max(0,c);lo[j]+=std::min(0,c);
            }
            if(g.weight(i,j)>g.capacity(i)||hi<0) pin[i][j]='0';
            else mass+=g.weight(i,j);
        }
        for(int j=0;j<g.m;j++){
            if(mass<=g.capacity(i)&&lo[j]>0&&pin[i][j]=='?')pin[i][j]='1';
            if(pin[i][j]=='?')freebits[i].push_back(j);
            else {++fixed_bits;x[i][j]=pin[i][j];}
        }
    }
    // Reinsert free bits from the supplied incumbent where they still fit.
    auto initialize=[&](int i,bool randomize){
        int left=g.capacity(i);
        for(int j=0;j<g.m;++j) {
            x[i][j]=pin[i][j]=='1'?'1':'0';
            if(x[i][j]=='1')left-=g.weight(i,j);
        }
        auto items=freebits[i];
        if(randomize)std::shuffle(items.begin(),items.end(),rng);
        for(int j:items)if(g.weight(i,j)<=left && (randomize ? rng()%2!=0 : best[i][j]=='1')){
            x[i][j]='1';left-=g.weight(i,j);
        }
    };
    for(int i=0;i<g.n;i++){
        initialize(i,false);
        for(int h=0;h<g.n;h++)if(i!=h)
            for(int j:freebits[i])if(pin[h][j]=='?'&&g.interaction(i,h,j)){
                edges[h].push_back(i);break;
            }
    }
    // Tarjan pops sinks first. Keep fixed rows outside the residual graph.
    std::vector<std::vector<int>> blocks;
    std::vector<int> id(g.n,-1),low(g.n),stack;
    std::vector<bool> live(g.n);
    int next=0;
    std::function<void(int)> visit=[&](int i){
        id[i]=low[i]=next++;stack.push_back(i);live[i]=true;
        for(int h:edges[i]){
            if(id[h]<0){visit(h);low[i]=std::min(low[i],low[h]);}
            else if(live[h])low[i]=std::min(low[i],id[h]);
        }
        if(id[i]==low[i]){
            blocks.emplace_back();
            while(true){
                int h=stack.back();stack.pop_back();live[h]=false;
                blocks.back().push_back(h);if(h==i)break;
            }
            std::sort(blocks.back().begin(),blocks.back().end());
            largest=std::max(largest,int(blocks.back().size()));
        }
    };
    for(int i=0;i<g.n;i++)if(!freebits[i].empty()&&id[i]<0)visit(i);
    std::reverse(blocks.begin(),blocks.end());parts=int(blocks.size());
    if(largest<=1){
        for(auto& block:blocks){if(done())break;g.improve(block.front(),x);}
        offer(x);return "dag";
    }
    const bool exact=g.weighted_potential();
    const double start=cpu();
    const double switch_at=start+.70*(deadline-start);
    while(!done()){
        bool retry=false;
        for(auto block:blocks){
            if(done())return "components";
            if(block.size()==1){g.improve(block.front(),x);continue;}
            std::vector<std::pair<int,int>> bits;
            for(int i:block)for(int j:freebits[i])bits.emplace_back(i,j);
            std::vector<std::string> history;
            unsigned stale=0,slot=0;
            while(!done()){
                auto before=std::make_pair(incumbent.regret,incumbent.total);
                std::shuffle(block.begin(),block.end(),rng);
                bool changed=false;
                for(int i:block){
                    if(done())return "components";
                    if(g.improve(i,x))changed=true;
                }
                ++sweeps;offer(x);
                if(done())return "components";
                if(!changed)break;
                if(exact)continue;
                // Compare full states in fixed player order despite shuffling.
                std::string key;
                for(auto [i,j]:bits)key+=x[i][j];
                bool seen=std::find(history.begin(),history.end(),key)!=history.end();
                if(history.size()<32)history.push_back(key);
                else history[slot++%32]=key;
                stale=before==std::make_pair(incumbent.regret,incumbent.total)?stale+1:0;
                if(seen){
                    ++repeats;
                    if(bits.size()<=12){
                        ++enumerations;
                        bool found=false;
                        for(unsigned mask=0;mask<(1u<<bits.size())&&!done();mask++){
                            auto y=x;
                            for(unsigned k=0;k<bits.size();k++){
                                auto [i,j]=bits[k];y[i][j]=char('0'+((mask>>k)&1));
                            }
                            bool ok=true;
                            for(int i:block){
                                Value w=0;
                                for(int j=0;j<g.m;j++)if(y[i][j]=='1')w+=g.weight(i,j);
                                if(w>g.capacity(i)||g.improve(i,y)){ok=false;break;}
                            }
                            if(ok){x=std::move(y);found=true;break;}
                        }
                        retry=!found;
                        break;
                    }
                    for(int i:block)initialize(i,true);
                    ++restarts;history.clear();
                }
                if(stale>=48 || cpu()>=switch_at){
                    // Leave the decomposition. Repair the best original-game
                    // incumbent globally; only full scores can establish success.
                    ++interventions;
                    joint_repair(seed);
                    return "component-repair";
                }
            }
            if(retry)break;
        }
        if(done())break;
        if(!retry){offer(x);break;}
        for(int i=0;i<g.n;i++)initialize(i,true);
        ++restarts;
        if(restarts>=4){++interventions;joint_repair(seed);return "component-repair";}
    }
    return "components";
}
