# The Relational Value of Data Reuse: How Author Data Coupling Is Associated with Coauthorship and Citation Performance

Replication materials for the manuscript by Hyowon Kim and Sarah Bratt. ADC measures the strength of a pair's shared dataset use. The primary models relate cumulative ADC to first coauthorship and citation performance.

- [Reproduction and runtime prerequisites](docs/reproduction.md)
- [Input paths and access](inputs/README.md), [source provenance](docs/data_sources.md), and [variable dictionary](docs/data_dictionary.md)
- [Measurement and models](docs/measurement_and_models.md)
- [Manuscript and supplement output map](docs/output_mapping.csv)
- [Archived aggregate results](results/) and [historical quality checks](manifests/historical/)
- [Source inventory](docs/file_inventory.csv), [withheld artifact metadata](docs/withheld_artifacts.csv), [script renames](docs/script_renames.csv), and [packaging changes](docs/CHANGELOG.md)
- [Validation and release review](docs/validation.md)

## Data included in this repository

- The [main analysis results](results/baseline/) include sample counts, descriptive statistics, model estimates, standard errors, confidence intervals, and predicted values used in the manuscript.
- The robustness results cover [bibliographic coupling adjustment](results/abc/), [common third-party coauthor adjustment](results/thirdparty/), [both adjustments](results/combined/), and [complete five-year windows](results/strict5/). The [comparison tables](results/comparison/) summarize the estimates and samples across specifications.
- The [measurement-validation results](results/measurement_validation/) include aggregate distributions, correlations, collinearity diagnostics, and nested regression estimates.
- The [historical quality checks](manifests/historical/) record processing counts and coverage. Use the [manuscript output map](docs/output_mapping.csv) to find the source files for individual tables and figures.

## Why the repository shares aggregate results

These outputs let readers check the reported estimates, sample counts, and figure inputs without redistributing the underlying records. The original ICPSR files, raw OpenAlex downloads, and author-level matching records are held separately. The matching records link researcher identifiers to publications and source metadata, and their redistribution terms have not been established. The [input guide](inputs/README.md#obtain-the-icpsr-study-metadata) provides a direct source link and checksum for the exact public copy of the ICPSR study metadata. The full researcher-pair tables and large intermediate files are also held separately because they are large and can contain researcher, publication, or study identifiers. See the [source and access notes](docs/data_sources.md) and [withheld artifact inventory](docs/withheld_artifacts.csv).

The included code and saved results support inspection of the reported findings and regeneration of statistical figures. Rebuilding the analytic samples and refitting the models requires the historical inputs and original ABC matching checkpoints listed in the [input guide](inputs/README.md). See the [reproduction instructions](docs/reproduction.md), [citation metadata](CITATION.cff), and [license status](LICENSE).

A versioned archival release of this replication package on Zenodo is planned in the near future. The DOI will be added once the archive is available.
