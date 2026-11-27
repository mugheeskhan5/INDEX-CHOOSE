"""Exhaustive validation on a small candidate set (10 single-column indexes)."""
from itertools import combinations
from evaluator import Evaluator
from algorithms import drop, extend

ev = Evaluator()
base = ev.workload_cost(frozenset())
wanted = [("lineitem","l_shipdate"),("lineitem","l_orderkey"),("lineitem","l_partkey"),
          ("lineitem","l_suppkey"),("orders","o_orderdate"),("orders","o_custkey"),
          ("orders","o_orderkey"),("customer","c_custkey"),("part","p_size"),
          ("partsupp","ps_suppkey")]
small = [w for w in wanted if w in ev.candidate_columns()]
ev.candidate_columns = lambda: small          # restrict the algorithms to this set
cands = [(t, (c,)) for t, c in small]
print(f"{len(cands)} candidates -> {2**len(cands)} subsets")

# Exhaustive evaluation of every subset
subsets = []
for r in range(len(cands) + 1):
    for combo in combinations(cands, r):
        s = frozenset(combo)
        subsets.append((ev.workload_cost(s), ev.config_size(s), len(s), s))

print("\nDROP vs exhaustive optimum (best subset with at most k indexes)")
res = drop(ev, [2, 3, 4, 5])
for k in (5, 4, 3, 2):
    opt = min(c for c, sz, n, s in subsets if n <= k)
    g = res[k]["cost"]
    print(f"  k={k}: Drop {g/base:.4f} | optimum {opt/base:.4f} | gap {100*(g-opt)/opt:.2f}%")

print("\nEXTEND (width 1) vs exhaustive optimum (best subset within budget)")
for mb in (15, 30, 50):
    opt = min(c for c, sz, n, s in subsets if sz <= mb * 1e6)
    r = extend(ev, mb * 1e6, max_width=1)
    print(f"  {mb} MB: Extend {r['cost']/base:.4f} | optimum {opt/base:.4f} | "
          f"gap {100*(r['cost']-opt)/opt:.2f}%")
