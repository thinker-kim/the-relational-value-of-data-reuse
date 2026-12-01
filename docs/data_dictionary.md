# Analysis variables

The [variable list](../results/baseline/11_paper_variable_dictionary.csv)
gives the exact column names and years used for each measure. The
[sample flow table](../results/baseline/16_paper_sample_flow.csv) shows how
many researcher pairs were included at each step.

## Where the variables are constructed

`T` is the index year for a researcher pair.

| Role | What we measure | Code |
| --- | --- | --- |
| Outcome and H3 intermediate variable | First coauthorship in years `T+3` through `T+7` (`newco_main`). | [Coauthorship histories](../scripts/08_build_researcher_histories.py) find the first year a pair published together. The [model engine](../model/model_engine.py) sets the outcome in `attach_covariates`. |
| Outcome | The pair’s mean normalized citation performance for publications in `T+3` through `T+7`, modeled as `log(1 + mean citation performance)`. | [Annual citation collection](../scripts/06_collect_annual_citations.py), [citation normalization](../scripts/09_normalize_citation_performance.py), and [model input preparation](../scripts/13_prepare_model_inputs.py) build the publication-level inputs. The [model engine](../model/model_engine.py) builds the pair outcome in `build_author_index` and `attach_covariates`. It keeps missing citation values as missing. |
| Explanatory variable | Cumulative author data coupling (ADC) through `T+2` (`adc`), whether ADC is positive (`coupling_any`), and the log measures used in the models. | [Researcher histories](../scripts/08_build_researcher_histories.py) link authors, publications, and studies. [ADC construction](../scripts/10_compute_author_data_coupling.py) calculates ADC. The [model engine](../model/model_engine.py) matches zero-ADC pairs and applies the log transformations. |
| Moderator | Number of mutual coauthors before `T`, whether there are any, and `log(1 + mutual coauthors)`. | [Coauthorship histories](../scripts/08_build_researcher_histories.py) supply coauthor links. The [model engine](../model/model_engine.py) counts common coauthors in `add_mutual` and builds the ADC interaction in `run_models`. |
| Control | Topical similarity (`pre5_topic_cosine`) between the two researchers in `T-5` through `T-1`. | [Metadata export](../scripts/04_export_openalex_metadata.py) and [model input preparation](../scripts/13_prepare_model_inputs.py) supply the topics. The [model engine](../model/model_engine.py) uses the three highest-scoring topics per publication and computes cosine similarity. See `build_topic_tables`, `topic_profile`, and `add_topic`. |
| Controls | Prior publication counts, citation performance, publications citing datasets, coauthor counts, ADC network connections, and career age. | [Researcher histories](../scripts/08_build_researcher_histories.py), [citation normalization](../scripts/09_normalize_citation_performance.py), and [ADC construction](../scripts/10_compute_author_data_coupling.py) supply the inputs. The [model engine](../model/model_engine.py) combines each researcher’s measures into pair-level controls in `build_author_index` and `attach_covariates`. |
| Controls | Number of researchers in the pair with a recorded ICPSR PI role and whether the two researchers ever shared an institution in the records used. | [ICPSR input preparation](../scripts/01_prepare_icpsr_inputs.py), [affiliation export](../scripts/export_institutions.py), and [model input preparation](../scripts/13_prepare_model_inputs.py) supply the records. The [model engine](../model/model_engine.py) builds the controls in `add_ever_controls`. |
| Robustness analyses | ADC adjusted for common third-party coauthors, author bibliographic coupling (ABC), and both adjustments together. | [Third-party ADC adjustment](../scripts/14_compute_third_party_adjusted_adc.py), [reference histories](../scripts/08_build_researcher_histories.py), and the [model runner](../scripts/15_run_hypothesis_models.py). ABC uses observed references. A pair with no shared references is kept distinct from a pair with missing reference data. |
| Robustness analysis | Citation performance based on complete five-year citation windows. | [Model input preparation](../scripts/13_prepare_model_inputs.py) builds the input for [model runner](../scripts/15_run_hypothesis_models.py) mode `strict5`. |
| Supplementary measures | Age and popularity of datasets used by both researchers. | [Dataset measures](../scripts/12_compute_dataset_covariates.py). |

See the [run steps](reproduction.md) for the order of these analyses.
