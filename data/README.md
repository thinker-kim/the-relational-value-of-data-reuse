# Focal research data

[`focal_research_data.csv`](focal_research_data.csv) contains four record types.
Filter by `record_type` before joining records.

| Record type | One row per | Relevant columns |
| --- | --- | --- |
| `author` | Retained researcher | OpenAlex author ID, OpenAlex display name, and binary observed ICPSR PI experience |
| `pi_study` | Researcher, ICPSR study, and recorded series | OpenAlex author ID, ICPSR study ID, and ICPSR series ID |
| `author_publication` | Historical researcher–bibliography match | OpenAlex author ID, original ICPSR `REF_ID`, and resolved OpenAlex work ID |
| `publication_study` | Historical bibliography–study link | Original ICPSR `REF_ID`, resolved OpenAlex work ID, and ICPSR study ID |

Join the last two record types on `icpsr_ref_id`. This is the original
`REF_ID` in the ICPSR publication data. Links come from the historical
bibliography for the focal cohort. The work ID is blank when there is no
unique DOI match. Blank names and series IDs indicate unavailable values in
the historical sources. A PI flag of 0 indicates no observed PI match.

OpenAlex metadata are [CC0](https://help.openalex.org/data/licenses/).
The [ICPSR Bibliography](https://www.icpsr.umich.edu/sites/icpsr/find-data/citations)
supplies the publication–study links, and the
[MICA study metadata](https://doi.org/10.5281/zenodo.8432666) supply series IDs.
See the [repository README](../README.md) for the original data citation.
