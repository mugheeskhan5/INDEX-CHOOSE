import json
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

df = pd.read_csv("results_raw.csv")

# ---- summary table (median, min, max across repetitions) ----
g = df.groupby(["algorithm", "width", "setting"], sort=False)
summary = g.agg(rel_cost=("rel_cost", "median"),
                size_mb=("size_mb", "median"),
                n_indexes=("n_indexes", "median"),
                time_median=("time_s", "median"),
                time_min=("time_s", "min"),
                time_max=("time_s", "max"),
                optimizer_calls=("optimizer_calls", "median"),
                cache_hits=("cache_hits", "median")).reset_index()
summary.to_csv("results_summary.csv", index=False)
print(summary.round(3).to_string())

style = {("Drop", 1): ("tab:red", "o", "Drop (w=1)"),
         ("Extend", 1): ("tab:blue", "s", "Extend (w=1)"),
         ("Extend", 2): ("tab:blue", "^", "Extend (w=2)"),
         ("DB2Advis", 1): ("tab:green", "s", "DB2Advis (w=1)"),
         ("DB2Advis", 2): ("tab:green", "^", "DB2Advis (w=2)")}

def curve(ycol, ylabel, fname, logy=False):
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for (alg, w), (col, mk, lab) in style.items():
        s = summary[(summary.algorithm == alg) & (summary.width == w)].sort_values("size_mb")
        ls = "-" if w == 2 or alg == "Drop" else "--"
        ax.plot(s["size_mb"], s[ycol], marker=mk, color=col, linestyle=ls, label=lab)
    ax.set_xlabel("Estimated storage of selected indexes (MB)")
    ax.set_ylabel(ylabel)
    if logy: ax.set_yscale("log")
    ax.grid(alpha=0.3); ax.legend()
    fig.tight_layout(); fig.savefig(fname, dpi=150); plt.close(fig)

curve("rel_cost", "Relative workload cost (lower is better)", "plot_cost_vs_storage.png")
curve("time_median", "Median selection time (s, log scale)", "plot_time_vs_storage.png", logy=True)

# ---- per-query comparison at comparable storage (~50 MB budget / k=5) ----
d = json.load(open("results_details.json"))
base_q = d["baseline_per_query"]
pick = [("Drop", 1, "k=5"), ("Extend", 2, "50MB"), ("DB2Advis", 2, "50MB")]
runs = {(r["algorithm"], r["width"], r["setting"]): r for r in d["runs"]}
queries = list(base_q)
fig, ax = plt.subplots(figsize=(11, 4.5))
bw = 0.27
for j, key in enumerate(pick):
    r = runs[key]
    vals = [r["per_query_cost"][q] / base_q[q] for q in queries]
    ax.bar([i + (j - 1) * bw for i in range(len(queries))], vals, bw,
           label=f"{key[0]} ({key[2]})")
ax.set_xticks(range(len(queries))); ax.set_xticklabels(queries, rotation=45)
ax.set_ylabel("Query cost relative to no-index baseline")
ax.axhline(1, color="gray", lw=0.8); ax.legend(); ax.grid(axis="y", alpha=0.3)
fig.tight_layout(); fig.savefig("plot_per_query.png", dpi=150); plt.close(fig)
print("\nsaved: plot_cost_vs_storage.png, plot_time_vs_storage.png, plot_per_query.png, results_summary.csv")
