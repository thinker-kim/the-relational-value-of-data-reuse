# Model code

[`model_engine.py`](model_engine.py) builds the researcher-pair analysis
sample and fits H1–H4. It matches zero-ADC pairs, calculates first
coauthorship and citation outcomes, and builds mutual coauthors, topic
similarity, and other controls. It also computes the H3 indirect association
and H4 interaction and predictions.

Use the [model runner](../scripts/15_run_hypothesis_models.py) to choose the
main or robustness specification. See the [run guide](../docs/reproduction.md)
and [variable guide](../docs/data_dictionary.md).
