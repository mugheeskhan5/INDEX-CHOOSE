import psycopg, pathlib, json
conn = psycopg.connect("host=localhost dbname=tpch user=bench password=bench", autocommit=True)
total = 0
for f in sorted(pathlib.Path("queries").glob("q*.sql"), key=lambda p: int(p.stem[1:])):
    try:
        plan = conn.execute("EXPLAIN (FORMAT JSON) " + f.read_text().strip().rstrip(";")).fetchone()[0]
        cost = plan[0]["Plan"]["Total Cost"]
        total += cost
        print(f"{f.stem:5s} OK   cost={cost:,.0f}")
    except Exception as e:
        print(f"{f.stem:5s} FAIL {str(e).splitlines()[0]}")
print(f"\nBaseline workload cost (no indexes): {total:,.0f}")
