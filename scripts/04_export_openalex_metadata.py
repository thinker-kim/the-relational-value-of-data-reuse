#!/usr/bin/env python3
"""Export all OpenAlex Works JSON pages to the legacy analysis Parquet schema.

No re-collection. Works pages and checkpoints are treated as immutable inputs.
Preflight compiles all requested export queries before writing any output.
"""
import os
from pathlib import Path
import duckdb

root = Path(os.environ.get('ADC_ROOT', str(Path(__file__).resolve().parents[1])))
src = root / 'raw/openalex/parquet_store/fresh_works'
out = root / 'raw/openalex/parquet'
staging = root / 'staging'
spill = Path(
    os.environ.get(
        'ADC_DUCKDB_TMPDIR',
        str(staging / 'duckdb_spill')
    )
)
for directory in (out, staging, spill):
    directory.mkdir(parents=True, exist_ok=True)

if not any(src.glob('*.parquet')):
    raise RuntimeError('Missing fresh_works/*.parquet source data')

q = lambda path: "'" + str(path).replace("'", "''") + "'"
d = duckdb.connect()
d.execute("SET threads=8")
d.execute("SET memory_limit='160GB'")
d.execute("SET preserve_insertion_order=false")
d.execute(f'SET temp_directory={q(spill)}')

unique = staging / 'openalex_unique_work_payloads.parquet'
unique_tmp = staging / 'openalex_unique_work_payloads.parquet.partial'

def valid_parquet(path):
    if not path.is_file() or path.stat().st_size < 12:
        return False
    try:
        d.execute(f'SELECT id,payload,updated FROM read_parquet({q(path)}) LIMIT 1').fetchall()
        return True
    except Exception as exc:
        print('Invalid intermediate Parquet:', repr(exc), flush=True)
        return False

if not valid_parquet(unique):
    if unique_tmp.exists():
        unique_tmp.unlink()
    print('Deduplicating existing Works pages (no API calls)', flush=True)
    d.execute(f'''COPY (
      SELECT id, ARG_MAX(payload,updated) AS payload, MAX(updated) AS updated
      FROM read_parquet({q(src / '*.parquet')})
      WHERE id IS NOT NULL AND payload IS NOT NULL
      GROUP BY id
    ) TO {q(unique_tmp)} (FORMAT PARQUET, COMPRESSION ZSTD)''')
    if not valid_parquet(unique_tmp):
        raise RuntimeError('Deduplicated Works Parquet failed validation')
    os.replace(unique_tmp, unique)
else:
    print('Reusing verified deduplicated Works Parquet', flush=True)

d.execute(f'''CREATE OR REPLACE VIEW w AS
SELECT id, payload, updated,
       TRY_CAST(json_extract_string(payload, '$.publication_year') AS INTEGER) AS yr
FROM read_parquet({q(unique)})''')

auth = root / 'raw/openalex/parquet_store/authors'
skip_profiles = os.environ.get('ADC_EXPORT_SKIP_AUTHOR_PROFILES') == '1'
if not skip_profiles and not any(auth.glob('*.parquet')):
    raise RuntimeError('Author profiles Parquet is missing')

# Explicit aliases for reserved or potentially ambiguous names, e.g. year, type.
queries = {
    'works': '''SELECT
      id AS paperid,
      json_extract_string(payload,'$.doi') AS doi,
      json_extract_string(payload,'$.title') AS title,
      yr AS "year",
      json_extract_string(payload,'$.publication_date') AS publication_date,
      json_extract_string(payload,'$.type') AS "type",
      TRY_CAST(json_extract_string(payload,'$.cited_by_count') AS BIGINT) AS cited_by_count,
      json_extract_string(payload,'$.primary_topic.field.id') AS primary_field,
      CAST(json_extract(payload,'$.counts_by_year') AS VARCHAR) AS counts_by_year_json
    FROM w''',
    'authorships': '''SELECT
      w.id AS paperid,
      regexp_extract(json_extract_string(a.value,'$.author.id'),'[^/]+$',0) AS authorid,
      json_extract_string(a.value,'$.author.display_name') AS author_name,
      json_extract_string(a.value,'$.author_position') AS author_position,
      w.yr AS "year",
      CAST(a.key AS INTEGER) AS authorship_index
    FROM w, LATERAL json_each(w.payload,'$.authorships') AS a
    WHERE json_extract_string(a.value,'$.author.id') IS NOT NULL''',
    'institutions': '''SELECT
      w.id AS paperid,
      regexp_extract(json_extract_string(a.value,'$.author.id'),'[^/]+$',0) AS authorid,
      regexp_extract(json_extract_string(i.value,'$.id'),'[^/]+$',0) AS institution_id,
      json_extract_string(i.value,'$.display_name') AS institution_name,
      w.yr AS "year"
    FROM w, LATERAL json_each(w.payload,'$.authorships') AS a,
         LATERAL json_each(a.value,'$.institutions') AS i
    WHERE json_extract_string(i.value,'$.id') IS NOT NULL
      AND json_extract_string(a.value,'$.author.id') IS NOT NULL''',
    'topics': '''SELECT
      w.id AS paperid,
      regexp_extract(json_extract_string(t.value,'$.id'),'[^/]+$',0) AS topic_id,
      TRY_CAST(json_extract_string(t.value,'$.score') AS DOUBLE) AS topic_score,
      CAST(t.key AS INTEGER)+1 AS topic_rank,
      w.yr AS "year"
    FROM w, LATERAL json_each(w.payload,'$.topics') AS t
    WHERE json_extract_string(t.value,'$.id') IS NOT NULL''',
    'references': '''SELECT
      w.id AS paperid,
      regexp_extract(CAST(r.value AS VARCHAR),'W[0-9]+',0) AS referenced_paperid,
      w.yr AS "year"
    FROM w, LATERAL json_each(w.payload,'$.referenced_works') AS r
    WHERE regexp_extract(CAST(r.value AS VARCHAR),'W[0-9]+',0) <> '' ''',
    'authors': f'''SELECT
      id AS authorid,
      json_extract_string(payload,'$.display_name') AS display_name,
      json_extract_string(payload,'$.orcid') AS orcid,
      payload AS profile_json
    FROM read_parquet({q(auth / '*.parquet')})
    WHERE status='done' AND payload IS NOT NULL''',
}

if skip_profiles:
    queries.pop('authors')

print(f'PREFLIGHT: compiling {len(queries)} export SQL queries', flush=True)
for name, sql in queries.items():
    d.execute('EXPLAIN ' + sql).fetchall()
    print('  SQL OK:', name, flush=True)
print('PREFLIGHT PASSED', flush=True)

if os.environ.get('ADC_EXPORT_VALIDATE_ONLY') == '1':
    print('VALIDATION ONLY: No normalized tables written', flush=True)
    raise SystemExit(0)

def valid_export(path):
    if not path.is_file() or path.stat().st_size < 12:
        return False
    try:
        d.execute(f'SELECT * FROM read_parquet({q(path)}) LIMIT 1').fetchall()
        return True
    except Exception:
        return False

for name, sql in queries.items():
    target = out / f'{name}.parquet'
    partial = out / f'{name}.parquet.partial'
    if partial.exists():
        partial.unlink()
    # Previously completed outputs are reused, not recomputed on every retry.
    if name in ('works', 'authorships') and valid_export(target):
        print('SKIP validated export:', name, flush=True)
        continue
    if name == 'institutions':
        import subprocess
        import sys
        subprocess.run([sys.executable, str(root / 'scripts/export_institutions.py')], check=True)
        if not valid_export(target):
            raise RuntimeError('Institutions export did not create valid Parquet')
        continue
    print('Export:', name, flush=True)
    d.execute(f'COPY ({sql}) TO {q(partial)} (FORMAT PARQUET, COMPRESSION ZSTD)')
    # Footer/schema check before atomic replace.
    d.execute(f'SELECT * FROM read_parquet({q(partial)}) LIMIT 1').fetchall()
    os.replace(partial, target)
    n = d.execute(f'SELECT COUNT(*) FROM read_parquet({q(target)})').fetchone()[0]
    print(name, 'rows', f'{n:,}', flush=True)
print('FRESH PARQUET EXPORT COMPLETE', flush=True)
