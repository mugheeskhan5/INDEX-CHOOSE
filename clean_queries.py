import re, pathlib
d = pathlib.Path("queries")
for f in sorted(d.glob("q*.sql")):
    s = f.read_text()
    # Oracle-isms -> PostgreSQL
    s = re.sub(r"interval\s+'(\d+)'\s+(day|month|year)\s*\(\d\)", r"interval '\1 \2'", s)
    s = re.sub(r"(?im)^\s*where\s+rownum\s*<=\s*-?\d+\s*;\s*$", ";", s)
    s = re.sub(r"(?im)^\s*(set\s+rowcount.*|commit\s*;)\s*$", "", s)
    if f.stem == "q15":
        m = re.search(r"date\s+'(\d{4}-\d\d-\d\d)'", s)
        dt = m.group(1)
        s = f"""with revenue0 as (
  select l_suppkey as supplier_no, sum(l_extendedprice * (1 - l_discount)) as total_revenue
  from lineitem
  where l_shipdate >= date '{dt}' and l_shipdate < date '{dt}' + interval '3 month'
  group by l_suppkey)
select s_suppkey, s_name, s_address, s_phone, total_revenue
from supplier, revenue0
where s_suppkey = supplier_no and total_revenue = (select max(total_revenue) from revenue0)
order by s_suppkey;
"""
    f.write_text(s)
print("cleaned")
