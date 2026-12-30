    // Restricted binary multiple-choice search. Prices remain frozen inside an epoch.
    void polish(unsigned seed,bool sparse){
        int n=g.n,m=g.m;
        require(n<=100&&m<=2000,"polish size limit");
        double end=deadline;
        deadline*=sparse?.12:.38;
        if(sparse)brd(seed);else prices(seed);
        deadline=end;stopped=false;
        std::mt19937 rng(seed+7411);
        using Row=std::vector<double>;
        struct Option {std::string bits;Row loss;double sum;};
        std::vector<int> load(n),pos(m);
        Row price(n),loss(n),factor(n);
        Profile x;
        for(int epoch=0;!done();epoch++){
            x=best;
            std::fill(load.begin(),load.end(),0);
            std::fill(loss.begin(),loss.end(),0.);
            std::fill(pos.begin(),pos.end(),0);
            for(int i=0;i<n;i++){
                std::vector<std::pair<double,int>> ratios;
                for(int j=0;j<m;j++){
                    Value v=g.base(i,j);
                    for(int k=0;k<n;k++)if(x[k][j]=='1')v+=g.interaction(i,k,j);
                    if(x[i][j]=='1')load[i]+=g.weight(i,j);
                    ratios.emplace_back(double(v)/g.weight(i,j),g.weight(i,j));
                }
                std::sort(ratios.rbegin(),ratios.rend());
                int b=g.capacity(i);price[i]=0;
                for(auto [r,w]:ratios)if((b-=w)<0){price[i]=std::max(0.,r);break;}
                factor[i]=.85+.003*(rng()%101);
            }
            std::vector<std::vector<Option>> cols(m);
            for(int j=0;j<m;j++){
                if(done())return;
                auto& opts=cols[j];
                std::string init(n,'0');
                for(int i=0;i<n;i++)init[i]=x[i][j];
                Row r(n);
                auto margins=[&](const std::string& a){
                    for(int i=0;i<n;i++){
                        r[i]=g.base(i,j)-price[i]*g.weight(i,j);
                        for(int k=0;k<n;k++)if(a[k]=='1')r[i]+=g.interaction(i,k,j);
                    }
                };
                auto add=[&](const std::string& a){
                    Option opt{a,Row(n),0};
                    for(int i=0;i<n;i++){
                        opt.loss[i]=std::max(0.,a[i]=='1'?-r[i]:r[i]);
                        opt.sum+=opt.loss[i]*factor[i];
                    }
                    opts.push_back(std::move(opt));
                };
                margins(init);add(init);
                for(int i=0;i<n;i++)loss[i]+=opts.front().loss[i];
                if(!sparse){
                    std::string a(n,'0');margins(a);
                    for(int k=0;k<(1<<n);k++){
                        if(k){
                            int h=__builtin_ctz(unsigned(k));
                            int sign=a[h]=='0'?1:-1;a[h]=char(a[h]+sign);
                            for(int i=0;i<n;i++)r[i]+=sign*g.interaction(i,h,j);
                        }
                        if(a!=init)add(a);
                    }
                }else{
                    // Descent oracle for a single column. Update margins incrementally.
                    for(int pass=0;pass<2;pass++){
                        auto a=init;
                        if(pass)for(char& c:a)c='0'+rng()%2;
                        margins(a);
                        for(int sweep=0;sweep<4;sweep++){
                            bool moved=false;
                            int off=rng()%n;
                            for(int h=0;h<n;h++){
                                int k=(h+off)%n,sign=a[k]=='0'?1:-1;
                                double d=0;
                                for(int i=0;i<n;i++){
                                    int s=a[i]=='0'?1:-1;
                                    double y=r[i]+sign*g.interaction(i,k,j);
                                    d+=factor[i]*(std::max(0.,(i==k?-s:s)*y)-std::max(0.,s*r[i]));
                                }
                                if(d< -1e-8){
                                    moved=true;a[k]=char(a[k]+sign);
                                    for(int i=0;i<n;i++)r[i]+=sign*g.interaction(i,k,j);
                                    add(a);
                                }
                            }
                            if(!moved)break;
                        }
                        add(a);
                        if(done())return;
                    }
                    margins(init);
                    for(int k=0;k<n;k++){
                        auto a=init;int sign=a[k]=='0'?1:-1;a[k]=char(a[k]+sign);
                        for(int i=0;i<n;i++)r[i]+=sign*g.interaction(i,k,j);
                        add(a);
                        for(int i=0;i<n;i++)r[i]-=sign*g.interaction(i,k,j);
                    }
                }
                if(opts.size()>10){
                    std::nth_element(opts.begin()+1,opts.begin()+10,opts.end(),
                        [](const Option&a,const Option&b){return a.sum<b.sum;});
                    opts.resize(10);
                }
            }
            auto merit=[&](int j,int a,int k,int b){
                auto& u=cols[j][a];auto& v=cols[j][pos[j]];
                auto& y=cols[k][b];auto& z=cols[k][pos[k]];
                double mx=0,sum=0;
                for(int i=0;i<n;i++){
                    int slack=g.capacity(i)-load[i]-(u.bits[i]-v.bits[i])*g.weight(i,j)
                        -(y.bits[i]-z.bits[i])*g.weight(i,k);
                    double val=loss[i]+u.loss[i]-v.loss[i]+y.loss[i]-z.loss[i]
                        +(slack<0?-(price[i]+1.)*slack:price[i]*slack);
                    mx=std::max(mx,val);sum+=val;
                }
                return mx+.45*sum/n;
            };
            auto apply=[&](int j,int a){
                auto& u=cols[j][a];auto& v=cols[j][pos[j]];
                for(int i=0;i<n;i++){
                    load[i]+=(u.bits[i]-v.bits[i])*g.weight(i,j);
                    loss[i]+=u.loss[i]-v.loss[i];x[i][j]=u.bits[i];
                }
                pos[j]=a;
            };
            for(int t=0;t<6*m&&m>1;t++){
                if(done())return;
                int j=rng()%m,k=rng()%m;
                if(t%3)for(int l=0;l<6;l++){
                    int h=rng()%m;
                    if(cols[h][pos[h]].sum>cols[j][pos[j]].sum)j=h;
                }
                if(k==j)k=(k+1)%m;
                int p=pos[j],q=pos[k];double val=merit(j,p,k,q);
                for(int a=0;a<int(cols[j].size());a++)for(int b=0;b<int(cols[k].size());b++){
                    double v=merit(j,a,k,b);
                    if(v<val-1e-7){p=a;q=b;val=v;}
                }
                ++neighborhoods;
                if(p==pos[j]&&q==pos[k])continue;
                apply(j,p);apply(k,q);
                bool feasible=true;
                for(int i=0;i<n;i++)if(load[i]>g.capacity(i))feasible=false;
                if(feasible)offer(x);
            }
            // Project the relaxed trajectory back into the private budgets.
            for(int i=0;i<n;i++)if(load[i]>g.capacity(i)){
                std::vector<std::pair<double,int>> density;
                for(int j=0;j<m;j++)if(x[i][j]=='1'){
                    Value v=g.base(i,j);
                    for(int k=0;k<n;k++)if(x[k][j]=='1')v+=g.interaction(i,k,j);
                    density.emplace_back(double(v)/g.weight(i,j),j);
                }
                std::sort(density.begin(),density.end());
                for(auto [d,j]:density)if(load[i]>g.capacity(i)){load[i]-=g.weight(i,j);x[i][j]='0';}
            }
            offer(x);
        }
    }
