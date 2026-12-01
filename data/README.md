# Focal research data

## What we share

[`focal_research_data.csv`](focal_research_data.csv) lists the 52,471 researchers
in our study, their OpenAlex IDs and available names, and whether we found
an ICPSR principal investigator (PI) record for them. It also lists the
studies and series linked to those PI records, and the ICPSR bibliography
entries and studies linked to the researchers' publications.

## What to check at the original sources

- For a researcher's full publication history or a publication's title and
  DOI, look up its author ID or work ID in [OpenAlex](https://openalex.org/).
- For the original publication record, use `icpsr_ref_id` to match the
  `REF_ID` in the original ICPSR publication data. For study descriptions
  and access, use `icpsr_study_id` in the [ICPSR catalog](https://www.icpsr.umich.edu/).
  See the [ICPSR Bibliography](https://www.icpsr.umich.edu/sites/icpsr/find-data/citations)
  and the [MICA data record](https://doi.org/10.3886/ICPSR38845.v1).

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
