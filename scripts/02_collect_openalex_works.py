#!/usr/bin/env python3
"""Fresh OpenAlex works -> page-wise compressed Parquet, using the released cohort CSV or historical author profiles.
Does NOT use the former records.sqlite, its progress, or the earlier migration manifest.
One page is atomically saved before checkpoint; on restart orphaned complete pages are replayed.
"""
import argparse
import csv
import json
import os
import random
import re
import sqlite3
import sys
import time
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import requests

ap = argparse.ArgumentParser()
ap.add_argument('--root', default=os.environ.get('ADC_ROOT', str(Path(__file__).resolve().parents[1])))
ap.add_argument('--cohort-csv', type=Path, help='Released focal_research_data.csv')
ap.add_argument('--rate', type=float, default=2.5)
ap.add_argument('--max-authors', type=int, default=0, help='Pilot: first N authors; resumes in main run')
args = ap.parse_args()
assert args.rate > 0
root = Path(args.root).resolve()
auth_glob = str(root / 'raw/openalex/parquet_store/authors/*.parquet')
out = root / 'raw/openalex/parquet_store/fresh_works'
out.mkdir(parents=True, exist_ok=True)
db_path = root / 'raw/openalex/parquet_store/fresh_works_progress.sqlite'

if args.cohort_csv:
    with args.cohort_csv.open(newline='', encoding='utf-8') as handle:
        reader = csv.DictReader(handle)
        if not {'record_type', 'openalex_author_id'} <= set(reader.fieldnames or []):
            ap.error('Expected record_type and openalex_author_id in the released CSV.')
        aids = [row['openalex_author_id'] for row in reader if row['record_type'] == 'author']
    if any(not value or not re.fullmatch(r'A[0-9]+', value) for value in aids):
        ap.error('The cohort contains an invalid OpenAlex author ID.')
    if len(aids) != 52471 or len(set(aids)) != 52471:
        ap.error('Expected exactly 52,471 unique authors in the released cohort.')
    aids.sort()
    print(f'Released cohort validated: {len(aids):,} authors', flush=True)
else:
    con = duckdb.connect(':memory:')
    try:
        stats = con.execute('''SELECT COUNT(*), COUNT(DISTINCT id),
            COUNT(*) FILTER (WHERE status='done' AND payload IS NOT NULL),
            COUNT(*) FILTER (WHERE status='not_found')
            FROM read_parquet(?)''', [auth_glob]).fetchone()
        assert stats == (53971, 53971, 52471, 1500), f'Unexpected author archive counts: {stats}'
        aids = [r[0] for r in con.execute('''SELECT id FROM read_parquet(?)
              WHERE status='done' AND payload IS NOT NULL ORDER BY id''',[auth_glob]).fetchall()]
    finally:
        con.close()
    print(f'Historical author archive validated: {stats}', flush=True)
if args.max_authors:
    aids = aids[:args.max_authors]
print(f'Target authors this run: {len(aids):,}', flush=True)

key = os.environ.get('OPENALEX_API_KEY', '')
if not key:
    sys.exit('OpenAlex API key missing: set OPENALEX_API_KEY')

c = sqlite3.connect(db_path, timeout=120)
c.execute('PRAGMA busy_timeout=120000')
c.execute('PRAGMA journal_mode=DELETE')
c.execute('''CREATE TABLE IF NOT EXISTS progress
    (author_id TEXT PRIMARY KEY, page_no INTEGER NOT NULL, cursor TEXT,
     status TEXT NOT NULL, updated REAL NOT NULL, error TEXT)''')
c.execute('''CREATE TABLE IF NOT EXISTS pages
    (author_id TEXT NOT NULL, page_no INTEGER NOT NULL, filename TEXT NOT NULL,
     cursor_before TEXT, cursor_after TEXT, rows INTEGER NOT NULL,
     PRIMARY KEY(author_id,page_no))''')
c.commit()

fields = ('id,doi,title,publication_year,publication_date,type,'
          'cited_by_count,counts_by_year,authorships,topics,primary_topic,referenced_works')
session = requests.Session()
session.headers.update({'User-Agent': 'UA-ADC-Research/2026 (OpenAlex Works)'})
last_req = 0.0

def fetch(author_id, cursor):
    global last_req
    params = {'filter':f'authorships.author.id:{author_id}', 'select':fields,
              'per-page':200,'cursor':cursor,'api_key':key}
    for attempt in range(8):
        time.sleep(max(0, 1.0/args.rate - (time.monotonic()-last_req)))
        try:
            response = session.get('https://api.openalex.org/works', params=params, timeout=(15,120))
            last_req = time.monotonic()
            if response.status_code in (429,500,502,503,504):
                time.sleep(min(90, 2**attempt + random.random()))
                continue
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError):
            if attempt == 7:
                raise
            time.sleep(min(90,2**attempt+random.random()))
    raise RuntimeError('Exhausted API retries')

schema = pa.schema([('id',pa.string()), ('payload',pa.string()), ('updated',pa.float64())])

for index, aid in enumerate(aids,1):
    prev = c.execute('SELECT page_no,cursor,status FROM progress WHERE author_id=?', (aid,)).fetchone()
    if prev and prev[2]=='done':
        continue
    page_no, cursor = (prev[0], prev[1]) if prev else (0,'*')
    if not cursor:
        cursor='*' # Not a valid done state; restart only if there's no recorded page completion.
    try:
        while True:
            path = out / f'{aid}-p{page_no:06d}.parquet'
            if path.exists():
                # Crash after atomic rename but before SQLite commit: recover without API request.
                meta = pq.read_metadata(path).metadata or {}
                if meta.get(b'adc_author_id',b'').decode() != aid or int(meta.get(b'adc_page_no',b'-1')) != page_no:
                    raise RuntimeError(f'Orphan parquet has mismatched identity: {path}')
                if meta.get(b'adc_cursor_before',b'').decode() != cursor:
                    raise RuntimeError(f'Orphan parquet has mismatched cursor: {path}')
                next_cursor = meta.get(b'adc_cursor_after',b'').decode() or None
                n = pq.read_metadata(path).num_rows
            else:
                response = fetch(aid,cursor)
                works = response.get('results') or []
                next_cursor = (response.get('meta') or {}).get('next_cursor') if works else None
                rows = [{'id':w['id'].rsplit('/',1)[-1],
                         'payload':json.dumps(w, ensure_ascii=False, separators=(',',':')),
                         'updated':time.time()} for w in works if w.get('id')]
                n=len(rows)
                extra = {b'adc_author_id':aid.encode(),b'adc_page_no':str(page_no).encode(),
                         b'adc_cursor_before':cursor.encode(),
                         b'adc_cursor_after':(next_cursor or '').encode()}
                table=pa.Table.from_pylist(rows,schema=schema).replace_schema_metadata(extra)
                tmp=out / (path.name+'.partial')
                pq.write_table(table,tmp,compression='zstd',compression_level=6)
                os.replace(tmp,path)
            c.execute('INSERT OR REPLACE INTO pages VALUES (?,?,?,?,?,?)',
                      (aid,page_no,path.name,cursor,next_cursor,n))
            c.execute('INSERT OR REPLACE INTO progress VALUES (?,?,?,?,?,?)',
                      (aid,page_no+1,next_cursor,'pending' if next_cursor else 'done',time.time(),None))
            c.commit()
            page_no+=1
            if not next_cursor:
                break
            cursor=next_cursor
        if index % 100 == 0 or (args.max_authors and index == len(aids)):
            completed = c.execute(
                "SELECT COUNT(*) FROM progress WHERE status='done'"
            ).fetchone()[0]
            pages = c.execute(
                "SELECT COUNT(*) FROM pages"
            ).fetchone()[0]
            print(
                f"Processed {index:,}/{len(aids):,} authors; "
                f"completed={completed:,}; pages={pages:,}",
                flush=True
            )
    except Exception as e:
        c.rollback()
        c.execute('INSERT OR REPLACE INTO progress VALUES (?,?,?,?,?,?)',
                  (aid,page_no,cursor,'error',time.time(),repr(e).replace(key, '[redacted]')[:500]))
        c.commit()
        print(f"ERROR author {aid}: {str(e).replace(key, '[redacted]')}",flush=True)

completed_ids = {row[0] for row in c.execute("SELECT author_id FROM progress WHERE status='done'")}
remaining = len(set(aids) - completed_ids)
print('Final statuses:',c.execute('SELECT status, COUNT(*) FROM progress GROUP BY status').fetchall(),flush=True)
print('Stored pages:', c.execute('SELECT COUNT(*) FROM pages').fetchone()[0],flush=True)
c.close()
if remaining:
    sys.exit(f'{remaining:,} target authors are incomplete. Rerun with the same output folder to resume.')
