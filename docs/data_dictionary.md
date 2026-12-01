# Data dictionary

The [baseline variable dictionary](../results/baseline/11_paper_variable_dictionary.csv) gives paper labels and measurement windows. [Matched sample flow](../results/baseline/16_paper_sample_flow.csv) records the transitions used for the main analyses.

`adc` is cumulative author data coupling. `coupling_any` is its positive indicator. `newco_main` is first observed direct coauthorship. `mean_post_mncs_primary` is the pair's mean normalized citation performance, modeled as `log1p_mean_post_mncs_primary`. `log1p_abc_observed` represents observed reference coupling. A genuine zero overlap and unavailable reference evidence are treated differently.

## Where the variables are constructed

`T` is the dyad index year. The [saved variable dictionary](../results/baseline/11_paper_variable_dictionary.csv)
lists the individual columns and their windows. The following crosswalk
identifies the executable implementation for each variable family.

| Role | Variables | Construction code |
| --- | --- | --- |
| Outcome and H3 intermediate variable | First direct coauthorship in `T+3:T+7` | [Coauthorship histories](../scripts/08_build_researcher_histories.py) build first-coauthorship years. [Model engine](../model/model_engine.py) `attach_covariates` assigns `newco_main`. |
| Outcome | Mean normalized citation impact in `T+3:T+7` and its `log1p` transform | [Annual citation collection](../scripts/06_collect_annual_citations.py), [normalization](../scripts/09_normalize_citation_performance.py), and [model-input adapter](../scripts/13_prepare_model_inputs.py) build work-level citation inputs. [Model engine](../model/model_engine.py) `build_author_index` and `attach_covariates` build the dyad outcome and preserve missing citation histories. |
| Focal explanatory variable | Cumulative ADC through `T+2`, positive ADC indicator, `log1p(ADC)`, and positive-part log ADC | [Researcher histories](../scripts/08_build_researcher_histories.py) links authors, works, and studies. [ADC construction](../scripts/10_compute_author_data_coupling.py) builds the shared-data exposure. The [model engine](../model/model_engine.py) constructs sampled zeros, combines positive and zero dyads, and applies model transforms. |
| Moderator | Count, `log1p`, and presence of mutual coauthors strictly before `T` | [Coauthorship histories](../scripts/08_build_researcher_histories.py) and [model engine](../model/model_engine.py) `add_mutual` and the model-fitting functions. |
| Control | Pre-index topical cosine similarity | [Metadata export](../scripts/04_export_openalex_metadata.py), [model-input adapter](../scripts/13_prepare_model_inputs.py), and [model engine](../model/model_engine.py) `build_topic_tables`, `topic_profile`, and `add_topic`. The engine uses weighted top-three topics over `T-5:T-1`. |
| Controls | Recent publication count, baseline normalized citation impact, prior data-citing publications, prior coauthor degree, prior ADC-network degree, and career age | [Researcher histories](../scripts/08_build_researcher_histories.py), [citation normalization](../scripts/09_normalize_citation_performance.py), [ADC construction](../scripts/10_compute_author_data_coupling.py), and [model engine](../model/model_engine.py) `build_author_index` and `attach_covariates`. The engine constructs the specified dyad means, minima, gaps, and log transforms. |
| Controls | Ever ICPSR PI count and ever shared institution | [Foundation input staging](../scripts/01_prepare_icpsr_inputs.py), [institution export](../scripts/export_institutions.py), [model-input adapter](../scripts/13_prepare_model_inputs.py), and [model engine](../model/model_engine.py) `add_ever_controls`. |
| Robustness exposure and control | Third-party-adjusted ADC, observed-reference ABC, and their combined specification | [Third-party evidence adjustment](../scripts/14_compute_third_party_adjusted_adc.py), [reference histories](../scripts/08_build_researcher_histories.py), and [model runner](../scripts/15_run_hypothesis_models.py). |
| Robustness outcome input | Citation normalization restricted to complete five-year windows | [Model-input adapter](../scripts/13_prepare_model_inputs.py) and [model runner](../scripts/15_run_hypothesis_models.py) with `--mode strict5`. |
| Supplementary measures | Shared-dataset age and popularity | [Dataset covariates](../scripts/12_compute_dataset_covariates.py) calculates these on shared datasets for supplementary use. |

The [execution guide](reproduction.md) gives the order for building these inputs
and fitting the main, robustness, and supplementary models.
