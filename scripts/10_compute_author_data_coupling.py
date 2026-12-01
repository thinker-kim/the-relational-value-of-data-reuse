#!/usr/bin/env python3
"""Positive ADC dyads; first T based on independent citations, cumulative min through T+2.
Strictly focal authors in matched ICPSR bibliography. DuckDB external-memory joins.
"""
import argparse
from common import P,duck,q,log,dump
ap=argparse.ArgumentParser();ap.add_argument('--threads',type=int,default=16);ap.add_argument('--mem',type=int,default=110);a=ap.parse_args()
c=duck(a.threads,a.mem)
r=P('derived/adc/author_ref_study.parquet');assert r.exists()
# The same REF_ID cannot supply independent evidence for focal pair.
auth=P('raw/openalex/parquet/authorships.parquet')
c.execute(f"CREATE VIEW auth_by_paper AS SELECT paperid,LIST(DISTINCT authorid) author_ids FROM read_parquet({q(auth)}) WHERE authorid IS NOT NULL GROUP BY 1")
c.execute(f'''CREATE VIEW item AS SELECT DISTINCT x.authorid,x.study_id,x.ref_id,CAST(x.pub_year AS INTEGER) pub_year,
    a.author_ids
 FROM read_parquet({q(r)}) x LEFT JOIN auth_by_paper a USING(paperid)
 WHERE x.authorid IS NOT NULL AND x.study_id IS NOT NULL AND x.pub_year IS NOT NULL''')
c.execute('''CREATE VIEW hist AS SELECT study_id,authorid,
 LIST(STRUCT_PACK(ref_id:=ref_id,yr:=pub_year,author_ids:=author_ids)) history,
 LIST(DISTINCT ref_id) refs FROM item GROUP BY study_id,authorid''')
# Building paired lists per study is disk-intensive; perform in DuckDB, not Python RAM.
log('ADC: enumerate dataset-linked author pairs')
c.execute('''CREATE VIEW paired AS SELECT x.study_id,x.authorid a,y.authorid b,
 LIST_FILTER(x.history,h -> NOT LIST_CONTAINS(y.refs,h.ref_id) AND (h.author_ids IS NULL OR NOT LIST_CONTAINS(h.author_ids,y.authorid))) xa,
 LIST_FILTER(y.history,h -> NOT LIST_CONTAINS(x.refs,h.ref_id) AND (h.author_ids IS NULL OR NOT LIST_CONTAINS(h.author_ids,x.authorid))) yb
 FROM hist x JOIN hist y ON x.study_id=y.study_id AND x.authorid<y.authorid''')
log('ADC: compute first exposure time by dataset')
t1=P('staging/positive_by_study.parquet')
c.execute(f'''COPY (SELECT study_id,a,b,xa,yb,
 GREATEST(LIST_MIN(LIST_TRANSFORM(xa,h -> h.yr)),LIST_MIN(LIST_TRANSFORM(yb,h -> h.yr))) t_dataset
 FROM paired WHERE LEN(xa)>0 AND LEN(yb)>0)
 TO {q(t1)} (FORMAT PARQUET,COMPRESSION ZSTD)''')
c.execute(f'CREATE VIEW bystudy AS SELECT * FROM read_parquet({q(t1)})')
t2=P('staging/positive_first_T.parquet')
c.execute(f'''COPY (SELECT a,b,MIN(t_dataset) t FROM bystudy GROUP BY a,b) TO {q(t2)} (FORMAT PARQUET,COMPRESSION ZSTD)''')
log('ADC: accumulate eligible uses through T+2')
out=P('derived/adc/positive_dyads.parquet')
c.execute(f'''COPY (
 WITH contrib AS (SELECT d.a,d.b,d.t,
 LEAST(LEN(LIST_FILTER(s.xa,h -> h.yr<=d.t+2)),LEN(LIST_FILTER(s.yb,h -> h.yr<=d.t+2))) score
 FROM bystudy s JOIN read_parquet({q(t2)}) d ON s.a=d.a AND s.b=d.b)
 SELECT a author1_id,b author2_id,t first_data_coupling_year,
 SUM(score)::BIGINT adc_min_cumulative_t2,COUNT(*) FILTER(WHERE score>0) shared_dataset_count_cumulative_t2
 FROM contrib GROUP BY a,b,t HAVING SUM(score)>0
 ) TO {q(out)} (FORMAT PARQUET,COMPRESSION ZSTD)''')
n=c.execute(f'SELECT COUNT(*) FROM read_parquet({q(out)})').fetchone()[0]
dump(dict(positive_dyads=n,definition='per dataset exclude all pair-coauthored REF_ID records; cumulative independent histories through T+2',third_party_adjusted='NOT YET EXECUTED'), 'manifests/adc_qc.json');log(f'positive ADC dyads={n:,}')
