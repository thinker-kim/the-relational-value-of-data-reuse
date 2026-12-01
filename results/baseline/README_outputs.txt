ADC zero-inclusive outputs v4.5 — final temporal/complete-case design

Baseline citation means are not imputed; genuine zeros remain eligible. Institutional overlap is missing when either researcher lacks institution records, and model-complete samples exclude those dyads. ADC=0 matching and all H1-H4 analyses require no direct coauthorship through T+2. H2, H3, and H4b additionally require an observed T+3:T+7 citation outcome.

Large intermediates are scratch-only.

00_manifest.json: design/configuration
01_input_schema.csv: schema audit (includes PI and institution sources)
02_positive_counts_by_year.csv: positive ADC cohorts
03_zero_match_qc_by_year.csv: pseudo-T zero matching success
04_combined_sample_qc.csv: combined sample counts/rates
05_variable_descriptives.csv: descriptive statistics
06_missingness.csv: variable missingness
07_main_coefficients.csv: all model coefficients
08_main_model_diagnostics.csv: model N/authors/within-R2
09_key_results.csv: focal coefficients
10_followup_qc_by_year.csv: cohort outcome/topic coverage
11_paper_variable_dictionary.csv: manuscript variable definitions
12_paper_descriptives_model_scale.csv: model-scale descriptives
13_paper_descriptives_raw_scale.csv: raw-scale descriptives
14_paper_table1_H1_H2.csv: manuscript-ready H1/H2 descriptive subset
15_paper_descriptives_by_coupling_status.csv: ADC=0 vs ADC>0 descriptives
16_paper_sample_flow.csv: sample sizes/coverage
17_ever_controls_source_qc.csv: source coverage for all-time PI/institution controls
18_ever_controls_sample_qc.csv: PI/institution-control distributions by analytic sample
19_h3_indirect_association.csv: same-sample H3 a-path, b-path, direct, total, and a*b indirect association with dyadic-robust delta-method CI

New v4.3 model controls:
- ever_pi_count: 0, 1, or 2 dyad members recovered from the legacy matched-person PI intermediate.
- ever_institution_overlap: 1 if both researchers have institution records and ever share at least one observed institution ID; 0 if both are observed with no overlap; missing if either researcher lacks institution data.

Both are treated as all-time controls. PI status is recovered from the prior matched-person PI intermediate; institution overlap has no usable dyad-aligned timing. They are not interpreted as pre-index covariates. Missing institutional coverage is not coded as no overlap.

New v4.4 H3 analysis:
- H3_TOTAL estimates the ADC-citation association on the H3 sample.
- H3_A_PATH estimates ADC -> subsequent first coauthorship on the same H3 sample.
- H3_PATH estimates citation performance on ADC + subsequent first coauthorship on the same H3 sample.
- 19_h3_indirect_association.csv reports a*b and a 95% CI using a joint dyadic actor-overlap robust delta method.
- Interpret a*b as a statistical indirect association, not a causal mediation effect.
