# Validation and release review

## Checks completed

- Compared 426 included aggregate outputs to the original archives by SHA-256. The verifier also checked that mapped output files exist.
- Matched H3 path estimates, total associations, and indirect estimates across all five specifications to the comparison table. Recomputed the indirect products and checked the 0.35%–0.89% range. Confirmed the focal researcher counts (53,971 before profile filtering and 52,471 after filtering) and the archived positive dyad count (24,263,256).
- Compiled the packaged Python source, verified the model-to-measurement code handoff, checked shell syntax, and imported the pinned packages under Python 3.12.2.
- Passed the exact tied-rank correlation self-test and the OLS, VIF, and repeated/reversed-dyad covariance self-tests.
- Rendered Figures 2–4 in PDF and PNG using the packaged aggregate files. The rendering script uses the original archived estimates.

## Repository layout audit

The [rename map](script_renames.csv) covers the 19 numbered entry points, three shared helpers, and the model engine at `model/model_engine.py`. The five result directories use the model names directly: `baseline`, `abc`, `thirdparty`, `combined`, and `strict5`. Historical QC is under `manifests/historical/`. The private input subdirectories are documented in the [input guide](../inputs/README.md) and are created in the private run directory when authorized inputs are staged.

The tracked files exclude the watchdog, backups, bytecode, credentials, runtime markers, and raw inputs. The 243 tracked result CSV headers were screened for researcher-, work-, study-, and pair-identifier columns. See the [source inventory](file_inventory.csv) for file-level inclusion and exclusion decisions.

## Reproduction limits

The full pipeline remains unverified. The measurement reconstruction preflight detected missing historical inputs, including the analytic dyad sample, PI scaffold, OpenAlex-dependent intermediates, and ABC checkpoints. See the [input guide](../inputs/README.md) and [reproduction instructions](reproduction.md) for the required layout and stage dependencies. The two identifier-bearing robustness Parquets were inspected for metadata only and are documented in [withheld_artifacts.csv](withheld_artifacts.csv).

## Release status

This is a local release candidate. Confirm the software license, rights to share the included files, and the output mapping against the final manuscript before publishing. Use the verified repository URL in the manuscript once available. See the [archival plan and Data Availability Statement](archival_plan.md).
