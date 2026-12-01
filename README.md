# The Relational Value of Data Reuse: How Author Data Coupling Is Associated with Coauthorship and Citation Performance

Do researchers who use the same datasets later collaborate and receive more
citations? This study introduces author data coupling (ADC) to measure shared
dataset use between researchers. Higher ADC was associated with a greater
likelihood of first coauthorship and higher citation performance.

## How we built the data

We used [MICA data](https://doi.org/10.3886/ICPSR38845.v1) to identify
publications citing ICPSR datasets. We linked these publications and their
authors to OpenAlex to obtain publication histories, affiliations, references,
topics, and citations. We used these records to measure shared dataset use
between researcher pairs and track later coauthorship and citation performance.
See the [MICA data paper](https://www.nature.com/articles/s41597-024-03303-2)
and the [study metadata release](https://doi.org/10.5281/zenodo.8432666)
for details about the source data.

## What we share and how to use it

This repository provides matched OpenAlex author IDs, publication–dataset
links, PI records, and summary results. We link to the original sources for
additional records and provide code to collect OpenAlex records, build
researcher pairs and analysis variables, and run the main and robustness analyses.

| Location | Contents |
| --- | --- |
| [`data/`](data/) | One CSV covering 52,471 researchers, with author IDs, available names and affiliations, principal investigator (PI) records, and publication–dataset links. |
| [`scripts/`](scripts/) · [`model/`](model/) | Code to collect records, build the analysis data, and run the models. |
| [`results/`](results/) | Summary results for the paper and supplement. |
| [`docs/`](docs/) | Run instructions, variable definitions, and a table and figure index. |

The [data guide](data/README.md) explains the shared fields and how to find
related information in the original sources. The [run guide](docs/reproduction.md)
explains how to use the shared data and original records to run the code.

## Why we share selected data

- **ICPSR records.** We link to the original records instead of redistributing
  them to respect ICPSR's terms of use.
- **Researcher-pair data.** We omit the full researcher-pair files because of
  their size and provide code to build them. Recreating the original pairs
  requires the original inputs and saved matching files.

## Run the code

Start with the [run guide](docs/reproduction.md) to check the shared files
and recreate Figures 2–4 from the saved estimates. You can also collect current
OpenAlex records and build a new analysis using the shared data and the original
ICPSR bibliography workbook.

Current OpenAlex records and newly matched comparison pairs may produce
different results. Rerunning the original analysis requires additional
historical inputs and matching files. A full rerun of the original models
has not yet been verified.

- [Variable definitions](docs/data_dictionary.md)
- [Table and figure index](docs/output_mapping.csv)

A versioned archive is planned on Zenodo. The DOI will be added once available.

## Contact

[hyowonkim@arizona.edu](mailto:hyowonkim@arizona.edu)
