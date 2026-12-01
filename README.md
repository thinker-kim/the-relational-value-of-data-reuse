# The Relational Value of Data Reuse: How Author Data Coupling Is Associated with Coauthorship and Citation Performance

Replication materials for the manuscript by Hyowon Kim and Sarah Bratt. ADC measures the strength of a pair's shared dataset use. The primary models relate cumulative ADC to first coauthorship and citation performance.

- [Reproduction and runtime prerequisites](docs/reproduction.md)
- [Input paths and access](inputs/README.md), [source provenance](docs/data_sources.md), and [variable dictionary](docs/data_dictionary.md)
- [Measurement and models](docs/measurement_and_models.md)
- [Manuscript and supplement output map](docs/output_mapping.csv)
- [Archived aggregate results](results/) and [historical quality checks](manifests/historical/)
- [Source inventory](docs/file_inventory.csv), [withheld artifact metadata](docs/withheld_artifacts.csv), [script renames](docs/script_renames.csv), and [packaging changes](docs/CHANGELOG.md)
- [Validation and release review](docs/validation.md)

The point of entry for inspecting saved results is the baseline directory, [`results/baseline/`](results/baseline/). Additional specifications control for author bibliographic coupling (`abc`), adjust ADC for common third-party coauthors (`thirdparty`), combine those adjustments (`combined`), or apply strict citation windows (`strict5`). Measurement-validation outputs retain their source layout.

The repository requires private historical inputs to reproduce the analytic samples. Archived numerical outputs are preserved in this checkout. Write regenerated outputs to a separate run directory. See [citation metadata](CITATION.cff) and the [license status](LICENSE).

A versioned archival release of this replication package on Zenodo is planned in the near future. The DOI will be added once the archive is available.
