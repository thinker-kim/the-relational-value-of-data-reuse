# Reproduction

Use Python 3.12 with the tested package versions listed in `requirements.txt`. Historical bytecode filenames indicate Python 3.9. The original dependency versions and environment logs were unavailable.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
bash scripts/run_pipeline.sh verify
```

The verifier works without scientific Python packages. Use `--check-runtime` to import the required libraries and report their versions. For data processing, source an edited copy of `config.example.env`, provide the source data and historical inputs available to you, then run individual stages. The launcher links the code and engine into the private run directory, and historical results in this repository remain available for comparison.

## Collect publication histories using the shared author IDs

The shared CSV identifies the study cohort and its ICPSR-linked papers. To
collect the broader publication history available in OpenAlex for those
authors, use the [Works collector](../scripts/02_collect_openalex_works.py).
It reads the `author` rows, queries OpenAlex by author ID, and saves
paginated results that can be resumed. Use a separate run directory for a
fresh collection and set `OPENALEX_API_KEY` before running these commands.

```sh
export ADC_ROOT=/path/to/new-run
ADC_ENABLE_LIVE_API=1 bash scripts/run_pipeline.sh works --cohort-csv "$PWD/data/focal_research_data.csv"
ADC_EXPORT_SKIP_AUTHOR_PROFILES=1 bash scripts/run_pipeline.sh export
```

The [metadata exporter](../scripts/04_export_openalex_metadata.py) deduplicates
the collected Works and extracts publication years, authorships, affiliations,
references, and topics. The [variable construction code](data_dictionary.md)
uses these records for coauthorship and mutual coauthors, publication counts,
career age, institutional overlap, ABC, and topical similarity. Citation
outcomes also need annual citation data. ADC additionally uses ICPSR
publication–study evidence. A current OpenAlex collection can differ from
the historical snapshot used for the paper.

## Execution order from source dependencies

1. Run `foundation` after staging the original workbook, CSV, cohort, crosswalk, and PI file. The supplied code starts after earlier author-profile acquisition and matching.
2. Stage the historical author profiles, Works pages, and their collection checkpoints. Run `filter`, then `export` once the Works collection is complete. For fresh Works collection from the released cohort, use the commands above.
3. Stage the annual citation store. To reconstruct annual counts, the `citations` stage can initialize the database with `--max-requests 0`, followed by `prefill` and opt-in live `citations` as needed. Check the original prefill cutoff before exact replay. `citation-qc` checks coverage. Never substitute fresh data for the historical analysis archive without recording the difference.
4. Run `histories`, `normalize`, `adc`, and then `describe` or `covariates` as needed. Run `prepare` for model-ready inputs and `thirdparty` for the third-party exposure artifacts.
5. Run `bash scripts/run_pipeline.sh model --mode MODE` for each of `baseline abc thirdparty combined strict5`, then `compare`. Each mode writes to `results/MODE/` in the private run directory. The default positive input comes from `prepare`. The third-party and combined modes additionally require the adjustment Parquet from `thirdparty`. ABC and combined require observed-reference histories from `histories`. The runner also accepts `--positive-file`.
6. For exact measurement validation, stage original ABC zero checkpoints, original ABC QC and coefficient files and the corresponding verified ABC completion record in the private run. Run `reconstruct --preflight`, then `reconstruct`, `validate`, and `nested`. A freshly run ABC model does not establish that the historical zero rows are identical. The reconstruction checks the original partition inventory and uses the renamed runner's AST preamble. Its completion markers remain runtime evidence, including the historical ABC marker. Generated markers for upstream stages cannot substitute for original ABC checkpoints.

The wrapper preserves the model runner's original defaults of 16 threads and 170 GB and exposes overrides. Other stages use their original default resource settings; the measurement scripts provide explicit resource flags. Actual peak RAM, disk use, and elapsed time were not available in the supplied logs. The historical Works archive covers over 5.4 million works, the candidate pool over 40 million pair observations, and the withheld third-party result ZIP is approximately 421 MB compressed.

## Compare against archived results

Use `docs/output_mapping.csv` to locate the correct outputs and check literal counts and matched keys before comparing estimates. Verify missingness and sample sizes per model. Compare regenerated coefficients, standard errors, products and intervals at original precision and at the paper's displayed precision. The archived aggregate results are the reference when exact row-level replay is unavailable.

To render the workspace's statistical figure layouts from the saved CSVs, run:

```sh
python scripts/render_manuscript_figures.py results --output /path/to/rendered-figures
```

The historical finish jobs requested 224 GB of RAM. Peak usage and the
effective historical citation prefill cutoff are unavailable.

## Run from the shared package

```sh
bash scripts/run_pipeline.sh verify
python scripts/render_manuscript_figures.py results --output /path/to/figures
```

## Rebuild the shared dataset from historical inputs

```sh
python scripts/build_focal_research_data.py \
  "$COHORT_PARQUET" "$OPENALEX_WORKS_PARQUET" "$PI_PARQUET" \
  "$ICPSR_STUDY_METADATA_CSV" focal_research_data.csv \
  --bibliography-matches "$BIBLIOGRAPHY_MATCHES_PARQUET" \
  --bibliography-studies "$BIBLIOGRAPHY_STUDIES_PARQUET"
```

For a model-only replay restricted to the focal cohort, generate the PI lookup:

```sh
python scripts/build_focal_pi_model_input.py data/focal_research_data.csv \
  "$MODEL_PI_LOOKUP_PARQUET"
```

The historical matching and cohort-construction programs were unavailable.
The published CSV supplies the historical matched identifiers, including ICPSR
`REF_ID`. Complete model refitting also needs the archived OpenAlex inputs,
the original analytical staging files, and the matching checkpoints relevant
to the requested specification. The full model replay remains unverified.
