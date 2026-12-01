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

To regenerate the [shared author metadata](../data/README.md) from locally
held historical exports, run:

```sh
python scripts/export_focal_author_metadata.py \
  data/focal_openalex_author_ids.csv \
  /path/to/openalex_unique_work_payloads.parquet \
  /path/to/pi_existing.parquet \
  /path/to/exported-metadata \
  --bibliography-matches /path/to/focal_bibliography_matches.parquet \
  --bibliography-studies /path/to/bib_ref_study.parquet
```

Export the PI study and series identifiers using the historical PI mapping and
the public MICA v1.0 [study metadata CSV](../inputs/README.md#obtain-the-icpsr-study-metadata).

```sh
python scripts/export_focal_pi_study_series.py \
  data/focal_openalex_author_ids.csv /path/to/pi_existing.parquet \
  /path/to/ICPSR_STUDIES.csv /path/to/focal_pi_study_series.csv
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

## Collection and variable construction

| Stage | Code |
| --- | --- |
| Collect historical OpenAlex publications and export authorships, affiliations, references, and topics | [Works collector](../scripts/02_collect_openalex_works.py) and [metadata export](../scripts/04_export_openalex_metadata.py) |
| Construct ADC and dataset controls | [Researcher histories](../scripts/08_build_researcher_histories.py), [ADC construction](../scripts/10_compute_author_data_coupling.py), and [dataset covariates](../scripts/12_compute_dataset_covariates.py) |
| Construct ABC | [Reference histories](../scripts/08_build_researcher_histories.py) and [observed-reference scoring in the model runner](../scripts/15_run_hypothesis_models.py) |
| Construct topical similarity | [Model-input adapter](../scripts/13_prepare_model_inputs.py) and [top-three topic profiles and cosine scoring in the model engine](../model/model_engine.py) |
| Construct citation outcomes and other controls | [Citation normalization](../scripts/09_normalize_citation_performance.py), [model-input adapter](../scripts/13_prepare_model_inputs.py), and [model engine](../model/model_engine.py) |
| Fit main and robustness models | [Model runner](../scripts/15_run_hypothesis_models.py) and [third-party ADC adjustment](../scripts/14_compute_third_party_adjusted_adc.py) |

The publication-to-study export joins matched focal bibliography records to
their historical study links. It uses normalized DOI matches with exactly
one OpenAlex Work per bibliography reference. The export writes both a distinct work ID list and a two-column table of observed publication–study links.

## Rebuilding variables that are not shared as dyad-level data

Use the [variable-to-code crosswalk](data_dictionary.md#where-the-variables-are-constructed)
and the [pipeline order](reproduction.md). Coauthorship and publication counts
require the historical authorships, ADC requires the author-to-work-to-study
evidence, ABC requires observed references, topic similarity requires topic
scores and publication years, and citation outcomes require annual citation
counts. The work–study CSV identifies linked works and studies. The historical
author-to-publication crosswalk is still needed to reproduce the original
author-level attribution and matched samples.

For dyads drawn from the released cohort, the binary PI flags can regenerate
the author lookup used by the model engine to count PI experience:

```sh
python scripts/build_focal_pi_model_input.py data/focal_pi_experience.csv \
  /path/to/private/08_pi_author_study_release.parquet
```

For a model-only replay, use the generated lookup as
`staging/v45_inputs/08_pi_author_study_release.parquet` in the private run.
The other prepared inputs are still required. The lookup contains the
`authorid` column read by the model engine. The foundation stage continues
to require the historical source with study and release-year fields.
