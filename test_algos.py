from evaluator import Evaluator
from algorithms import drop, extend
ev = Evaluator()
base = ev.workload_cost(frozenset())

res = drop(ev, [10, 5, 3])
for k in sorted(res, reverse=True):
    r = res[k]
    print(f"Drop k={k:2d}: rel cost {r['cost']/base:.3f}, {r['size_bytes']/1e6:6.1f} MB, "
          f"{r['time_s']:.0f}s (cumulative), {r['optimizer_calls']} calls")

ev.reset_counters()
r = extend(ev, budget_bytes=200e6)
print(f"Extend 200MB: rel cost {r['cost']/base:.3f}, {r['size_bytes']/1e6:.1f} MB, "
      f"{len(r['indexes'])} indexes, {r['time_s']:.0f}s, {r['optimizer_calls']} calls")
for i in r["indexes"]:
    print("   ", i)
