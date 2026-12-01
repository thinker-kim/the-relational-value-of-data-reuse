#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse, gc, json, math, os, shutil, time
from pathlib import Path
import duckdb
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from scipy import sparse, stats
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter


BASE=Path(os.environ.get('ADC_ROOT', str(Path(__file__).resolve().parents[1])))
ADC_OUT=BASE/'adc_analysis_outputs'
FINAL=ADC_OUT/'12_final_adc_analysis_extended.parquet'
AP=ADC_OUT/'04_author_paper_year.parquet'
PN=ADC_OUT/'05_paper_normalized_c5.parquet'
DL=ADC_OUT/'01_dataset_long.parquet'
COAUTH=ADC_OUT/'07_coauthor_first_year.parquet'
TOPIC_CSV=BASE/'adc_authors_all_sciscinet_papers_topics_withkey_2026-09-16'/'adc_authors_all_sciscinet_papers_with_topics.csv'
PI_FILE=ADC_OUT/'08_pi_author_study_release.parquet'
INSTITUTION_FILE=BASE/'citing_icpsr_dataset_author_level_with_metrics_1230.csv'
DEFAULT_OUT=BASE/'adc_zero_inclusive_2026-09-27_v4_5_finaldesign'
SEED=20260920
ZERO_MATCH_ATTEMPTS=6
CAREER_MAX=80
C5_COMPLETE_THROUGH_YEAR=2020

MODEL_FITS={}  # fitted betas + dyadic-robust covariance for one-pass marginal predictions

CONTROLS=[
 'log1p_min_baseline_recent_publication_count','log1p_gap_baseline_recent_publication_count',
 'log1p_mean_baseline_mncs_primary','log1p_gap_baseline_mncs_primary',
 'log1p_min_prior_data_citing_paper_count','log1p_gap_prior_data_citing_paper_count',
 'log1p_min_pre_coauthor_degree','log1p_gap_pre_coauthor_degree',
 'log1p_min_pre_coupled_dyad_degree','log1p_gap_pre_coupled_dyad_degree',
 'min_career_age_at_index','gap_career_age_at_index','pre5_topic_cosine',
 'ever_pi_count','ever_institution_overlap']

def log(s): print(time.strftime('%F %T'),s,flush=True)
def esc(p): return Path(p).as_posix().replace("'","''")
def scratch_dir(x=None):
    if x: p=Path(x)
    elif os.environ.get('ADC_SCRATCH'): p=Path(os.environ['ADC_SCRATCH'])
    elif os.environ.get('SLURM_TMPDIR'): p=Path(os.environ['SLURM_TMPDIR'])/'adc_zero'
    elif os.environ.get('TMPDIR'): p=Path(os.environ['TMPDIR'])/'adc_zero'
    else: p=Path('/tmp')/os.environ.get('USER','user')/f'adc_zero_{os.getpid()}'
    p.mkdir(parents=True,exist_ok=True); return p

def connect(db,tmp,threads,mem):
    c=duckdb.connect(str(db)); c.execute(f"SET threads={threads}")
    c.execute(f"SET memory_limit='{mem}GB'"); c.execute(f"SET temp_directory='{esc(tmp)}'")
    # Allow large external spill files on node-local NVMe rather than failing when a
    # hash/group-by operator cannot stay fully in the buffer manager.
    try: c.execute("SET max_temp_directory_size='1500GB'")
    except Exception: pass
    c.execute('SET preserve_insertion_order=false'); return c

def cols(c,p,csv=False):
    src=f"read_csv_auto('{esc(p)}',header=true,all_varchar=true)" if csv else f"read_parquet('{esc(p)}')"
    return [r[0] for r in c.execute(f'DESCRIBE SELECT * FROM {src}').fetchall()]
def choose(avail,cands,label):
    lo={x.lower():x for x in avail}
    for x in cands:
        if x.lower() in lo:return lo[x.lower()]
    raise KeyError(f'{label}: none of {cands}')

def validate_inputs():
    m=[p for p in [FINAL,AP,PN,DL,COAUTH,TOPIC_CSV,PI_FILE,INSTITUTION_FILE] if not p.exists()]
    if m: raise FileNotFoundError('Missing inputs:\n'+'\n'.join(map(str,m)))

def manifest(out,scratch,args):
    d=dict(run_date='2026-09-27',baseline_missing_policy='Both author baseline citation means required; observed zero retained; missing values excluded from every model',parent_version='v4.5 final-design rerun v2: T+2 non-coauthorship eligibility applied in zero matching and all H1-H4 models; institutional missingness preserved',design='zero-inclusive ADC design with T+2 non-coauthorship eligibility throughout, same-sample H3 statistical indirect-association estimation (a*b), and joint dyadic actor-overlap robust delta-method inference',
      exposure='log1p(ADC), eligible independent dataset-use counts cumulative through T+2',baseline_recent='T-5:T-1',
      baseline_citation='T-9:T-5',outcome='T+3:T+7',
      zero_match='retain one endpoint; replace the other within year/career/productivity/data-use stratum; require no observed ADC and no direct coauthorship through T+2',
      topic='OpenAlex top3 score-normalized cosine T-5:T-1',
      fixed_effects=['index_year'],
      ever_pi_control='ever_pi_count: number of dyad members (0,1,2) present in the previously generated matched-person PI intermediate 08_pi_author_study_release.parquet; treated as ever-PI status in this analysis',
      institution_control='ever_institution_overlap: 1 if both authors have observed institution records and ever share >=1 institution id; 0 if both are observed with no overlap; NULL if either author lacks institution data; no year restriction',
      temporal_limitation='PI is recovered from the legacy matched-person PI intermediate and used as an all-time ever-PI control; institution overlap is also all-time because usable dyad-aligned timing is unavailable; all H1-H4 analyses require no direct coauthorship through T+2',
      inference='unordered dyadic actor-overlap robust sandwich',scratch=str(scratch),
      large_intermediates='scratch only',zero_match_attempts=ZERO_MATCH_ATTEMPTS,seed=SEED)
    (out/'00_manifest.json').write_text(json.dumps(d,indent=2))

def source_views(c):
    pncols=cols(c,PN); dlcols=cols(c,DL)
    ncs=choose(pncols,['ncs_c5_primary','mncs_c5_primary','ncs_c5_top3'],'normalized c5')
    ref=choose(dlcols,['ref_id','REF_ID','paperid','paper_id'],'ref id')
    ds=choose(dlcols,['dataset_id','study_no','STUD_NUMS'],'dataset id')
    yr=choose(dlcols,['year','YEAR_PUB','pub_year'],'dataset year')
    c.execute(f"""
    CREATE OR REPLACE VIEW ap AS SELECT DISTINCT CAST(authorid AS VARCHAR) authorid,CAST(paperid AS VARCHAR) paperid,CAST(\"year\" AS INTEGER) pub_year FROM read_parquet('{esc(AP)}');
    CREATE OR REPLACE VIEW pn AS SELECT CAST(paperid AS VARCHAR) paperid,CAST(\"year\" AS INTEGER) pub_year,TRY_CAST(\"{ncs}\" AS DOUBLE) ncs FROM read_parquet('{esc(PN)}');
    CREATE OR REPLACE VIEW dl AS SELECT DISTINCT CAST(authorid AS VARCHAR) authorid,CAST(\"{ref}\" AS VARCHAR) ref_id,CAST(\"{ds}\" AS VARCHAR) dataset_id,CAST(\"{yr}\" AS INTEGER) pub_year FROM read_parquet('{esc(DL)}');
    CREATE OR REPLACE VIEW icpsr_citing_authors AS SELECT DISTINCT authorid FROM dl WHERE authorid IS NOT NULL AND TRIM(authorid)<>'';
    CREATE OR REPLACE VIEW pos_raw AS SELECT CAST(author1_id AS VARCHAR) author1_id,CAST(author2_id AS VARCHAR) author2_id,CAST(first_data_coupling_year AS INTEGER) index_year,TRY_CAST(adc_min_cumulative_t2 AS DOUBLE) adc,LN(1+TRY_CAST(adc_min_cumulative_t2 AS DOUBLE)) log1p_adc FROM read_parquet('{esc(FINAL)}') WHERE first_data_coupling_year IS NOT NULL AND TRY_CAST(adc_min_cumulative_t2 AS DOUBLE)>0;
    CREATE OR REPLACE VIEW pos AS SELECT p.* FROM pos_raw p JOIN icpsr_citing_authors u1 ON p.author1_id=u1.authorid JOIN icpsr_citing_authors u2 ON p.author2_id=u2.authorid;
    CREATE OR REPLACE VIEW coauth AS SELECT CAST(author_low AS VARCHAR) author_low,CAST(author_high AS VARCHAR) author_high,CAST(first_coauthor_year AS INTEGER) first_coauthor_year FROM read_parquet('{esc(COAUTH)}');
    """)

def schema_report(c,out):
    rows=[]
    for role,p,is_csv in [('final',FINAL,0),('author_paper',AP,0),('paper_norm',PN,0),('dataset_long',DL,0),('coauth',COAUTH,0),('topics',TOPIC_CSV,1),('pi_source',PI_FILE,0),('institution_source',INSTITUTION_FILE,1)]:
        for x in cols(c,p,bool(is_csv)): rows.append((role,str(p),x))
    pd.DataFrame(rows,columns=['role','path','column']).to_csv(out/'01_input_schema.csv',index=False)

def build_author_index(c,scratch):
    out=scratch/'author_index.parquet'; log('build author-index covariates')
    c.execute(f"""COPY (
    WITH years AS (SELECT DISTINCT index_year FROM pos),
    span AS (SELECT ap.authorid,MIN(ap.pub_year) first_pub_year,MAX(ap.pub_year) last_pub_year FROM ap JOIN icpsr_citing_authors u ON ap.authorid=u.authorid GROUP BY 1),
    active AS (SELECT s.authorid,y.index_year,s.first_pub_year,s.last_pub_year,y.index_year-s.first_pub_year career_age FROM span s CROSS JOIN years y WHERE y.index_year BETWEEN s.first_pub_year+1 AND s.last_pub_year+5),
    pub AS (
      SELECT a.authorid,a.index_year,
       COUNT(DISTINCT ap.paperid) FILTER(WHERE ap.pub_year BETWEEN a.index_year-5 AND a.index_year-1) prior_pub_count,
       AVG(pn.ncs) FILTER(WHERE ap.pub_year BETWEEN a.index_year-9 AND a.index_year-5) prior_mncs,
       COUNT(DISTINCT ap.paperid) FILTER(WHERE ap.pub_year BETWEEN a.index_year+3 AND a.index_year+7 AND pn.ncs IS NOT NULL) post_c5_paper_count,
       AVG(pn.ncs) FILTER(WHERE ap.pub_year BETWEEN a.index_year+3 AND a.index_year+7) post_mncs
      FROM active a LEFT JOIN ap ON a.authorid=ap.authorid AND ap.pub_year BETWEEN a.index_year-9 AND a.index_year+7 LEFT JOIN pn ON ap.paperid=pn.paperid AND ap.pub_year=pn.pub_year GROUP BY 1,2),
    dat AS (SELECT a.authorid,a.index_year,COUNT(DISTINCT dl.ref_id) FILTER(WHERE dl.pub_year BETWEEN a.index_year-5 AND a.index_year-1) prior_data_paper_count FROM active a LEFT JOIN dl ON a.authorid=dl.authorid AND dl.pub_year BETWEEN a.index_year-5 AND a.index_year-1 GROUP BY 1,2),
    cod AS (SELECT author_low AS ego, author_high AS coauthor_id, first_coauthor_year AS edge_year FROM coauth UNION ALL SELECT author_high AS ego, author_low AS coauthor_id, first_coauthor_year AS edge_year FROM coauth),
    addir AS (SELECT author1_id AS ego, author2_id AS coauthor_id, index_year AS edge_year FROM pos UNION ALL SELECT author2_id AS ego, author1_id AS coauthor_id, index_year AS edge_year FROM pos),
    cd AS (SELECT a.authorid,a.index_year,COUNT(DISTINCT e.coauthor_id) AS pre_coauthor_degree FROM active a LEFT JOIN cod e ON e.ego=a.authorid AND e.edge_year<a.index_year GROUP BY 1,2),
    ad AS (SELECT a.authorid,a.index_year,COUNT(DISTINCT e.coauthor_id) AS pre_coupled_dyad_degree FROM active a LEFT JOIN addir e ON e.ego=a.authorid AND e.edge_year<a.index_year GROUP BY 1,2)
    SELECT a.authorid,a.index_year,a.first_pub_year,a.last_pub_year,a.career_age,
      COALESCE(p.prior_pub_count,0) prior_pub_count,p.prior_mncs,COALESCE(d.prior_data_paper_count,0) prior_data_paper_count,
      COALESCE(cd.pre_coauthor_degree,0) pre_coauthor_degree,COALESCE(ad.pre_coupled_dyad_degree,0) pre_coupled_dyad_degree,
      COALESCE(p.post_c5_paper_count,0) post_c5_paper_count,p.post_mncs,
      CAST(FLOOR(GREATEST(a.career_age,0)/5.0) AS INTEGER) career_bin,
      CAST(LEAST(FLOOR(COALESCE(p.prior_pub_count,0)/5.0),20) AS INTEGER) pub_bin,
      CAST(LEAST(FLOOR(COALESCE(d.prior_data_paper_count,0)/2.0),20) AS INTEGER) data_bin
    FROM active a LEFT JOIN pub p USING(authorid,index_year) LEFT JOIN dat d USING(authorid,index_year) LEFT JOIN cd USING(authorid,index_year) LEFT JOIN ad USING(authorid,index_year)
    ) TO '{esc(out)}' (FORMAT PARQUET,COMPRESSION ZSTD)""")
    return out

def positive_counts(c,out):
    q=c.execute('SELECT index_year,COUNT(*) n_positive FROM pos GROUP BY 1 ORDER BY 1').fetchdf()
    q.to_csv(out/'02_positive_counts_by_year.csv',index=False)

def prepare_matching_lookups(c):
    """Materialize compact canonical-pair lookup tables once for fast equality joins.

    Canonicalization is applied consistently on VARCHAR ids, so it does not depend on
    numeric/lexical ordering used in any source file.
    """
    log('prepare optimized matching lookups')
    c.execute("""
    CREATE OR REPLACE TABLE pos_pair_lookup AS
    SELECT LEAST(author1_id,author2_id) pair_lo,
           GREATEST(author1_id,author2_id) pair_hi,
           MIN(index_year) first_adc_year
    FROM pos
    GROUP BY 1,2;

    CREATE OR REPLACE TABLE coauth_pair_lookup AS
    SELECT LEAST(author_low,author_high) pair_lo,
           GREATEST(author_low,author_high) pair_hi,
           MIN(first_coauthor_year) first_coauthor_year
    FROM coauth
    GROUP BY 1,2;

    CREATE OR REPLACE TABLE pos_work AS
    SELECT * FROM pos ORDER BY index_year;
    """)


def seed_resume_zeros(resume_dir,zdir):
    if not resume_dir:
        return 0
    resume=Path(resume_dir)
    if not resume.exists():
        raise FileNotFoundError(f'resume-zero-dir not found: {resume}')
    n=0
    for p in sorted(resume.glob('zero_*.parquet')):
        try:
            pq.ParquetFile(p).metadata
        except Exception as e:
            log(f'skip invalid resume parquet {p.name}: {e}')
            continue
        dest=zdir/p.name
        if not dest.exists():
            shutil.copy2(p,dest)
        n+=1
    log(f'seeded {n} completed zero-year files from {resume}')
    return n

def build_zero_controls(c,ay,scratch,out,resume_dir=None,checkpoint_dir=None):
    zdir=scratch/'zero_by_year'; zdir.mkdir(exist_ok=True)
    c.execute(f"CREATE OR REPLACE VIEW ay AS SELECT * FROM read_parquet('{esc(ay)}')")
    seed_resume_zeros(resume_dir,zdir)
    ck=None
    if checkpoint_dir:
        ck=Path(checkpoint_dir); ck.mkdir(parents=True,exist_ok=True)
    years=[int(r[0]) for r in c.execute('SELECT DISTINCT index_year FROM pos_work ORDER BY 1').fetchall()]
    qc=[]
    for j,y in enumerate(years,1):
        target=zdir/f'zero_{y}.parquet'
        npos=c.execute(f'SELECT COUNT(*) FROM pos_work WHERE index_year={y}').fetchone()[0]
        if target.exists():
            try:
                nz=c.execute(f"SELECT COUNT(*) FROM read_parquet('{esc(target)}')").fetchone()[0]
                log(f'zero matching {y} ({j}/{len(years)}) RESUME n={nz}')
                qc.append((y,npos,nz,nz/npos if npos else np.nan,'resumed'))
                continue
            except Exception as e:
                log(f'invalid existing {target.name}; recomputing: {e}')
                target.unlink(missing_ok=True)
        log(f'zero matching {y} ({j}/{len(years)})')
        c.execute(f"""COPY (
        WITH pool0 AS (SELECT * FROM ay WHERE index_year={y} AND career_age BETWEEN 0 AND {CAREER_MAX}),
        pool AS (
          SELECT *,ROW_NUMBER() OVER(PARTITION BY career_bin,pub_bin,data_bin ORDER BY HASH(authorid,{SEED})) rn,
                 COUNT(*) OVER(PARTITION BY career_bin,pub_bin,data_bin) nstratum
          FROM pool0),
        tr AS (
          SELECT ROW_NUMBER() OVER(ORDER BY HASH(p.author1_id,p.author2_id,{y},{SEED})) treated_id,
                 p.author1_id,p.author2_id,p.index_year,
                 a1.career_bin c1,a1.pub_bin p1,a1.data_bin d1,a2.career_bin c2,a2.pub_bin p2,a2.data_bin d2,
                 CASE WHEN MOD(HASH(p.author1_id,p.author2_id,{SEED}),2)=0 THEN 1 ELSE 2 END anchor_side
          FROM pos_work p JOIN ay a1 ON p.author1_id=a1.authorid AND p.index_year=a1.index_year
                     JOIN ay a2 ON p.author2_id=a2.authorid AND p.index_year=a2.index_year
          WHERE p.index_year={y} AND a1.career_age BETWEEN 0 AND {CAREER_MAX} AND a2.career_age BETWEEN 0 AND {CAREER_MAX}),
        attempts AS (
          SELECT tr.*,x.attempt,
                 CASE WHEN anchor_side=1 THEN author1_id ELSE author2_id END anchor_id,
                 CASE WHEN anchor_side=1 THEN c2 ELSE c1 END mc,
                 CASE WHEN anchor_side=1 THEN p2 ELSE p1 END mp,
                 CASE WHEN anchor_side=1 THEN d2 ELSE d1 END md
          FROM tr CROSS JOIN range(0,{ZERO_MATCH_ATTEMPTS}) x(attempt)),
        sc AS (SELECT DISTINCT career_bin,pub_bin,data_bin,nstratum FROM pool),
        wn AS (SELECT a.*,s.nstratum FROM attempts a JOIN sc s ON s.career_bin=a.mc AND s.pub_bin=a.mp AND s.data_bin=a.md),
        donors AS (
          SELECT w.*,p.authorid donor_id FROM wn w JOIN pool p
            ON p.career_bin=w.mc AND p.pub_bin=w.mp AND p.data_bin=w.md
           AND p.rn=1+MOD(HASH(w.author1_id,w.author2_id,w.attempt,{SEED}+11),w.nstratum)
          WHERE p.authorid<>w.author1_id AND p.authorid<>w.author2_id),
        cand AS (
          SELECT treated_id,index_year,attempt,anchor_id author1_id,donor_id author2_id,
                 LEAST(anchor_id,donor_id) pair_lo,GREATEST(anchor_id,donor_id) pair_hi
          FROM donors WHERE anchor_id<>donor_id),
        noadc AS (
          SELECT x.* FROM cand x LEFT JOIN pos_pair_lookup e
            ON e.pair_lo=x.pair_lo AND e.pair_hi=x.pair_hi AND e.first_adc_year<=x.index_year+2
          WHERE e.pair_lo IS NULL),
        ch AS (
          SELECT x.*,co.first_coauthor_year FROM noadc x LEFT JOIN coauth_pair_lookup co
            ON co.pair_lo=x.pair_lo AND co.pair_hi=x.pair_hi
          WHERE co.first_coauthor_year IS NULL OR co.first_coauthor_year>x.index_year+2),
        ranked AS (SELECT *,ROW_NUMBER() OVER(PARTITION BY treated_id ORDER BY attempt,HASH(author1_id,author2_id,{SEED}+31)) zr FROM ch)
        SELECT treated_id,author1_id,author2_id,index_year,first_coauthor_year,0.0::DOUBLE adc,0.0::DOUBLE log1p_adc,0::INTEGER coupling_any,1::INTEGER is_sampled_zero
        FROM ranked WHERE zr=1
        ) TO '{esc(target)}' (FORMAT PARQUET,COMPRESSION ZSTD)""")
        nz=c.execute(f"SELECT COUNT(*) FROM read_parquet('{esc(target)}')").fetchone()[0]
        qc.append((y,npos,nz,nz/npos if npos else np.nan,'computed'))
        if ck is not None:
            free=shutil.disk_usage(ck).free
            sz=target.stat().st_size
            if free > sz*2 + 256*1024*1024:
                shutil.copy2(target,ck/target.name)
                log(f'checkpointed {target.name} ({sz/1024**2:.1f} MiB)')
            else:
                log(f'WARNING checkpoint skipped for {target.name}: insufficient free space')
    pd.DataFrame(qc,columns=['index_year','n_positive','n_zero_matched','zero_match_rate','source']).to_csv(out/'03_zero_match_qc_by_year.csv',index=False)

    # Final-design guard: every sampled ADC=0 dyad must remain a non-coauthor
    # through T+2. This also catches resumed/checkpointed zero files that were
    # created under an older temporal eligibility rule.
    zsrc=f"read_parquet('{esc(zdir/'zero_*.parquet')}')"
    n_bad=c.execute(f"""SELECT COUNT(*) FROM {zsrc}
        WHERE first_coauthor_year IS NOT NULL
          AND first_coauthor_year <= index_year + 2""").fetchone()[0]
    if n_bad:
        raise RuntimeError(
            f'Zero-match temporal eligibility violation: {n_bad} dyads coauthored by T+2'
        )

    return zdir

def build_keys(c,zdir,scratch):
    out=scratch/'combined_keys.parquet'; log('combine positive + zero')
    c.execute(f"""COPY (
      SELECT author1_id,author2_id,index_year,adc,log1p_adc,1::INTEGER coupling_any,0::INTEGER is_sampled_zero,NULL::INTEGER first_coauthor_year FROM pos
      UNION ALL
      SELECT author1_id,author2_id,index_year,adc,log1p_adc,coupling_any,is_sampled_zero,first_coauthor_year FROM read_parquet('{esc(zdir/'zero_*.parquet')}')
    ) TO '{esc(out)}' (FORMAT PARQUET,COMPRESSION ZSTD)""")
    return out

def attach_covariates(c,keys,ay,scratch):
    """Attach dyad covariates/outcomes one index year at a time.

    v4.1 attempted one all-years COPY and used an OR predicate against the full
    coauthorship table. On the zero-inclusive sample this can create a very large
    join state and exhaust DuckDB's buffer manager. v4.2 bounds the working set by
    year and uses the canonical coauth_pair_lookup equality join prepared earlier.
    """
    od=scratch/'combined_covariates_by_year'; od.mkdir(exist_ok=True)
    log('attach common covariates/outcomes by year (memory-bounded)')
    c.execute(f"CREATE OR REPLACE VIEW k AS SELECT * FROM read_parquet('{esc(keys)}')")
    c.execute(f"CREATE OR REPLACE VIEW ay2 AS SELECT * FROM read_parquet('{esc(ay)}')")
    years=[int(r[0]) for r in c.execute("SELECT DISTINCT index_year FROM k ORDER BY 1").fetchall()]
    for j,y in enumerate(years,1):
        out=od/f'part_{y}.parquet'
        log(f'attach covariates {y} ({j}/{len(years)})')
        c.execute(f"""COPY (
        WITH ky AS (
          SELECT * FROM k WHERE index_year={y}
        ), a1y AS (
          SELECT * FROM ay2 WHERE index_year={y}
        ), b AS (
          SELECT ky.*,co.first_coauthor_year first_coauth,
           a1.prior_pub_count p1_pub,a2.prior_pub_count p2_pub,a1.prior_mncs p1_mncs,a2.prior_mncs p2_mncs,
           a1.prior_data_paper_count p1_data,a2.prior_data_paper_count p2_data,
           a1.pre_coauthor_degree p1_coauthdeg,a2.pre_coauthor_degree p2_coauthdeg,
           a1.pre_coupled_dyad_degree p1_adcdeg,a2.pre_coupled_dyad_degree p2_adcdeg,
           a1.career_age p1_career,a2.career_age p2_career,a1.post_mncs p1_postmncs,a2.post_mncs p2_postmncs,
           a1.post_c5_paper_count p1_postn,a2.post_c5_paper_count p2_postn
          FROM ky
          JOIN a1y a1 ON ky.author1_id=a1.authorid
          JOIN a1y a2 ON ky.author2_id=a2.authorid
          LEFT JOIN coauth_pair_lookup co
            ON co.pair_lo=LEAST(ky.author1_id,ky.author2_id)
           AND co.pair_hi=GREATEST(ky.author1_id,ky.author2_id)
        ), x AS (
          SELECT *,
           CASE WHEN first_coauth IS NULL OR first_coauth>index_year+2 THEN 1 ELSE 0 END risk_h2,
           CASE WHEN first_coauth IS NULL OR first_coauth>index_year+2 THEN 1 ELSE 0 END risk_h1,
           CASE WHEN first_coauth BETWEEN index_year+3 AND index_year+7 THEN 1 ELSE 0 END newco_main,
           LEAST(p1_pub,p2_pub) min_baseline_recent_publication_count,ABS(p1_pub-p2_pub) gap_baseline_recent_publication_count,
           CASE WHEN p1_mncs IS NOT NULL AND p2_mncs IS NOT NULL THEN (p1_mncs+p2_mncs)/2.0 END mean_baseline_mncs_primary,
           CASE WHEN p1_mncs IS NOT NULL AND p2_mncs IS NOT NULL THEN ABS(p1_mncs-p2_mncs) END gap_baseline_mncs_primary,
           LEAST(p1_data,p2_data) min_prior_data_citing_paper_count,ABS(p1_data-p2_data) gap_prior_data_citing_paper_count,
           LEAST(p1_coauthdeg,p2_coauthdeg) min_pre_coauthor_degree,ABS(p1_coauthdeg-p2_coauthdeg) gap_pre_coauthor_degree,
           LEAST(p1_adcdeg,p2_adcdeg) min_pre_coupled_dyad_degree,ABS(p1_adcdeg-p2_adcdeg) gap_pre_coupled_dyad_degree,
           LEAST(p1_career,p2_career) min_career_age_at_index,ABS(p1_career-p2_career) gap_career_age_at_index,
           CASE WHEN p1_postmncs IS NOT NULL AND p2_postmncs IS NOT NULL THEN (p1_postmncs+p2_postmncs)/2.0 END mean_post_mncs_primary,
           CASE WHEN p1_postmncs IS NOT NULL AND p2_postmncs IS NOT NULL THEN 1 ELSE 0 END citation_eligible
          FROM b)
        SELECT *,
          LN(1+GREATEST(min_baseline_recent_publication_count,0)) log1p_min_baseline_recent_publication_count,
          LN(1+GREATEST(gap_baseline_recent_publication_count,0)) log1p_gap_baseline_recent_publication_count,
          CASE WHEN mean_baseline_mncs_primary IS NOT NULL THEN LN(1+GREATEST(mean_baseline_mncs_primary,0)) END log1p_mean_baseline_mncs_primary,
          CASE WHEN gap_baseline_mncs_primary IS NOT NULL THEN LN(1+GREATEST(gap_baseline_mncs_primary,0)) END log1p_gap_baseline_mncs_primary,
          LN(1+GREATEST(min_prior_data_citing_paper_count,0)) log1p_min_prior_data_citing_paper_count,
          LN(1+GREATEST(gap_prior_data_citing_paper_count,0)) log1p_gap_prior_data_citing_paper_count,
          LN(1+GREATEST(min_pre_coauthor_degree,0)) log1p_min_pre_coauthor_degree,
          LN(1+GREATEST(gap_pre_coauthor_degree,0)) log1p_gap_pre_coauthor_degree,
          LN(1+GREATEST(min_pre_coupled_dyad_degree,0)) log1p_min_pre_coupled_dyad_degree,
          LN(1+GREATEST(gap_pre_coupled_dyad_degree,0)) log1p_gap_pre_coupled_dyad_degree,
          CASE WHEN mean_post_mncs_primary IS NOT NULL THEN LN(1+GREATEST(mean_post_mncs_primary,0)) END log1p_mean_post_mncs_primary
        FROM x
        ) TO '{esc(out)}' (FORMAT PARQUET,COMPRESSION ZSTD)""")
    return od

def add_mutual(c,covdir,scratch):
    od=scratch/'mutual_by_year'; od.mkdir(exist_ok=True)
    c.execute("""CREATE OR REPLACE VIEW cod AS
      SELECT author_low AS ego, author_high AS coauthor_id, first_coauthor_year AS edge_year FROM coauth
      UNION ALL
      SELECT author_high AS ego, author_low AS coauthor_id, first_coauthor_year AS edge_year FROM coauth""")
    years=sorted(int(p.stem.split('_')[-1]) for p in Path(covdir).glob('part_*.parquet'))
    for j,y in enumerate(years,1):
        log(f'mutual coauthors {y} ({j}/{len(years)})'); t=od/f'part_{y}.parquet'; src=Path(covdir)/f'part_{y}.parquet'
        c.execute(f"""COPY (
        WITH d AS (SELECT * FROM read_parquet('{esc(src)}')),
        m AS (SELECT d.author1_id,d.author2_id,d.index_year,COUNT(DISTINCT e1.coauthor_id) AS pre_mutual_coauthor_count
              FROM d JOIN cod e1 ON e1.ego=d.author1_id AND e1.edge_year<d.index_year
                     JOIN cod e2 ON e2.ego=d.author2_id AND e2.coauthor_id=e1.coauthor_id AND e2.edge_year<d.index_year
              GROUP BY 1,2,3)
        SELECT d.*,COALESCE(m.pre_mutual_coauthor_count,0) pre_mutual_coauthor_count,
               CASE WHEN COALESCE(m.pre_mutual_coauthor_count,0)>0 THEN 1 ELSE 0 END has_pre_mutual_coauthor,
               LN(1+COALESCE(m.pre_mutual_coauthor_count,0)) log1p_pre_mutual_coauthor_count
        FROM d LEFT JOIN m USING(author1_id,author2_id,index_year)
        ) TO '{esc(t)}' (FORMAT PARQUET,COMPRESSION ZSTD)""")
    return od

def build_topic_tables(c):
    log('build topic tables')
    c.execute(f"""
    CREATE OR REPLACE TABLE paper_topics AS
    SELECT CAST(paperid AS VARCHAR) paperid,
      ANY_VALUE(CAST(topic1_id AS VARCHAR)) topic1_id,ANY_VALUE(TRY_CAST(topic1_score AS DOUBLE)) topic1_score,
      ANY_VALUE(CAST(topic2_id AS VARCHAR)) topic2_id,ANY_VALUE(TRY_CAST(topic2_score AS DOUBLE)) topic2_score,
      ANY_VALUE(CAST(topic3_id AS VARCHAR)) topic3_id,ANY_VALUE(TRY_CAST(topic3_score AS DOUBLE)) topic3_score
    FROM read_csv_auto('{esc(TOPIC_CSV)}',header=true,all_varchar=true,parallel=true) GROUP BY 1;
    CREATE OR REPLACE TABLE author_year_topic AS
    WITH p AS (SELECT *,COALESCE(CASE WHEN topic1_score>0 THEN topic1_score ELSE 0 END,0)+COALESCE(CASE WHEN topic2_score>0 THEN topic2_score ELSE 0 END,0)+COALESCE(CASE WHEN topic3_score>0 THEN topic3_score ELSE 0 END,0) s FROM paper_topics),
    l AS (SELECT paperid,topic1_id topic_id,CASE WHEN s>0 AND topic1_score>0 THEN topic1_score/s END w FROM p UNION ALL SELECT paperid,topic2_id,CASE WHEN s>0 AND topic2_score>0 THEN topic2_score/s END FROM p UNION ALL SELECT paperid,topic3_id,CASE WHEN s>0 AND topic3_score>0 THEN topic3_score/s END FROM p)
    SELECT ap.authorid,ap.pub_year,l.topic_id,SUM(l.w)::DOUBLE weight FROM ap JOIN l USING(paperid) WHERE l.topic_id IS NOT NULL AND l.w IS NOT NULL AND l.w>0 GROUP BY 1,2,3;
    """)

def topic_profile(c,y):
    d=c.execute(f"SELECT authorid,topic_id,SUM(weight)::DOUBLE weight FROM author_year_topic WHERE pub_year BETWEEN {y-5} AND {y-1} GROUP BY 1,2 ORDER BY 1,2").fetchdf()
    if d.empty:return sparse.csr_matrix((0,0),dtype=np.float32),pd.Index([])
    au=pd.Index(d.authorid.astype(str).unique()); tp=pd.Index(d.topic_id.astype(str).unique())
    ai=au.get_indexer(d.authorid.astype(str)); ti=tp.get_indexer(d.topic_id.astype(str))
    m=sparse.coo_matrix((d.weight.to_numpy(np.float32),(ai,ti)),shape=(len(au),len(tp)),dtype=np.float32).tocsr()
    return m,au

def pair_cos(m,au,a1,a2):
    out=np.full(len(a1),np.nan,np.float32)
    if m.shape[0]==0:return out
    i1=au.get_indexer(pd.Series(a1,dtype='string').astype(str)); i2=au.get_indexer(pd.Series(a2,dtype='string').astype(str))
    pos=np.flatnonzero((i1>=0)&(i2>=0)); norm=np.sqrt(np.asarray(m.multiply(m).sum(axis=1)).ravel())
    for s in range(0,len(pos),250000):
        p=pos[s:s+250000]; x=i1[p]; y=i2[p]; den=norm[x]*norm[y]; g=den>0
        if np.any(g):
            dot=np.asarray(m[x[g]].multiply(m[y[g]]).sum(axis=1)).ravel(); out[p[g]]=(dot/den[g]).astype(np.float32)
    return out

def add_topic(c,mdir,scratch):
    build_topic_tables(c); od=scratch/'analysis_by_year'; od.mkdir(exist_ok=True)
    years=sorted(int(p.stem.split('_')[-1]) for p in mdir.glob('part_*.parquet'))
    for j,y in enumerate(years,1):
        log(f'topic {y} ({j}/{len(years)})'); src=mdir/f'part_{y}.parquet'; d=c.execute(f"SELECT * FROM read_parquet('{esc(src)}')").fetchdf()
        m,au=topic_profile(c,y); d['pre5_topic_cosine']=pair_cos(m,au,d.author1_id.to_numpy(),d.author2_id.to_numpy())
        pq.write_table(pa.Table.from_pandas(d,preserve_index=False),od/f'part_{y}.parquet',compression='zstd')
        del d,m,au; gc.collect()
    return od


def _truthy_pd(s):
    return s.astype("string").str.strip().str.lower().isin(["true","1","yes","y","t"])

def prepare_ever_status_lookups(c,scratch,out):
    """Recreate the two legacy all-time controls for the zero-inclusive design.

    PI lineage is recovered from the prior ADC pipeline's persistent intermediate:
      <original research storage>/adc_analysis_outputs/08_pi_author_study_release.parquet
      authorid, study_no, release_year.
    That intermediate was itself created only after retaining matched person PIs
    and excluding institutional PI rows, so for the current all-time control we
    only need the distinct authorid values.

    Institution lineage follows the prior ADC pipeline:
      <original research storage>/citing_icpsr_dataset_author_level_with_metrics_1230.csv
      matched_authorid_row, institutionids_joined.
    Semicolon-delimited institution IDs are exploded and deduplicated.

    Neither source provides a usable dyad-aligned year for this analysis, so these
    are intentionally all-time controls rather than pre-T controls.
    """
    log('prepare all-time PI and institution lookups')

    # ---- Ever ICPSR PI experience ----
    # Reuse the persistent legacy PI intermediate rather than recreating a CSV.
    # This saves home-directory space and preserves the earlier matched-person PI
    # filtering already applied by the original ADC pipeline.
    pi = pd.read_parquet(PI_FILE, columns=['authorid'])
    pi['authorid'] = pi['authorid'].astype('string').str.strip()
    pi = pi[
        pi['authorid'].notna()
        & ~pi['authorid'].str.lower().isin(['','nan','none','null','<na>'])
    ].copy()
    pi_auth = pi[['authorid']].drop_duplicates()
    pi_path = scratch/'ever_pi_authors.parquet'
    pi_auth.to_parquet(pi_path,index=False)

    # ---- All-time institution affiliations ----
    inst = pd.read_csv(
        INSTITUTION_FILE,
        usecols=['matched_authorid_row','institutionids_joined'],
        dtype={'matched_authorid_row':'string','institutionids_joined':'string'},
        low_memory=False
    ).rename(columns={'matched_authorid_row':'authorid'})
    inst['authorid'] = inst['authorid'].astype('string').str.strip()
    ilong = inst.assign(
        institution_id=inst['institutionids_joined'].str.split(';')
    ).explode('institution_id')
    ilong['institution_id'] = ilong['institution_id'].astype('string').str.strip()
    ilong = ilong[
        ilong['authorid'].notna()
        & ilong['institution_id'].notna()
        & ~ilong['authorid'].str.lower().isin(['','nan','none','null','<na>'])
        & ~ilong['institution_id'].str.lower().isin(['','nan','none','null','<na>'])
    ][['authorid','institution_id']].drop_duplicates()
    inst_path = scratch/'author_institution_long.parquet'
    ilong.to_parquet(inst_path,index=False)

    # Compact DuckDB lookups used by every year-partition.
    c.execute(f"""
      CREATE OR REPLACE TABLE ever_pi_author_lookup AS
      SELECT DISTINCT CAST(authorid AS VARCHAR) authorid, 1::INTEGER ever_icpsr_pi
      FROM read_parquet('{esc(pi_path)}');

      CREATE OR REPLACE TABLE institution_author_lookup AS
      SELECT CAST(authorid AS VARCHAR) authorid,
             LIST(DISTINCT CAST(institution_id AS VARCHAR)) AS institutions
      FROM read_parquet('{esc(inst_path)}')
      GROUP BY 1;
    """)

    pd.DataFrame([{
        'n_ever_pi_authors': int(len(pi_auth)),
        'n_authors_with_institution_data': int(ilong['authorid'].nunique()),
        'n_unique_institution_ids': int(ilong['institution_id'].nunique())
    }]).to_csv(out/'17_ever_controls_source_qc.csv',index=False)

    del pi,pi_auth,inst,ilong
    gc.collect()

def add_ever_controls(c,adir,scratch,out):
    """Attach all-time PI and institutional-overlap controls, year by year."""
    od=scratch/'analysis_v43_by_year'
    od.mkdir(exist_ok=True)
    years=sorted(int(p.stem.split('_')[-1]) for p in Path(adir).glob('part_*.parquet'))

    for j,y in enumerate(years,1):
        log(f'ever PI / institution controls {y} ({j}/{len(years)})')
        src=Path(adir)/f'part_{y}.parquet'
        target=od/f'part_{y}.parquet'
        c.execute(f"""COPY (
          WITH d AS (
            SELECT * FROM read_parquet('{esc(src)}')
          )
          SELECT d.*,
                 COALESCE(p1.ever_icpsr_pi,0)::INTEGER AS author1_ever_icpsr_pi,
                 COALESCE(p2.ever_icpsr_pi,0)::INTEGER AS author2_ever_icpsr_pi,
                 (COALESCE(p1.ever_icpsr_pi,0)+COALESCE(p2.ever_icpsr_pi,0))::INTEGER AS ever_pi_count,
                 CASE WHEN COALESCE(p1.ever_icpsr_pi,0)+COALESCE(p2.ever_icpsr_pi,0)>0
                      THEN 1 ELSE 0 END::INTEGER AS any_ever_icpsr_pi,
                 CASE WHEN COALESCE(p1.ever_icpsr_pi,0)=1 AND COALESCE(p2.ever_icpsr_pi,0)=1
                      THEN 1 ELSE 0 END::INTEGER AS both_ever_icpsr_pi,
                 CASE
                   WHEN i1.institutions IS NULL OR i2.institutions IS NULL THEN NULL
                   WHEN list_has_any(i1.institutions,i2.institutions) THEN 1
                   ELSE 0
                 END::INTEGER AS ever_institution_overlap
          FROM d
          LEFT JOIN ever_pi_author_lookup p1 ON d.author1_id=p1.authorid
          LEFT JOIN ever_pi_author_lookup p2 ON d.author2_id=p2.authorid
          LEFT JOIN institution_author_lookup i1 ON d.author1_id=i1.authorid
          LEFT JOIN institution_author_lookup i2 ON d.author2_id=i2.authorid
        ) TO '{esc(target)}' (FORMAT PARQUET,COMPRESSION ZSTD)""")

    # Analysis-sample QC for the new controls.
    srcall=f"read_parquet('{esc(od/'part_*.parquet')}')"
    rows=[]
    for nm,w in [
        ('combined_all','TRUE'),
        ('adc_zero','coupling_any=0'),
        ('adc_positive','coupling_any=1'),
        ('H1_risk_set','risk_h1=1'),
        ('H2_citation_set','risk_h2=1 AND citation_eligible=1')
    ]:
        r=c.execute(f"""
          SELECT COUNT(*) n_dyads,
                 AVG(ever_pi_count) mean_ever_pi_count,
                 AVG(any_ever_icpsr_pi) any_ever_pi_share,
                 AVG(both_ever_icpsr_pi) both_ever_pi_share,
                 AVG(ever_institution_overlap) ever_institution_overlap_share,
                 AVG(CAST(ever_institution_overlap IS NULL AS DOUBLE)) institution_missing_share
          FROM {srcall} WHERE {w}
        """).fetchone()
        rows.append([nm,*r])
    pd.DataFrame(rows,columns=[
        'sample','n_dyads','mean_ever_pi_count','any_ever_pi_share',
        'both_ever_pi_share','ever_institution_overlap_share','institution_missing_share'
    ]).to_csv(out/'18_ever_controls_sample_qc.csv',index=False)

    return od


def save_qc(c,adir,out):
    src=f"read_parquet('{esc(adir/'part_*.parquet')}')"
    q=c.execute(f"""SELECT COUNT(*) n_rows,SUM(coupling_any) n_positive,SUM(is_sampled_zero) n_zero,
      AVG(adc) mean_adc,AVG(log1p_adc) mean_log1p_adc,AVG(pre5_topic_cosine) mean_topic,
      AVG(newco_main) newco_rate,AVG(citation_eligible) citation_eligible_rate,SUM(risk_h1) n_risk_h1,SUM(risk_h2) n_risk_h2 FROM {src}""").fetchdf()
    q.to_csv(out/'04_combined_sample_qc.csv',index=False)
    vars=['adc','log1p_adc','coupling_any','newco_main','log1p_mean_post_mncs_primary','log1p_pre_mutual_coauthor_count','pre5_topic_cosine']+[x for x in CONTROLS if x!='pre5_topic_cosine']
    rr=[]; n=int(q.n_rows.iloc[0]); mm=[]
    for v in vars:
        print(f"[QC DEBUG] variable={v} source={src}", flush=True)
        r=c.execute(f"SELECT COUNT({v}),AVG({v}),STDDEV_SAMP({v}),MIN({v}),QUANTILE_CONT({v},.25),QUANTILE_CONT({v},.5),QUANTILE_CONT({v},.75),QUANTILE_CONT({v},.95),MAX({v}) FROM {src}").fetchone(); rr.append([v,*r])
        m=c.execute(f"SELECT SUM(({v} IS NULL)::INTEGER) FROM {src}").fetchone()[0]; mm.append([v,n,m,m/n if n else np.nan])
    pd.DataFrame(rr,columns=['variable','n','mean','sd','min','p25','median','p75','p95','max']).to_csv(out/'05_variable_descriptives.csv',index=False)
    pd.DataFrame(mm,columns=['variable','n_total','n_missing','missing_rate']).to_csv(out/'06_missingness.csv',index=False)
    c.execute(f"COPY (SELECT index_year,COUNT(*) n,AVG(newco_main) newco_rate,AVG(citation_eligible) citation_eligible_rate,AVG(CAST(pre5_topic_cosine IS NOT NULL AS DOUBLE)) topic_coverage,SUM(risk_h1) n_risk_h1,SUM(risk_h2) n_risk_h2 FROM {src} GROUP BY 1 ORDER BY 1) TO '{esc(out/'10_followup_qc_by_year.csv')}' (HEADER,DELIMITER ',')")


    baseline_qc=[]
    for label,where in [('combined_all','TRUE'),('H1_H4a_risk','risk_h1=1'),
                        ('H2_H4b_citation_risk','risk_h2=1 AND citation_eligible=1'),
                        ('H3_citation_risk','risk_h1=1 AND citation_eligible=1')]:
        row=c.execute(f"""SELECT COUNT(*),
          COUNT(*) FILTER(WHERE p1_mncs IS NULL OR p2_mncs IS NULL),
          COUNT(*) FILTER(WHERE p1_mncs IS NOT NULL AND p2_mncs IS NOT NULL),
          COUNT(*) FILTER(WHERE p1_mncs IS NOT NULL AND p2_mncs IS NOT NULL AND (p1_mncs=0 OR p2_mncs=0))
          FROM {src} WHERE {where}""").fetchone()
        baseline_qc.append([label,*row])
    pd.DataFrame(baseline_qc,columns=['sample','n_before_baseline_filter',
        'n_missing_either_baseline','n_both_baselines_observed',
        'n_both_observed_with_at_least_one_zero']).to_csv(out/'20_baseline_missingness_qc.csv',index=False)


def paper_descriptives(c,adir,out):
    """Create manuscript-ready descriptive statistics for all analysis variables."""
    src=f"read_parquet('{esc(adir/'part_*.parquet')}')"

    dictionary = [
      ('coupling_any','Any data coupling (ADC > 0)','Focal exposure','through T+2; binary'),
      ('adc','Author Data Coupling (ADC)','Focal exposure','through T+2; cumulative raw'),
      ('log1p_adc','log(1 + ADC)','Focal exposure','through T+2; cumulative model scale'),
      ('newco_main','Subsequent first coauthorship','Outcome','T+3:T+7; binary'),
      ('mean_post_mncs_primary','Mean post-period normalized citation impact','Outcome','T+3:T+7; raw'),
      ('log1p_mean_post_mncs_primary','log(1 + mean post-period normalized citation impact)','Outcome','T+3:T+7; model scale'),
      ('pre_mutual_coauthor_count','Prior mutual coauthors','Moderator','strictly before T; raw'),
      ('log1p_pre_mutual_coauthor_count','log(1 + prior mutual coauthors)','Moderator','strictly before T; model scale'),
      ('has_pre_mutual_coauthor','Any prior mutual coauthor','Moderator robustness','strictly before T; binary'),
      ('pre5_topic_cosine','Pre-coupling topical similarity','Control','T-5:T-1; cosine'),
      ('min_baseline_recent_publication_count','Lower recent-publication count','Control','T-5:T-1; raw'),
      ('gap_baseline_recent_publication_count','Recent-publication gap','Control','T-5:T-1; raw'),
      ('log1p_min_baseline_recent_publication_count','log(1 + lower recent-publication count)','Control','T-5:T-1; model scale'),
      ('log1p_gap_baseline_recent_publication_count','log(1 + recent-publication gap)','Control','T-5:T-1; model scale'),
      ('mean_baseline_mncs_primary','Mean baseline normalized citation impact','Control','T-9:T-5; raw'),
      ('gap_baseline_mncs_primary','Baseline citation-impact gap','Control','T-9:T-5; raw'),
      ('log1p_mean_baseline_mncs_primary','log(1 + mean baseline normalized citation impact)','Control','T-9:T-5; model scale'),
      ('log1p_gap_baseline_mncs_primary','log(1 + baseline citation-impact gap)','Control','T-9:T-5; model scale'),
      ('min_prior_data_citing_paper_count','Lower prior data-citing publication count','Control','T-5:T-1; raw'),
      ('gap_prior_data_citing_paper_count','Prior data-citing publication gap','Control','T-5:T-1; raw'),
      ('log1p_min_prior_data_citing_paper_count','log(1 + lower prior data-citing publication count)','Control','T-5:T-1; model scale'),
      ('log1p_gap_prior_data_citing_paper_count','log(1 + prior data-citing publication gap)','Control','T-5:T-1; model scale'),
      ('min_pre_coauthor_degree','Lower prior coauthor degree','Control','strictly before T; raw'),
      ('gap_pre_coauthor_degree','Prior coauthor-degree gap','Control','strictly before T; raw'),
      ('log1p_min_pre_coauthor_degree','log(1 + lower prior coauthor degree)','Control','strictly before T; model scale'),
      ('log1p_gap_pre_coauthor_degree','log(1 + prior coauthor-degree gap)','Control','strictly before T; model scale'),
      ('min_pre_coupled_dyad_degree','Lower prior ADC-network degree','Control','strictly before T; raw'),
      ('gap_pre_coupled_dyad_degree','Prior ADC-network degree gap','Control','strictly before T; raw'),
      ('log1p_min_pre_coupled_dyad_degree','log(1 + lower prior ADC-network degree)','Control','strictly before T; model scale'),
      ('log1p_gap_pre_coupled_dyad_degree','log(1 + prior ADC-network degree gap)','Control','strictly before T; model scale'),
      ('min_career_age_at_index','Lower career age','Control','at T; years'),
      ('gap_career_age_at_index','Career-age gap','Control','at T; years'),
      ('ever_pi_count','Number of researchers with any ICPSR PI experience','Control','all observed ICPSR records; 0-2'),
      ('any_ever_icpsr_pi','Any ICPSR PI experience in dyad','Descriptive control indicator','all observed ICPSR records; binary'),
      ('both_ever_icpsr_pi','Both researchers have ICPSR PI experience','Descriptive control indicator','all observed ICPSR records; binary'),
      ('ever_institution_overlap','Ever shared institutional affiliation','Control','all observed affiliations; binary'),
    ]
    dd=pd.DataFrame(dictionary,columns=['variable','paper_label','role','measurement_window'])
    dd.to_csv(out/'11_paper_variable_dictionary.csv',index=False)

    model_vars=[
      'log1p_adc','coupling_any','newco_main','log1p_mean_post_mncs_primary',
      'log1p_pre_mutual_coauthor_count','pre5_topic_cosine',
      'log1p_min_baseline_recent_publication_count',
      'log1p_gap_baseline_recent_publication_count',
      'log1p_mean_baseline_mncs_primary',
      'log1p_gap_baseline_mncs_primary',
      'log1p_min_prior_data_citing_paper_count',
      'log1p_gap_prior_data_citing_paper_count',
      'log1p_min_pre_coauthor_degree',
      'log1p_gap_pre_coauthor_degree',
      'log1p_min_pre_coupled_dyad_degree',
      'log1p_gap_pre_coupled_dyad_degree',
      'min_career_age_at_index','gap_career_age_at_index',
      'ever_pi_count','ever_institution_overlap'
    ]

    raw_vars=[
      'adc','coupling_any','newco_main','mean_post_mncs_primary',
      'pre_mutual_coauthor_count','has_pre_mutual_coauthor','pre5_topic_cosine',
      'min_baseline_recent_publication_count','gap_baseline_recent_publication_count',
      'mean_baseline_mncs_primary','gap_baseline_mncs_primary',
      'min_prior_data_citing_paper_count','gap_prior_data_citing_paper_count',
      'min_pre_coauthor_degree','gap_pre_coauthor_degree',
      'min_pre_coupled_dyad_degree','gap_pre_coupled_dyad_degree',
      'min_career_age_at_index','gap_career_age_at_index',
      'ever_pi_count','any_ever_icpsr_pi','both_ever_icpsr_pi',
      'ever_institution_overlap'
    ]

    complete_controls=' AND '.join(f'{v} IS NOT NULL' for v in CONTROLS)
    samples=[
      ('combined_all','TRUE'),
      ('adc_zero','coupling_any=0'),
      ('adc_positive','coupling_any=1'),
      ('H1_risk_set','risk_h1=1'),
      ('H1_model_complete','risk_h1=1 AND newco_main IS NOT NULL AND log1p_adc IS NOT NULL AND '+complete_controls),
      ('H2_risk_set','risk_h2=1'),
      ('H2_model_complete','risk_h2=1 AND citation_eligible=1 AND log1p_mean_post_mncs_primary IS NOT NULL AND log1p_adc IS NOT NULL AND '+complete_controls),
      ('H3_model_complete','risk_h1=1 AND citation_eligible=1 AND log1p_mean_post_mncs_primary IS NOT NULL AND newco_main IS NOT NULL AND log1p_adc IS NOT NULL AND '+complete_controls)
    ]

    def summarize(varlist,sample_name,where):
        rows=[]
        for v in varlist:
            r=c.execute(f"""
              SELECT COUNT(*) n_total,COUNT({v}) n_nonmissing,
                     SUM(CAST({v} IS NULL AS BIGINT)) n_missing,
                     AVG({v}) mean,STDDEV_SAMP({v}) sd,MIN({v}) min,
                     QUANTILE_CONT({v},.01) p01,QUANTILE_CONT({v},.05) p05,
                     QUANTILE_CONT({v},.25) p25,QUANTILE_CONT({v},.50) median,
                     QUANTILE_CONT({v},.75) p75,QUANTILE_CONT({v},.95) p95,
                     QUANTILE_CONT({v},.99) p99,MAX({v}) max,
                     SUM(CAST({v}=0 AS BIGINT)) n_zero
              FROM {src} WHERE {where}
            """).fetchone()
            rows.append([sample_name,v,*r])
        return rows

    colsout=['sample','variable','n_total','n_nonmissing','n_missing','mean','sd',
             'min','p01','p05','p25','median','p75','p95','p99','max','n_zero']

    mr=[]; rr=[]
    for nm,w in samples:
        log(f'paper descriptives {nm}')
        mr.extend(summarize(model_vars,nm,w))
        rr.extend(summarize(raw_vars,nm,w))

    mdf=pd.DataFrame(mr,columns=colsout).merge(dd,on='variable',how='left')
    rdf=pd.DataFrame(rr,columns=colsout).merge(dd,on='variable',how='left')
    front=['sample','variable','paper_label','role','measurement_window']
    mdf=mdf[front+[x for x in mdf.columns if x not in front]]
    rdf=rdf[front+[x for x in rdf.columns if x not in front]]
    mdf.to_csv(out/'12_paper_descriptives_model_scale.csv',index=False)
    rdf.to_csv(out/'13_paper_descriptives_raw_scale.csv',index=False)

    t1=mdf[mdf['sample'].isin(['H1_model_complete','H2_model_complete'])].copy()
    t1.to_csv(out/'14_paper_table1_H1_H2.csv',index=False)

    bygrp=mdf[mdf['sample'].isin(['adc_zero','adc_positive'])].copy()
    bygrp.to_csv(out/'15_paper_descriptives_by_coupling_status.csv',index=False)

    flow=[]
    for nm,w in samples:
        nd=c.execute(f"SELECT COUNT(*) FROM {src} WHERE {w}").fetchone()[0]
        na=c.execute(f"""
          SELECT COUNT(DISTINCT a) FROM (
            SELECT author1_id a FROM {src} WHERE {w}
            UNION ALL
            SELECT author2_id a FROM {src} WHERE {w}
          )
        """).fetchone()[0]
        r=c.execute(f"""
          SELECT AVG(coupling_any),AVG(newco_main),AVG(citation_eligible),
                 AVG(CAST(pre5_topic_cosine IS NOT NULL AS DOUBLE))
          FROM {src} WHERE {w}
        """).fetchone()
        flow.append([nm,nd,na,*r])
    pd.DataFrame(flow,columns=[
      'sample','n_dyads','n_unique_authors','positive_adc_share',
      'newco_rate','citation_eligible_rate','topic_coverage'
    ]).to_csv(out/'16_paper_sample_flow.csv',index=False)


def analytic_sample_coupling_descriptives(c,adir,out):
    """Extra descriptives by exact model-complete analytic sample and ADC status."""
    log('analytic-sample x coupling-status descriptives')
    src=f"read_parquet('{esc(adir/'part_*.parquet')}')"
    complete_controls=' AND '.join(f'{v} IS NOT NULL' for v in CONTROLS)
    h1='risk_h1=1 AND newco_main IS NOT NULL AND log1p_adc IS NOT NULL AND '+complete_controls
    h2='risk_h2=1 AND citation_eligible=1 AND log1p_mean_post_mncs_primary IS NOT NULL AND log1p_adc IS NOT NULL AND '+complete_controls
    sample_defs=[('H1_H4a',h1),('H2_H3_H4b',h2)]
    status_defs=[('All','TRUE'),('Matched_ADC_0','coupling_any=0'),('ADC_positive','coupling_any=1')]
    vars_raw=[
      ('adc','Author Data Coupling (ADC)'),('newco_main','Subsequent first coauthorship'),
      ('mean_post_mncs_primary','Mean post-period normalized citation impact'),
      ('pre_mutual_coauthor_count','Prior mutual coauthors'),('pre5_topic_cosine','Pre-index topical similarity'),
      ('min_baseline_recent_publication_count','Lower recent-publication count'),
      ('mean_baseline_mncs_primary','Mean baseline normalized citation impact'),
      ('min_prior_data_citing_paper_count','Lower prior data-citing publication count'),
      ('min_pre_coauthor_degree','Lower prior coauthor degree'),
      ('min_pre_coupled_dyad_degree','Lower prior ADC-network degree'),
      ('min_career_age_at_index','Lower career age'),
      ('ever_pi_count','Number of researchers with any ICPSR PI experience'),
      ('ever_institution_overlap','Ever shared institutional affiliation')]
    rows=[]; flow=[]
    for sample_name,base_where in sample_defs:
      for status_name,status_where in status_defs:
        where=f'({base_where}) AND ({status_where})'
        nd=c.execute(f"SELECT COUNT(*) FROM {src} WHERE {where}").fetchone()[0]
        na=c.execute(f"""SELECT COUNT(DISTINCT author_id) FROM (
          SELECT author1_id author_id FROM {src} WHERE {where}
          UNION ALL SELECT author2_id author_id FROM {src} WHERE {where})""").fetchone()[0]
        posshare,newcorate,citrate=c.execute(f"""SELECT AVG(coupling_any),AVG(newco_main),
          AVG(mean_post_mncs_primary) FROM {src} WHERE {where}""").fetchone()
        flow.append([sample_name,status_name,nd,na,posshare,newcorate,citrate])
        for v,label in vars_raw:
          r=c.execute(f"""SELECT COUNT({v}),AVG({v}),STDDEV_SAMP({v}),MIN({v}),
            QUANTILE_CONT({v},.25),QUANTILE_CONT({v},.50),QUANTILE_CONT({v},.75),
            QUANTILE_CONT({v},.90),QUANTILE_CONT({v},.95),QUANTILE_CONT({v},.99),MAX({v})
            FROM {src} WHERE {where}""").fetchone()
          rows.append([sample_name,status_name,v,label,nd,na,*r])
    cols=['analytic_sample','coupling_status','variable','paper_label','n_dyads','n_unique_authors','n_nonmissing','mean','sd','min','p25','median','p75','p90','p95','p99','max']
    df=pd.DataFrame(rows,columns=cols)
    df.to_csv(out/'24_descriptives_by_analytic_sample_and_coupling_status.csv',index=False)
    flowdf=pd.DataFrame(flow,columns=['analytic_sample','coupling_status','n_dyads','n_unique_authors','positive_adc_share','subsequent_first_coauthorship_rate','mean_post_normalized_citation_impact'])
    flowdf.to_csv(out/'24a_sample_counts_by_analytic_sample_and_coupling_status.csv',index=False)
    tab=df[['analytic_sample','coupling_status','paper_label','n_dyads','n_unique_authors','mean','sd','median','p25','p75','p90','p95','p99']].copy()
    tab.to_csv(out/'TableS1_Analytic_Sample_By_Coupling_Status.csv',index=False)
    try:
      (out/'TableS1_Analytic_Sample_By_Coupling_Status.md').write_text('### Table S1. Descriptive Statistics by Analytic Sample and ADC Status\n\n'+tab.to_markdown(index=False,floatfmt='.4f')+'\n\n*Note.* Matched ADC=0 dyads are sampled zero controls retained in the exact model-complete analytic sample, not all possible uncoupled author pairs. Statistics are on the original scale.\n')
    except Exception: pass

    prows=[]
    for sample_name,base_where in sample_defs:
      poswhere=f'({base_where}) AND coupling_any=1'
      q25,q50,q75,q90,q95,q99=c.execute(f"""SELECT QUANTILE_CONT(adc,.25),QUANTILE_CONT(adc,.50),QUANTILE_CONT(adc,.75),QUANTILE_CONT(adc,.90),QUANTILE_CONT(adc,.95),QUANTILE_CONT(adc,.99) FROM {src} WHERE {poswhere}""").fetchone()
      groups=[('All_positive','TRUE'),('Q1',f'adc<={q25}'),('Q2',f'adc>{q25} AND adc<={q50}'),('Q3',f'adc>{q50} AND adc<={q75}'),('Q4',f'adc>{q75}'),('Top_10pct',f'adc>={q90}'),('Top_5pct',f'adc>={q95}'),('Top_1pct',f'adc>={q99}')]
      for group,gwhere in groups:
        where=f'({poswhere}) AND ({gwhere})'
        r=c.execute(f"""SELECT COUNT(*),AVG(adc),STDDEV_SAMP(adc),MIN(adc),QUANTILE_CONT(adc,.50),MAX(adc),AVG(newco_main),AVG(mean_post_mncs_primary),AVG(pre_mutual_coauthor_count),AVG(pre5_topic_cosine) FROM {src} WHERE {where}""").fetchone()
        na=c.execute(f"""SELECT COUNT(DISTINCT author_id) FROM (SELECT author1_id author_id FROM {src} WHERE {where} UNION ALL SELECT author2_id author_id FROM {src} WHERE {where})""").fetchone()[0]
        prows.append([sample_name,group,na,*r,q25,q50,q75,q90,q95,q99])
    pdf=pd.DataFrame(prows,columns=['analytic_sample','adc_group','n_unique_authors','n_dyads','mean_adc','sd_adc','min_adc','median_adc','max_adc','subsequent_first_coauthorship_rate','mean_post_normalized_citation_impact','mean_prior_mutual_coauthors','mean_preindex_topic_similarity','sample_adc_p25','sample_adc_p50','sample_adc_p75','sample_adc_p90','sample_adc_p95','sample_adc_p99'])
    pdf.to_csv(out/'25_adc_positive_percentile_descriptives.csv',index=False)
    try:
      (out/'25_adc_positive_percentile_descriptives.md').write_text('### ADC>0 Intensity Descriptives by Analytic Sample\n\n'+pdf.to_markdown(index=False,floatfmt='.4f')+'\n\n*Note.* Percentile cutoffs are calculated separately within each exact model-complete analytic sample among ADC>0 dyads. Because ADC is discrete, ties at a cutoff can make a tail group larger than its nominal percentage. These are descriptive, not additional hypothesis tests.\n')
    except Exception: pass

def fit_model(c,src,name,outcome,xvars,where):
    non=' AND '.join([f'{v} IS NOT NULL' for v in [outcome]+xvars])
    sel=','.join([outcome]+xvars)
    z=','.join([f'{v}-AVG({v}) OVER(PARTITION BY index_year) z_{v}' for v in [outcome]+xvars])
    q=f"WITH s AS (SELECT author1_id,author2_id,index_year,{sel} FROM {src} WHERE {where} AND {non}) SELECT author1_id,author2_id,{z} FROM s"
    d=c.execute(q).fetchdf(); n=len(d)
    if n==0: raise RuntimeError(name+' no rows')
    X=d[[f'z_{v}' for v in xvars]].to_numpy(np.float64); y=d[f'z_{outcome}'].to_numpy(np.float64)
    beta=np.linalg.pinv(X.T@X)@(X.T@y); resid=y-X@beta; sc=X*resid[:,None]
    a1=d.author1_id.astype(str).to_numpy(); a2=d.author2_id.astype(str).to_numpy(); actors=pd.Index(pd.unique(np.concatenate([a1,a2]))); mp={a:i for i,a in enumerate(actors)}
    i1=np.fromiter((mp[x] for x in a1),dtype=np.int64,count=n); i2=np.fromiter((mp[x] for x in a2),dtype=np.int64,count=n)
    agg=np.zeros((len(actors),len(xvars)),np.float64); np.add.at(agg,i1,sc); np.add.at(agg,i2,sc)
    bread=np.linalg.pinv(X.T@X); meat=agg.T@agg-sc.T@sc; vc=bread@meat@bread
    if n>len(xvars):vc*=n/(n-len(xvars))
    se=np.sqrt(np.clip(np.diag(vc),0,None)); pv=2*stats.norm.sf(np.abs(beta/se))
    rows=[dict(model=name,outcome=outcome,term=t,estimate=b,se_dyadic=s,p_value=p,ci_low=b-1.96*s,ci_high=b+1.96*s,n=n,n_authors=len(actors)) for t,b,s,p in zip(xvars,beta,se,pv)]
    diag=dict(model=name,n=n,n_authors=len(actors),k=len(xvars),within_r2=1-float(resid@resid)/float(y@y) if float(y@y)>0 else np.nan)
    MODEL_FITS[name]=dict(outcome=outcome,xvars=list(xvars),where=where,beta=beta.copy(),vcov=vc.copy(),n=n,n_authors=len(actors))
    del d,X,y,resid,sc,agg; gc.collect(); return rows,diag

def fit_h3_indirect(c,src):
    """Estimate H3 on one common analytic sample and test the indirect association a*b.

    a-path: subsequent first coauthorship ~ ADC + controls
    b/c'-paths: citation performance ~ ADC + subsequent first coauthorship + controls

    Both equations use the same H3 sample (risk_h1=1, citation eligible, complete cases),
    the same index-year fixed-effect implementation (within-year demeaning), and the same
    control vector. Uncertainty for a*b uses the delta method with the cross-equation
    covariance of a and b estimated using the same unordered dyadic actor-overlap
    sandwich logic used elsewhere in the pipeline.
    """
    where='risk_h1=1 AND citation_eligible=1'
    med='newco_main'
    yvar='log1p_mean_post_mncs_primary'
    xa=['log1p_adc']+CONTROLS
    xb=['log1p_adc',med]+CONTROLS

    needed=[]
    for v in [med,yvar]+xa+xb:
        if v not in needed:
            needed.append(v)
    non=' AND '.join([f'{v} IS NOT NULL' for v in needed])
    sel=','.join(needed)
    z=','.join([f'{v}-AVG({v}) OVER(PARTITION BY index_year) z_{v}' for v in needed])
    q=(f"WITH s AS (SELECT author1_id,author2_id,index_year,{sel} FROM {src} "
       f"WHERE {where} AND {non}) "
       f"SELECT author1_id,author2_id,{z} FROM s")
    d=c.execute(q).fetchdf(); n=len(d)
    if n==0:
        raise RuntimeError('H3 indirect: no rows')

    Xa=d[[f'z_{v}' for v in xa]].to_numpy(np.float64)
    ym=d[f'z_{med}'].to_numpy(np.float64)
    Xb=d[[f'z_{v}' for v in xb]].to_numpy(np.float64)
    yy=d[f'z_{yvar}'].to_numpy(np.float64)

    Ba=np.linalg.pinv(Xa.T@Xa)
    Bb=np.linalg.pinv(Xb.T@Xb)
    beta_a=Ba@(Xa.T@ym)
    beta_b=Bb@(Xb.T@yy)
    ra=ym-Xa@beta_a
    rb=yy-Xb@beta_b
    sa=Xa*ra[:,None]
    sb=Xb*rb[:,None]

    a1=d.author1_id.astype(str).to_numpy()
    a2=d.author2_id.astype(str).to_numpy()
    actors=pd.Index(pd.unique(np.concatenate([a1,a2])))
    mp={a:i for i,a in enumerate(actors)}
    i1=np.fromiter((mp[x] for x in a1),dtype=np.int64,count=n)
    i2=np.fromiter((mp[x] for x in a2),dtype=np.int64,count=n)

    agga=np.zeros((len(actors),len(xa)),np.float64)
    aggb=np.zeros((len(actors),len(xb)),np.float64)
    np.add.at(agga,i1,sa); np.add.at(agga,i2,sa)
    np.add.at(aggb,i1,sb); np.add.at(aggb,i2,sb)

    # Unordered dyadic actor-overlap meats, including the cross-equation block.
    maa=agga.T@agga-sa.T@sa
    mbb=aggb.T@aggb-sb.T@sb
    mab=agga.T@aggb-sa.T@sb

    ka=len(xa); kb=len(xb)
    fa=n/(n-ka) if n>ka else 1.0
    fb=n/(n-kb) if n>kb else 1.0
    Vaa=fa*(Ba@maa@Ba)
    Vbb=fb*(Bb@mbb@Bb)
    Vab=math.sqrt(fa*fb)*(Ba@mab@Bb)

    se_a=np.sqrt(np.clip(np.diag(Vaa),0,None))
    se_b=np.sqrt(np.clip(np.diag(Vbb),0,None))
    p_a=2*stats.norm.sf(np.abs(beta_a/se_a))
    p_b=2*stats.norm.sf(np.abs(beta_b/se_b))

    rows=[]
    for t,b,se,p in zip(xa,beta_a,se_a,p_a):
        rows.append(dict(model='H3_A_PATH',outcome=med,term=t,estimate=b,
                         se_dyadic=se,p_value=p,ci_low=b-1.96*se,ci_high=b+1.96*se,
                         n=n,n_authors=len(actors)))
    for t,b,se,p in zip(xb,beta_b,se_b,p_b):
        rows.append(dict(model='H3_PATH',outcome=yvar,term=t,estimate=b,
                         se_dyadic=se,p_value=p,ci_low=b-1.96*se,ci_high=b+1.96*se,
                         n=n,n_authors=len(actors)))

    ia=xa.index('log1p_adc')
    ib=xb.index(med)
    icp=xb.index('log1p_adc')
    aval=float(beta_a[ia]); bval=float(beta_b[ib]); cp=float(beta_b[icp])
    vara=float(Vaa[ia,ia]); varb=float(Vbb[ib,ib]); covab=float(Vab[ia,ib])
    indirect=aval*bval
    var_ind=(bval*bval*vara)+(aval*aval*varb)+(2*aval*bval*covab)
    se_ind=math.sqrt(max(var_ind,0.0))
    z_ind=indirect/se_ind if se_ind>0 else np.nan
    p_ind=2*stats.norm.sf(abs(z_ind)) if np.isfinite(z_ind) else np.nan

    summary=dict(
        sample='H3_same_sample',
        exposure='log1p_adc', mediator=med, outcome=yvar,
        a_path=aval, se_a=float(se_a[ia]), p_a=float(p_a[ia]),
        b_path=bval, se_b=float(se_b[ib]), p_b=float(p_b[ib]),
        cov_a_b=covab,
        direct_cprime=cp, se_direct_cprime=float(se_b[icp]), p_direct_cprime=float(p_b[icp]),
        indirect_a_times_b=indirect, se_indirect=se_ind, z_indirect=z_ind,
        p_indirect=p_ind, ci_low_indirect=indirect-1.96*se_ind,
        ci_high_indirect=indirect+1.96*se_ind,
        n=n, n_authors=len(actors),
        inference='delta method using joint unordered dyadic actor-overlap robust covariance'
    )
    diags=[
        dict(model='H3_A_PATH',n=n,n_authors=len(actors),k=ka,
             within_r2=1-float(ra@ra)/float(ym@ym) if float(ym@ym)>0 else np.nan),
        dict(model='H3_PATH',n=n,n_authors=len(actors),k=kb,
             within_r2=1-float(rb@rb)/float(yy@yy) if float(yy@yy)>0 else np.nan),
    ]

    del d,Xa,ym,Xb,yy,ra,rb,sa,sb,agga,aggb
    gc.collect()
    return rows,diags,summary

def run_models(c,adir,out):
    src=f"read_parquet('{esc(adir/'part_*.parquet')}')"
    c.execute(f"CREATE OR REPLACE VIEW analysis AS SELECT *,CASE WHEN adc>0 THEN LN(adc) ELSE 0 END positive_log_adc,log1p_adc*log1p_pre_mutual_coauthor_count adc_x_mutual FROM {src}")
    specs=[
      ('H1_CONTINUOUS','newco_main',['log1p_adc']+CONTROLS,'risk_h1=1'),
      ('H1_TWOPART','newco_main',['coupling_any','positive_log_adc']+CONTROLS,'risk_h1=1'),
      ('H2_CONTINUOUS','log1p_mean_post_mncs_primary',['log1p_adc']+CONTROLS,'risk_h2=1 AND citation_eligible=1'),
      ('H2_TWOPART','log1p_mean_post_mncs_primary',['coupling_any','positive_log_adc']+CONTROLS,'risk_h2=1 AND citation_eligible=1'),
      # H3 total association is estimated on the same H3 sample used for the
      # a-path and b/c'-path models below. This makes the decomposition coherent.
      ('H3_TOTAL','log1p_mean_post_mncs_primary',['log1p_adc']+CONTROLS,'risk_h1=1 AND citation_eligible=1'),
      ('H4A','newco_main',['log1p_adc','log1p_pre_mutual_coauthor_count','adc_x_mutual']+CONTROLS,'risk_h1=1'),
      ('H4B','log1p_mean_post_mncs_primary',['log1p_adc','log1p_pre_mutual_coauthor_count','adc_x_mutual']+CONTROLS,'risk_h2=1 AND citation_eligible=1')]
    rows=[]; dg=[]
    for j,(n,y,x,w) in enumerate(specs,1):
        log(f'model {j}/{len(specs)} {n}'); r,d=fit_model(c,'analysis',n,y,x,w); rows+=r; dg.append(d)

    # H3: fit a-path and b/c'-path jointly on exactly the same sample and
    # estimate the statistical indirect association a*b with dyadic-robust inference.
    log('H3 joint indirect-association analysis')
    h3_rows,h3_dg,h3_summary=fit_h3_indirect(c,'analysis')
    rows+=h3_rows; dg+=h3_dg

    cf=pd.DataFrame(rows)
    cf.to_csv(out/'07_main_coefficients.csv',index=False)
    pd.DataFrame(dg).to_csv(out/'08_main_model_diagnostics.csv',index=False)
    cf[cf.term.isin(['log1p_adc','coupling_any','positive_log_adc','newco_main','adc_x_mutual'])].to_csv(out/'09_key_results.csv',index=False)

    # Add same-sample total association and a decomposition check to the H3 summary.
    tr=cf[(cf.model=='H3_TOTAL') & (cf.term=='log1p_adc')].iloc[0]
    h3_summary['total_c']=float(tr.estimate)
    h3_summary['se_total_c']=float(tr.se_dyadic)
    h3_summary['p_total_c']=float(tr.p_value)
    h3_summary['decomposition_c_minus_cprime_minus_ab']=(
        h3_summary['total_c']-h3_summary['direct_cprime']-h3_summary['indirect_a_times_b']
    )
    pd.DataFrame([h3_summary]).to_csv(out/'19_h3_indirect_association.csv',index=False)


def _model_complete_where(fit):
    needed=[fit['outcome']]+fit['xvars']
    non=' AND '.join([f"{v} IS NOT NULL" for v in needed])
    return f"({fit['where']}) AND {non}"


def _sample_means(c, model_name):
    fit=MODEL_FITS[model_name]
    where=_model_complete_where(fit)
    vars_=[fit['outcome']]+fit['xvars']
    expr=','.join([f"AVG({v}) AS m_{v}" for v in vars_])
    row=c.execute(f"SELECT {expr},QUANTILE_CONT(log1p_adc,0.95) AS q95_log1p_adc FROM analysis WHERE {where}").fetchdf().iloc[0]
    means={v:float(row[f'm_{v}']) for v in vars_}
    return means,float(row['q95_log1p_adc']),where


def _prediction_curve(c, model_name, adc_grid_log, mutual_raw=None):
    fit=MODEL_FITS[model_name]
    means,_,where=_sample_means(c,model_name)
    beta=np.asarray(fit['beta'],float); V=np.asarray(fit['vcov'],float)
    xbar=np.array([means[v] for v in fit['xvars']],float)
    ybar=means[fit['outcome']]
    rows=[]
    for lg in adc_grid_log:
        xv=xbar.copy()
        if 'log1p_adc' in fit['xvars']:
            xv[fit['xvars'].index('log1p_adc')]=lg
        if mutual_raw is not None:
            lm=math.log1p(mutual_raw)
            if 'log1p_pre_mutual_coauthor_count' in fit['xvars']:
                xv[fit['xvars'].index('log1p_pre_mutual_coauthor_count')]=lm
            if 'adc_x_mutual' in fit['xvars']:
                xv[fit['xvars'].index('adc_x_mutual')]=lg*lm
        d=xv-xbar
        pred=float(ybar + d@beta)
        var=float(d@V@d)
        se=math.sqrt(max(var,0.0))
        lo=pred-1.96*se; hi=pred+1.96*se
        rows.append(dict(model=model_name,adc_raw=math.expm1(lg),log1p_adc=lg,
                         mutual_coauthors=mutual_raw,pred_model=pred,se_model=se,
                         ci_low_model=lo,ci_high_model=hi,n=fit['n']))
    z=pd.DataFrame(rows)
    if fit['outcome']=='newco_main':
        z['pred_display']=z['pred_model']; z['ci_low_display']=z['ci_low_model']; z['ci_high_display']=z['ci_high_model']
        z['display_scale']='probability (LPM adjusted prediction)'
    else:
        z['pred_display']=np.expm1(z['pred_model']); z['ci_low_display']=np.expm1(z['ci_low_model']); z['ci_high_display']=np.expm1(z['ci_high_model'])
        z['display_scale']='back-transformed log(1 + citation outcome) prediction'
    return z,where


def generate_marginal_predictions(c,out):
    log('publication marginal predictions')
    _,q1,_=_sample_means(c,'H1_CONTINUOUS'); _,q2,_=_sample_means(c,'H2_CONTINUOUS')
    p1,_=_prediction_curve(c,'H1_CONTINUOUS',np.linspace(0,q1,101))
    p2,_=_prediction_curve(c,'H2_CONTINUOUS',np.linspace(0,q2,101))
    pd.concat([p1,p2],ignore_index=True).to_csv(out/'21_marginal_predictions_H1_H2.csv',index=False)

    fit=MODEL_FITS['H4A']; where=_model_complete_where(fit)
    q=c.execute(f"SELECT QUANTILE_CONT(pre_mutual_coauthor_count,0.5),QUANTILE_CONT(pre_mutual_coauthor_count,0.9) FROM analysis WHERE {where} AND pre_mutual_coauthor_count>0").fetchone()
    medpos=max(1,int(round(q[0])) if q[0] is not None else 1)
    p90pos=int(round(q[1])) if q[1] is not None else max(2,medpos+1)
    if p90pos<=medpos: p90pos=medpos+1
    levels=[0,medpos,p90pos]
    _,q4a,_=_sample_means(c,'H4A'); _,q4b,_=_sample_means(c,'H4B')
    grid=np.linspace(0,max(1e-9,min(q4a,q4b)),101)
    allp=[]
    for model in ['H4A','H4B']:
        for level in levels:
            z,_=_prediction_curve(c,model,grid,mutual_raw=level)
            z['mutual_level_label']=f'{level} prior mutual coauthor' + ('' if level==1 else 's')
            allp.append(z)
    pd.concat(allp,ignore_index=True).to_csv(out/'22_marginal_predictions_H4.csv',index=False)
    pd.DataFrame({'moderator_level_raw':levels,'label':['None',f'Median positive ({medpos})',f'90th percentile positive ({p90pos})']}).to_csv(out/'23_H4_moderator_levels.csv',index=False)


def _stars(p):
    if pd.isna(p): return ''
    return '***' if p<.001 else ('**' if p<.01 else ('*' if p<.05 else ''))


def _fnum(x,d=4):
    if pd.isna(x): return ''
    if abs(float(x))<.001 and float(x)!=0: return f'{x:.6f}'
    return f'{x:.{d}f}'


def _escape_tex(x):
    
    z=str(x).replace('\\','\\textbackslash{}').replace('&','\\&').replace('%','\\%').replace('_','\\_').replace('#','\\#')
    return z.replace('→',' $\\rightarrow$ ').replace('×',' $\\times$ ').replace('′',"'").replace('–','--')


def _write_latex_table(df,path,caption,label,colfmt=None,notes=None):
    cols=list(df.columns)
    if colfmt is None: colfmt='l'+'r'*(len(cols)-1)
    lines=['\\begin{table}[!htbp]','\\centering',f'\\caption{{{caption}}}',f'\\label{{{label}}}',f'\\begin{{tabular}}{{{colfmt}}}','\\toprule']
    lines.append(' & '.join(_escape_tex(c) for c in cols)+' \\\\')
    lines.append('\\midrule')
    for _,r in df.iterrows(): lines.append(' & '.join(_escape_tex(r[c]) for c in cols)+' \\\\')
    lines+=['\\bottomrule','\\end{tabular}']
    if notes: lines.append('\\begin{minipage}{0.96\\linewidth}\\footnotesize\\textit{Note.} '+notes+'\\end{minipage}')
    lines.append('\\end{table}')
    path.write_text('\n'.join(lines))


def _df_to_markdown(df):
    def esc_cell(x):
        return str(x).replace("|","\\|").replace("\n"," ")
    cols=[esc_cell(c) for c in df.columns]
    lines=["| "+" | ".join(cols)+" |","| "+" | ".join(["---"]*len(cols))+" |"]
    for _,r in df.iterrows():
        lines.append("| "+" | ".join(esc_cell(r[c]) for c in df.columns)+" |")
    return "\n".join(lines)


def make_publication_tables(out):
    log("publication tables + LaTeX + Markdown")
    coef=pd.read_csv(out/"07_main_coefficients.csv")
    diag=pd.read_csv(out/"08_main_model_diagnostics.csv")
    h3=pd.read_csv(out/"19_h3_indirect_association.csv").iloc[0]
    raw=pd.read_csv(out/"13_paper_descriptives_raw_scale.csv")

    model_map={"H1":"H1_CONTINUOUS","H2":"H2_CONTINUOUS","H3":"H3_PATH","H4a":"H4A","H4b":"H4B"}
    summaries={
      "H1":"Stronger ADC is associated with a higher likelihood of subsequent first direct coauthorship.",
      "H2":"Stronger ADC is associated with higher subsequent mean citation performance.",
      "H3":"Subsequent first direct coauthorship partly accounts for the association between ADC and subsequent mean citation performance.",
      "H4a":"The positive association between ADC and subsequent first direct coauthorship is stronger as prior mutual coauthors increase.",
      "H4b":"The positive association between ADC and subsequent mean citation performance is stronger as prior mutual coauthors increase."}
    outcomes={"H1":"First direct coauthorship, T+3:T+7","H2":"Mean citation performance, T+3:T+7","H3":"Mean citation performance, T+3:T+7","H4a":"First direct coauthorship, T+3:T+7","H4b":"Mean citation performance, T+3:T+7"}
    addelig={"H1":"Complete cases","H2":"Observed citation outcome; complete cases","H3":"Observed citation outcome; complete cases","H4a":"Same as H1","H4b":"Same as H2"}
    rows=[]
    for hyp in ["H1","H2","H3","H4a","H4b"]:
        r=diag[diag.model.eq(model_map[hyp])].iloc[0]
        rows.append([hyp,summaries[hyp],outcomes[hyp],"No direct coauthorship through T+2",addelig[hyp],f"{int(r['n']):,}",f"{int(r['n_authors']):,}"])
    t1=pd.DataFrame(rows,columns=["Hypothesis","Hypothesis summary","Outcome","No-coauthorship restriction","Additional eligibility","Dyads (N)","Unique authors"])
    t1.to_csv(out/"Table1_Final_Analytic_Samples.csv",index=False)
    note1="All hypotheses require dyads to remain non-coauthors through T+2, the end of the ADC exposure period. H1 and H4a share the same model-complete sample; H2, H3, and H4b share the citation-eligible model-complete sample."
    _write_latex_table(t1,out/"Table1_Final_Analytic_Samples.tex","Final analytic samples by hypothesis","tab:analytic_samples",colfmt="lllllrr",notes=note1)
    (out/"Table1_Final_Analytic_Samples.md").write_text("### Table 1. Final Analytic Samples by Hypothesis\n\n"+_df_to_markdown(t1)+"\n\n*Note.* "+note1+"\n")

    preferred_h1=["adc","newco_main","pre_mutual_coauthor_count","pre5_topic_cosine","min_baseline_recent_publication_count","mean_baseline_mncs_primary","min_prior_data_citing_paper_count","min_pre_coauthor_degree","min_pre_coupled_dyad_degree","min_career_age_at_index","ever_pi_count","ever_institution_overlap"]
    preferred_h2=["adc","newco_main","mean_post_mncs_primary","pre_mutual_coauthor_count","pre5_topic_cosine","min_baseline_recent_publication_count","mean_baseline_mncs_primary","min_prior_data_citing_paper_count","min_pre_coauthor_degree","min_pre_coupled_dyad_degree","min_career_age_at_index","ever_pi_count","ever_institution_overlap"]
    panels=[]
    for sample,plabel,preferred in [("H1_model_complete","H1/H4a sample",preferred_h1),("H2_model_complete","H2/H3/H4b citation sample",preferred_h2)]:
        z=raw[(raw["sample"]==sample)&raw["variable"].isin(preferred)].copy()
        order={v:i for i,v in enumerate(preferred)}; z["o"]=z.variable.map(order); z=z.sort_values("o")
        for _,r in z.iterrows():
            med=r["p50"] if "p50" in z.columns else r["median"]
            panels.append([plabel,r["paper_label"],f"{int(r['n_nonmissing']):,}",_fnum(r["mean"],3),_fnum(r["sd"],3),_fnum(med,3),_fnum(r["p25"],3),_fnum(r["p75"],3)])
    t2=pd.DataFrame(panels,columns=["Sample","Variable","N","Mean","SD","Median","P25","P75"])
    t2.to_csv(out/"Table2_Descriptive_Statistics.csv",index=False)
    note2="Descriptive statistics are reported on the original scale. The table presents the outcomes, ADC, prior mutual coauthors, and selected controls; additional gap-based controls are included in the regression models but are not shown. Variables entered in log(1+x) form are described in Section 3. ICPSR PI status and institutional overlap are measured across the full observed period. Dyads missing institutional information for either researcher are excluded from model-complete samples."
    _write_latex_table(t2,out/"Table2_Descriptive_Statistics.tex","Descriptive statistics for key variables and selected controls","tab:descriptives",colfmt="llrrrrrr",notes=note2)
    (out/"Table2_Descriptive_Statistics.md").write_text("### Table 2. Descriptive Statistics for Key Variables and Selected Controls\n\n"+_df_to_markdown(t2)+"\n\n*Note.* "+note2+"\n")

    models=[("H1_CONTINUOUS","H1: Continuous ADC"),("H1_TWOPART","H1: Two-part ADC"),("H2_CONTINUOUS","H2: Continuous ADC"),("H2_TWOPART","H2: Two-part ADC")]
    terms=["log1p_adc","coupling_any","positive_log_adc"]+CONTROLS
    labels={"log1p_adc":"log(1 + ADC)","coupling_any":"Any ADC (ADC > 0)","positive_log_adc":"ln(ADC), positive ADC dyads","log1p_min_baseline_recent_publication_count":"Lower recent publication count","log1p_gap_baseline_recent_publication_count":"Recent publication gap","log1p_mean_baseline_mncs_primary":"Mean baseline citation performance","log1p_gap_baseline_mncs_primary":"Baseline citation gap","log1p_min_prior_data_citing_paper_count":"Lower prior data-use experience","log1p_gap_prior_data_citing_paper_count":"Prior data-use gap","log1p_min_pre_coauthor_degree":"Lower prior coauthor degree","log1p_gap_pre_coauthor_degree":"Prior coauthor degree gap","log1p_min_pre_coupled_dyad_degree":"Lower prior ADC-network degree","log1p_gap_pre_coupled_dyad_degree":"Prior ADC-network degree gap","min_career_age_at_index":"Lower career age","gap_career_age_at_index":"Career-age gap","pre5_topic_cosine":"Pre-index topical similarity","ever_pi_count":"Number of authors with any ICPSR PI experience","ever_institution_overlap":"Ever shared institutional affiliation"}
    rows=[]
    for t in terms:
        row=[labels.get(t,t)]
        for m,_ in models:
            q=coef[(coef.model==m)&(coef.term==t)]
            row.append(f"{_fnum(q.iloc[0].estimate)}{_stars(q.iloc[0].p_value)} ({_fnum(q.iloc[0].se_dyadic)})" if len(q) else "")
        rows.append(row)
    row=["Dyads"]
    for m,_ in models: row.append(f"{int(diag[diag.model==m].iloc[0]['n']):,}")
    rows.append(row)
    t3=pd.DataFrame(rows,columns=["Variable"]+[x[1] for x in models])
    t3.to_csv(out/"Table3_H1_H2_Regression_Results.csv",index=False)
    note3="Entries are regression coefficients with unordered dyadic actor-overlap robust standard errors in parentheses. H1 models are linear probability models for subsequent first direct coauthorship. H2 models are OLS regressions of log(1 + mean subsequent citation performance). All models require no direct coauthorship through T+2 and include index-year fixed effects and the full control vector. In the continuous specification, ADC enters as log(1 + ADC). In the two-part specification, Any ADC equals 1 for ADC > 0, while the positive-ADC term equals ln(ADC) for positive ADC dyads and 0 for ADC=0 dyads. Publication counts, data-use counts, network-degree measures, and baseline citation measures enter in log(1 + x) form. ICPSR PI status and institutional overlap are all-time controls. * p < .05, ** p < .01, *** p < .001."
    _write_latex_table(t3,out/"Table3_H1_H2_Regression_Results.tex","ADC and subsequent coauthorship and citation performance","tab:h1h2",colfmt="lrrrr",notes=note3)
    (out/"Table3_H1_H2_Regression_Results.md").write_text("### Table 3. H1 and H2 Regression Results\n\n"+_df_to_markdown(t3)+"\n\n*Note.* "+note3+"\n")

    r4=[]
    for lab,est,se,pv,lo,hi in [("H3 a: ADC → first coauthorship",h3.a_path,h3.se_a,h3.p_a,h3.a_path-1.96*h3.se_a,h3.a_path+1.96*h3.se_a),("H3 b: first coauthorship → citation | ADC",h3.b_path,h3.se_b,h3.p_b,h3.b_path-1.96*h3.se_b,h3.b_path+1.96*h3.se_b),("H3 c: total ADC–citation association",h3.total_c,h3.se_total_c,h3.p_total_c,h3.total_c-1.96*h3.se_total_c,h3.total_c+1.96*h3.se_total_c),("H3 c′: direct ADC–citation association",h3.direct_cprime,h3.se_direct_cprime,h3.p_direct_cprime,h3.direct_cprime-1.96*h3.se_direct_cprime,h3.direct_cprime+1.96*h3.se_direct_cprime),("H3 a×b: statistical indirect association",h3.indirect_a_times_b,h3.se_indirect,h3.p_indirect,h3.ci_low_indirect,h3.ci_high_indirect)]:
        r4.append([lab,f"{_fnum(est)}{_stars(pv)}",_fnum(se),f"[{_fnum(lo)}, {_fnum(hi)}]"])
    for model,hyp in [("H4A","H4a"),("H4B","H4b")]:
        for term,lab in [("log1p_adc","ADC"),("log1p_pre_mutual_coauthor_count","Prior mutual coauthors"),("adc_x_mutual","ADC × prior mutual coauthors")]:
            r=coef[(coef.model==model)&(coef.term==term)].iloc[0]
            r4.append([f"{hyp}: {lab}",f"{_fnum(r.estimate)}{_stars(r.p_value)}",_fnum(r.se_dyadic),f"[{_fnum(r.ci_low)}, {_fnum(r.ci_high)}]"])
    t4=pd.DataFrame(r4,columns=["Result","Estimate","SE","95% CI"])
    t4.to_csv(out/"Table4_H3_H4_Results.csv",index=False)
    note4="H3 a×b is interpreted as a statistical indirect association, not a causal mediation effect. H3, H4a, and H4b require dyads to remain non-coauthors through T+2. H4 interaction terms test moderation by prior mutual coauthors. Unordered dyadic actor-overlap robust inference is used throughout. * p < .05, ** p < .01, *** p < .001."
    _write_latex_table(t4,out/"Table4_H3_H4_Results.tex","Statistical indirect association and moderation results","tab:h3h4",colfmt="lrrr",notes=note4)
    (out/"Table4_H3_H4_Results.md").write_text("### Table 4. H3 and H4 Results\n\n"+_df_to_markdown(t4)+"\n\n*Note.* "+note4+"\n")

    combined="\n\n".join([(out/"Table1_Final_Analytic_Samples.md").read_text(),(out/"Table2_Descriptive_Statistics.md").read_text(),(out/"Table3_H1_H2_Regression_Results.md").read_text(),(out/"Table4_H3_H4_Results.md").read_text()])
    (out/"Tables_1_4_Manuscript.md").write_text(combined)

def _clean_axis(ax):
    ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False); ax.tick_params(labelsize=8); ax.grid(False)


def _savefig(fig,out,name):
    fig.savefig(out/f'{name}.pdf',bbox_inches='tight'); fig.savefig(out/f'{name}.png',dpi=600,bbox_inches='tight'); fig.savefig(out/f'{name}.svg',bbox_inches='tight'); plt.close(fig)


def make_publication_figures(out):
    log('publication figures')
    p=pd.read_csv(out/'21_marginal_predictions_H1_H2.csv'); fig,ax=plt.subplots(1,2,figsize=(7.2,3.25))
    z=p[p.model=='H1_CONTINUOUS']; ax[0].plot(z.adc_raw,z.pred_display,color='0.1',lw=1.5); ax[0].fill_between(z.adc_raw,z.ci_low_display,z.ci_high_display,color='0.75',alpha=.55,linewidth=0); ax[0].set_xlabel('Author Data Coupling (ADC)',fontsize=9); ax[0].set_ylabel('Adjusted probability of first coauthorship',fontsize=9); ax[0].set_title('A. Subsequent first coauthorship',loc='left',fontsize=9,fontweight='bold'); ax[0].yaxis.set_major_formatter(PercentFormatter(1.0)); _clean_axis(ax[0])
    z=p[p.model=='H2_CONTINUOUS']; ax[1].plot(z.adc_raw,z.pred_display,color='0.1',lw=1.5); ax[1].fill_between(z.adc_raw,z.ci_low_display,z.ci_high_display,color='0.75',alpha=.55,linewidth=0); ax[1].set_xlabel('Author Data Coupling (ADC)',fontsize=9); ax[1].set_ylabel('Adjusted citation performance',fontsize=9); ax[1].set_title('B. Subsequent citation performance',loc='left',fontsize=9,fontweight='bold'); _clean_axis(ax[1]); fig.subplots_adjust(wspace=.34); _savefig(fig,out,'Figure2_H1_H2_Marginal_Predictions')

    h=pd.read_csv(out/'19_h3_indirect_association.csv').iloc[0]; fig,ax=plt.subplots(1,2,figsize=(7.2,3.05),gridspec_kw={'width_ratios':[1.65,1]}); ax0=ax[0]; ax0.axis('off'); ax0.set_title('A. Path estimates',loc='left',fontsize=9,fontweight='bold')
    for x,y,t in [(.08,.52,'ADC'),(.42,.52,'Subsequent first\ncoauthorship'),(.78,.52,'Subsequent citation\nperformance')]: ax0.text(x,y,t,ha='center',va='center',fontsize=8.5,bbox=dict(boxstyle='round,pad=.35',fc='white',ec='0.35',lw=.8),transform=ax0.transAxes)
    ax0.annotate('',xy=(.34,.52),xytext=(.16,.52),xycoords='axes fraction',arrowprops=dict(arrowstyle='->',lw=1,color='0.25')); ax0.annotate('',xy=(.70,.52),xytext=(.52,.52),xycoords='axes fraction',arrowprops=dict(arrowstyle='->',lw=1,color='0.25'))
    ax0.text(.25,.59,f"a = {h.a_path:.6f}{_stars(h.p_a)}",ha='center',fontsize=8,transform=ax0.transAxes); ax0.text(.61,.59,f"b = {h.b_path:.4f}{_stars(h.p_b)}",ha='center',fontsize=8,transform=ax0.transAxes); ax0.annotate('',xy=(.70,.34),xytext=(.16,.34),xycoords='axes fraction',arrowprops=dict(arrowstyle='->',lw=.9,color='0.45')); ax0.text(.43,.23,f"Total c = {h.total_c:.4f}\nDirect c′ = {h.direct_cprime:.4f}",ha='center',fontsize=8,transform=ax0.transAxes)
    ax1=ax[1]; ax1.set_title('B. Statistical indirect association',loc='left',fontsize=9,fontweight='bold'); est=h.indirect_a_times_b; lo=h.ci_low_indirect; hi=h.ci_high_indirect; ax1.errorbar([est],[0],xerr=[[est-lo],[hi-est]],fmt='o',color='0.1',ecolor='0.1',capsize=3,lw=1.1); ax1.axvline(0,color='0.5',ls='--',lw=.8); ax1.set_yticks([]); ax1.set_ylim(-.5,.5); ax1.set_xlabel('a × b estimate (95% CI)',fontsize=9); _clean_axis(ax1); ax1.text(est,0.15,f'{est:.6f}\n[{lo:.6f}, {hi:.6f}]',ha='center',va='bottom',fontsize=8); fig.subplots_adjust(wspace=.32); _savefig(fig,out,'Figure3_H3_Indirect_Association')

    p=pd.read_csv(out/'22_marginal_predictions_H4.csv'); fig,ax=plt.subplots(1,2,figsize=(7.2,3.35)); styles=['-','--',':']
    for a,model,title,ylabel in [(ax[0],'H4A','A. Subsequent first coauthorship','Adjusted probability of first coauthorship'),(ax[1],'H4B','B. Subsequent citation performance','Adjusted citation performance')]:
        for ls,(lab,z) in zip(styles,p[p.model==model].groupby('mutual_level_label',sort=False)):
            a.plot(z.adc_raw,z.pred_display,color='0.15',ls=ls,lw=1.4,label=lab); a.fill_between(z.adc_raw,z.ci_low_display,z.ci_high_display,color='0.82',alpha=.22,linewidth=0)
        a.set_xlabel('Author Data Coupling (ADC)',fontsize=9); a.set_ylabel(ylabel,fontsize=9); a.set_title(title,loc='left',fontsize=9,fontweight='bold');
        if model=='H4A': a.yaxis.set_major_formatter(PercentFormatter(1.0))
        _clean_axis(a)
    ax[1].legend(frameon=False,fontsize=7,title='Prior mutual coauthors',title_fontsize=7,loc='best'); fig.subplots_adjust(wspace=.36); _savefig(fig,out,'Figure4_H4_Marginal_Interactions')

    cf=pd.read_csv(out/'07_main_coefficients.csv'); fig,ax=plt.subplots(1,2,figsize=(7.2,3.35))
    specs=[(ax[0],[('H1_CONTINUOUS','log1p_adc','H1: log(1 + ADC)'),('H1_TWOPART','coupling_any','H1: any ADC'),('H1_TWOPART','positive_log_adc','H1: positive strength')],'A. Coauthorship models',100,'Coefficient (percentage points)'),(ax[1],[('H2_CONTINUOUS','log1p_adc','H2: log(1 + ADC)'),('H2_TWOPART','coupling_any','H2: any ADC'),('H2_TWOPART','positive_log_adc','H2: positive strength')],'B. Citation models',1,'Coefficient')]
    for a,items,title,mult,xlab in specs:
        ys=np.arange(len(items))[::-1]
        for y,(m,t,lab) in zip(ys,items):
            r=cf[(cf.model==m)&(cf.term==t)].iloc[0]; e=r.estimate*mult; lo=r.ci_low*mult; hi=r.ci_high*mult; a.errorbar(e,y,xerr=[[e-lo],[hi-e]],fmt='o',color='0.1',ecolor='0.1',capsize=3,lw=1)
        a.axvline(0,color='0.5',ls='--',lw=.8); a.set_yticks(ys); a.set_yticklabels([x[2] for x in items],fontsize=8); a.set_xlabel(xlab,fontsize=9); a.set_title(title,loc='left',fontsize=9,fontweight='bold'); _clean_axis(a)
    fig.subplots_adjust(wspace=.5); _savefig(fig,out,'FigureS1_H1_H2_Coefficients')

    fig,ax=plt.subplots(1,2,figsize=(7.2,3.35))
    for a,model,title,mult,xlab in [(ax[0],'H4A','A. H4a coauthorship',100,'Coefficient (percentage points)'),(ax[1],'H4B','B. H4b citation',1,'Coefficient')]:
        items=[('log1p_adc','ADC'),('log1p_pre_mutual_coauthor_count','Prior mutual coauthors'),('adc_x_mutual','ADC × mutual coauthors')]; ys=np.arange(3)[::-1]
        for y,(t,lab) in zip(ys,items):
            r=cf[(cf.model==model)&(cf.term==t)].iloc[0]; e=r.estimate*mult; lo=r.ci_low*mult; hi=r.ci_high*mult; a.errorbar(e,y,xerr=[[e-lo],[hi-e]],fmt='o',color='0.1',ecolor='0.1',capsize=3,lw=1)
        a.axvline(0,color='0.5',ls='--',lw=.8); a.set_yticks(ys); a.set_yticklabels([x[1] for x in items],fontsize=8); a.set_xlabel(xlab,fontsize=9); a.set_title(title,loc='left',fontsize=9,fontweight='bold'); _clean_axis(a)
    fig.subplots_adjust(wspace=.55); _savefig(fig,out,'FigureS2_H4_Coefficients')

    captions='''Figure 2. Marginal predictions for the primary continuous ADC specifications. Panel A shows adjusted predicted probability of subsequent first direct coauthorship from the H1 linear probability model. Panel B shows adjusted subsequent citation performance from the H2 model after back-transforming predictions from the log(1 + outcome) scale. ADC is displayed from 0 to the 95th percentile of the corresponding analytic sample. Shaded bands are 95% confidence intervals based on the dyadic-robust coefficient covariance matrix.\n\nFigure 3. Statistical indirect association through subsequent first coauthorship. Panel A displays the estimated a and b paths and the total (c) and direct (c′) ADC–citation associations. Panel B displays the a×b statistical indirect association and its 95% confidence interval. The indirect association is not interpreted as a causal mediation effect.\n\nFigure 4. Moderation by prior mutual coauthors. Lines show adjusted predictions over ADC at three observed moderator levels: no prior mutual coauthors, the median among positive counts, and the 90th percentile among positive counts. Panel A corresponds to H4a and Panel B to H4b. Shaded bands are 95% confidence intervals based on the dyadic-robust coefficient covariance matrix.\n'''
    (out/'Figure_Captions.txt').write_text(captions)


def make_results_assets(c,out):
    generate_marginal_predictions(c,out); make_publication_tables(out); make_publication_figures(out)
    (out/'RESULTS_ASSETS_README.txt').write_text('''One-pass manuscript outputs generated from the same final v4.5 temporal/complete-case analysis run.\n\nMain text: Figure 2 H1/H2 marginal predictions; Figure 3 H3 statistical indirect-association decomposition; Figure 4 H4 marginal interaction plots; Tables 1-4 in CSV and LaTeX.\n\nSupplement: Figure S1 H1/H2 coefficient plots; Figure S2 H4 coefficient plots.\n\nPredictions are anchored at the observed model-sample outcome and predictor means while varying focal predictors, which is algebraically consistent with averaging the index-year within-estimator predictions. Confidence bands propagate the unordered dyadic actor-overlap robust coefficient covariance. Citation predictions are back-transformed from the fitted log(1 + citation outcome) scale.\n''')

def write_outputs_readme(out):
    txt='''ADC zero-inclusive outputs v4.5 — final temporal/complete-case design\n\nBaseline citation means are not imputed; genuine zeros remain eligible. Institutional overlap is missing when either researcher lacks institution records, and model-complete samples exclude those dyads. ADC=0 matching and all H1-H4 analyses require no direct coauthorship through T+2. H2, H3, and H4b additionally require an observed T+3:T+7 citation outcome.\n\nLarge intermediates are scratch-only.\n\n00_manifest.json: design/configuration\n01_input_schema.csv: schema audit (includes PI and institution sources)\n02_positive_counts_by_year.csv: positive ADC cohorts\n03_zero_match_qc_by_year.csv: pseudo-T zero matching success\n04_combined_sample_qc.csv: combined sample counts/rates\n05_variable_descriptives.csv: descriptive statistics\n06_missingness.csv: variable missingness\n07_main_coefficients.csv: all model coefficients\n08_main_model_diagnostics.csv: model N/authors/within-R2\n09_key_results.csv: focal coefficients\n10_followup_qc_by_year.csv: cohort outcome/topic coverage\n11_paper_variable_dictionary.csv: manuscript variable definitions\n12_paper_descriptives_model_scale.csv: model-scale descriptives\n13_paper_descriptives_raw_scale.csv: raw-scale descriptives\n14_paper_table1_H1_H2.csv: manuscript-ready H1/H2 descriptive subset\n15_paper_descriptives_by_coupling_status.csv: ADC=0 vs ADC>0 descriptives\n16_paper_sample_flow.csv: sample sizes/coverage\n17_ever_controls_source_qc.csv: source coverage for all-time PI/institution controls\n18_ever_controls_sample_qc.csv: PI/institution-control distributions by analytic sample\n19_h3_indirect_association.csv: same-sample H3 a-path, b-path, direct, total, and a*b indirect association with dyadic-robust delta-method CI\n\nNew v4.3 model controls:\n- ever_pi_count: 0, 1, or 2 dyad members recovered from the legacy matched-person PI intermediate.\n- ever_institution_overlap: 1 if both researchers have institution records and ever share at least one observed institution ID; 0 if both are observed with no overlap; missing if either researcher lacks institution data.\n\nBoth are treated as all-time controls. PI status is recovered from the prior matched-person PI intermediate; institution overlap has no usable dyad-aligned timing. They are not interpreted as pre-index covariates. Missing institutional coverage is not coded as no overlap.\n\nNew v4.4 H3 analysis:\n- H3_TOTAL estimates the ADC-citation association on the H3 sample.\n- H3_A_PATH estimates ADC -> subsequent first coauthorship on the same H3 sample.\n- H3_PATH estimates citation performance on ADC + subsequent first coauthorship on the same H3 sample.\n- 19_h3_indirect_association.csv reports a*b and a 95% CI using a joint dyadic actor-overlap robust delta method.\n- Interpret a*b as a statistical indirect association, not a causal mediation effect.\n'''
    (out/'README_outputs.txt').write_text(txt)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--output-dir',default=str(DEFAULT_OUT))
    p.add_argument('--scratch')
    p.add_argument('--threads',type=int,default=28)
    p.add_argument('--memory-gb',type=int,default=320)
    p.add_argument('--resume-zero-dir',default=None,help='directory containing completed zero_YYYY.parquet files')
    p.add_argument('--checkpoint-zero-dir',default=None,help='optional persistent directory for per-year zero checkpoints')
    args=p.parse_args()
    validate_inputs(); out=Path(args.output_dir); out.mkdir(parents=True,exist_ok=True); scratch=scratch_dir(args.scratch); tmp=scratch/'duckdb_tmp'; tmp.mkdir(exist_ok=True)
    manifest(out,scratch,args); write_outputs_readme(out)
    c=connect(scratch/'adc_zero.duckdb',tmp,args.threads,args.memory_gb)
    try:
        schema_report(c,out); source_views(c); positive_counts(c,out)
        ay=build_author_index(c,scratch)
        prepare_matching_lookups(c)
        zd=build_zero_controls(c,ay,scratch,out,args.resume_zero_dir,args.checkpoint_zero_dir)
        keys=build_keys(c,zd,scratch)
        cov=attach_covariates(c,keys,ay,scratch); md=add_mutual(c,cov,scratch); ad=add_topic(c,md,scratch)
        prepare_ever_status_lookups(c,scratch,out)
        ad43=add_ever_controls(c,ad,scratch,out)
        save_qc(c,ad43,out); paper_descriptives(c,ad43,out); analytic_sample_coupling_descriptives(c,ad43,out); run_models(c,ad43,out); make_results_assets(c,out); log('DONE')
    finally:
        c.close(); shutil.rmtree(scratch,ignore_errors=True)

if __name__=='__main__': main()
