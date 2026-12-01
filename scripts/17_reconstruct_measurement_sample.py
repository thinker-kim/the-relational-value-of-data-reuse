#!/usr/bin/env python3
"""Restore original ADC+ABC analytic rows without modifying any v45 results.

Reuse the exact saved ABC zero-matching files; use the installed, repaired ABC
function and the actual v4.5 engine. Derive adjusted exposure on those same rows.
"""
import argparse, ast, sys, os, json, shutil, gc, inspect
from pathlib import Path
import pandas as pd
import pyarrow.parquet as pq
from measurement_common import *


def inputs_and_checkpoints():
    staging=ROOT/'staging/v45_inputs'
    paths=[RUNNER,LEGACY,ROOT/'scripts/common.py',Path(__file__),Path(__file__).with_name('measurement_common.py'),TP,STUDY,POS,EVID,
           ROOT/'derived/abc/author_references.parquet',ROOT/'manifests/thirdparty_qc.json',
           ABC/'02_positive_counts_by_year.csv',ABC/'03_zero_match_qc_by_year.csv',ABC/'04_combined_sample_qc.csv',
           ABC/'07_main_coefficients.csv',ABC/'08_main_model_diagnostics.csv']
    paths += [staging/x for x in ['12_final_adc_analysis_extended.parquet','04_author_paper_year.parquet','05_paper_normalized_c5.parquet','01_dataset_long.parquet','07_coauthor_first_year.parquet','paper_topics.csv','08_pi_author_study_release.parquet','author_institutions.csv']]
    assert_files(paths)
    for stage in ['citation_metrics','v45_adapter','v45_abc','thirdparty_evidence']:
        assert_files([ROOT/f'manifests/.optimized_done_{stage}'])
    qc=json.loads((ROOT/'manifests/thirdparty_qc.json').read_text())
    for k in ['original_mismatch','invalid_adjusted','invalid_keys','duplicate_keys']:
        if qc.get(k)!=0: raise RuntimeError(f'Third-party input QC failed: {k}={qc.get(k)}')
    if qc.get('pairs')!=qc.get('expected_pairs'): raise RuntimeError('Third-party count mismatch')
    z=pd.read_csv(ABC/'03_zero_match_qc_by_year.csv')
    if z.index_year.duplicated().any(): raise RuntimeError('Duplicate checkpoint years in prior QC')
    expected={f'zero_{int(r.index_year)}.parquet':int(r.n_zero_matched) for r in z.itertuples()}
    actual={p.name:p for p in ZERO.glob('zero_*.parquet')}
    if set(actual)!=set(expected): raise RuntimeError(f'ABC checkpoints missing or extra: {set(actual)^set(expected)}')
    for name,n in expected.items():
        p=actual[name]
        if pq.ParquetFile(p).metadata.num_rows != n: raise RuntimeError(f'Checkpoint count mismatch: {p}')
    log(f'All {len(actual)} original ABC zero checkpoints verified ({sum(expected.values()):,} rows)')
    return paths+list(actual.values()), sorted(int(y) for y in z.index_year)


def load_abc_engine():
    # Execute only the setup/ABC wrapper of the actual installed runner. Do not run
    # its main() or its standard output-directory assignments. Fail closed if the
    # source differs from the known structure. No source file is edited.
    source=RUNNER.read_text(); tree=ast.parse(source)
    cutoff=[]
    for node in tree.body:
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='out' for t in node.targets):
            text=ast.get_source_segment(source,node)
            if "results/v45_" in text: cutoff.append(node.lineno)
    if len(cutoff)!=1 or not source.rstrip().endswith('v.main()'):
        raise RuntimeError('Installed runner layout changed; cannot safely extract ABC setup')
    prefix='\n'.join(source.splitlines()[:cutoff[0]-1])+'\n'
    if "mask=missing" not in prefix or "log1p_abc_observed" not in prefix:
        raise RuntimeError('Expected repaired ABC NULL masking not found in installed runner')
    if prefix.count('@njit(cache=True)')==1:
        prefix=prefix.replace('@njit(cache=True)','@njit(cache=False)')
    elif '@njit(cache=False)' not in prefix:
        raise RuntimeError('Unexpected ABC Numba decorator')
    old=sys.argv[:]
    env={'__name__':'__main__','__file__':str(RUNNER)}
    try:
        sys.argv=[str(RUNNER),'--mode','abc']
        exec(compile(prefix,str(RUNNER),'exec'),env,env)
    finally: sys.argv=old
    v=env['v']
    if list(v.CONTROLS)!=CONTROLS: raise RuntimeError(f'Current model controls differ: {v.CONTROLS}')
    if v.FINAL != ROOT/'staging/v45_inputs/12_final_adc_analysis_extended.parquet': raise RuntimeError('Unexpected positive exposure input')
    for name in ['source_views','build_author_index','prepare_matching_lookups','build_keys','attach_covariates','add_mutual','add_topic','prepare_ever_status_lookups','add_ever_controls','connect','validate_inputs']:
        if not callable(getattr(v,name,None)): raise RuntimeError('Engine missing '+name)
    return v


def prepare(args):
    paths,years=inputs_and_checkpoints(); sig=signature(paths)
    v=load_abc_engine(); v.validate_inputs()
    log('Actual ABC setup and model controls validated; no existing source edited')
    if args.preflight: return
    if CACHE.exists():
        if not (CACHE/'READY.json').is_file(): raise RuntimeError(f'Incomplete cache exists: {CACHE}; rename it before retrying')
        c=connect(args.threads,args.mem)
        try: use_cache(c)
        finally: c.close()
        return
    job=str(os.getenv('SLURM_JOB_ID',os.getpid()))
    work=ROOT/'staging'/f'measurement_validation_work_{job}'
    pending=ROOT/'staging'/f'measurement_validation_cache_pending_{job}'
    if work.exists() or pending.exists(): raise RuntimeError('Work path already exists; refusing to overwrite')
    work.mkdir(parents=True); pending.mkdir(parents=True); tmp=work/'duckdb_tmp'; tmp.mkdir()
    audit=OUT/'reconstruction'; audit.mkdir(parents=True,exist_ok=True)
    c=None; ok=False
    try:
        c=v.connect(work/'measurement.duckdb',tmp,args.threads,args.mem)
        v.schema_report(c,audit); v.source_views(c); v.positive_counts(c,audit)
        ay=v.build_author_index(c,work); v.prepare_matching_lookups(c)
        # The saved checkpoints are already complete and validated. Do not rematch.
        keys=v.build_keys(c,ZERO,work)
        cov=v.attach_covariates(c,keys,ay,work); md=v.add_mutual(c,cov,work); ad=v.add_topic(c,md,work)
        v.prepare_ever_status_lookups(c,work,audit)
        adabc=v.add_ever_controls(c,ad,work,audit)
        parts=sorted(adabc.glob('part_*.parquet'))
        if sorted(int(p.stem.split('_')[-1]) for p in parts)!=years: raise RuntimeError('Reconstructed year coverage differs')
        c.execute(f'CREATE OR REPLACE VIEW measurement_tp AS SELECT * FROM {src(TP)}')
        qcrows=[]; total=0
        for fi in parts:
            yr=int(fi.stem.split('_')[-1]); n=pq.ParquetFile(fi).metadata.num_rows
            missing=set(REQUIRED)-set(pq.ParquetFile(fi).schema_arrow.names)
            if missing: raise RuntimeError(f'{fi}: missing {missing}')
            # Do not join a matched zero to the original positive table even if it
            # becomes positive later. Original sampled zeros are zero by design.
            cols=','.join('d.'+ident(x) for x in REQUIRED)
            sql=f"""WITH linked AS (
              SELECT {cols}, a.author1_id IS NOT NULL AS tp_matched,
                a.original_adc AS tp_original_adc,
                CASE WHEN d.is_sampled_zero=1 THEN 0.0 ELSE a.adjusted_adc::DOUBLE END AS adc_adjusted,
                CASE WHEN d.is_sampled_zero=1 THEN 0 ELSE a.unknown_evidence_pairs END AS unknown_evidence_pairs,
                CASE WHEN d.is_sampled_zero=1 THEN 0 ELSE a.observed_lower_bound END AS observed_lower_bound
              FROM {src(fi)} d LEFT JOIN measurement_tp a
              ON d.is_sampled_zero=0 AND d.author1_id=a.author1_id AND d.author2_id=a.author2_id
              AND d.index_year=a.index_year AND a.index_year={yr}
            ) SELECT *, LN(1+adc_adjusted) AS {ADJ},
              CASE WHEN adc_adjusted IS NULL THEN NULL WHEN adc_adjusted>0 THEN 1 ELSE 0 END AS adjusted_coupling_any,
              CASE WHEN is_sampled_zero=1 THEN 'original_matched_zero'
                   WHEN adc_adjusted IS NULL THEN 'adjusted_unknown'
                   WHEN adc_adjusted=0 THEN 'adjusted_to_zero'
                   ELSE 'adjusted_positive' END AS adc_origin
              FROM linked"""
            target=pending/fi.name
            c.execute(f'COPY ({sql}) TO {q(target)} (FORMAT PARQUET,COMPRESSION ZSTD)')
            # Check every required numeric column for NaN/Inf (SQL NULL is allowed).
            numeric=[x for x in REQUIRED+EXTRA if x not in ['author1_id','author2_id','adc_origin']]
            invalid=' OR '.join(f'({ident(x)} IS NOT NULL AND NOT isfinite(CAST({ident(x)} AS DOUBLE)))' for x in numeric)
            r=c.execute(f"""SELECT COUNT(*),
                COUNT(*) FILTER(WHERE is_sampled_zero=0 AND (NOT tp_matched OR tp_original_adc IS DISTINCT FROM adc)),
                COUNT(*) FILTER(WHERE adc_adjusted<0 OR adc_adjusted>adc),
                COUNT(*) FILTER(WHERE ({invalid})),
                COUNT(*) FILTER(WHERE author1_id IS NULL OR author2_id IS NULL OR author1_id=author2_id OR index_year IS NULL OR is_sampled_zero IS NULL OR is_sampled_zero NOT IN (0,1) OR adc IS NULL OR adc<0 OR (is_sampled_zero=1 AND adc<>0) OR (is_sampled_zero=0 AND adc<=0)),
                COUNT(*) FILTER(WHERE adc_adjusted IS NULL)
                FROM {src(target)}""").fetchone()
            if r[0]!=n or any(r[1:5]): raise RuntimeError(f'Join/finite/key QC failed in {yr}: {r}; source n={n}')
            qcrows.append([yr,n,*r[1:]]); total+=n; log(f'Cached {yr}: {n:,} rows; adjusted missing={r[5]:,}')
        expected=int(pd.read_csv(ABC/'04_combined_sample_qc.csv').n_rows.iloc[0])
        if total!=expected: raise RuntimeError(f'ABC total row count mismatch: {total} != {expected}')
        csv(pd.DataFrame(qcrows,columns=['index_year','n_rows','unmatched_or_original_mismatch','invalid_adjusted','nonfinite','invalid_keys','adjusted_missing']),audit/'cache_qc_by_year.csv')
        if signature(paths)!=sig: raise RuntimeError('Inputs changed during reconstruction')
        # Rename only our own new cache. Never overwrite a previous cache.
        pending.rename(CACHE)
        finalparts=sorted(CACHE.glob('part_*.parquet'))
        atomic_json(CACHE/'READY.json',{'n_rows':total,'parts':[x.name for x in finalparts],'inputs':sig,'cache_files':signature(finalparts),'sample':'exact saved ABC matching; original exposure plus third-party adjustment on identical rows'})
        ok=True; log(f'PASS: sample reconstruction complete: {total:,} rows')
    finally:
        if c is not None: c.close()
        # Only these uniquely named scratch directories are removed. Existing v45
        # scratch/results/checkpoints and source inputs are never removed.
        shutil.rmtree(work,ignore_errors=True)
        if pending.exists(): shutil.rmtree(pending,ignore_errors=True)
        if not ok: log('Preparation failed; previous results unchanged; inspect job log.')


if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--threads',type=int,default=16); p.add_argument('--mem',type=int,default=170); p.add_argument('--preflight',action='store_true'); prepare(p.parse_args())
