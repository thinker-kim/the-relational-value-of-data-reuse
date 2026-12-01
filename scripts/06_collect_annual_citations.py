#!/usr/bin/env python3
"""Checkpointed citation counts per citing year, without downloading citing Works.

Keeps the existing progress and citation_counts schemas used by the Slurm runner.
Adds citation_year_counts with one row per Work and observed citing year.
"""
import argparse
import json
import os
import random
import time
from datetime import datetime, timezone

import requests
from common import P, conn_db, duck, q, log, dump

ap = argparse.ArgumentParser()
ap.add_argument('--rate', type=float, default=5.0)
ap.add_argument('--max-requests', type=int, default=-1, help='-1 (default): no request cap; 0: no HTTP; positive: cap for debugging')
ap.add_argument('--batch-size', type=int, default=10, help='Kept for Slurm compatibility')
ap.add_argument('--max-pages', type=int, default=0, help='Maximum new API HTTP requests (test mode)')
a = ap.parse_args()
assert a.rate > 0, '--rate must be positive'
assert a.max_requests >= -1

key = os.environ.get('OPENALEX_API_KEY', '')
if a.max_requests != 0: assert key, 'OpenAlex API key missing'
through = int(os.getenv('ADC_CITATION_THROUGH_YEAR', '2025'))
current = datetime.now(timezone.utc).year
# The complete early citation window for newer Works fits inside recent counts_by_year.
# Stay conservative because the exact historical coverage of the API is rolling.
first_trusted_year = int(os.environ.get('ADC_FIRST_TRUSTED_CITATION_YEAR', current - 8))

c = conn_db('incoming.sqlite')
c.executescript('''
CREATE TABLE IF NOT EXISTS progress(
 paperid TEXT PRIMARY KEY, cursor TEXT, state TEXT, n_pages INTEGER DEFAULT 0, error TEXT);
CREATE TABLE IF NOT EXISTS citation_counts(
 paperid TEXT PRIMARY KEY, cited_upto5 INTEGER, observed_years INTEGER, source TEXT, updated REAL);
CREATE TABLE IF NOT EXISTS citation_year_counts(
 paperid TEXT NOT NULL, citation_year INTEGER NOT NULL, cited_count INTEGER NOT NULL,
 source TEXT NOT NULL, updated REAL NOT NULL,
 PRIMARY KEY (paperid,citation_year));
CREATE INDEX IF NOT EXISTS i_status ON progress(state);
CREATE INDEX IF NOT EXISTS i_citation_year ON citation_year_counts(citation_year);
''')
c.commit()

d = duck(4, 12)
import pyarrow.parquet as pq
w = P('raw/openalex/parquet/works.parquet')
assert w.exists(), w
n = d.execute(f'SELECT COUNT(DISTINCT paperid) FROM read_parquet({q(w)})').fetchone()[0]
s = requests.Session()
s.headers.update({'User-Agent': 'UA-ADC-Research/2026'})
last = 0.0
requests_this_run = 0
completed = 0
failed = 0


def existing_complete(paperid, year, years):
    """Re-query old count-only checkpoints instead of inventing annual attribution."""
    prior = c.execute('''SELECT p.state,cc.cited_upto5,cc.observed_years
        FROM progress p LEFT JOIN citation_counts cc USING(paperid)
        WHERE p.paperid=?''', (paperid,)).fetchone()
    if not prior or prior[0] != 'done':
        return False
    if years == 0:
        return prior[2] == 0
    if prior[2] != years or prior[1] is None:
        return False
    annual = c.execute('''SELECT COUNT(*),SUM(cited_count),MIN(citation_year),MAX(citation_year)
        FROM citation_year_counts WHERE paperid=?''', (paperid,)).fetchone()
    return (annual[0] == years and annual[1] == prior[1]
            and annual[2] == year and annual[3] == year + years - 1)


def request_grouped_counts(paperid, year, years):
    """One grouped API call returns up to five annual buckets, including no Work records."""
    global last, requests_this_run
    end = year + years - 1
    for retry in range(9):
        if a.max_requests >= 0 and requests_this_run >= a.max_requests:
            return None
        if a.max_pages and requests_this_run >= a.max_pages:
            return None
        time.sleep(max(0, 1 / a.rate - (time.monotonic() - last)))
        try:
            resp = s.get('https://api.openalex.org/works', params={
                'api_key': key,
                'filter': f'cites:{paperid},publication_year:{year}-{end}',
                'group_by': 'publication_year',
                'per-page': 200,
            }, timeout=(20, 120))
            last = time.monotonic()
            requests_this_run += 1
            if resp.status_code in (429, 500, 502, 503, 504):
                try:
                    wait = float(resp.headers.get('Retry-After', '0') or 0)
                except ValueError:
                    wait = 0
                time.sleep(max(wait, min(120, 2 ** retry + random.random())))
                continue
            resp.raise_for_status()
            data = resp.json()
            groups = data['group_by']  # missing group_by is an error, not zero citations
            if not isinstance(groups, list):
                raise ValueError('Invalid group_by response')
            annual = {yr: 0 for yr in range(year, end + 1)}
            for item in groups:
                yr = int(item['key'])
                count = int(item['count'])
                if yr not in annual or count < 0:
                    raise ValueError(f'Unexpected grouped year/count: {item}')
                annual[yr] += count
            # If a result is truncated, do NOT mark the paper complete.
            meta = data.get('meta') or {}
            total = meta.get('count')
            if total is not None and sum(annual.values()) != int(total):
                raise ValueError(f'Incomplete grouped count: {sum(annual.values())} != {total}')
            return annual
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            if retry == 8:
                raise RuntimeError(f"Citation group query failed: {str(exc).replace(key, '[redacted]') if key else type(exc).__name__}") from exc
            time.sleep(min(120, 2 ** retry + random.random()))
    raise RuntimeError('Citation group query exhausted retries')


if a.max_requests == 0:
    log('API budget 0: nothing to fetch; prior records preserved')
    raise SystemExit(0)

# Stream from Parquet; do not materialize 5.48M records in DuckDB/Python.
complete = set(x[0] for x in c.execute('''SELECT p.paperid FROM progress p
 JOIN citation_counts cc USING(paperid) WHERE p.state='done' AND
 ((cc.cited_upto5 IS NOT NULL AND cc.observed_years BETWEEN 1 AND 5) OR cc.observed_years=0)'''))

def work_rows():
    pf = pq.ParquetFile(w)
    for batch in pf.iter_batches(batch_size=20000,columns=['paperid','year','counts_by_year_json']):
        cols=batch.to_pydict()
        yield from zip(cols['paperid'],cols['year'],cols['counts_by_year_json'])

for pid, year, raw in work_rows():
    try:
        if pid in complete:
            continue
        if year is None:
            # No publication year: do not spend API credits on an undefined window.
            continue
        year = int(year)
        years = max(0, min(5, through - year + 1))
        if existing_complete(pid, year, years):
            continue
        if years == 0:
            with c:
                c.execute('DELETE FROM citation_year_counts WHERE paperid=?', (pid,))
                c.execute('INSERT OR REPLACE INTO citation_counts VALUES (?,?,?,?,?)',
                          (pid, None, 0, 'no_observation_window', time.time()))
                c.execute("INSERT OR REPLACE INTO progress VALUES (?,NULL,'done',0,NULL)", (pid,))
            completed += 1
            continue

        annual = None
        source = None
        if year >= first_trusted_year:
            try:
                rows = json.loads(raw) if isinstance(raw, str) else (raw or [])
                if isinstance(rows, list):
                    annual = {yr: 0 for yr in range(year, year + years)}
                    for item in rows:
                        if not isinstance(item, dict):
                            continue
                        yr = int(item['year'])
                        if yr in annual:
                            annual[yr] += int(item['cited_by_count'])
                    if any(x < 0 for x in annual.values()):
                        annual = None
                    else:
                        source = 'counts_by_year'
            except (ValueError, TypeError, KeyError):
                annual = None
        if annual is None:
            if a.max_requests >= 0 and requests_this_run >= a.max_requests:
                log('Optional API request limit reached; safe to resume later')
                break
            annual = request_grouped_counts(pid, year, years)
            if annual is None:  # test request cap reached; preserve all existing checkpoints
                log('Reached --max-pages API request cap; existing checkpoints preserved')
                break
            source = 'filtered_group_by_year'

        stamp = time.time()
        with c:
            c.execute('DELETE FROM citation_year_counts WHERE paperid=?', (pid,))
            c.executemany('INSERT INTO citation_year_counts VALUES (?,?,?,?,?)',
                          [(pid, yr, cnt, source, stamp) for yr, cnt in sorted(annual.items())])
            c.execute('INSERT OR REPLACE INTO citation_counts VALUES (?,?,?,?,?)',
                      (pid, sum(annual.values()), years, source, stamp))
            c.execute("INSERT OR REPLACE INTO progress VALUES (?,NULL,'done',1,NULL)", (pid,))
        complete.add(pid)
        completed += 1
        if completed % 2000 == 0:
            log(f'Citation counts completed this run {completed:,}; '
                f'API calls {requests_this_run:,}; targets {n:,}')
    except Exception as exc:
        c.rollback()
        with c:
            c.execute("INSERT OR REPLACE INTO progress VALUES (?,NULL,'error',0,?)",
                      (pid, (str(exc).replace(key, '[redacted]') if key else str(exc))[:500]))
        failed += 1
        log(f"ERROR citation {pid}: {str(exc).replace(key, '[redacted]') if key else type(exc).__name__}")

state = c.execute('SELECT state,COUNT(*) FROM progress GROUP BY state').fetchall()
dump({'target_works': n, 'progress_by_state': state,
      'api_requests_this_run': requests_this_run,
      'newly_completed': completed, 'errors_this_run': failed,
      'counts_by_source': c.execute('SELECT source,COUNT(*) FROM citation_counts GROUP BY source').fetchall(),
      'citation_year_rows': c.execute('SELECT COUNT(*) FROM citation_year_counts').fetchone()[0],
      'citation_through_year': through,
      'counts_by_year_trusted_from': first_trusted_year},
     'manifests/citation_collection_status.json')
log(f'Citation windows status: {state}')
