"""Drop and Extend index selection algorithms."""
import time

def _result(name, config, ev, t0, trace, calls0):
    return {
        "algorithm": name,
        "indexes": sorted(config),
        "size_bytes": ev.config_size(config),
        "cost": ev.workload_cost(frozenset(config)),
        "time_s": time.perf_counter() - t0,
        "optimizer_calls": ev.optimizer_calls - calls0,
        "cache_hits": ev.cache_hits,
        "trace": trace,
    }

def drop(ev, max_indexes_list):
    """Start with all single-column candidates; remove the index whose
    removal leaves the lowest workload cost. Returns a result for each
    index-count limit in max_indexes_list (one pass, snapshots on the way)."""
    t0, calls0 = time.perf_counter(), ev.optimizer_calls
    config = {(t, (c,)) for t, c in ev.candidate_columns()}
    targets = sorted(set(max_indexes_list), reverse=True)
    results, trace = {}, []
    while config:
        if len(config) in targets:
            results[len(config)] = _result("Drop", set(config), ev, t0, list(trace), calls0)
        if len(config) <= min(targets):
            break
        best_idx, best_cost = None, float("inf")
        for idx in sorted(config):
            c = ev.workload_cost(frozenset(config - {idx}))
            if c < best_cost:
                best_idx, best_cost = idx, c
        config.remove(best_idx)
        trace.append({"step": len(trace) + 1, "removed": str(best_idx),
                      "cost_after": best_cost, "remaining": len(config)})
    return results

def extend(ev, budget_bytes, max_width=2):
    """Start empty; repeatedly add a single-column index or extend an existing
    one by a column, choosing the best cost reduction per extra byte,
    until the storage budget is exhausted."""
    t0, calls0 = time.perf_counter(), ev.optimizer_calls
    config = set()
    cur_cost = ev.workload_cost(frozenset(config))
    cur_size = 0
    cols_by_table = {}
    for t, c in ev.candidate_columns():
        cols_by_table.setdefault(t, []).append(c)
    trace = []
    while True:
        options = []  # (new_config, removed_idx or None)
        for t, cols in cols_by_table.items():
            for c in cols:
                new = (t, (c,))
                if new not in config:
                    options.append((config | {new}, None))
        if max_width >= 2:
            for idx in config:
                t, cs = idx
                if len(cs) < max_width:
                    for c in cols_by_table[t]:
                        if c not in cs:
                            options.append(((config - {idx}) | {(t, cs + (c,))}, idx))
        best, best_ratio = None, 0.0
        for new_cfg, removed in options:
            new_size = ev.config_size(new_cfg)
            if new_size > budget_bytes:
                continue
            gain = cur_cost - ev.workload_cost(frozenset(new_cfg))
            extra = max(new_size - cur_size, 1)
            if gain > 0 and gain / extra > best_ratio:
                best, best_ratio = (new_cfg, new_size, gain), gain / extra
        if best is None:
            break
        config, cur_size, gain = best
        cur_cost -= gain
        trace.append({"step": len(trace) + 1, "config_size": len(config),
                      "gain": gain, "cost_after": cur_cost, "size_bytes": cur_size})
    return _result("Extend", config, ev, t0, trace, calls0)


# ---------------- DB2Advis ----------------
from itertools import permutations
from collections import defaultdict

def _used_index_names(node, acc):
    if "Index Name" in node:
        acc.add(node["Index Name"])
    for child in node.get("Plans", []):
        _used_index_names(child, acc)
    return acc

def db2advis(ev, budget_bytes, max_width=2):
    """Per query: create all candidates hypothetically, see which the optimizer
    uses, credit the query's gain to them. Rank by benefit/size, fill budget."""
    t0, calls0 = time.perf_counter(), ev.optimizer_calls
    benefit = defaultdict(float)
    for q in ev.queries:
        by_table = defaultdict(list)
        for c in sorted(ev.query_cols[q]):
            by_table[ev.col_table[c]].append(c)
        cands = set()
        for t, cols in by_table.items():
            for c in cols:
                cands.add((t, (c,)))
            if max_width >= 2:
                for a, b in permutations(cols, 2):
                    cands.add((t, (a, b)))
        base = ev.query_cost(q, frozenset())
        ev.conn.execute("SELECT hypopg_reset()")
        name_to_idx = {}
        for idx in sorted(cands):
            name = ev.conn.execute("SELECT indexname FROM hypopg_create_index(%s)",
                                   (ev._ddl(idx),)).fetchone()[0]
            name_to_idx[name] = idx
        ev.optimizer_calls += 1
        plan = ev.conn.execute("EXPLAIN (FORMAT JSON) " + ev.queries[q]).fetchone()[0][0]["Plan"]
        used = {name_to_idx[n] for n in _used_index_names(plan, set()) if n in name_to_idx}
        gain = base - plan["Total Cost"]
        if gain > 0 and used:
            for i in used:
                benefit[i] += gain / len(used)
    ev.conn.execute("SELECT hypopg_reset()")

    ranked = sorted(benefit, key=lambda i: benefit[i] / ev.index_size(i), reverse=True)
    config, size, trace = set(), 0, []
    for idx in ranked:
        t, cs = idx
        if any(t == t2 and cs2[:len(cs)] == cs for t2, cs2 in config):
            continue  # already covered by a wider chosen index
        prefixes = [i for i in config if i[0] == t and cs[:len(i[1])] == i[1]]
        new_size = size + ev.index_size(idx) - sum(ev.index_size(p) for p in prefixes)
        if new_size > budget_bytes:
            continue
        config -= set(prefixes)
        config.add(idx)
        size = new_size
        trace.append({"step": len(trace) + 1, "added": str(idx),
                      "replaced": [str(p) for p in prefixes],
                      "benefit": benefit[idx], "size_bytes": size})
    res = _result("DB2Advis", config, ev, t0, trace, calls0)
    res["candidates_with_benefit"] = len(benefit)
    return res
