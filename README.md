# The Relational Value of Data Reuse: How Author Data Coupling Is Associated with Coauthorship and Citation Performance

Do researchers who use the same datasets later collaborate and receive more
citations? This study introduces author data coupling (ADC) to measure shared
dataset use between researchers. Higher ADC was associated with a greater
likelihood of first coauthorship and higher citation performance.

## How we built the data

We used MICA data to identify publications that cite ICPSR datasets and
the datasets they cite. We linked the publications and their authors to
OpenAlex records for publication histories, affiliations, references,
topics, and citations. We used these records to measure how much data
researcher pairs used in common and to track later coauthorship and citation
performance. The source dataset is [ICPSR 38845 v1](https://doi.org/10.3886/ICPSR38845.v1).
See the [MICA data paper](https://www.nature.com/articles/s41597-024-03303-2#Sec6)
and the [study metadata download](https://doi.org/10.5281/zenodo.8432666).

This repository provides selected data, summary results, and
code to build the analysis variables and run the main and robustness
analyses. See the [data guide](data/README.md) for what is included and
where to find details in the original sources.

## Why we share selected data

- **Source data.** We share selected data derived from ICPSR and OpenAlex
  records. To respect the original providers’ redistribution terms, we link
  to the source files and provide [code and instructions](docs/reproduction.md)
  for building the analysis data.
- **Researcher-pair data.** The full researcher-pair files are large, so we
  share summary results and the [code used to construct the pairs and calculate
  the analysis variables](docs/data_dictionary.md). Recreating the original
  pairs requires the original inputs and matching files.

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

A versioned archive is planned on Zenodo. The DOI will be added once available.

## Contact

[Hyowon Kim](mailto:hyowonkim@arizona.edu)
