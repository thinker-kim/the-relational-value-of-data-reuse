#!/usr/bin/env python3
"""Supplementary shared-ICPSR dataset age and popularity; no invented zero-dyad values."""
from common import P,duck,q,log,dump
c=duck(12,96)
ps=P('derived/adc/author_ref_study.parquet');positive=P('derived/adc/positive_dyads.parquet')
st=P('staging/studies_original.parquet');pop=P('staging/study_citation_raw.parquet')
assert all(x.exists() for x in [ps,positive,st,pop])
# Metadata keyed on ICPSR STUDY. Normalize the numeric IDs used by Bib.STUD_NUMS.
c.execute(f'''CREATE VIEW x AS SELECT DISTINCT authorid,study_id FROM read_parquet({q(ps)})''')
c.execute(f'''CREATE VIEW p AS SELECT author1_id a,author2_id b,first_data_coupling_year t FROM read_parquet({q(positive)})''')
c.execute(f'''CREATE VIEW study_meta AS SELECT DISTINCT study_id,
 TRY_CAST(EXTRACT(YEAR FROM original_release_date) AS INTEGER) release_year
 FROM read_parquet({q(st)})''')
c.execute(f'''CREATE VIEW study_pop AS SELECT study_id,MAX(citation_count_to_20211116) citations_to_20211116
 FROM read_parquet({q(pop)}) GROUP BY 1''')
out=P('derived/adc/shared_study_controls.parquet');out.parent.mkdir(exist_ok=True,parents=True)
c.execute(f'''COPY (
 WITH common AS (SELECT p.a,p.b,p.t,x.study_id FROM p JOIN x ON p.a=x.authorid
 JOIN x y ON p.b=y.authorid AND x.study_id=y.study_id),
 sample AS (SELECT c.a,c.b,c.t,COUNT(DISTINCT c.study_id) shared_studies,
 AVG(c.t-m.release_year) FILTER(WHERE m.release_year IS NOT NULL AND m.release_year<=c.t) mean_age_observed,
 COUNT(DISTINCT c.study_id) FILTER(WHERE m.release_year IS NOT NULL AND m.release_year<=c.t) n_age_observed,
 AVG(p.citations_to_20211116) mean_dataset_citations_observed,
 COUNT(DISTINCT c.study_id) FILTER(WHERE p.citations_to_20211116 IS NOT NULL) n_popularity_observed
 FROM common c LEFT JOIN study_meta m USING(study_id) LEFT JOIN study_pop p USING(study_id)
 GROUP BY 1,2,3)
 SELECT * FROM sample
 ) TO {q(out)} (FORMAT PARQUET, COMPRESSION ZSTD)''')
log('Dataset-level age and fixed-2021 popularity supplementary covariates generated. Not injected into original v4.5 models because undefined for matched ADC=0; model extension requires an explicit exposure-independent definition.')
