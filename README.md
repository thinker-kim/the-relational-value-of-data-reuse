# The Relational Value of Data Reuse: How Author Data Coupling Is Associated with Coauthorship and Citation Performance

Replication materials for the manuscript by Hyowon Kim and Sarah Bratt. ADC measures the strength of a pair's shared dataset use. The primary models relate cumulative ADC to first coauthorship and citation performance.

## What this repository contains

| Analysis | Code | Shared results |
| --- | --- | --- |
| Main analysis (H1–H4) | [Model runner](scripts/15_run_hypothesis_models.py) with `--mode baseline` | [Baseline estimates, sample counts, and predictions](results/baseline/) |
| Robustness analyses | [Model runner](scripts/15_run_hypothesis_models.py) with `--mode abc`, `thirdparty`, `combined`, or `strict5`. [Third-party adjustment code](scripts/14_compute_third_party_adjusted_adc.py) recalculates ADC for that check. | [Bibliographic coupling](results/abc/), [third-party coauthors](results/thirdparty/), [combined adjustments](results/combined/), [complete five-year windows](results/strict5/), and [cross-model comparisons](results/comparison/) |
| Supplementary measurement validation | [Sample reconstruction](scripts/17_reconstruct_measurement_sample.py), [measure validation](scripts/18_validate_proximity_measures.py), and [nested regressions](scripts/19_run_nested_regressions.py) | [Distributions, correlations, and regression diagnostics](results/measurement_validation/) |

The [manuscript output map](docs/output_mapping.csv) locates the source files for each table and figure. The [pipeline guide](docs/reproduction.md) explains the input preparation, execution order, and requirements for each analysis.

## Folder structure

- [`data/`](data/) contains the focal cohort IDs, OpenAlex display names, observed ICPSR PI flags, matched OpenAlex work IDs, and publication–study links.
- [`scripts/`](scripts/) contains numbered data construction and analysis scripts, plus figure and cohort export utilities.
- [`model/`](model/) contains the shared model engine.
- [`results/`](results/) contains the selected aggregate CSVs, grouped by model specification, cross-model comparison, and measurement validation.
- [`inputs/`](inputs/) documents the private input paths and public source links.
- [`docs/`](docs/) documents the pipeline, variable definitions, and the exact CSVs used for the manuscript and supplement.

## Data construction code

The [data construction guide](docs/data_build.md) links the cohort, citation, ADC, and model-input scripts to their inputs and outputs. The [variable-to-code crosswalk](docs/data_dictionary.md#where-the-variables-are-constructed) lists the outcomes, explanatory variables, moderators, and controls. The guide also gives commands to verify the shared results and regenerate figures without accessing the raw source data.

## Original data and access

The original ICPSR administrative data come from the MICA project, described by [Hemphill et al. (2024)](https://www.nature.com/articles/s41597-024-03303-2#Sec6) and archived as [ICPSR 38845, version 1](https://doi.org/10.3886/ICPSR38845.v1). The [input guide](inputs/README.md) links to the byte-identical public Zenodo copy of the study metadata CSV and lists the other historical inputs.

## Data sharing

We share selected aggregate CSVs that support the manuscript and supplement, along with a [one-column list of 52,471 unique OpenAlex author IDs](data/focal_openalex_author_ids.csv). The IDs identify the researcher cohort retained after OpenAlex profile filtering. We also share selected [author metadata](data/README.md) for this cohort, including OpenAlex display names and a binary indicator of matched ICPSR PI experience and the corresponding observed study and series IDs. The work ID list and two-column publication–study table describe the historical bibliography links. Original third-party files and author–publication matching records are retained separately because of redistribution restrictions or unresolved permissions. See the [input guide](inputs/README.md) for source access and the [reproduction guide](docs/reproduction.md) for the inputs needed to refit the models.

A versioned archival release of this replication package on Zenodo is planned in the near future. The DOI will be added once the archive is available.
