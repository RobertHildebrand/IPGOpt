#pragma once

#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <istream>
#include <functional>
#include <type_traits>
#include <numeric>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#include "core.hpp"
namespace ipg {
using Value = std::int64_t;

using Profile = std::vector<std::string>;

inline void require(bool ok, const char* message) {
    if (!ok) throw std::runtime_error(message);
}

struct Score {
    Value regret = 0, total = 0;
    std::vector<Value> payoff, deviation;
    bool better(const Score& b) const {
        return regret < b.regret || (regret == b.regret && total < b.total);
    }
};

class Game {
    std::vector<int> cap;
    std::vector<std::vector<int>> weights, profit;
    std::vector<std::vector<std::vector<int>>> cross;

    static int number(std::istream& in, int lo, int hi) {
        int v;
        require(bool(in >> v) && lo <= v && v <= hi, "missing or out-of-range integer");
        return v;
    }

    // For assigned player i, bound regret from below against any completion
    // of rows [fixed,n). When all rows are fixed this is exact.
    std::vector<Value> values(int i, const Profile& x, int fixed) const {
        std::vector<Value> v(profit[i].begin(), profit[i].end());
        for (int k = 0; k < n; ++k) if (k != i) {
            for (int j = 0; j < m; ++j) {
                const auto c = cross[i][k][j];
                if (k < fixed) v[j] += c * (x[k][j] - '0');
                else v[j] += x[i][j] == '1' ? std::max(c, 0) : std::min(c, 0);
            }
        }
        return v;
    }

    // A bit per item and capacity records the strict improvements for traceback.
    Value pack(int i, const std::vector<Value>& v, std::string* action) const {
        if(use_core) return corePack(cap[i],weights[i],v,action);
        const int b = cap[i];
        const std::size_t stride = std::size_t(b) + 1;
        std::vector<Value> dp(stride, 0);
        std::vector<bool> take(action ? stride * m : 0);
        for (int j = 0; j < m; ++j) if (v[j] > 0) {
            int w = weights[i][j];
            for (int h = b; h >= w; --h) {
                const Value z = v[j] + dp[h-w];
                if (z > dp[h]) {
                    dp[h] = z;
                    if (action) take[j*stride+h] = true;
                }
            }
        }
        if (action) {
            action->assign(m, '0');
            for (int j = m-1, h = b; j >= 0; --j) {
                if (take[j*stride+h]) {
                    (*action)[j] = '1';
                    h -= weights[i][j];
                }
            }
        }
        return dp[b];
    }

    static Value current(const std::string& row, const std::vector<Value>& v) {
        return std::inner_product(row.begin(), row.end(), v.begin(), Value{0},
            std::plus<Value>(), [](char bit, Value p) { return bit == '1' ? p : Value{0}; });
    }

public:
    struct Block {
        std::vector<int> items;
        std::vector<std::vector<Value>> outside;
    };
    Block prepare(const Profile& x,const std::vector<std::pair<int,int>>& bits) const {
        Block t;
        std::vector<bool> inside(m);
        for(auto [i,j]:bits) if(!inside[j]){inside[j]=true;t.items.push_back(j);}
        require(t.items.size()<=7,"block too large");
        for(int i=0;i<n;++i){
            auto v=values(i,x,n);
            std::vector<Value> dp(cap[i]+1);
            for(int j=0;j<m;++j) if(!inside[j] && v[j]>0)
                for(int h=cap[i];h>=weights[i][j];--h)
                    dp[h]=std::max(dp[h],dp[h-weights[i][j]]+v[j]);
            t.outside.push_back(std::move(dp));
        }
        return t;
    }
    Score blockScore(const Profile& x,const Block& t) const {
        validate(x);
        Score s;
        for(int i=0;i<n;++i){
            auto v=values(i,x,n);
            Value pay=current(x[i],v),br=t.outside[i][cap[i]];
            Value gain[128]={};
            int left[128]={cap[i]};
            for(unsigned a=1;a<(1u<<t.items.size());++a){
                int j=t.items[__builtin_ctz(a)],prev=a&(a-1);
                if(left[prev]<weights[i][j]){left[a]=-1;continue;}
                left[a]=left[prev]-weights[i][j];
                gain[a]=gain[prev]+v[j];
                br=std::max(br,gain[a]+t.outside[i][left[a]]);
            }
            s.payoff.push_back(pay);
            s.deviation.push_back(br-pay);
            s.regret=std::max(s.regret,br-pay);
            s.total+=br-pay;
        }
        return s;
    }

    const int n, m;
    bool use_core=false;
    int base(int i,int j)const{return profit[i][j];}
    int interaction(int i,int k,int j)const{return cross[i][k][j];}
    explicit Game(std::istream& in) : n(number(in, 1, 512)), m(number(in, 1, 100000)) {
        require(Value(n)*n*m <= 20000000, "game exceeds coefficient limit");
        cap.resize(n);
        for (int& b : cap) b = number(in, 0, 1000000000);
        weights.assign(n, std::vector<int>(m));
        profit = weights;
        cross.assign(n, weights);
        for (int j = 0; j < m; ++j) {
            require(number(in, 0, m-1) == j, "items must be numbered from zero in order");
            for (int i = 0; i < n; ++i) {
                profit[i][j] = number(in, -1000000000, 1000000000);
                weights[i][j] = number(in, 1, 1000000000);
            }
            for (int i = 0; i < n; ++i)
                for (int k = 0; k < n; ++k) if (i != k)
                    cross[i][k][j] = number(in, -1000000000, 1000000000);
        }
        std::string extra;
        require(!(in >> extra), "unexpected trailing input");
        for (int i = 0; i < n; ++i) {
            auto& w = weights[i];
            int unit = std::accumulate(w.begin(), w.end(), 0, [](int a, int b) {return std::gcd(a,b);});
            for (int& a : w) a /= unit;
            cap[i] = int(std::min<Value>(cap[i]/unit, std::accumulate(w.begin(), w.end(), Value{0})));
            require(cap[i] <= 2000000 && Value(cap[i]+1)*m <= 500000000,
                "game exceeds response DP limit");
        }
    }

    bool redundant() const {
        for (int i=0;i<n;++i)
            if (std::accumulate(weights[i].begin(),weights[i].end(),Value{0})>cap[i]) return false;
        return true;
    }

    Value item_regret(int i, int j, int state) const {
        Value v=profit[i][j];
        for (int k=0;k<n;++k) if ((state>>k)&1) v+=cross[i][k][j];
        return std::max<Value>(0,v)-((state>>i)&1)*v;
    }

    // For each connected pair, all nonzero items must give the same
    // positive ratio a[h]/a[i] = c[h][i][j]/c[i][h][j]. Check ratios on
    // non-tree edges too, since individually valid ratios may form a bad cycle.
    bool weighted_potential() const {
        struct Edge { int player, num, den; };
        std::vector<std::vector<Edge>> graph(n);
        for (int i=0; i<n; ++i) for (int h=0; h<i; ++h) {
            int num=0, den=1;
            for (int j=0; j<m; ++j) {
                int x=cross[h][i][j], y=cross[i][h][j];
                if (!x && !y) continue;
                if (!x || !y || (x<0)!=(y<0)) return false;
                if (!num) {
                    int g=std::gcd(x,y);
                    num=std::abs(x)/g;
                    den=std::abs(y)/g;
                } else if (Value(x)*den != Value(y)*num) return false;
            }
            if (num) {
                graph[i].push_back({h,num,den});
                graph[h].push_back({i,den,num});
            }
        }

        // Use base 10^9 digits for products of arbitrarily many edge factors.
        // Each factor is at most 10^9, so each intermediate fits in int64.
        using Scale = std::vector<int>;
        constexpr Value base=1000000000;
        auto times=[](Scale a,int k) {
            Value carry=0;
            for (int& digit:a) {
                Value t=Value(digit)*k+carry;
                digit=int(t%base);
                carry=t/base;
            }
            if (carry) a.push_back(int(carry));
            return a;
        };
        std::vector<Scale> scale(n);
        std::vector<int> parent(n,-1);
        std::vector<Edge> tree;
        for (int root=0; root<n; ++root) if (parent[root]<0) {
            // The product of tree denominators clears every path denominator.
            parent[root]=root;
            scale[root]={1};
            tree.clear();
            tree.push_back({root,1,1});
            for (std::size_t q=0; q<tree.size(); ++q) {
                int i=tree[q].player;
                for (Edge e:graph[i]) if (parent[e.player]<0) {
                    parent[e.player]=i;
                    tree.push_back(e);
                    scale[root]=times(scale[root],e.den);
                }
            }
            for (Edge e:tree) if (e.player!=root) {
                Scale a=scale[parent[e.player]];
                Value rem=0;
                for (auto it=a.rbegin(); it!=a.rend(); ++it) {
                    Value t=rem*base+*it;
                    *it=int(t/e.den);
                    rem=t%e.den;
                }
                require(rem==0,"nonintegral tree scale");
                while (a.size()>1 && !a.back()) a.pop_back();
                scale[e.player]=times(std::move(a),e.num);
            }
        }
        for (int i=0; i<n; ++i) for (Edge e:graph[i])
            if (i<e.player && times(scale[i],e.num)!=times(scale[e.player],e.den))
                return false;
        return true;
    }

    Value coefficient(int i,int j,int mask) const {
        Value v=profit[i][j];
        for(int k=0;k<n;++k) if((mask>>k)&1) v+=cross[i][k][j];
        return v;
    }
    int capacity(int i) const { return cap[i]; }
    int weight(int i, int j) const { return weights[i][j]; }
    Profile empty() const { return Profile(n, std::string(m, '0')); }

    void validate(const Profile& x) const {
        require(int(x.size()) == n, "need one bit string per player");
        for (int i = 0; i < n; ++i) {
            require(int(x[i].size()) == m && x[i].find_first_not_of("01") == std::string::npos,
                    "invalid bit string");
            Value load = 0;
            for (int j = 0; j < m; ++j) if (x[i][j] == '1') load += weights[i][j];
            require(load <= cap[i], "profile exceeds private capacity");
        }
    }

    Score score(const Profile& x) const {
        validate(x);
        Score s;
        for (int i = 0; i < n; ++i) {
            auto v = values(i, x, n);
            Value pay = current(x[i], v), br = pack(i, v, nullptr);
            s.payoff.push_back(pay);
            s.deviation.push_back(br-pay);
            s.regret = std::max(s.regret, br-pay);
            s.total += br-pay;
        }
        return s;
    }

    // Proximal response: charge p per flipped bit, with ties left unchanged.
    bool damped(int i, Profile& x, int p) const {
        auto v=values(i,x,n);
        for(int j=0;j<m;++j) v[j]=2*v[j]+(x[i][j]=='1' ? p : -p);
        std::string y;
        if(pack(i,v,&y)<=current(x[i],v)) return false;
        x[i]=std::move(y);
        return true;
    }
    // Flip one decision and complete the row by a proximal knapsack DP.
    bool compensate(int i, int j, Profile& x, int penalty) const {
        bool add=x[i][j]=='0';
        int b=cap[i]-(add ? weights[i][j] : 0);
        if (b<0) return false;
        auto v=values(i,x,n);
        for(int h=0;h<m;++h) v[h]+=x[i][h]=='1' ? penalty : -penalty;
        v[j]=0;
        std::string row;
        corePack(b,weights[i],v,&row);
        row[j]=add ? '1' : '0';
        x[i]=std::move(row);
        return true;
    }

    bool improve(int i, Profile& x) const {
        auto v = values(i, x, n);
        std::string y;
        if (pack(i, v, &y) <= current(x[i], v)) return false;
        x[i] = std::move(y);
        return true;
    }

    bool cannot_improve(const Profile& x, int fixed, Value cutoff) const {
        for (int i = 0; i < fixed; ++i) {
            auto v = values(i, x, fixed);
            if (pack(i, v, nullptr) - current(x[i], v) >= cutoff) return true;
        }
        return false;
    }
};
} // namespace ipg
