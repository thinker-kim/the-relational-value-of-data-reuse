#!/usr/bin/env python3
"""Build paper/author, pre-coauthor network, topic/ABC source, citation windows and ADC evidence.
Large SQL uses DuckDB spill. Data not observed is NULL, never fill with zero.
"""
import argparse
from pathlib import Path
from common import P,duck,q,dump,log
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument('--threads', type=int, default=16)
ap.add_argument('--mem', type=int, default=96)
ap.add_argument('--shared-data', type=Path, help='Released focal_research_data.csv')
ap.add_argument('--bibliography', type=Path, help='ICPSR bibliography workbook, used for publication years')
args = ap.parse_args()
if bool(args.shared_data) != bool(args.bibliography):
    ap.error('--shared-data and --bibliography must be supplied together')

d=duck(args.threads,args.mem)
def par(x):return 'read_parquet('+q(P(x))+')'
def cp(sql,name):
 dest=P(name);dest.parent.mkdir(parents=True,exist_ok=True)
 log('BUILD '+name);d.execute(f'COPY ({sql}) TO {q(dest)} (FORMAT PARQUET,COMPRESSION ZSTD)')
required = [P('raw/openalex/parquet/works.parquet'), P('raw/openalex/parquet/authorships.parquet')]
if args.shared_data:
    required.extend([args.shared_data, args.bibliography])
else:
    required.extend([P('staging/focal_authors.parquet'), P('staging/bib_ref_study.parquet'),
                     P('staging/focal_bibliography_matches.parquet')])
for path in required:
    if not path.is_file():
        ap.error(f'Missing input: {path}')


def shared_evidence():
    import pandas as pd

    bibliography = pd.read_excel(args.bibliography, sheet_name='Bib',
                                 usecols=['REF_ID', 'YEAR_PUB'], dtype='string')
    ref = bibliography['REF_ID'].str.strip().str.replace(r'\.0+$', '', regex=True)
    bibliography['ref_id'] = ref.str.lstrip('0').where(ref.str.fullmatch(r'[0-9]+', na=False))
    d.register('source_years', bibliography[['ref_id', 'YEAR_PUB']])
    d.execute(f"""
        CREATE TEMP TABLE shared_links AS
        SELECT record_type, openalex_author_id, icpsr_ref_id, openalex_work_id, icpsr_study_id
        FROM read_csv({q(args.shared_data)}, header=true, all_varchar=true, delim=',', quote='"', escape='"')
        WHERE record_type IN ('author', 'author_publication', 'publication_study');
        CREATE VIEW focal AS
        SELECT DISTINCT openalex_author_id AS authorid FROM shared_links
        WHERE record_type = 'author' AND openalex_author_id IS NOT NULL;
        CREATE VIEW publication_years AS
        SELECT ref_id, MIN(TRY_CAST(YEAR_PUB AS INTEGER)) AS pub_year
        FROM source_years WHERE TRY_CAST(YEAR_PUB AS INTEGER) BETWEEN 1800 AND 2100
        GROUP BY ref_id HAVING COUNT(DISTINCT TRY_CAST(YEAR_PUB AS INTEGER)) = 1;
    """)
    missing = d.execute("""
        SELECT COUNT(DISTINCT a.icpsr_ref_id)
        FROM shared_links a LEFT JOIN publication_years y ON a.icpsr_ref_id = y.ref_id
        WHERE a.record_type = 'author_publication' AND y.ref_id IS NULL
    """).fetchone()[0]
    if missing:
        ap.error(f'The bibliography lacks a unique valid publication year for {missing:,} shared REF_IDs.')
    return """
        SELECT DISTINCT a.openalex_author_id AS authorid, a.icpsr_ref_id AS ref_id,
            s.icpsr_study_id AS study_id, y.pub_year, a.openalex_work_id AS paperid,
            CASE WHEN a.openalex_work_id IS NOT NULL THEN 1::BIGINT END AS n_matches
        FROM shared_links a
        JOIN focal f ON a.openalex_author_id = f.authorid
        JOIN shared_links s ON a.icpsr_ref_id = s.icpsr_ref_id
        JOIN publication_years y ON a.icpsr_ref_id = y.ref_id
        WHERE a.record_type = 'author_publication' AND s.record_type = 'publication_study'
    """


# Work metadata, all-involved authors, entire observed bibliography.
d.execute(f'CREATE VIEW w AS SELECT * FROM {par("raw/openalex/parquet/works.parquet")}')
d.execute(f'CREATE VIEW a AS SELECT DISTINCT paperid,authorid,year FROM {par("raw/openalex/parquet/authorships.parquet")} WHERE authorid IS NOT NULL')
if args.shared_data:
    evidence_sql = shared_evidence()
else:
    d.execute(f'CREATE VIEW focal AS SELECT DISTINCT authorid FROM {par("staging/focal_authors.parquet")}')
cp('SELECT DISTINCT a.authorid,a.paperid,a.year FROM a JOIN focal USING(authorid) WHERE year IS NOT NULL','derived/author_papers.parquet')
# Complete focal ego network, including external C. First coauthored year, missing years excluded and quantified.
cp('''SELECT LEAST(x.authorid,y.authorid) author_low,GREATEST(x.authorid,y.authorid) author_high,MIN(x.year) first_coauthor_year
 FROM a x JOIN focal f ON x.authorid=f.authorid JOIN a y ON x.paperid=y.paperid AND x.authorid<>y.authorid
 WHERE x.year IS NOT NULL AND y.year IS NOT NULL
 GROUP BY 1,2''','derived/coauthorship/first_year.parquet')
# Only references available from API, never assume missing records imply zero.
if P('raw/openalex/parquet/references.parquet').exists():
 cp(f'''SELECT DISTINCT a.authorid,r.paperid,r.referenced_paperid,a.year FROM {par('derived/author_papers.parquet')} a
 JOIN {par('raw/openalex/parquet/references.parquet')} r USING(paperid)
 WHERE r.referenced_paperid IS NOT NULL''','derived/abc/author_references.parquet')
if P('raw/openalex/parquet/topics.parquet').exists():
 cp(f'''SELECT a.authorid,t.paperid,t.topic_id,t.topic_score,t.topic_rank,a.year FROM {par('derived/author_papers.parquet')} a JOIN {par('raw/openalex/parquet/topics.parquet')} t USING(paperid) WHERE t.topic_rank<=3 AND TRY_CAST(t.topic_score AS DOUBLE)>0''','derived/topics/author_top3.parquet')
if args.shared_data:
    cp(evidence_sql, 'derived/adc/author_ref_study.parquet')
else:
    # Map Bib REF_ID to OpenAlex W ID by canonical normalized DOI. Preserve unresolved mapping.
    match=par('staging/focal_bibliography_matches.parquet');ps=par('staging/bib_ref_study.parquet')
    cp(f'''WITH refs AS (SELECT DISTINCT ref_id,LOWER(REGEXP_REPLACE(TRIM(doi),'^https?://(dx\\.)?doi\\.org/','')) doi_key FROM {match} WHERE doi IS NOT NULL),
     works AS (SELECT DISTINCT paperid,LOWER(REGEXP_REPLACE(TRIM(doi),'^https?://(dx\\.)?doi\\.org/','')) doi_key FROM w WHERE doi IS NOT NULL)
     SELECT refs.ref_id,refs.doi_key,works.paperid FROM refs LEFT JOIN works USING(doi_key)''','staging/ref_to_work_candidate.parquet')
    # Avoid arbitrary mapping of ambiguous DOI to multiple works.
    cp(f'''WITH k AS (SELECT ref_id,COUNT(DISTINCT paperid) n_matches,MIN(paperid) paperid FROM {par('staging/ref_to_work_candidate.parquet')} GROUP BY 1)
     SELECT ref_id,CASE WHEN n_matches=1 THEN paperid ELSE NULL END paperid,n_matches FROM k''','staging/ref_to_work.parquet')
    # Credible ADC source needs the mapped OpenAlex Work ID so same-paper coauthor exclusion can be checked.
    cp(f'''SELECT DISTINCT m.authorid,m.ref_id,s.study_id,TRY_CAST(m.pub_year AS INTEGER) pub_year,
     mapping.paperid,mapping.n_matches FROM {match} m
     JOIN {ps} s ON m.ref_id=s.ref_id
     LEFT JOIN {par('staging/ref_to_work.parquet')} mapping ON m.ref_id=mapping.ref_id
     WHERE TRY_CAST(m.pub_year AS INTEGER) BETWEEN 1800 AND 2100''','derived/adc/author_ref_study.parquet')
# Work-level normalized observed 1..5 year citation counts. Only completed target queries.
if P('raw/openalex/incoming.sqlite').exists():
 # DuckDB SQLite extension may not exist on offline compute; export with Python separately.
 log('Incoming citation edges kept in SQLite; execute 09_normalize_citation_performance.py to normalize and assess completeness')
# Summary QC with missing mapping, missing publication year and network coverage.
audit={}
for k,sql in {
 'focal_authors':'SELECT COUNT(*) FROM focal',
 'unique_works':'SELECT COUNT(*) FROM w',
 'all_authorship_links':'SELECT COUNT(*) FROM a',
 'focal_authorships':'SELECT COUNT(*) FROM '+par('derived/author_papers.parquet'),
 'coauthor_edges':'SELECT COUNT(*) FROM '+par('derived/coauthorship/first_year.parquet'),
 'adc_citation_evidence':'SELECT COUNT(*) FROM '+par('derived/adc/author_ref_study.parquet'),
 'adc_evidence_missing_work_id':'SELECT COUNT(*) FROM '+par('derived/adc/author_ref_study.parquet')+' WHERE paperid IS NULL',
 }.items():audit[k]=d.execute(sql).fetchone()[0]
dump(audit,'manifests/build_qc.json');log(audit)
