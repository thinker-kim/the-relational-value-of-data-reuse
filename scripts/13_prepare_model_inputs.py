#!/usr/bin/env python3
"""Build v4.5-compatible inputs from rebuilt corpus; no legacy derived data used."""
import argparse
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from common import P,duck,q,log,dump
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument('--shared-data', type=Path, help='Read PI flags from the released CSV')
args = ap.parse_args()
r=P('staging/v45_inputs');r.mkdir(parents=True,exist_ok=True)
c=duck(12,96)
def src(x):return f'read_parquet({q(P(x))})'
def cp(sql,n):
 path=r/n;log('ADAPT '+n);c.execute(f'COPY ({sql}) TO {q(path)} (FORMAT PARQUET,COMPRESSION ZSTD)')
cp(f"SELECT DISTINCT authorid,paperid,year FROM {src('derived/author_papers.parquet')}",'04_author_paper_year.parquet')
cp(f"SELECT paperid,year,normalized_citations AS ncs_c5_primary,observed_years,cited_upto5 FROM {src('derived/citations/normalized_observed_upto5.parquet')}",'05_paper_normalized_c5.parquet')
cp(f"SELECT paperid,year,CASE WHEN observed_years=5 THEN normalized_citations ELSE NULL END AS ncs_c5_primary,observed_years,cited_upto5 FROM {src('derived/citations/normalized_observed_upto5.parquet')}",'05_paper_normalized_strict5.parquet')
cp(f"SELECT DISTINCT authorid,ref_id,study_id AS dataset_id,pub_year AS year FROM {src('derived/adc/author_ref_study.parquet')} WHERE authorid IS NOT NULL AND pub_year IS NOT NULL",'01_dataset_long.parquet')
cp(f"SELECT author_low,author_high,first_coauthor_year FROM {src('derived/coauthorship/first_year.parquet')}",'07_coauthor_first_year.parquet')
cp(f"SELECT * FROM {src('derived/adc/positive_dyads.parquet')}",'12_final_adc_analysis_extended.parquet')
# CSV for legacy topic source; pivot all top3 records, dedupe by paper.
top=f'''SELECT paperid,
 MAX(topic_id) FILTER(WHERE topic_rank=1) topic1_id,
 MAX(topic_score) FILTER(WHERE topic_rank=1) topic1_score,
 MAX(topic_id) FILTER(WHERE topic_rank=2) topic2_id,
 MAX(topic_score) FILTER(WHERE topic_rank=2) topic2_score,
 MAX(topic_id) FILTER(WHERE topic_rank=3) topic3_id,
 MAX(topic_score) FILTER(WHERE topic_rank=3) topic3_score
 FROM {src('raw/openalex/parquet/topics.parquet')} GROUP BY 1'''
c.execute(f'COPY ({top}) TO {q(r/"paper_topics.csv")} (HEADER,DELIMITER \',\')')
# Not a legacy file: all-time institution controls are derived from new API works.
# Group institution IDs by author; preserve NA for authors who have zero observed institutions.
inst=f'''SELECT authorid AS matched_authorid_row,STRING_AGG(DISTINCT institution_id,';' ORDER BY institution_id) institutionids_joined
 FROM {src('raw/openalex/parquet/institutions.parquet')} GROUP BY 1'''
c.execute(f'COPY ({inst}) TO {q(r/"author_institutions.csv")} (HEADER,DELIMITER \',\')')
target = r/'08_pi_author_study_release.parquet'
if args.shared_data:
    with TemporaryDirectory(dir=r) as temp:
        lookup = Path(temp)/target.name
        subprocess.run([sys.executable, str(Path(__file__).with_name('build_focal_pi_model_input.py')),
                        str(args.shared_data), str(lookup)], check=True)
        lookup.replace(target)
else:
    pi = P('inputs/pi/08_pi_author_study_release.parquet')
    if target.is_symlink() and target.resolve()!=pi.resolve(): target.unlink()
    if not target.exists(): target.symlink_to(pi)
dump({'adapted':True,'citation_normalization':'observed 1-5yr, cohort normalization; differs from full-c5 original','institution':'new API all-time publications'},'manifests/v45_adapter.json')
