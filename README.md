# The Relational Value of Data Reuse: How Author Data Coupling Is Associated with Coauthorship and Citation Performance

Replication materials for the manuscript by Hyowon Kim and Sarah Bratt. ADC measures the strength of a pair's shared dataset use. The primary models relate cumulative ADC to first coauthorship and citation performance.

## What this repository contains

| Analysis | Code | Shared results |
| --- | --- | --- |
| Main analysis (H1–H4) | [Model runner](scripts/15_run_hypothesis_models.py) with `--mode baseline` | [Baseline estimates, sample counts, and predictions](results/baseline/) |
| Robustness analyses | [Model runner](scripts/15_run_hypothesis_models.py) with `--mode abc`, `thirdparty`, `combined`, or `strict5`. [Third-party adjustment code](scripts/14_compute_third_party_adjusted_adc.py) recalculates ADC for that check. | [Bibliographic coupling](results/abc/), [third-party coauthors](results/thirdparty/), [combined adjustments](results/combined/), [complete five-year windows](results/strict5/), and [cross-model comparisons](results/comparison/) |
| Supplementary measurement validation | [Sample reconstruction](scripts/17_reconstruct_measurement_sample.py), [measure validation](scripts/18_validate_proximity_measures.py), and [nested regressions](scripts/19_run_nested_regressions.py) | [Distributions, correlations, and regression diagnostics](results/measurement_validation/) |

The [manuscript output map](docs/output_mapping.csv) locates the source files for each table and figure. The [pipeline guide](docs/reproduction.md) explains the input preparation, execution order, and requirements for each analysis.

## Original data and access

The original ICPSR administrative data come from the MICA project, described by [Hemphill et al. (2024)](https://www.nature.com/articles/s41597-024-03303-2#Sec6) and archived as [ICPSR 38845, version 1](https://doi.org/10.3886/ICPSR38845.v1). The [input guide](inputs/README.md) links to the byte-identical public Zenodo copy of the study metadata CSV and lists the other historical inputs.

## Why the repository shares aggregate results

These outputs let readers check the reported estimates, sample counts, and figure inputs without redistributing the underlying records. The original ICPSR files, raw OpenAlex downloads, and author-level matching records are held separately. The matching records link researcher identifiers to publications and source metadata, and their redistribution terms have not been established. The [input guide](inputs/README.md#obtain-the-icpsr-study-metadata) provides a direct source link and checksum for the exact public copy of the ICPSR study metadata. The researcher cohort IDs, full researcher-pair tables and large intermediate files are also held separately because they are large and can contain researcher, publication, or study identifiers. See the [source and access notes](docs/data_sources.md) and [withheld artifact inventory](docs/withheld_artifacts.csv). The [historical quality checks](manifests/historical/) document processing counts and coverage.

The included code and saved results support inspection of the reported findings and regeneration of statistical figures. Rebuilding the analytic samples and refitting the models requires the historical inputs and original ABC matching checkpoints listed in the [input guide](inputs/README.md). See the [reproduction instructions](docs/reproduction.md), [citation metadata](CITATION.cff), and [license status](LICENSE).

Additional documentation includes the [variable dictionary](docs/data_dictionary.md), [model definitions](docs/measurement_and_models.md), [file inventory](docs/file_inventory.csv), [script renames](docs/script_renames.csv), [changelog](docs/CHANGELOG.md), and [validation record](docs/validation.md).

A versioned archival release of this replication package on Zenodo is planned in the near future. The DOI will be added once the archive is available.
