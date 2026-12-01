# The Relational Value of Data Reuse: How Author Data Coupling Is Associated with Coauthorship and Citation Performance

Do researchers who use the same datasets later collaborate and receive more
citations? This study introduces author data coupling (ADC) to measure shared
dataset use between researchers. Higher ADC was associated with a greater
likelihood of first coauthorship and higher citation performance.

This repository provides selected study data and the code used to build the
analysis variables and run the main and robustness analyses.

| Location | Contents |
| --- | --- |
| [`data/`](data/) | One CSV with 52,471 researcher IDs, available names and affiliations, principal investigator (PI) records, and links between publications and ICPSR studies. |
| [`scripts/`](scripts/) · [`model/`](model/) | Code to collect publication records, build variables, and run the main and robustness analyses. |
| [`results/`](results/) | Summary results for the paper and supplement. |
| [`docs/`](docs/) | Steps for running the code, variable definitions, and a guide to the tables and figures. |

Follow the [setup and run steps](docs/reproduction.md) to check the shared
data and recreate Figures 2–4.

- [Outcomes, explanatory variables, and controls](docs/data_dictionary.md)
- [Manuscript table and figure index](docs/output_mapping.csv)

The original MICA administrative data are documented in the
[Scientific Data article](https://www.nature.com/articles/s41597-024-03303-2#Sec6)
and distributed as [ICPSR 38845 v1](https://doi.org/10.3886/ICPSR38845.v1).
The original source files and full publication and affiliation histories are
kept separately. The study metadata CSV used in the analysis is available in the
[MICA v1.0 release](https://doi.org/10.5281/zenodo.8432666).

A versioned archive is planned on Zenodo. The DOI will be added once available.
