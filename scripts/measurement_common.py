"""Shared paths and utilities for the separate ADC measurement-validation job."""
from pathlib import Path
import os, json, time, hashlib

ROOT = Path(os.environ.get('ADC_ROOT', str(Path(__file__).resolve().parents[1]))).resolve()
OUT = ROOT/'results/measurement_validation'
CACHE = ROOT/'staging/measurement_validation_cache'
ABC = ROOT/'results/v45_abc'
ZERO = ROOT/'staging/zero_checkpoints_abc'
RUNNER = ROOT/'scripts/15_run_hypothesis_models.py'
LEGACY = ROOT/'reference_v45/model_engine.py'
TP = ROOT/'robustness/thirdparty_adc_by_pair.parquet'
STUDY = ROOT/'robustness/thirdparty_study_contribution.parquet'
POS = ROOT/'derived/adc/positive_dyads.parquet'
EVID = ROOT/'derived/adc/author_ref_study.parquet'
TOPIC = 'pre5_topic_cosine'
BIB = 'log1p_abc_observed'
ADC = 'log1p_adc'
ADJ = 'log1p_adc_adjusted'
BASE = [
    'log1p_min_baseline_recent_publication_count','log1p_gap_baseline_recent_publication_count',
    'log1p_mean_baseline_mncs_primary','log1p_gap_baseline_mncs_primary',
    'log1p_min_prior_data_citing_paper_count','log1p_gap_prior_data_citing_paper_count',
    'log1p_min_pre_coauthor_degree','log1p_gap_pre_coauthor_degree',
    'log1p_min_pre_coupled_dyad_degree','log1p_gap_pre_coupled_dyad_degree',
    'min_career_age_at_index','gap_career_age_at_index','ever_pi_count','ever_institution_overlap'
]
CONTROLS = BASE[:12]+[TOPIC]+BASE[12:]+[BIB]
OUTCOMES = {'H1':('newco_main','risk_h1=1'), 'H2':('log1p_mean_post_mncs_primary','risk_h2=1 AND citation_eligible=1')}
RAW = [
    'adc','abc_observed','coupling_any','newco_main','mean_post_mncs_primary',
    'pre_mutual_coauthor_count','has_pre_mutual_coauthor',TOPIC,
    'min_baseline_recent_publication_count','gap_baseline_recent_publication_count',
    'mean_baseline_mncs_primary','gap_baseline_mncs_primary',
    'min_prior_data_citing_paper_count','gap_prior_data_citing_paper_count',
    'min_pre_coauthor_degree','gap_pre_coauthor_degree',
    'min_pre_coupled_dyad_degree','gap_pre_coupled_dyad_degree',
    'min_career_age_at_index','gap_career_age_at_index','ever_pi_count',
    'any_ever_icpsr_pi','both_ever_icpsr_pi','ever_institution_overlap'
]
MODEL = list(dict.fromkeys([ADC,'coupling_any','newco_main','log1p_mean_post_mncs_primary','log1p_pre_mutual_coauthor_count']+CONTROLS))
REQUIRED = list(dict.fromkeys(['author1_id','author2_id','index_year','is_sampled_zero','risk_h1','risk_h2','citation_eligible']+RAW+MODEL))
EXTRA = ['adc_adjusted',ADJ,'adjusted_coupling_any','adc_origin','unknown_evidence_pairs','observed_lower_bound']


def log(s): print(time.strftime('%F %T'), s, flush=True)
def q(s): return "'"+str(s).replace("'","''")+"'"
def ident(s): return '"'+s.replace('"','""')+'"'
def src(p): return f'read_parquet({q(p)})'
def finite(v): return f'({ident(v)} IS NOT NULL AND isfinite(CAST({ident(v)} AS DOUBLE)))'
def complete(vs): return ' AND '.join(finite(x) for x in dict.fromkeys(vs)) or 'TRUE'
def sample_where(h, adjusted=False):
    y,w=OUTCOMES[h]
    return f'({w}) AND '+complete([y,ADC]+CONTROLS+([ADJ] if adjusted else []))
def atomic_json(path,obj):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+'.tmp'); tmp.write_text(json.dumps(obj,indent=2,default=str,allow_nan=False)+'\n'); tmp.replace(path)
def csv(df,path):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+'.tmp'); df.to_csv(tmp,index=False); tmp.replace(path)
def assert_files(paths):
    absent=[str(p) for p in paths if not Path(p).is_file() or Path(p).stat().st_size==0]
    if absent: raise FileNotFoundError('Missing or empty inputs: '+repr(absent))
def signature(paths):
    out={}
    for p in sorted(set(map(Path,paths))):
        st=p.stat(); row={'size':st.st_size,'mtime_ns':st.st_mtime_ns}
        if p.suffix in ('.py','.csv','.json') and st.st_size<10_000_000:
            row['sha256']=hashlib.sha256(p.read_bytes()).hexdigest()
        out[str(p)]=row
    return out

def connect(threads=12,mem=120):
    import duckdb
    tmp=Path(os.environ.get('ADC_MEASUREMENT_TMPDIR',str(ROOT/'staging/measurement_validation_spill')))
    tmp.mkdir(parents=True,exist_ok=True)
    c=duckdb.connect(); c.execute(f'SET threads={int(threads)}'); c.execute(f"SET memory_limit='{int(mem)}GB'")
    c.execute(f'SET temp_directory={q(tmp)}'); c.execute('SET preserve_insertion_order=false'); return c

def use_cache(c):
    import pandas as pd
    ready=CACHE/'READY.json'
    if not ready.is_file(): raise RuntimeError('Sample cache not ready: '+str(ready))
    meta=json.loads(ready.read_text()); inputs=meta['inputs']
    if signature([Path(x) for x in inputs]) != inputs:
        raise RuntimeError('Upstream inputs changed; cache cannot be reused. Preserve/rename old cache and rerun preparation.')
    parts=sorted(CACHE.glob('part_*.parquet'))
    if [p.name for p in parts]!=meta['parts']: raise RuntimeError('Cache partition list differs from READY.json')
    if signature(parts)!=meta['cache_files']: raise RuntimeError('Cached partitions changed; refuse to use')
    c.execute(f'CREATE OR REPLACE VIEW validation AS SELECT * FROM {src(CACHE/"part_*.parquet")}')
    cols={x[0] for x in c.execute('DESCRIBE validation').fetchall()}
    if not set(REQUIRED+EXTRA)<=cols: raise RuntimeError(f'Missing cache columns: {set(REQUIRED+EXTRA)-cols}')
    n=c.execute('SELECT COUNT(*) FROM validation').fetchone()[0]
    if n!=meta['n_rows']: raise RuntimeError(f'Cache row mismatch: {n} vs {meta["n_rows"]}')
    log(f'Validated sample cache: {n:,} rows, {len(parts)} partitions')
    return meta


def stage_inputs(code):
    return signature([Path(code),Path(__file__),CACHE/'READY.json'])


def stage_ready(name,code):
    marker=OUT/(name+'_complete.json')
    if not marker.exists():return False
    try:
        d=json.loads(marker.read_text())
        return d.get('status')=='complete' and d.get('inputs')==stage_inputs(code) and signature([Path(x) for x in d['outputs']])==d['outputs']
    except (KeyError,ValueError,OSError):return False


def finish_stage(name,code,files,**details):
    files=[Path(p) for p in files if Path(p).is_file()]
    if not files:raise RuntimeError('No stage outputs')
    atomic_json(OUT/(name+'_complete.json'),dict(status='complete',inputs=stage_inputs(code),outputs=signature(files),**details))
