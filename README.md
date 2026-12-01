# The Relational Value of Data Reuse: How Author Data Coupling Is Associated with Coauthorship and Citation Performance

Do researchers who use the same datasets later collaborate and receive more
citations? This study introduces author data coupling (ADC) to measure shared
dataset use between researchers. Higher ADC was associated with a greater
likelihood of first coauthorship and higher citation performance.

This repository provides selected study data and the code used to build the
analysis variables and run the main and robustness analyses.

| Location | Contents |
| --- | --- |
| [`data/`](data/) | One CSV for 52,471 researchers, researcher affiliations, PI records, and ICPSR publication and study links keyed by the original `REF_ID`. |
| [`scripts/`](scripts/) · [`model/`](model/) | Collection, variable construction, and the shared model engine. The model runner fits `baseline`, `abc`, `thirdparty`, `combined`, and `strict5`. |
| [`results/`](results/) | Selected aggregate CSVs supporting the manuscript and supplement. |
| [`docs/`](docs/) | Execution instructions, variable definitions, and the table and figure index. |

Start with `bash scripts/run_pipeline.sh quickstart ./rendered-figures`
after installing the dependencies. It verifies the shared files and draws
Figures 2–4 from the included results.

- [Reproduction and data construction](docs/reproduction.md)
- [Outcomes, explanatory variables, and controls](docs/data_dictionary.md)
- [Manuscript table and figure index](docs/output_mapping.csv)

The original MICA administrative data are documented in the
[Scientific Data article](https://www.nature.com/articles/s41597-024-03303-2#Sec6)
and distributed as [ICPSR 38845 v1](https://doi.org/10.3886/ICPSR38845.v1).
The package shares selected identifiers, metadata, and aggregate results.
Original source files and full publication and affiliation histories are
held separately. The exact study metadata CSV is available from the
[MICA v1.0 release](https://doi.org/10.5281/zenodo.8432666).

A versioned archive is planned on Zenodo. The DOI will be added once available.
