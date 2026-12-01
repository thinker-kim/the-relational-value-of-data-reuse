#!/usr/bin/env python3
"""Source-of-truth ICPSR tables. Never alters inputs. Focal cohort fixed at 53,971."""
import pandas as pd, re, json
from common import P,duck,q,dump,log
root=P('inputs')
xlsx=root/'icpsr/ICPSR_BIBLIOGRAPHY.xlsx'
assert xlsx.exists(),xlsx
# XLSX read is bounded by size of ICPSR bibliography and needs openpyxl.
bib=pd.read_excel(xlsx,sheet_name='Bib',dtype='string')
studies=pd.read_excel(xlsx,sheet_name='Studies',dtype='string')
for c in ['REF_ID','STUD_NUMS','AUTHORS','YEAR_PUB','DOI']:assert c in bib.columns,c
for c in ['STUDY','ORIGRELDATE']:assert c in studies.columns,c
out=P('staging');out.mkdir(exist_ok=True,parents=True)
def norm_id(v):
 if pd.isna(v):return None
 v=str(v).strip()
 if re.fullmatch(r'\d+(\.0+)?',v):return str(int(float(v)))
 return v
bib['ref_id']=bib.REF_ID.map(norm_id)
bib['publication_year']=pd.to_numeric(bib.YEAR_PUB,errors='coerce').astype('Int64')
bib['authors_original']=bib.AUTHORS
bib.to_parquet(out/'bib_original.parquet',index=False)
studies['study_id']=studies.STUDY.map(norm_id)
studies['original_release_date']=pd.to_datetime(studies.ORIGRELDATE,errors='coerce')
studies.to_parquet(out/'studies_original.parquet',index=False)
# Separate semicolon lists. Do not infer matched author IDs from name order.
ps=bib[['ref_id','STUD_NUMS']].dropna(subset=['ref_id']).copy()
ps['study_id']=ps.STUD_NUMS.str.split(';');ps=ps.explode('study_id');ps.study_id=ps.study_id.map(norm_id)
ps=ps.dropna(subset=['study_id']);ps=ps[ps.study_id!=''][['ref_id','study_id']].drop_duplicates()
ps.to_parquet(out/'bib_ref_study.parquet',index=False)
names=bib[['ref_id','authors_original']].dropna(subset=['ref_id']).copy()
names['author_original']=names.authors_original.str.split(';');names=names.explode('author_original');names.author_original=names.author_original.str.strip()
names=names.dropna(subset=['author_original']).drop_duplicates()
names.to_parquet(out/'bib_ref_author_names.parquet',index=False)
con=duck(4,12)
legacy=root/'cohort/01_dataset_long.parquet'
matched=root/'matching/bib_subject_withdoi_authors_long_1230_with_sci_match.csv'
pi=root/'pi/08_pi_author_study_release.parquet'
cites=root/'icpsr/ICPSR_STUDIES.csv'
for f in [legacy,matched,pi,cites]:assert f.exists(),f
# Validate source fields first; only keep original legacy focal IDs.
con.execute(f"CREATE VIEW focal AS SELECT DISTINCT UPPER(TRIM(CAST(authorid AS VARCHAR))) authorid FROM read_parquet({q(legacy)})")
count=con.execute('SELECT COUNT(*) FROM focal').fetchone()[0]
assert count==53971,f'Unexpected focal authors {count}; stop and investigate'
con.execute(f"COPY focal TO {q(out/'focal_authors.parquet')} (FORMAT PARQUET,COMPRESSION ZSTD)")
con.execute(f"CREATE VIEW m AS SELECT * FROM read_csv_auto({q(matched)},ALL_VARCHAR=true)")
con.execute(f"""COPY (
 SELECT DISTINCT TRIM(CAST(REF_ID AS VARCHAR)) ref_id,UPPER(TRIM(matched_sci_id)) authorid,
 AUTHOR AS original_author_name,AUTHOR_FIRST_LAST AS original_first_last,
 matched_sci_name AS matched_author_name,DOI AS doi,YEAR_PUB AS pub_year,STUD_NUMS AS original_study_ids
 FROM m JOIN focal ON UPPER(TRIM(m.matched_sci_id))=focal.authorid
 WHERE REF_ID IS NOT NULL AND TRIM(REF_ID)<>''
) TO {q(out/'focal_bibliography_matches.parquet')} (FORMAT PARQUET,COMPRESSION ZSTD)""")
con.execute(f"CREATE VIEW citations AS SELECT * FROM read_csv_auto({q(cites)},ALL_VARCHAR=true)")
con.execute(f"""COPY (SELECT TRIM(STUDY) study_id,TRY_CAST(CITATIONS_TO_20211116 AS DOUBLE) citation_count_to_20211116 FROM citations)
TO {q(out/'study_citation_raw.parquet')} (FORMAT PARQUET,COMPRESSION ZSTD)""")
con.execute(f"COPY (SELECT DISTINCT authorid,TRY_CAST(study_no AS BIGINT) study_no,TRY_CAST(release_year AS INTEGER) release_year FROM read_parquet({q(pi)})) TO {q(out/'pi_existing.parquet')} (FORMAT PARQUET,COMPRESSION ZSTD)")
missing=con.execute(f"SELECT COUNT(*) FROM focal f ANTI JOIN (SELECT DISTINCT authorid FROM read_parquet({q(out/'focal_bibliography_matches.parquet')})) m USING(authorid)").fetchone()[0]
audit=dict(focal_authors=count,authors_absent_from_match_csv=missing,bib_rows=len(bib),bib_unique_ref=bib.ref_id.nunique(),bib_study_pairs=len(ps),bib_author_name_rows=len(names),study_metadata_rows=len(studies),study_ids=studies.study_id.nunique(),pi_rows=con.execute(f'SELECT COUNT(*) FROM read_parquet({q(out/"pi_existing.parquet")})').fetchone()[0]);dump(audit,'manifests/stage1_foundation.json');log(audit)
