#!/usr/bin/env python3
"""Read-only citation coverage QC; no API calls."""
import sqlite3, json, os
from pathlib import Path
import duckdb
root=Path(os.environ.get('ADC_ROOT',str(Path(__file__).resolve().parents[1])))
db=root/'raw/openalex/incoming.sqlite'
con=sqlite3.connect(f'file:{db}?mode=ro',uri=True,timeout=120)
con.execute('PRAGMA busy_timeout=120000')
d=duckdb.connect()
w=root/'raw/openalex/parquet/works.parquet'
total=d.execute('SELECT COUNT(*) FROM read_parquet(?)',[str(w)]).fetchone()[0]
through=int(os.environ.get('ADC_CITATION_THROUGH_YEAR','2025'))
counts=dict(con.execute('SELECT state,COUNT(*) FROM progress GROUP BY state').fetchall())
sources=dict(con.execute('SELECT source,COUNT(*) FROM citation_counts GROUP BY source').fetchall())
usable=con.execute('''SELECT COUNT(*) FROM progress p JOIN citation_counts c USING(paperid)
 WHERE p.state='done' AND c.cited_upto5 IS NOT NULL AND c.observed_years BETWEEN 1 AND 5''').fetchone()[0]
annual=con.execute('SELECT COUNT(*) FROM citation_year_counts').fetchone()[0]
inconsistent=con.execute('''SELECT COUNT(*) FROM citation_counts c JOIN
 (SELECT paperid,COUNT(*) n,SUM(cited_count) s FROM citation_year_counts GROUP BY paperid) a USING(paperid)
 WHERE c.observed_years BETWEEN 1 AND 5 AND (a.n != c.observed_years OR a.s != c.cited_upto5)''').fetchone()[0]
future=d.execute('SELECT COUNT(*) FROM read_parquet(?) WHERE year > ?',[str(w),through]).fetchone()[0]
missing=d.execute('SELECT COUNT(*) FROM read_parquet(?) WHERE year IS NULL',[str(w)]).fetchone()[0]
# Completed no-observation and missing-year records do not require paid API.
valid_done=counts.get('done',0)
summary={'total_works':total,'completed_checkpoints':valid_done,'usable_citation_counts':usable,
 'annual_records':annual,'inconsistent_annual_count':inconsistent,'states':counts,'sources':sources,
 'future_year_works':future,'missing_year_works':missing,'unresolved_at_most':total-valid_done,
 'through_year':through}
print(json.dumps(summary,indent=2,ensure_ascii=False),flush=True)
(root/'manifests').mkdir(exist_ok=True)
(root/'manifests/citation_local_qc.json').write_text(json.dumps(summary,indent=2))
assert inconsistent==0,'Annual counts do not match totals'
