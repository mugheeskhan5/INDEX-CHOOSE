"""Quick live demo: run all three algorithms at a comparable size and print a comparison."""
from evaluator import Evaluator
from algorithms import drop, extend, db2advis

ev = Evaluator()
base = ev.workload_cost(frozenset())
print(f"Baseline workload cost (no indexes): {base:,.0f}\n")
print(f"{'Algorithm':<10} {'Rel.cost':>8} {'Size MB':>8} {'#Idx':>5} {'Time s':>7} {'Opt.calls':>9}")

runs = []
ev.reset_counters(); runs.append(drop(ev, [3])[3])
ev.reset_counters(); runs.append(extend(ev, 50e6, max_width=2))
ev.reset_counters(); runs.append(db2advis(ev, 50e6, max_width=2))
for r in runs:
    print(f"{r['algorithm']:<10} {r['cost']/base:>8.3f} {r['size_bytes']/1e6:>8.1f} "
          f"{len(r['indexes']):>5} {r['time_s']:>7.1f} {r['optimizer_calls']:>9}")

print("\nExtend: first 3 decisions")
for t in runs[1]["trace"][:3]:
    print("  ", t)
print("\nExtend: chosen indexes")
for i in runs[1]["indexes"]:
    print("  ", i)
