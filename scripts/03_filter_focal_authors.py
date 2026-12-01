#!/usr/bin/env python3
"""Restrict 53,971 original focal authors to 52,471 successfully fetched author IDs.
Preserves original focal listing for audit and reports counts.
"""
import os,json
from pathlib import Path
import duckdb
root=Path(os.environ.get('ADC_ROOT',str(Path(__file__).resolve().parents[1])))
staging=root/'staging';p=staging/'focal_authors.parquet';backup=staging/'focal_authors_original_53971.parquet'
auth=root/'raw/openalex/parquet_store/authors'
assert p.exists() or backup.exists(),'Foundation must be completed first'
if not backup.exists():
    assert p.exists()
    p.rename(backup)
d=duckdb.connect()
a=str(auth/'*.parquet').replace("'","''")
b=str(backup).replace("'","''")
target=str(p).replace("'","''")
stats=d.execute(f"SELECT COUNT(*),COUNT(DISTINCT id) FROM read_parquet('{a}') WHERE status='done' AND payload IS NOT NULL").fetchone()
assert stats==(52471,52471),stats
count=d.execute(f"SELECT COUNT(*) FROM read_parquet('{b}')").fetchone()[0]
assert count==53971,count
n=d.execute(f"SELECT COUNT(*) FROM read_parquet('{b}') b JOIN read_parquet('{a}') a ON b.authorid=a.id WHERE a.status='done' AND a.payload IS NOT NULL").fetchone()[0]
assert n==52471,(n,'Unexpected focal overlap')
d.execute(f"COPY (SELECT b.authorid FROM read_parquet('{b}') b JOIN read_parquet('{a}') a ON b.authorid=a.id WHERE a.status='done' AND a.payload IS NOT NULL) TO '{target}' (FORMAT PARQUET,COMPRESSION ZSTD)")
(root/'manifests/focal_profile_filter.json').write_text(json.dumps(dict(original=53971,profiles_done=52471,not_found=1500,final_focal=52471),indent=2))
print('Focal filtered to 52,471; original retained',flush=True)
