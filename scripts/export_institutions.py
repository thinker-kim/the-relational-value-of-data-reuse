#!/usr/bin/env python3
"""Streaming, loss-aware institution export from deduplicated OpenAlex Work payloads.

Avoid DuckDB's nested JSON table-function parser. Original Works are read only.
Final file is promoted atomically only after successful full scan.
"""
import json
import os
from pathlib import Path
import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(os.environ.get('ADC_ROOT', str(Path(__file__).resolve().parents[1])))
SOURCE = ROOT / 'staging/openalex_unique_work_payloads.parquet'
OUT = ROOT / 'raw/openalex/parquet/institutions.parquet'
PARTIAL = OUT.with_name(OUT.name + '.partial')
SCHEMA = pa.schema([
    ('paperid', pa.string()),
    ('authorid', pa.string()),
    ('institution_id', pa.string()),
    ('institution_name', pa.string()),
    ('year', pa.int32()),
])


def short_id(value):
    if not isinstance(value, str) or not value:
        return None
    return value.rstrip('/').rsplit('/', 1)[-1]


def flush(writer, columns):
    if not columns['paperid']:
        return 0
    count = len(columns['paperid'])
    batch = pa.Table.from_pydict(columns, schema=SCHEMA)
    writer.write_table(batch)
    for key in columns:
        columns[key].clear()
    return count


def main():
    if not SOURCE.is_file():
        raise SystemExit(f'Missing deduplicated Works: {SOURCE}')
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if PARTIAL.exists():
        PARTIAL.unlink()
    columns = {field.name: [] for field in SCHEMA}
    scanned = 0
    written = 0
    missing_authorships = 0
    writer = None
    try:
        pf = pq.ParquetFile(SOURCE)
        writer = pq.ParquetWriter(PARTIAL, SCHEMA, compression='zstd')
        for batch in pf.iter_batches(batch_size=512, columns=['id', 'payload']):
            ids = batch.column(0).to_pylist()
            payloads = batch.column(1).to_pylist()
            for paperid, payload in zip(ids, payloads):
                scanned += 1
                if payload is None:
                    raise ValueError(f'NULL payload for {paperid}')
                try:
                    obj = json.loads(payload)
                except (ValueError, TypeError) as exc:
                    raise ValueError(f'Invalid Work JSON for paperid={paperid}: {exc}') from exc
                authorships = obj.get('authorships')
                if authorships is None:
                    missing_authorships += 1
                    continue
                if not isinstance(authorships, list):
                    raise ValueError(f'Non-array authorships at paperid={paperid}')
                year = obj.get('publication_year')
                try:
                    year = int(year) if year is not None else None
                except (ValueError, TypeError):
                    year = None
                for author_entry in authorships:
                    if not isinstance(author_entry, dict):
                        raise ValueError(f'Non-object authorship at paperid={paperid}')
                    author = author_entry.get('author') or {}
                    aid = short_id(author.get('id')) if isinstance(author, dict) else None
                    institutions = author_entry.get('institutions')
                    if institutions is None:
                        continue
                    if not isinstance(institutions, list):
                        raise ValueError(f'Non-array institutions at paperid={paperid}')
                    for inst in institutions:
                        if not isinstance(inst, dict):
                            raise ValueError(f'Non-object institution at paperid={paperid}')
                        iid = short_id(inst.get('id'))
                        if iid is None or aid is None:
                            continue  # Mirrors original SQL null-ID predicate.
                        columns['paperid'].append(paperid)
                        columns['authorid'].append(aid)
                        columns['institution_id'].append(iid)
                        columns['institution_name'].append(inst.get('display_name'))
                        columns['year'].append(year)
                        if len(columns['paperid']) >= 50_000:
                            written += flush(writer, columns)
                if scanned % 100_000 == 0:
                    print(f'institutions streaming: works={scanned:,}, rows={written + len(columns["paperid"]):,}', flush=True)
        written += flush(writer, columns)
        writer.close()
        writer = None
        # Reading footer validates completed Parquet file before publishing.
        test = pq.ParquetFile(PARTIAL)
        assert test.metadata.num_rows == written, 'Row count mismatch'
        os.replace(PARTIAL, OUT)
        print(f'INSTITUTIONS COMPLETE: works={scanned:,}; rows={written:,}; '
              f'works_with_null_authorships={missing_authorships:,}', flush=True)
    finally:
        if writer is not None:
            writer.close()
        # Keep incomplete .partial for diagnostics; never replace good output on failure.


if __name__ == '__main__':
    main()
