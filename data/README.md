# Focal research data

## What we share

[`focal_research_data.csv`](focal_research_data.csv) covers the 52,471 researchers
in our study who authored publications citing ICPSR datasets. For each
researcher, we share their OpenAlex author ID, name when available, and
whether they were listed as a principal investigator (PI) for an ICPSR
study, along with the associated study and series IDs where available. For publications that cite ICPSR datasets, we provide the original
ICPSR publication ID (`REF_ID`), the OpenAlex work ID when matched, and the
IDs of the ICPSR datasets cited.

## What to check at the original sources

- **ICPSR publication details.** In the original ICPSR publication data used
  for this study, match `icpsr_ref_id` from our CSV to `REF_ID`. Check that
  original record for the publication's title, DOI, and other details.
- **ICPSR study details.** In the original ICPSR study metadata used for this
  study, match `icpsr_study_id` to `STUDY`. Check that record for the study
  description and other study details. For download and access conditions,
  look up the study number in the [ICPSR catalog](https://www.icpsr.umich.edu/).
- **OpenAlex publication history.** To look up a researcher's broader
  publication history, use their author ID in [OpenAlex](https://openalex.org/).
  For all authors, see the [collection code and how the histories are used](../docs/reproduction.md#collect-publication-histories-using-the-shared-author-ids).

The [MICA data record](https://doi.org/10.3886/ICPSR38845.v1) describes the
source data. The study metadata CSV used in our analysis is also available
from the [MICA v1.0 release](https://doi.org/10.5281/zenodo.8432666).

## How to read the CSV

| `record_type` | What each row shows |
| --- | --- |
| `author` | One researcher, with their OpenAlex ID, available name, and PI flag. |
| `pi_study` | A study or series linked to the researcher's PI record. |
| `author_publication` | An ICPSR publication entry matched to a researcher. |
| `publication_study` | An ICPSR study linked to that publication entry. |

Use `icpsr_ref_id` to connect `author_publication` and `publication_study`
rows. A blank OpenAlex work ID means we could not match the entry to a
single OpenAlex publication. Blank names and series IDs mean the information
was unavailable in the historical sources. A PI flag of 0 means we found
no PI match in the records used for this study.

OpenAlex metadata are [CC0](https://help.openalex.org/data/licenses/).
Series IDs come from the [MICA study metadata](https://doi.org/10.5281/zenodo.8432666).
