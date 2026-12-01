# Private inputs

Stage authorized copies at the following paths inside the private `ADC_ROOT`.

| Path | Role |
| --- | --- |
| `inputs/icpsr/ICPSR_BIBLIOGRAPHY.xlsx` | ICPSR bibliography and study sheets |
| `inputs/icpsr/ICPSR_STUDIES.csv` | ICPSR study metadata with historical citation counts |
| `inputs/cohort/01_dataset_long.parquet` | Original cohort evidence and focal author IDs |
| `inputs/matching/bib_subject_withdoi_authors_long_1230_with_sci_match.csv` | Existing author–publication matches with source fields |
| `inputs/pi/08_pi_author_study_release.parquet` | Matched PI, study, and release-year records |
| `raw/openalex/parquet_store/authors/*.parquet` | Historical author-profile archive |
| `raw/openalex/parquet_store/fresh_works/` and `fresh_works_progress.sqlite` in the same parent | Historical Works pages and collection state |
| `raw/openalex/incoming.sqlite` | Annual citation records and collection state |
| `staging/zero_checkpoints_abc/` | Original ABC matched-zero checkpoints |

The foundation script uses `REF_ID`, `matched_sci_id`, `AUTHOR`, `AUTHOR_FIRST_LAST`, `matched_sci_name`, `DOI`, `YEAR_PUB`, and `STUD_NUMS` when creating the matched-bibliography intermediate. An ID-only projection has not been demonstrated to reproduce that output. Retain the original inputs locally. Candidate cohort and matching files were located outside the release checkout. The PI input and archived checkpoint were not found in the supplied analysis archives. See [source provenance](../docs/data_sources.md).
