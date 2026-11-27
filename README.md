# Comparative Evaluation of Index Selection Algorithms in PostgreSQL

A scaled reproduction of part of *"Magic mirror in my hand, which is the best in the land? An Experimental
Evaluation of Index Selection Algorithms"* (Kossmann et al., PVLDB 13(11), 2020).

We implement **three** of the paper's eight algorithms (Drop, Extend, DB2Advis), chosen because they are the
simplest to build on a what-if cost evaluator, and compare them on 19 TPC-H queries (scale factor 0.1) by
estimated workload cost, index storage and selection time. Results therefore do **not** show which algorithm is
best overall, only how these three compare.

Costs are PostgreSQL planner estimates (planner units), not measured execution times. Indexes are simulated
with [HypoPG](https://hypopg.readthedocs.io), so no index is ever physically built.

## Main results (SF 0.1, median of 3 runs)

| Algorithm | Best relative cost | Typical selection time |
|---|---|---|
| Extend (width 2) | 0.581 at 98 MB | 3-18 s |
| Drop (12 single-column indexes) | 0.594 at 94 MB | about 14 s |
| DB2Advis (width 1) | 0.592 at 97 MB | 0.4-1 s |

Baseline (no indexes) workload cost: 468,387 planner units. See `Index_Selection_Report.pdf` for the full analysis.

## Repository contents

| File | Purpose |
|---|---|
| `evaluator.py` | Shared what-if cost evaluator (HypoPG + `EXPLAIN (FORMAT JSON)`, per-query cache, counters) |
| `algorithms.py` | Drop, Extend, DB2Advis |
| `schema.sql` | TPC-H tables, no indexes or keys |
| `clean_queries.py` | Converts qgen's Oracle-style SQL to PostgreSQL (Q15 view becomes a CTE) |
| `check_queries.py` | Checks that all 19 queries plan and prints the baseline cost |
| `validate.py` | Exhaustive-search validation on 10 candidate indexes |
| `run_experiments.py` | Final experiment runner (75 runs), writes CSV/JSON |
| `make_plots.py` | Summary table and plots |
| `demo.py` | Short live demo of all three algorithms |
| `queries/` | The 19 cleaned queries |
| `results_*.csv`, `results_details.json`, `settings.json` | Our results, per-query costs, traces, software versions |
| `Index_Selection_Report.pdf` | Final report |

Not included: the TPC-H generator (`tpch-dbgen/`), generated data (`data/`) and the virtual environment (`venv/`).

## Reproducing the experiments

Tested on Ubuntu with PostgreSQL 16, HypoPG 1.4.0 and Python 3. Run everything from the repository root.

### 1. Install PostgreSQL, HypoPG and tools
```bash
sudo apt update
sudo apt install -y postgresql postgresql-contrib postgresql-16-hypopg build-essential git python3-venv python3-pip
sudo service postgresql start
```
Replace `16` with your PostgreSQL major version if different (`psql --version`).

### 2. Create the database
```bash
sudo -u postgres psql -c "CREATE USER bench WITH SUPERUSER PASSWORD 'bench';"
sudo -u postgres psql -c "CREATE DATABASE tpch OWNER bench;"
PGPASSWORD=bench psql -h localhost -U bench -d tpch -c "CREATE EXTENSION hypopg;"
```

### 3. Python environment
```bash
python3 -m venv venv
source venv/bin/activate
pip install "psycopg[binary]" pandas matplotlib
```

### 4. Generate TPC-H data and queries (SF 0.1)
```bash
git clone https://github.com/electrum/tpch-dbgen.git
cd tpch-dbgen && make
./dbgen -s 0.1 -f
mkdir -p ../data && mv *.tbl ../data/
export DSS_QUERY=$PWD/queries
mkdir -p ../queries
for q in 1 3 4 5 6 7 8 9 10 11 12 13 14 15 16 18 19 21 22; do
  ./qgen -d -s 0.1 $q > ../queries/q$q.sql
done
cd ..
python clean_queries.py
```
This produces the 19-query subset used in the paper (Q2, Q17 and Q20 excluded). The compiler warnings during `make` are harmless.
If you keep the `queries/` folder from this repository, you can skip the query generation and cleaning commands.

### 5. Create tables and load data
```bash
PGPASSWORD=bench psql -h localhost -U bench -d tpch -f schema.sql
for t in nation region part supplier partsupp customer orders lineitem; do
  sed 's/|$//' data/$t.tbl | PGPASSWORD=bench psql -h localhost -U bench -d tpch \
    -c "\copy $t FROM STDIN WITH (FORMAT text, DELIMITER '|')"
done
```
Expected row counts: lineitem about 600,572, orders 150,000.

### 6. Freeze statistics (important for reproducibility)
```bash
for t in nation region part supplier partsupp customer orders lineitem; do
  PGPASSWORD=bench psql -h localhost -U bench -d tpch -c "ALTER TABLE $t SET (autovacuum_enabled = false);"
done
PGPASSWORD=bench psql -h localhost -U bench -d tpch -c "ANALYZE;"
```
Run `ANALYZE` once only. `ANALYZE` samples randomly, so your baseline may differ slightly from ours (468,387); all results are relative to your own baseline.

### 7. Check the setup
```bash
python check_queries.py     # all 19 queries should print OK, plus the baseline cost
python evaluator.py         # baseline should equal the previous number
```

### 8. Validate the implementations
```bash
python validate.py          # Drop and Extend vs exhaustive search; no gap may be negative
```

### 9. Run the experiments
```bash
python run_experiments.py   # about 10-15 minutes; writes results_raw.csv, results_details.json, settings.json
head -3 results_raw.csv; wc -l results_raw.csv    # 76 lines = header + 75 runs
```
Settings: storage budgets 10/25/50/75/100 MB (Extend, DB2Advis), Drop limits 2/3/5/8/12 indexes,
width 1 and 2, 3 repetitions each with caches reset.

### 10. Make plots and the summary table
```bash
python make_plots.py        # results_summary.csv and three PNG plots
```
The report's per-query figure compares Drop with 3 indexes (about 47 MB) against the 50 MB budgets. To match it, change
`("Drop", 1, "k=5")` to `("Drop", 1, "k=3")` in the `pick` list in `make_plots.py` before running.

### 11. Quick demo (about 30 seconds)
```bash
python demo.py
```

## Method summary

- **Cost model:** total cost of each query's root plan node from `EXPLAIN (FORMAT JSON)`; workload cost is the sum over 19 queries.
- **Drop:** start with all 51 single-column candidates, repeatedly remove the index whose removal gives the lowest workload cost.
- **Extend:** start empty, repeatedly add a single-column index or append a column (max width 2) with the best cost reduction per extra byte, within a storage budget.
- **DB2Advis:** per query, create all 1- and 2-column candidates, record which ones the optimiser uses, credit the gain (split equally), rank by benefit per byte, fill the budget. Random-variation phase disabled.

## Limitations

- Three of the paper's eight algorithms; SF 0.1 only; estimated costs only.
- Own evaluator written; the authors' platform (https://github.com/hyrise/index_selection_evaluation) was used only as a reference.
- DB2Advis uses a simplified benefit attribution (equal split, all column permutations), which likely explains its weak width-2 results.
- qgen row limits were removed when converting queries to PostgreSQL.

## Authors

Mughees (24K-2003), Shayan (24K-2050). Database Systems project.
