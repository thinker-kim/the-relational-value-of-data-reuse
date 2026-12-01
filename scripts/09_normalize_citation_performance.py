#!/usr/bin/env python3
"""Year-window citation counts -> normalized c5. Missing API != zero."""
import os,sqlite3
import pyarrow as pa, pyarrow.parquet as pq
from common import P,duck,q,dump,log
p=P('raw/openalex/incoming.sqlite');assert p.exists(),p
s=sqlite3.connect('file:'+str(p)+'?mode=ro',uri=True)
assert s.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='citation_counts'").fetchone()[0], 'Missing citation_counts table: run new 06_collect_annual_citations.py'
out=P('staging/citation_window_counts.parquet');out.parent.mkdir(parents=True,exist_ok=True)
cur=s.execute('''SELECT p.paperid,p.state,p.n_pages,c.cited_upto5,c.observed_years,c.source
FROM progress p LEFT JOIN citation_counts c ON p.paperid=c.paperid''')
schema=pa.schema([('paperid',pa.string()),('citation_api_state',pa.string()),('n_pages',pa.int64()),('cited_upto5',pa.int64()),('stored_observed_years',pa.int64()),('count_source',pa.string())])
writer=pq.ParquetWriter(str(out),schema,compression='zstd')
try:
 while True:
  rows=cur.fetchmany(50000)
  if not rows:break
  tbl=pa.Table.from_pylist([dict(zip(schema.names,r)) for r in rows],schema=schema)
  writer.write_table(tbl)
finally:writer.close();s.close()
# Export per-year citation counts for downstream auditing and longitudinal plots.
yearly_out=P('staging/citation_year_counts.parquet')
s=sqlite3.connect('file:'+str(p)+'?mode=ro',uri=True)
annual_cur=s.execute('SELECT paperid,citation_year,cited_count,source FROM citation_year_counts ORDER BY paperid,citation_year')
annual_schema=pa.schema([('paperid',pa.string()),('citation_year',pa.int64()),('cited_count',pa.int64()),('source',pa.string())])
annual_writer=pq.ParquetWriter(str(yearly_out),annual_schema,compression='zstd')
try:
 while True:
  rows=annual_cur.fetchmany(50000)
  if not rows:break
  annual_writer.write_table(pa.Table.from_pylist([dict(zip(annual_schema.names,r)) for r in rows],schema=annual_schema))
finally:annual_writer.close();s.close()
log(f'Exported yearly citing-work counts: {yearly_out}')
d=duck(12,80)
w=P('raw/openalex/parquet/works.parquet')
through=int(os.getenv('ADC_CITATION_THROUGH_YEAR','2025'))
query=f'''WITH base AS (
 SELECT w.paperid,w.year,w.type,w.primary_field,
 GREATEST(0,LEAST(5,{through}-w.year+1)) AS observed_years,
 s.citation_api_state,s.count_source,
 CASE WHEN s.citation_api_state='done' AND s.stored_observed_years=GREATEST(0,LEAST(5,{through}-w.year+1))
       AND s.stored_observed_years>=1 THEN s.cited_upto5 ELSE NULL END AS cited_upto5,
 s.cited_upto5 AS observed_lower_bound
 FROM read_parquet({q(w)}) w LEFT JOIN read_parquet({q(out)}) s USING(paperid)
), cells AS (
 SELECT year,type,primary_field,observed_years,COUNT(*) n,AVG(cited_upto5) expected_citations
 FROM base WHERE cited_upto5 IS NOT NULL AND primary_field IS NOT NULL AND type IS NOT NULL
 GROUP BY ALL
)
SELECT b.*,c.n normalization_cell_n,c.expected_citations,
 CASE WHEN c.n>=30 AND c.expected_citations>0 AND b.cited_upto5 IS NOT NULL
 THEN b.cited_upto5/c.expected_citations ELSE NULL END normalized_citations,
 CASE WHEN b.observed_years=5 THEN 1 ELSE 0 END full_five_year_window
FROM base b LEFT JOIN cells c USING(year,type,primary_field,observed_years)'''
target=P('derived/citations/normalized_observed_upto5.parquet');target.parent.mkdir(parents=True,exist_ok=True)
d.execute(f'COPY ({query}) TO {q(target)} (FORMAT PARQUET,COMPRESSION ZSTD)')
qc=d.execute(f'''SELECT COUNT(*),COUNT(*) FILTER(WHERE citation_api_state='done'),
 COUNT(*) FILTER(WHERE normalized_citations IS NOT NULL),
 COUNT(*) FILTER(WHERE observed_years<5) FROM read_parquet({q(target)})''').fetchone()
dump(dict(total_works=qc[0],citation_queries_completed=qc[1],normalized_works=qc[2],
 short_windows=qc[3],citation_through_year=through,
 normalization_population='focal-author observed Works only; not SciSciNet full population'),
 'manifests/citation_qc.json')
log(qc)
