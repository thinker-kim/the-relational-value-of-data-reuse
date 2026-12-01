# Focal research data

[`focal_research_data.csv`](focal_research_data.csv) covers the 52,471 researchers
in our study who authored publications citing ICPSR datasets. The CSV uses
`record_type` to group five kinds of records.

| `record_type` | What we share |
| --- | --- |
| `author` | OpenAlex author ID, name when available, and whether the researcher was listed as a principal investigator (PI) for an ICPSR study. |
| `author_institution` | OpenAlex institution ID and name for each affiliation observed on the researcher's publications in the historical OpenAlex collection. |
| `pi_study` | ICPSR study and series IDs associated with the researcher's PI records. |
| `author_publication` | The original ICPSR publication ID (`REF_ID`) for an ICPSR-linked publication authored by the researcher, plus the OpenAlex work ID when matched. |
| `publication_study` | The ICPSR study IDs linked to each publication in the original bibliography. |

## Connect the records

Use `openalex_author_id` to connect a researcher to their institutions, PI
records, and ICPSR-linked publications. Use `icpsr_ref_id` to connect each
`author_publication` row to its `publication_study` rows.

A PI flag of 0 means we found no PI record for that researcher in the study
sources. A researcher with no `author_institution` rows has no affiliation
recorded on their publications in our OpenAlex collection. The institution
rows summarize observed affiliations across the collection. A blank work ID
means the bibliography entry had no unique OpenAlex match. Names and series
IDs are included where available.

## Look up details in the original sources

| Details | Where to look |
| --- | --- |
| Publication title, DOI, and linked study numbers | In the `Bib` sheet of the original `ICPSR_BIBLIOGRAPHY.xlsx`, match `icpsr_ref_id` to `REF_ID`. Read `TITLE`, `DOI`, or `STUD_NUMS` in that row. |
| Study name, description, series title, and access terms | In `data_transform/ICPSR_STUDIES.csv` from the [MICA v1.0 release](https://doi.org/10.5281/zenodo.8432666), match `icpsr_study_id` to `STUDY`. Read `NAME`, `DESCRIPTION`, `SERIES_TITLE`, or `TERMS`. See the [ICPSR catalog](https://www.icpsr.umich.edu/) for current access conditions. |
| Broader publication history and institutional details | Look up the author or institution ID in [OpenAlex](https://openalex.org/). The [reproduction guide](../docs/reproduction.md#collect-publication-histories-using-the-shared-author-ids) shows how to collect publication histories for the cohort and build variables from those records. |

The [MICA data record](https://doi.org/10.3886/ICPSR38845.v1) describes the ICPSR
source data. The bibliography workbook was obtained separately.
OpenAlex metadata are [CC0](https://help.openalex.org/data/licenses/).
