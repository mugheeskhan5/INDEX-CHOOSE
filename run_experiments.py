import json, time, platform, subprocess, statistics
import pandas as pd
from evaluator import Evaluator
from algorithms import drop, extend, db2advis

BUDGETS_MB = [10, 25, 50, 75, 100]
DROP_LIMITS = [2, 3, 5, 8, 12]
REPS = 3

ev = Evaluator()
base = ev.workload_cost(frozenset())
base_q = ev.per_query_costs(frozenset())
rows, details = [], []

def record(res, setting, width, rep):
    cfg = frozenset(res["indexes"])
    pq = ev.per_query_costs(cfg)
    rows.append({
        "algorithm": res["algorithm"], "width": width, "setting": setting, "rep": rep,
        "rel_cost": res["cost"] / base, "size_mb": res["size_bytes"] / 1e6,
        "n_indexes": len(res["indexes"]), "time_s": res["time_s"],
        "optimizer_calls": res["optimizer_calls"], "cache_hits": res["cache_hits"]})
    if rep == 1:
        details.append({"algorithm": res["algorithm"], "width": width, "setting": setting,
                        "indexes": [str(i) for i in res["indexes"]],
                        "per_query_cost": pq, "trace": res["trace"]})

for rep in range(1, REPS + 1):
    print(f"--- repetition {rep}/{REPS} ---", flush=True)
    for k in DROP_LIMITS:
        ev.reset_counters()
        res = drop(ev, [k])[k]
        record(res, f"k={k}", 1, rep)
    for width in (1, 2):
        for mb in BUDGETS_MB:
            ev.reset_counters()
            record(extend(ev, mb * 1e6, max_width=width), f"{mb}MB", width, rep)
            ev.reset_counters()
            record(db2advis(ev, mb * 1e6, max_width=width), f"{mb}MB", width, rep)
    print(f"rep {rep} done", flush=True)

pd.DataFrame(rows).to_csv("results_raw.csv", index=False)
json.dump({"baseline_cost": base, "baseline_per_query": base_q, "runs": details},
          open("results_details.json", "w"), indent=1, default=str)

def pg(q):
    return subprocess.run(["psql", "-h", "localhost", "-U", "bench", "-d", "tpch", "-Atc", q],
                          capture_output=True, text=True, env={"PGPASSWORD": "bench", "PATH": "/usr/bin"}).stdout.strip()
json.dump({"scale_factor": 0.1, "queries": list(ev.queries), "budgets_mb": BUDGETS_MB,
           "drop_limits": DROP_LIMITS, "repetitions": REPS, "baseline_cost": base,
           "python": platform.python_version(), "postgres": pg("SHOW server_version"),
           "hypopg": pg("SELECT extversion FROM pg_extension WHERE extname='hypopg'"),
           "pandas": pd.__version__}, open("settings.json", "w"), indent=1)
print("saved results_raw.csv, results_details.json, settings.json")
