#!/usr/bin/env python3
"""No-HTTP citation-window prefill from local OpenAlex Works Parquet.

Leaves prior finished citation API results intact. Applies only conservative
recent-year counts_by_year and verified zero lifetime cited_by_count.
This does not finalize the entire citation collection stage.
"""
import argparse
import json
import os
import sqlite3
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pyarrow.parquet as pq

ap = argparse.ArgumentParser()
ap.add_argument('--root', default=os.environ.get('ADC_ROOT', str(Path(__file__).resolve().parents[1])))
ap.add_argument('--through-year', type=int, default=2025)
ap.add_argument('--first-trusted-year', type=int, default=int(os.environ.get('ADC_FIRST_TRUSTED_CITATION_YEAR', datetime.now(timezone.utc).year - 8)))
ap.add_argument('--batch-size', type=int, default=5000)
ap.add_argument('--audit-only', action='store_true', help='Count eligible records, do not modify DB')
a = ap.parse_args()
root = Path(a.root)
work_path = root / 'raw/openalex/parquet/works.parquet'
db_path = root / 'raw/openalex/incoming.sqlite'
assert work_path.is_file(), f'Missing Works: {work_path}'
assert db_path.is_file(), f'Missing existing citation DB: {db_path}'
assert a.batch_size > 0

c = sqlite3.connect(f'file:{db_path}?mode=ro' if a.audit_only else str(db_path),
                    uri=a.audit_only, timeout=60)
c.execute('PRAGMA busy_timeout=60000')
if not a.audit_only:
    c.execute('PRAGMA journal_mode=WAL')
    c.execute('PRAGMA synchronous=NORMAL')
    c.executescript('''
    CREATE TABLE IF NOT EXISTS progress(paperid TEXT PRIMARY KEY, cursor TEXT,
        state TEXT, n_pages INTEGER DEFAULT 0, error TEXT);
    CREATE TABLE IF NOT EXISTS citation_counts(paperid TEXT PRIMARY KEY,
        cited_upto5 INTEGER, observed_years INTEGER, source TEXT, updated REAL);
    CREATE TABLE IF NOT EXISTS citation_year_counts(paperid TEXT NOT NULL,
        citation_year INTEGER NOT NULL, cited_count INTEGER NOT NULL,
        source TEXT NOT NULL, updated REAL NOT NULL,
        PRIMARY KEY(paperid,citation_year));
    ''')

# Existing checkpoints are small relative to Works; use in-memory ID lookup.
# SQLite progress could contain an error row with an incomplete query; those
# remain eligible for local recovery but are never treated as completed.
complete = set(row[0] for row in c.execute('''
    SELECT p.paperid FROM progress p JOIN citation_counts cc USING(paperid)
    WHERE p.state='done' AND (
       (cc.cited_upto5 IS NOT NULL AND cc.observed_years BETWEEN 1 AND 5)
       OR cc.observed_years=0
    )
'''))
print('Existing completed citation checkpoints:', format(len(complete), ','), flush=True)

pf = pq.ParquetFile(work_path)
required = ['paperid', 'year', 'cited_by_count', 'counts_by_year_json']
missing = set(required) - set(pf.schema_arrow.names)
if missing:
    raise SystemExit(f'Works schema missing columns: {sorted(missing)}')

stats = Counter()
count_batch = []
year_batch = []
progress_batch = []


def flush():
    if not count_batch:
        return
    with c:
        c.executemany('''INSERT OR REPLACE INTO citation_counts
            (paperid,cited_upto5,observed_years,source,updated)
            VALUES (?,?,?,?,?)''', count_batch)
        c.executemany('''INSERT OR REPLACE INTO citation_year_counts
            (paperid,citation_year,cited_count,source,updated)
            VALUES (?,?,?,?,?)''', year_batch)
        c.executemany('''INSERT OR REPLACE INTO progress
            (paperid,cursor,state,n_pages,error)
            VALUES (?,NULL,'done',0,NULL)''', progress_batch)
    count_batch.clear(); year_batch.clear(); progress_batch.clear()

try:
    for batch in pf.iter_batches(batch_size=20000, columns=required):
        cols = batch.to_pydict()
        for pid, pubyear, lifetime, raw in zip(*(cols[x] for x in required)):
            stats['scanned'] += 1
            if pid in complete:
                stats['already_done'] += 1
                continue
            if pubyear is None:
                stats['missing_publication_year'] += 1
                continue
            year = int(pubyear)
            years = max(0, min(5, a.through_year - year + 1))
            if years == 0:
                # No complete calendar-year observation: don't claim a c5=0.
                stats['no_completed_observation'] += 1
                continue
            annual = None
            source = None
            if lifetime is not None and int(lifetime) == 0:
                annual = {yr: 0 for yr in range(year, year + years)}
                source = 'local_lifetime_zero'
            elif year >= a.first_trusted_year and raw is not None:
                try:
                    arr = json.loads(raw) if isinstance(raw, str) else raw
                    if not isinstance(arr, list):
                        raise ValueError('counts_by_year not a list')
                    annual = {yr: 0 for yr in range(year, year + years)}
                    for item in arr:
                        cy = int(item['year'])
                        cnt = int(item['cited_by_count'])
                        if cnt < 0:
                            raise ValueError('negative citation count')
                        if cy in annual:
                            annual[cy] += cnt
                    source = 'local_counts_by_year'
                except (ValueError, TypeError, KeyError, json.JSONDecodeError):
                    annual = None
            if annual is None:
                stats['requires_review_or_api'] += 1
                continue
            stats[source] += 1
            if not a.audit_only:
                stamp = time.time()
                count_batch.append((pid, sum(annual.values()), years, source, stamp))
                year_batch.extend((pid, cy, cnt, source, stamp) for cy, cnt in annual.items())
                progress_batch.append((pid,))
                complete.add(pid)
                if len(count_batch) >= a.batch_size:
                    flush()
            if stats['scanned'] % 200000 == 0:
                print('scanned', format(stats['scanned'], ','),
                      'new local', format(stats['local_counts_by_year'] + stats['local_lifetime_zero'], ','),
                      flush=True)
    if not a.audit_only:
        flush()
finally:
    c.close()

print('=== LOCAL-ONLY CITATION PREFILL SUMMARY ===')
for k in ('scanned','already_done','local_counts_by_year','local_lifetime_zero',
          'requires_review_or_api','missing_publication_year','no_completed_observation'):
    print(f'{k}: {stats[k]:,}')
print('API requests made: 0')
print('MODE:', 'AUDIT ONLY' if a.audit_only else 'SAVED TO incoming.sqlite')
