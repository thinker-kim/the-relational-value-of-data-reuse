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

This GitHub repository shares matched OpenAlex author IDs, links between
publications and ICPSR datasets, and summary results. The
[run guide](docs/reproduction.md) shows how to use the shared data and
original records to collect OpenAlex publication and citation records,
build researcher pairs and analysis variables, and run the main and
robustness analyses. The [data guide](data/README.md) lists the shared
fields and explains how to look them up in the original sources.

## Why we share selected data

- **ICPSR records.** We direct readers to ICPSR for the original records
  to respect its redistribution terms.
- **Researcher-pair data.** We keep the full researcher-pair files separately
  because of their size. Recreating the original pairs requires the original
  inputs and saved matching files.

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

`hyowonkim@arizona.edu`
