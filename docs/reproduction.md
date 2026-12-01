# Follow the analysis

The shared files let you recreate Figures 2–4. You can also use the shared
author IDs to collect current OpenAlex publication records. Rebuilding the
original analysis data and refitting the models requires additional historical
inputs. Step 3 shows how to build a new analysis from the shared data.

## 1. Recreate the figures

Use Python 3.12. Run these commands from the repository folder.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
bash scripts/run_pipeline.sh quickstart ./rendered-figures
```

The last command checks the shared data and results. It also recreates
Figures 2–4 from the saved estimates. See the [data guide](../data/README.md) for the CSV
and the [table and figure index](output_mapping.csv) for individual outputs.

## 2. Collect publication histories

To collect the publications available in OpenAlex for the authors in the shared CSV,
set `OPENALEX_API_KEY` in your environment and run the following commands.

```sh
export ADC_ROOT=/path/to/new-run
ADC_ENABLE_LIVE_API=1 bash scripts/run_pipeline.sh collect
```

The [collector](../scripts/02_collect_openalex_works.py) reads the `author`
rows in the shared CSV and uses their IDs to find publications in OpenAlex.
The export starts after the requested authors are complete. Use the same output folder to resume an interrupted run. The [exporter](../scripts/04_export_openalex_metadata.py)
saves publication years, authors, affiliations, references, and topics.
Current OpenAlex records may differ from the records we used.

## 3. Build a new analysis from the shared data

After collecting and exporting the OpenAlex records in step 2, use the
original ICPSR bibliography workbook for publication years. The histories
stage reads the author, publication, and study links in the shared CSV. The
prepare stage reads the PI flags in the same CSV.

```sh
shared="$PWD/data/focal_research_data.csv"
bibliography="/path/to/ICPSR_BIBLIOGRAPHY.xlsx"

bash scripts/run_pipeline.sh histories --shared-data "$shared" --bibliography "$bibliography"
bash scripts/run_pipeline.sh citations --max-requests 0
bash scripts/run_pipeline.sh prefill
ADC_ENABLE_LIVE_API=1 bash scripts/run_pipeline.sh citations
bash scripts/run_pipeline.sh normalize
bash scripts/run_pipeline.sh adc
bash scripts/run_pipeline.sh prepare --shared-data "$shared"
bash scripts/run_pipeline.sh model --mode baseline
```

The first citation command sets up the citation store without API calls.
Prefill uses counts available in the exported records. The next citation
command requests remaining annual counts from OpenAlex. Both OpenAlex
collection stages require an API key for live requests.

The model code builds the ADC=0 comparison pairs from the inputs for the new
run. For robustness analyses, use `abc` for author bibliographic coupling,
`thirdparty` for ADC adjusted for common third-party coauthors, `combined`
for both adjustments, and `strict5` for complete five-year citation
windows. Run the `thirdparty` preparation stage before fitting either
`thirdparty` or `combined`. The `compare` stage summarizes the five models.
See the [variable guide](data_dictionary.md) for the measures and their code.

## Rerun the original analysis

A new OpenAlex collection and newly matched comparison pairs can give different
results. For the original analysis, use the historical ICPSR and OpenAlex
inputs, original author matches and PI mapping, and saved matching files.
The `foundation`, `filter`, and `export` stages prepare those inputs. Then run
`histories`, `normalize`, `adc`, and `prepare` in that order, followed by the
models. For the original supplementary measurement checks, use the saved ABC
matches and run `reconstruct --preflight`, `reconstruct`, `validate`, and
`nested`.

The [CSV builder](../scripts/build_focal_research_data.py) creates the shared
CSV from the original data. The original code that matched authors and selected
the researchers was unavailable. A full rerun of the original models has yet
to be verified.
