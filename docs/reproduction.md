# Follow the analysis

## 1. Check the data and recreate the figures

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

## 2. Collect publication histories using the shared author IDs

To collect the study researchers’ full publication histories from OpenAlex,
set `OPENALEX_API_KEY` in your environment and run the following commands.

```sh
export ADC_ROOT=/path/to/new-run
ADC_ENABLE_LIVE_API=1 bash scripts/run_pipeline.sh collect
```

The [collector](../scripts/02_collect_openalex_works.py) reads the `author`
rows in the shared CSV and uses their IDs to find publications in OpenAlex.
Use the same output folder to resume an interrupted run. The [exporter](../scripts/04_export_openalex_metadata.py)
saves publication years, authors, affiliations, references, and topics.
Current OpenAlex records may differ from the records used in the study.

## 3. Build variables and run the models

The [variable guide](data_dictionary.md) links to the code for the outcomes,
explanatory variables, moderators, and controls. The models use publication
histories, annual citation counts, and links between publications and ICPSR
studies. To rerun the original analysis, you also need the original author
matches and saved matching files.

Once these inputs are ready in a separate run folder, follow these steps.

1. Use `foundation`, `filter`, and `export` to prepare the bibliography,
   study researchers, and original OpenAlex publication records.
2. Run `histories`, `normalize`, `adc`, and `prepare` to build the model inputs.
   Run `thirdparty` for the adjusted ADC measure. The citation collection
   stages are `prefill` and `citations`.
3. Run `bash scripts/run_pipeline.sh model --mode baseline` for H1–H4.
   Use `abc`, `thirdparty`, `combined`, and `strict5` for the robustness models,
   then use `compare` to summarize them.
4. For the supplementary measurement checks, use the original saved ABC matches
   and run `reconstruct --preflight`, `reconstruct`, `validate`, and `nested`.

The [CSV builder](../scripts/build_focal_research_data.py) creates the shared
CSV from the original data. The [PI input builder](../scripts/build_focal_pi_model_input.py)
turns the shared PI flags into a model input. Run either script with `--help`
for the required files. The original code that matched authors and selected
the study researchers was unavailable. A full rerun of the original models
has yet to be verified.
