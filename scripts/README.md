# Analysis scripts

Start with the [run guide](../docs/reproduction.md) for commands and required data.
The [variable guide](../docs/data_dictionary.md) explains what each measure means.

## Collect and prepare data

| File | What it does |
| --- | --- |
| [`01_prepare_icpsr_inputs.py`](01_prepare_icpsr_inputs.py) | Prepares ICPSR publication, study, and PI records. It uses the original author matches and cohort as inputs. |
| [`02_collect_openalex_works.py`](02_collect_openalex_works.py) | Collects OpenAlex publications by author ID and saves progress so a run can resume. |
| [`03_filter_focal_authors.py`](03_filter_focal_authors.py) | Uses the historical profile records to retain the 52,471 researchers with a successful OpenAlex profile lookup. |
| [`04_export_openalex_metadata.py`](04_export_openalex_metadata.py) | Combines duplicate publication records and exports publication years, authorships, references, topics, and affiliations. |
| [`export_institutions.py`](export_institutions.py) | Reads affiliations from OpenAlex publications. The export feeds the shared-institution control. |
| [`05_prefill_citation_counts.py`](05_prefill_citation_counts.py) | Uses available counts in saved OpenAlex records to fill citation windows that pass the coverage rules. |
| [`06_collect_annual_citations.py`](06_collect_annual_citations.py) | Collects citation counts by year for the citation outcomes and baseline citation controls. |

## Build variables and fit models

| File | What it does |
| --- | --- |
| [`08_build_researcher_histories.py`](08_build_researcher_histories.py) | Builds publication, first coauthorship, reference, and topic histories. It also connects authors and publications to ICPSR studies. Use `--shared-data` with `--bibliography` to build those links from the shared CSV and the original publication years. |
| [`09_normalize_citation_performance.py`](09_normalize_citation_performance.py) | Normalizes publication citation counts by publication year, type, field, and observed citation window. |
| [`10_compute_author_data_coupling.py`](10_compute_author_data_coupling.py) | Finds researcher pairs with shared dataset use and calculates their index year and cumulative ADC. |
| [`12_compute_dataset_covariates.py`](12_compute_dataset_covariates.py) | Calculates the age and popularity of shared datasets for supplementary use. |
| [`13_prepare_model_inputs.py`](13_prepare_model_inputs.py) | Assembles the model inputs. It prepares the standard and complete five-year citation measures, topics, institutions, and other input tables. Use `--shared-data` to build the PI lookup from the shared flags. |
| [`14_compute_third_party_adjusted_adc.py`](14_compute_third_party_adjusted_adc.py) | Recalculates ADC for the robustness checks that address data use involving common third-party coauthors. |
| [`15_run_hypothesis_models.py`](15_run_hypothesis_models.py) | Runs H1–H4 with the main and robustness specifications. It also supplies the observed-reference ABC adjustment. |
| [`16_compare_model_specifications.py`](16_compare_model_specifications.py) | Compares estimates, sample sizes, and indirect associations across the five specifications. |
| [`17_reconstruct_measurement_sample.py`](17_reconstruct_measurement_sample.py) | Rebuilds the supplementary measurement sample using the saved ABC matches. |
| [`18_validate_proximity_measures.py`](18_validate_proximity_measures.py) | Computes distributions and correlations for the proximity measures and summarizes dataset concentration. |
| [`19_run_nested_regressions.py`](19_run_nested_regressions.py) | Fits supplementary nested models on common samples and checks collinearity. |

The [model engine](../model/README.md) builds the researcher-pair outcomes,
mutual coauthors, topic similarity, and other controls used by the model runner.

## Build and use the shared files

| File | What it does |
| --- | --- |
| [`build_focal_research_data.py`](build_focal_research_data.py) | Builds the shared CSV with researcher, institution, PI, publication, and study records. |
| [`build_focal_pi_model_input.py`](build_focal_pi_model_input.py) | Converts the shared PI flags into a model input for the released authors. |
| [`render_manuscript_figures.py`](render_manuscript_figures.py) | Recreates Figures 2–4 from the included summary results. |
| [`run_pipeline.sh`](run_pipeline.sh) | Runs the setup checks, figure export, data collection, or a selected analysis stage. |
| [`verify_release.py`](verify_release.py) | Checks the shared CSV, results, and output index. |
| [`common.py`](common.py) | Shares file paths and DuckDB setup across scripts. |
| [`measurement_common.py`](measurement_common.py) | Shares inputs and helper functions across the supplementary measurement scripts. |
