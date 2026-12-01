#!/usr/bin/env python3
"""Build paper/author, pre-coauthor network, topic/ABC source, citation windows and ADC evidence.
Large SQL uses DuckDB spill. Data not observed is NULL, never fill with zero.
"""
import argparse,json
from common import P,duck,q,dump,log
ap=argparse.ArgumentParser();ap.add_argument('--threads',type=int,default=16);ap.add_argument('--mem',type=int,default=96);args=ap.parse_args()
d=duck(args.threads,args.mem)
def par(x):return 'read_parquet('+q(P(x))+')'
def cp(sql,name):
 dest=P(name);dest.parent.mkdir(parents=True,exist_ok=True)
 log('BUILD '+name);d.execute(f'COPY ({sql}) TO {q(dest)} (FORMAT PARQUET,COMPRESSION ZSTD)')
for x in ['raw/openalex/parquet/works.parquet','raw/openalex/parquet/authorships.parquet','staging/focal_authors.parquet','staging/bib_ref_study.parquet','staging/focal_bibliography_matches.parquet']:
 assert P(x).exists(),x
# Work metadata, all-involved authors, entire observed bibliography.
d.execute(f'CREATE VIEW w AS SELECT * FROM {par("raw/openalex/parquet/works.parquet")}')
d.execute(f'CREATE VIEW a AS SELECT DISTINCT paperid,authorid,year FROM {par("raw/openalex/parquet/authorships.parquet")} WHERE authorid IS NOT NULL')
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
