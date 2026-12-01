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

The original matching and cohort construction code is unavailable in the supplied archives. The [foundation script](../scripts/01_prepare_icpsr_inputs.py) starts from those historical inputs. It uses `REF_ID`, `matched_sci_id`, `AUTHOR`, `AUTHOR_FIRST_LAST`, `matched_sci_name`, `DOI`, `YEAR_PUB`, and `STUD_NUMS` when creating the matched-bibliography intermediate. An ID-only projection has not been demonstrated to reproduce that output. Retain the original inputs locally. Candidate cohort and matching files were located outside the release checkout. The PI input and archived checkpoint were not found in the supplied analysis archives. See [source provenance](../docs/data_sources.md).

## Obtain the ICPSR study metadata

Download the MICA public release v1.0 by Sara Lafia and David Bleckley (2023).
Extract `data_transform/ICPSR_STUDIES.csv` and place it at
`inputs/icpsr/ICPSR_STUDIES.csv` in the private run directory.
The released CSV matched the local analysis copy by SHA-256.

- [MICA public release v1.0](https://doi.org/10.5281/zenodo.8432666)
- SHA-256: `4be1c94cf6c4f500300387bbbeac028a795cd32889d44ad310d3cab43ab86b1b`

The bibliography workbook `ICPSR_BIBLIOGRAPHY.xlsx` requires separate sourcing.
The Zenodo ZIP does not contain that workbook. See the [ICPSR study record](https://doi.org/10.3886/ICPSR38845.v1)
for the dataset and access information. The [initial cohort CSV](../data/focal_openalex_author_ids_prefilter.csv) contains only
the 53,971 unique OpenAlex author IDs before profile filtering. The IDs were
extracted from the historical cohort input using the foundation script's
trim, uppercase, and deduplication rules. OpenAlex releases its data under
[CC0](https://help.openalex.org/data/licenses/). To run the foundation stage,
use the original cohort Parquet and author–publication crosswalk listed above.
