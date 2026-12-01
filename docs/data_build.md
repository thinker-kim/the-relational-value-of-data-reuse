# Data construction and checkpoint reuse

## Run from the shared package

Verify the saved results and regenerate Figures 2–4 from their aggregate inputs. These commands require no raw ICPSR files, matching records, or API calls.

```sh
bash scripts/run_pipeline.sh verify
python scripts/render_manuscript_figures.py results --output /path/to/rendered-figures
```

## Reuse historical intermediate files locally

Run the [cohort export script](../scripts/export_focal_author_ids.py) on the historical filtered cohort checkpoint to regenerate the [shared ID list](../data/focal_openalex_author_ids.csv). This export reads only the author ID column.

```sh
python scripts/export_focal_author_ids.py /path/to/focal_authors.parquet /path/to/exported-ids.csv
```

The following historical files can be staged in a private `ADC_ROOT` when available. Keep their original names. Each stage also needs the other inputs specified in its code and the [reproduction guide](reproduction.md).

| Private path | Construction or use |
| --- | --- |
| `staging/focal_authors.parquet` | [Profile filter](../scripts/03_filter_focal_authors.py) selects the retained cohort. |
| `staging/focal_authors_original_53971.parquet`, `staging/focal_bibliography_matches.parquet`, `staging/bib_original.parquet`, `staging/bib_ref_study.parquet`, `staging/bib_ref_author_names.parquet`, `staging/pi_existing.parquet` | [Foundation](../scripts/01_prepare_icpsr_inputs.py) produces the bibliography and study tables and stages the pre-existing matches, cohort, and PI records. The original creation code for those pre-existing inputs was unavailable. |
| `staging/openalex_unique_work_payloads.parquet` | [Metadata export](../scripts/04_export_openalex_metadata.py) consolidates previously collected OpenAlex Works records. |
| `staging/citation_window_counts.parquet`, `staging/citation_year_counts.parquet` | [Citation normalization](../scripts/09_normalize_citation_performance.py) exports the window and annual counts. |
| `staging/positive_by_study.parquet` | [ADC construction](../scripts/10_compute_author_data_coupling.py) produces study-level positive coupling evidence for the [third-party adjustment](../scripts/14_compute_third_party_adjusted_adc.py). |
| `staging/zero_checkpoints_<mode>/zero_*.parquet` | [Model runner](../scripts/15_run_hypothesis_models.py) manages the mode-specific historical matched-zero partitions. Keep the original ABC partitions and completion record for exact measurement reconstruction. |

The [model runner](../scripts/15_run_hypothesis_models.py) uses the same engine for the main analysis (`baseline`) and robustness analyses (`abc`, `thirdparty`, `combined`, and `strict5`). Refitting requires the model-ready private inputs. The files listed above document available entry points for checkpoint reuse. Full checkpoint-to-model execution has not been verified with this subset.
