from evaluator import Evaluator
from algorithms import extend, db2advis
ev = Evaluator()
base = ev.workload_cost(frozenset())
for mb in (30, 60, 100):
    ev.reset_counters()
    r = db2advis(ev, mb * 1e6)
    print(f"DB2Advis {mb:3d}MB: rel cost {r['cost']/base:.3f}, {r['size_bytes']/1e6:5.1f} MB, "
          f"{len(r['indexes'])} idx, {r['time_s']:.0f}s, {r['optimizer_calls']} calls, "
          f"{r['candidates_with_benefit']} candidates with benefit")
    ev.reset_counters()
    e = extend(ev, mb * 1e6)
    print(f"Extend   {mb:3d}MB: rel cost {e['cost']/base:.3f}, {e['size_bytes']/1e6:5.1f} MB, "
          f"{len(e['indexes'])} idx, {e['time_s']:.0f}s, {e['optimizer_calls']} calls")
print("\nDB2Advis 100MB indexes:")
ev.reset_counters()
for i in db2advis(ev, 100e6)["indexes"]:
    print("   ", i)
