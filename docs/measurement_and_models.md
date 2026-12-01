# Measurement and models

The unit is an unordered researcher-pair observation anchored to an index year T. ADC sums the minimum eligible dataset-use count across the two histories by shared dataset through T+2. Outcome follow-up is T+3 through T+7. The primary samples exclude observed direct coauthorship through T+2.

H1 uses a linear probability model. H2 uses OLS on log-transformed pair citation performance. Continuous ADC uses `log(1 + ADC)`. The two-part specification uses the positive-ADC indicator and the log of positive ADC, with intensity set to zero at ADC zero. H3 estimates the product of two associations on a common citation-complete sample and divides by the total model-scale association. H4 tests the interaction with log-transformed prior mutual coauthor counts. H3 is a statistical decomposition of observational estimates.

The primary engine uses the historical actor-overlap covariance. The same-sample validation models use repeat-corrected covariance with unordered-dyad cluster subtraction. Strict5 applies complete five-year citation accumulation windows. The full-calendar sensitivity restricts index years through 2018 for full outcome follow-up through 2025. See Supplementary Tables S2–S5 via the [output map](output_mapping.csv).
