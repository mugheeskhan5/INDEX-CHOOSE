"""Shared what-if cost evaluator (PostgreSQL + HypoPG).
An index is represented as (table, (col1, col2, ...))."""
import re, pathlib, psycopg

DSN = "host=localhost dbname=tpch user=bench password=bench"

class Evaluator:
    def __init__(self, query_dir="queries"):
        self.conn = psycopg.connect(DSN, autocommit=True)
        self.queries = {}
        for f in sorted(pathlib.Path(query_dir).glob("q*.sql"),
                        key=lambda p: int(p.stem[1:])):
            self.queries[f.stem] = f.read_text().strip().rstrip(";")
        # column -> table map (TPC-H column names are unique per table)
        rows = self.conn.execute(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE table_schema='public'").fetchall()
        self.col_table = {c: t for t, c in rows}
        # columns each query references
        self.query_cols = {}
        for q, sql in self.queries.items():
            words = set(re.findall(r"[a-z_]+", sql.lower()))
            self.query_cols[q] = {c for c in self.col_table if c in words}
        self.reset_counters()

    def reset_counters(self):
        self.optimizer_calls = 0
        self.cache_hits = 0
        self.cost_cache = {}
        self.size_cache = {}

    # ---- internals ----
    @staticmethod
    def _ddl(idx):
        t, cols = idx
        return f"CREATE INDEX ON {t} ({', '.join(cols)})"

    def _relevant(self, q, config):
        """Only indexes whose columns all appear in the query can matter."""
        qc = self.query_cols[q]
        return tuple(sorted(i for i in config if set(i[1]) <= qc))

    def _explain(self, q, rel):
        self.conn.execute("SELECT hypopg_reset()")
        for idx in rel:
            self.conn.execute("SELECT hypopg_create_index(%s)", (self._ddl(idx),))
        self.optimizer_calls += 1
        plan = self.conn.execute("EXPLAIN (FORMAT JSON) " + self.queries[q]).fetchone()[0]
        return plan[0]["Plan"]["Total Cost"]

    # ---- public API ----
    def query_cost(self, q, config):
        rel = self._relevant(q, config)
        key = (q, rel)
        if key in self.cost_cache:
            self.cache_hits += 1
            return self.cost_cache[key]
        c = self._explain(q, rel)
        self.cost_cache[key] = c
        return c

    def workload_cost(self, config):
        return sum(self.query_cost(q, config) for q in self.queries)

    def per_query_costs(self, config):
        return {q: self.query_cost(q, config) for q in self.queries}

    def index_size(self, idx):
        """Estimated size in bytes of one hypothetical index."""
        if idx not in self.size_cache:
            self.conn.execute("SELECT hypopg_reset()")
            oid = self.conn.execute("SELECT indexrelid FROM hypopg_create_index(%s)",
                                    (self._ddl(idx),)).fetchone()[0]
            self.size_cache[idx] = self.conn.execute(
                "SELECT hypopg_relation_size(%s)", (oid,)).fetchone()[0]
        return self.size_cache[idx]

    def config_size(self, config):
        return sum(self.index_size(i) for i in config)

    def candidate_columns(self):
        """All (table, column) pairs referenced by at least one query."""
        s = set()
        for q in self.queries:
            for c in self.query_cols[q]:
                s.add((self.col_table[c], c))
        return sorted(s)

if __name__ == "__main__":
    ev = Evaluator()
    base = ev.workload_cost(frozenset())
    print(f"Baseline cost: {base:,.0f}  (optimizer calls: {ev.optimizer_calls})")
    test = frozenset({("lineitem", ("l_shipdate",))})
    c = ev.workload_cost(test)
    print(f"With index on lineitem(l_shipdate): {c:,.0f}  "
          f"({c/base:.3f} of baseline, size {ev.config_size(test)/1e6:.1f} MB)")
    ev.workload_cost(test)  # second call should be all cache hits
    print(f"Optimizer calls: {ev.optimizer_calls}, cache hits: {ev.cache_hits}")
    print(f"Candidate single columns: {len(ev.candidate_columns())}")
