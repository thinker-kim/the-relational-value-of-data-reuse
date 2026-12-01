# Focal researcher data

| File | Columns and unit |
| --- | --- |
| `focal_openalex_author_ids.csv` | `openalex_author_id`, one row per retained researcher. |
| `focal_author_names.csv` | `openalex_author_id` and `openalex_display_name`, one row per retained researcher. Names come from historical OpenAlex authorships. The latest observed publication year takes precedence, with alphabetical order breaking ties. Missing names are blank. |
| `focal_pi_experience.csv` | `openalex_author_id` and `ever_icpsr_pi`, one row per retained researcher. A value of 1 indicates a match in the historical PI records. A value of 0 indicates no observed match in those records. |
| `focal_pi_study_series.csv` | `openalex_author_id`, `icpsr_study_id`, and `icpsr_series_id` for observed PI matches. Series IDs come from the public MICA v1.0 study metadata. A blank series ID indicates that no series identifier was recorded in that source. |
| `focal_icpsr_publication_ids.csv` | `openalex_work_id`, one row per Work linked to an eligible focal bibliography record and at least one ICPSR study. |
| `focal_publication_study_links.csv` | `openalex_work_id` and `icpsr_study_id`, one row per distinct observed publication–study link in the historical bibliography. |

OpenAlex releases its own metadata under [CC0](https://help.openalex.org/data/licenses/).
The PI indicator and work selection derive from the study's historical inputs.
The original PI mapping source and bibliography are held separately. The exported PI links contain researcher, study, and series identifiers. The publication–study table contains identifiers and records the bibliography links used in the study. See the [ICPSR Bibliography](https://www.icpsr.umich.edu/sites/icpsr/find-data/citations) and its [redistribution policy](https://www.icpsr.umich.edu/sites/icpsr/about/policies/redistribution).
Publication and affiliation histories can be generated with the collection and
export scripts described in the [data construction guide](../docs/data_build.md).

To look up a work, append its `W` identifier to `https://openalex.org/`.
Use `icpsr_study_id` as the study number when searching the ICPSR catalog.
A publication can link to more than one study.
