# Follow the analysis

## 1. Inspect the data and recreate the figures

Run these commands from the repository folder with Python 3.12.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
bash scripts/run_pipeline.sh quickstart ./rendered-figures
```

This checks the included data and results and draws Figures 2–4 from the
saved estimates. See the [data guide](../data/README.md) for the CSV
and the [table and figure index](output_mapping.csv) for individual outputs.

## 2. Collect publication histories using the shared author IDs

The shared CSV identifies the researchers and their ICPSR-linked publications.
To collect their broader publication history, set `OPENALEX_API_KEY` in your
environment and run:

```sh
export ADC_ROOT=/path/to/new-run
ADC_ENABLE_LIVE_API=1 bash scripts/run_pipeline.sh collect
```

The [collector](../scripts/02_collect_openalex_works.py) reads the `author`
rows and queries OpenAlex by author ID. Rerun it with the same output
directory to resume collection. The [exporter](../scripts/04_export_openalex_metadata.py)
extracts publication years, authorships, affiliations, references, and topics.
A new collection reflects the current OpenAlex records. The study used a
historical collection.

## 3. Build variables and run the models

The [variable guide](data_dictionary.md) points to the code for each outcome,
exposure, moderator, and control. The model pipeline uses publication histories,
yearly citations, and ICPSR data-use evidence. Complete historical replay also
requires the original author matches and the relevant matching checkpoints.

With those inputs prepared in a separate run directory:

1. Use `foundation`, `filter`, and `export` to prepare the bibliography,
   cohort, and historical Works data.
2. Run `histories`, `normalize`, `adc`, and `prepare` to build the model inputs.
   Run `thirdparty` for the adjusted ADC measure. The citation collection
   stages are `prefill` and `citations`.
3. Run `bash scripts/run_pipeline.sh model --mode baseline` for H1–H4.
   Use `abc`, `thirdparty`, `combined`, and `strict5` for the robustness models,
   then use `compare` to summarize them.
4. For the supplementary measurement checks, use the original ABC checkpoints
   and run `reconstruct --preflight`, `reconstruct`, `validate`, and `nested`.

The [shared-data builder](../scripts/build_focal_research_data.py) exports the
CSV from the historical tables. The [PI input builder](../scripts/build_focal_pi_model_input.py)
creates a model lookup from the PI flags for the released cohort. Run either
script with `--help` for its inputs. The original author matching and cohort
construction code was unavailable. The complete model replay remains unverified.
