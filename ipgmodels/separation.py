"""Safe restrictions on equilibrium candidates. Deviations keep their full domains."""
from collections import defaultdict, Counter
from dataclasses import dataclass
from heapq import nlargest


@dataclass(frozen=True)
class LoadBounds:
    lower: tuple
    upper: tuple


def routing_bounds(game, aggregate=True):
    """Bound all arc loads on layered common-terminal networks using integer arithmetic."""
    n, t, edges = game.players, game.sink, game.arcs
    out = [[] for _ in range(t+1)]
    level = [None]*(t+1)
    level[0] = 0
    for j,(u,v,a,b) in enumerate(edges):
        if min(a,b)<0:
            raise ValueError('require nonnegative delays')
        out[u].append(j)
    layers = defaultdict(list)
    for u in range(t):
        if level[u] is None or not out[u]:
            raise ValueError('every vertex must lie on a path')
        for j in out[u]:
            v = edges[j][1]
            if level[v] not in (None,level[u]+1):
                raise ValueError('arcs must advance exactly one layer')
            level[v] = level[u]+1
            layers[level[u]].append(j)
    lo,hi = [0]*len(edges),[n]*len(edges)
    def shortest(load):
        d = [0]*(t+1)
        path = [-1]*t
        for u in reversed(range(t)):
            d[u],path[u] = min((a+b*(load[j]+1)+d[v],j)
                               for j in out[u] for _,v,a,b in [edges[j]])
        return d[0],path
    # Compare with every path in a feasible reference flow. The reference need
    # not be stable. Relax conservation to a separate total at each layer.
    if aggregate:
        y = [0]*len(edges)
        for _ in range(n):
            _,path = shortest(y)
            v = 0
            while v<t:
                j = path[v]
                y[j]+=1
                v = edges[j][1]
        rhs = sum(n*y[j]*(a+b) for j,(_,_,a,b) in enumerate(edges))
        charges = []
        for layer in layers.values():
            def delta(j,k):
                _,_,a,b = edges[j]
                return n*(a+b*(2*k-1)-b*y[j])
            import heapq
            heap = [(delta(j,1),j,1) for j in layer]
            heapq.heapify(heap)
            for _ in range(n):
                price,j,k = heapq.heappop(heap)
                rhs-=price
                heapq.heappush(heap,(delta(j,k+1),j,k+1))
            for j in layer:
                _,_,a,b = edges[j]
                opt = max(0,min(n, ((price//n-a+b*y[j])//b+1)//2)) if b else (n if price>=n*a else 0)
                charges.append((j,price,opt))
        if rhs<0:
            raise ArithmeticError('inconsistent aggregate bound')
        for j,price,opt in charges:
            _,_,a,b = edges[j]
            def loss(k):
                return (k-opt)*(n*(a+b*(k+opt-y[j]))-price)
            l,h = 0,opt
            while l<h:
                mid = (l+h)//2
                if loss(mid)<=rhs:h=mid
                else:l=mid+1
            lo[j]=l
            l,h = opt,n
            while l<h:
                mid = (l+h+1)//2
                if loss(mid)<=rhs:l=mid
                else:h=mid-1
            hi[j]=l
    old=None
    while old!=(lo,hi):
        old=lo[:],hi[:]
        top,_=shortest(hi)
        mins = [min(edges[j][2]+edges[j][3]*max(1,lo[j]) for j in layer if hi[j])
                for layer in layers.values()]
        total=sum(mins)
        for layer,low in zip(layers.values(),mins):
            lower=sum(lo[j] for j in layer)
            upper=sum(hi[j] for j in layer)
            for j in layer:
                _,_,a,b=edges[j]
                lo[j]=max(lo[j],n-upper+hi[j])
                hi[j]=min(hi[j],n-lower+old[0][j])
                r=top-total+low-a
                if b:hi[j]=min(hi[j],max(0,r//b))
                elif r<0:hi[j]=0
                if lo[j]>hi[j]:raise ArithmeticError('empty routing interval')
    return LoadBounds(tuple(lo),tuple(hi))


def assignment_bounds(game, joint=True):
    """Tighten assignment loads and player options using necessary rival loads."""
    n=game.players
    servers=len(game.delay)
    lo=[0]*servers
    hi=[sum(j in row for row in game.offers) for j in range(servers)]
    options=[set(row) for row in game.offers]
    old=None
    while old!=(lo,hi,options):
        old=lo[:],hi[:],[s.copy() for s in options]
        cache={}
        limits=[[] for _ in hi]
        for row,opts in zip(game.offers,options):
            key=tuple(sorted(row.items()))
            if key not in cache:
                def possible(j,h):
                    a,b=game.delay[j]
                    paid=row[j]+a+b*h
                    need=h
                    for k,v in row.items():
                        if j==k:continue
                        x,y=game.delay[k]
                        if paid>v+x+y*(hi[k]+1):return False
                        if joint and y:
                            need+=max(lo[k],(paid-v-x-1)//y)
                    return need<=n
                upper={}
                for j in row:
                    l,h=0,hi[j]
                    while l<h:
                        mid=(l+h+1)//2
                        if possible(j,mid):l=mid
                        else:h=mid-1
                    upper[j]=l
                cache[key]=upper
            for j in tuple(opts):
                z=cache[key][j]
                if z<max(1,lo[j]):opts.remove(j)
                else:limits[j].append(z)
            if not opts:raise ArithmeticError('empty assignment domain')
        counts=Counter(next(iter(s)) for s in options if len(s)==1)
        for j,r in enumerate(limits):
            lo[j]=max(lo[j],counts[j])
            hi[j]=min(hi[j],sum(1 for k,v in enumerate(sorted(r,reverse=True),1) if v>=k))
            if lo[j]>hi[j]:raise ArithmeticError('empty load interval')
    return LoadBounds(tuple(lo),tuple(hi)),tuple(frozenset(s) for s in options)


def inspection_bounds(game, budgets=True):
    """Return forced and forbidden sites for the at-most-capacity inspection model."""
    owner,cap=game.owner,game.capacity
    groups=[[] for _ in cap]
    adj=[Counter() for _ in owner]
    for j,i in enumerate(owner):groups[i].append(j)
    for u,v,w in game.trips:
        adj[v][u]+=w
        if owner[u]==owner[v] and u!=v:adj[u][v]+=w
    yes=set()
    no={j for j,i in enumerate(owner) if not cap[i]}
    while True:
        size=len(yes)+len(no)
        remaining=[cap[i]-sum(j in yes for j in row) for i,row in enumerate(groups)]
        if min(remaining)<0:raise ArithmeticError('capacity contradiction')
        low,high={},{}
        for j,neighbors in enumerate(adj):
            fixed=0
            by=defaultdict(list)
            for k,w in neighbors.items():
                if k==j or k in no:fixed+=w
                elif k not in yes:by[owner[k]].append(w)
            high[j]=fixed+sum(map(sum,by.values()))
            low[j]=fixed
            if budgets:
                for i,weights in by.items():
                    low[j]+=sum(weights)-sum(nlargest(remaining[i],weights))
        for i,row in enumerate(groups):
            free=[j for j in row if j not in yes and j not in no]
            b=remaining[i]
            if b==0:
                no.update(free)
                continue
            if not free:continue
            bottom=sorted((low[j] for j in free),reverse=True)
            top=sorted((high[j] for j in free),reverse=True)
            for j in free:
                if b<=len(free) and bottom[b-1]>high[j]:no.add(j)
                if low[j]>0 and (b>=len(free) or low[j]>top[b]):yes.add(j)
        if yes&no:raise ArithmeticError('inspection contradiction')
        if size==len(yes)+len(no):return frozenset(yes),frozenset(no)


@dataclass(frozen=True)
class Conflict:
    player: int
    fixed: tuple  # (index, strategy) pairs including the deviator's original choice
    deviation: tuple
    gain_lower: int


def separate(game, player, profile, backend='highs', seconds=10, shrink=True):
    """Find a profitable deviation valid for all completions. None is inconclusive."""
    from . import KnapsackGame, AssignmentGame, RoutingGame, InspectionGame, Model, optimize
    i=player
    if len(profile)!=game.players or not 0<=i<game.players or profile[i] is None:
        raise ValueError('require one slot per player and a fixed deviator')
    x=[None if s is None else tuple(s) for s in profile]
    for k,s in enumerate(x):
        if s is not None and (len(set(s))!=len(s) or not game.feasible(k,s)):
            raise ValueError('invalid strategy')
    old=x[i]
    def envelope():
        # Returns an objective minorizing gain after subtracting its value at old.
        known=tuple(s if s is not None else () for s in x)
        if isinstance(game,InspectionGame):
            # Unobserved external coverage is adversarial independently by trip.
            picked=set().union(*(s for k,s in enumerate(known) if k!=i))
            obj=[0]*len(game.owner)
            rows=[({j:1 for j,o in enumerate(game.owner) if o==i},'<=',game.capacity[i])]
            rows.extend(({j:1},'=',0) for j,o in enumerate(game.owner) if o!=i)
            terms=[]
            for u,v,w in game.trips:
                if game.owner[v]!=i or u in picked:continue
                if x[game.owner[u]] is None and v not in old:continue
                ids={v}
                if game.owner[u]==i:ids.add(u)
                row={j:-1 for j in ids}
                row[len(obj)]=1
                rows.append((row,'<=',0))
                obj.append(w)
                terms.append((ids,w))
            return Model(tuple(obj),tuple(rows)),lambda a:sum(w for ids,w in terms if ids.intersection(a))
        m=game.model(i,known)
        obj=list(m.objective)
        for k,s in enumerate(x):
            if s is not None:continue
            if isinstance(game,KnapsackGame):effects=game.effects[i][k]
            elif isinstance(game,RoutingGame):effects=[-e[3] for e in game.arcs]
            elif isinstance(game,AssignmentGame):effects=[-b if j in game.offers[k] else 0
                                                        for j,(_,b) in enumerate(game.delay)]
            else:raise TypeError('unsupported game')
            for j,a in enumerate(effects):obj[j]+=max(0,a) if j in old else min(0,a)
        return Model(tuple(obj),m.rows),lambda a:sum(obj[j] for j in a)
    m,value=envelope()
    action=game.decode(optimize(m,backend,seconds))
    if not game.feasible(i,action):raise ArithmeticError('invalid deviation')
    gain=value(action)-value(old)
    if gain<=0:return None
    if shrink:
        for k,s in enumerate(x):
            if k==i or s is None:continue
            x[k]=None
            _,score=envelope()
            lower=score(action)-score(old)
            if lower>0:gain=lower
            else:x[k]=s
    return Conflict(i,tuple((k,s) for k,s in enumerate(x) if s is not None),action,gain)


@dataclass(frozen=True)
class ExchangeCut:
    """Matching every literal requires at least minimum_load on player i."""
    player: int
    literals: tuple
    minimum_load: int
    gain_lower: int

    def residual_load(self, game):
        """Return (K, weighted unchanged items) for a generated exchange cut.

        The player's literals encode exactly the dropped and inserted items.
        Nonpositive weight changes require only a mismatch.
        """
        weights = game.weights[self.player]
        if self.minimum_load > game.capacity[self.player]:
            return 1, ()
        changed = {j: bit for i, j, bit in self.literals if i == self.player}
        k = self.minimum_load - sum(weights[j] for j, bit in changed.items() if bit)
        if k <= 0:
            raise ValueError("Residual threshold requires a feasible exchange")
        return k, tuple((j, min(w, k)) for j, w in enumerate(weights) if j not in changed)

    def row(self, game, *, residual=False):
        """Return (coefficients, relation, rhs) using player-major binary indices."""
        m=len(game.weights[0])
        coeff={self.player*m+j:w for j,w in enumerate(game.weights[self.player])}
        b=self.minimum_load
        if residual:
            b, terms = self.residual_load(game)
            coeff = {self.player*m+j:w for j,w in terms}
        rhs=b
        for i,j,t in self.literals:
            k=i*m+j
            coeff[k]=coeff.get(k,0)+(-b if t else b)
            if t:rhs-=b
        return coeff,">=",rhs


def exchange_cut(game, player, profile, backend='highs', seconds=10):
    """Separate a candidate using one exact response. No Cartesian state table."""
    from . import KnapsackGame
    if not isinstance(game,KnapsackGame):raise TypeError('expected a knapsack game')
    i=player
    response=game.response(i,profile,backend,seconds)
    if response.gain<=0:return None
    return exchange_from_response(game,i,profile,response.action)


def exchange_from_response(game,i,profile,action):
    """Form a valid row from an already known profitable, feasible response."""
    if any(int(w)!=w for w in (*game.weights[i],game.capacity[i])):
        raise ValueError("Exchange cuts require integral weights and capacity")
    x=[set(s) for s in profile]
    y=set(action)
    if not game.feasible(i,y):
        raise ValueError("Infeasible exchange response")
    fixed=[]
    loss=[]
    gain=0
    delta=0
    for j in sorted(y^x[i]):
        d=1 if j in y else -1
        fixed.append((i,j,int(j in x[i])))
        gain+=d*game.profit[i][j]
        delta+=d*game.weights[i][j]
        for k in range(game.players):
            if k==i:continue
            c=d*game.effects[i][k][j]
            gain+=min(0,c)
            t=int(j in x[k])
            increase=c*t-min(0,c)
            if increase>0:loss.append((increase,k,j,t))
    for inc,k,j,t in sorted(loss,reverse=True):
        if gain>0:break
        fixed.append((k,j,t))
        gain+=inc
    if gain<=0:raise ArithmeticError('gain computation failed')
    return ExchangeCut(i,tuple(fixed),game.capacity[i]-max(0,delta)+1,gain)


def fractional_exchanges(game, point, seen, *, residual=True, width=8, limit=6, tol=1e-6):
    """Heuristic separation at an LP point. No feasibility assumption on rounding.

    Rank drops and additions by fractional marginal payoff. For each move
    certify a positive gain on a literal face, then test the residual row on
    the actual LP vector. Only the latter test authorizes a submission.
    """
    m = len(game.weights[0])
    violated = []
    for i, w in enumerate(game.weights):
        cap = game.capacity[i]
        z = point[i*m:(i+1)*m]
        # Each favorable rival literal recovers abs(c) from the worst case.
        marginal = []
        for j, p in enumerate(game.profit[i]):
            marginal.append(p + sum(game.effects[i][h][j] * point[h*m+j]
                                    for h in range(game.players) if h != i))
        drops = sorted((j for j in range(m) if z[j] > tol),
                       key=lambda j: (marginal[j], -z[j]))[:width]
        adds = sorted((j for j in range(m) if z[j] < 1-tol and w[j] <= cap),
                      key=lambda j: (-marginal[j], z[j]))[:width]
        for a in [None] + drops:
            for b in [None] + adds:
                if a == b:
                    continue
                cost = (1-z[a] if a is not None else 0) + (z[b] if b is not None else 0)
                if cost >= 1-tol:
                    continue
                literals, credits = [], []
                gain = delta = 0
                for j, sign in ((a, -1), (b, 1)):
                    if j is None:
                        continue
                    literals.append((i, j, int(sign < 0)))
                    delta += sign*w[j]
                    gain += sign*game.profit[i][j]
                    for h in range(game.players):
                        if h == i:
                            continue
                        c = sign*game.effects[i][h][j]
                        if not c:
                            continue
                        gain += min(0, c)
                        mismatch = 1-point[h*m+j] if c > 0 else point[h*m+j]
                        credits.append((max(0, mismatch)/abs(c), mismatch, abs(c),
                                        h, j, int(c > 0)))
                for _, loss, credit, h, j, bit in sorted(credits):
                    if gain > 0 or cost >= 1-tol:
                        break
                    cost += loss
                    gain += credit
                    literals.append((h, j, bit))
                if gain <= 0 or cost >= 1-tol:
                    continue
                cut = ExchangeCut(i, tuple(sorted(literals)), cap+1-max(0,delta), gain)
                key = (i, cut.minimum_load, cut.literals)
                if key in seen:
                    continue
                if residual or delta <= 0:
                    k, terms = cut.residual_load(game)
                else:
                    k, terms = cut.minimum_load, enumerate(w)
                violation = 1-cost-sum(c*z[j] for j,c in terms)/k
                if violation > tol:
                    violated.append((violation, cut))
    return nlargest(limit, violated, key=lambda pair: pair[0])
