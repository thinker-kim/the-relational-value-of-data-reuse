#!/usr/bin/env python3
"""Execute the actual v4.5 engine on NEW-derived data, optional observed-reference ABC control."""
import argparse,importlib.util,sys,os,gc
from pathlib import Path
from common import P,log
ap=argparse.ArgumentParser();ap.add_argument('--mode',choices=['baseline','abc','thirdparty','combined','strict5'],required=True);ap.add_argument('--positive-file');args=ap.parse_args()
root=P('staging/v45_inputs')
file=P('reference_v45/model_engine.py')
spec=importlib.util.spec_from_file_location('adc_v45',file);v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
v.ADC_OUT=root;v.FINAL=Path(args.positive_file) if args.positive_file else root/'12_final_adc_analysis_extended.parquet'
v.AP=root/'04_author_paper_year.parquet';v.PN=root/('05_paper_normalized_strict5.parquet' if args.mode=='strict5' else '05_paper_normalized_c5.parquet')
v.DL=root/'01_dataset_long.parquet';v.COAUTH=root/'07_coauthor_first_year.parquet'
v.TOPIC_CSV=root/'paper_topics.csv';v.PI_FILE=root/'08_pi_author_study_release.parquet'
v.INSTITUTION_FILE=root/'author_institutions.csv'
if args.mode in ('abc','combined'):
 import pandas as pd,numpy as np,duckdb,pyarrow as pa,pyarrow.parquet as pq
 from scipy.sparse import csr_matrix
 try:
  from numba import njit
 except ImportError as e:
  raise SystemExit('numba is required for observed ABC scoring: install in environment') from e
 @njit(cache=True)
 def calc(indptr,indices,data,ai,bi):
  n=len(ai);z=np.full(n,np.nan,np.float64)
  for k in range(n):
   a=ai[k];b=bi[k]
   if a<0 or b<0:continue
   p=indptr[a];pe=indptr[a+1];q=indptr[b];qe=indptr[b+1];s=0.
   if p==pe or q==qe:continue
   while p<pe and q<qe:
    if indices[p]==indices[q]:
     s+=min(data[p],data[q]);p+=1;q+=1
    elif indices[p]<indices[q]:p+=1
    else:q+=1
   z[k]=s
  return z
 original=v.add_ever_controls
 def patched(c,adir,scratch,out):
  old=original(c,adir,scratch,out)
  new=scratch/'analysis_with_abc';new.mkdir(exist_ok=True)
  refs=P('derived/abc/author_references.parquet')
  assert refs.exists(),refs
  for fi in sorted(old.glob('part_*.parquet')):
   yr=int(fi.stem.rsplit('_',1)[1]);log(f'ABC year={yr}')
   # Author-specific count for each referenced work during pre-index 5 years.
   z=c.execute(f'''SELECT authorid,referenced_paperid,COUNT(DISTINCT paperid)::DOUBLE freq
     FROM read_parquet('{v.esc(refs)}') WHERE year BETWEEN {yr-5} AND {yr-1}
     GROUP BY 1,2''').fetchdf()
   frame=pq.read_table(fi);names=frame.column_names
   a=frame['author1_id'].to_pandas().astype(str);b=frame['author2_id'].to_pandas().astype(str)
   if len(z):
    ai,authors=pd.factorize(z.authorid.astype(str),sort=True)
    ri,rs=pd.factorize(z.referenced_paperid.astype(str),sort=True)
    mat=csr_matrix((z.freq.to_numpy(np.float64),(ai,ri)),shape=(len(authors),len(rs)))
    mat.sum_duplicates();mat.sort_indices()
    al=pd.Index(authors).get_indexer(a);bl=pd.Index(authors).get_indexer(b)
    score=calc(mat.indptr,mat.indices,mat.data,al.astype(np.int64),bl.astype(np.int64))
   else:score=np.full(len(a),np.nan)
   # Numeric 0 means no overlapping OBSERVED references; no observed references for either author -> NA.
   if np.isinf(score).any() or np.any(score < 0):
       raise ValueError('Invalid ABC score: infinite or negative')
   missing = np.isnan(score)
   log(f'ABC QC year={yr}: rows={len(score)}, missing={missing.sum()}, observed={(~missing).sum()}, zero={(score == 0).sum()}')
   tbl=frame.append_column('abc_observed', pa.array(score, mask=missing))
   tbl=tbl.append_column('log1p_abc_observed', pa.array(np.log1p(score), mask=missing))
   pq.write_table(tbl,new/fi.name,compression='zstd')
   del frame,tbl,a,b,z,score;gc.collect()
  return new
 v.add_ever_controls=patched
 v.CONTROLS=v.CONTROLS+['log1p_abc_observed']

if args.mode in ('thirdparty','combined'):
 import numpy as np
 import pyarrow as pa,pyarrow.parquet as pq
 import pandas as pd
 original_third=v.add_ever_controls
 def with_thirdparty(c,adir,scratch,out):
  old=original_third(c,adir,scratch,out)
  corrected=scratch/'analysis_thirdparty';corrected.mkdir(exist_ok=True)
  t=P('robustness/thirdparty_adc_by_pair.parquet');assert t.exists(),t
  c.execute(f"CREATE OR REPLACE VIEW thirdparty_adjusted AS SELECT * FROM read_parquet('{v.esc(t)}')")
  for fi in sorted(old.glob('part_*.parquet')):
   target=corrected/fi.name
   # Preserve baseline matched zeros and original pseudo-index T. Replace only exposure.
   # Missing third-party source evidence remains NULL and is excluded model-specifically.
   c.execute(f"""COPY (
      WITH matched AS (SELECT d.*,
       CASE WHEN d.coupling_any=0 THEN 0.0 ELSE a.adjusted_adc END adc_new
       FROM read_parquet('{v.esc(fi)}') d
       LEFT JOIN thirdparty_adjusted a ON d.author1_id=a.author1_id
             AND d.author2_id=a.author2_id AND d.index_year=a.index_year)
      SELECT * EXCLUDE(adc,log1p_adc,coupling_any,is_sampled_zero,adc_new),
        adc_new AS adc,
        CASE WHEN adc_new IS NOT NULL THEN LN(1+adc_new) END log1p_adc,
        CASE WHEN adc_new IS NULL THEN NULL WHEN adc_new>0 THEN 1 ELSE 0 END coupling_any,
        is_sampled_zero
      FROM matched
     ) TO '{v.esc(target)}' (FORMAT PARQUET,COMPRESSION ZSTD)""")
  return corrected
 v.add_ever_controls=with_thirdparty
# The v4.5 source code performs its standard matched zero selection, models, descriptives and publication plots.
out=P('results/v45_'+args.mode)
scratch=P('staging/v45_scratch_'+args.mode)
zero=P('staging/zero_checkpoints_'+args.mode)
for p in (out,scratch,zero):p.mkdir(parents=True,exist_ok=True)
sys.argv=[str(file),'--output-dir',str(out),'--scratch',str(scratch),'--checkpoint-zero-dir',str(zero),'--threads',os.environ.get('ADC_MODEL_THREADS','16'),'--memory-gb',os.environ.get('ADC_MODEL_MEMORY_GB','170')]
log(f'RUN v4.5 mode={args.mode} positive={v.FINAL}')
v.main()
