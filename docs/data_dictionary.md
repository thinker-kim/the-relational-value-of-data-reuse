# Data dictionary

The [baseline variable dictionary](../results/v45_baseline/11_paper_variable_dictionary.csv) gives paper labels and measurement windows. The [input-schema export](../results/v45_baseline/01_input_schema.csv) lists the model-stage schema. [Matched sample flow](../results/v45_baseline/16_paper_sample_flow.csv) records the transitions used for the main analyses.

`adc` is cumulative author data coupling. `coupling_any` is its positive indicator. `newco_main` is first observed direct coauthorship. `mean_post_mncs_primary` is the pair's mean normalized citation performance, modeled as `log1p_mean_post_mncs_primary`. `log1p_abc_observed` represents observed reference coupling. A genuine zero overlap and unavailable reference evidence are treated differently.
