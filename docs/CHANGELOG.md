# Packaging changes

- Copied active scripts and the required model engine under descriptive names and updated dynamic references. See [rename table](script_renames.csv).
- Added portable project root defaults, resource overrides, and an explicit citation cutoff option. API credentials come from the environment. Credential values are removed from collector error strings.
- Preserved original aggregate numbers and canonical result paths. Removed historical absolute storage paths from packaged text metadata. Historical QC is separate from runtime completion state.
- Documented the dependencies that require historical inputs and authorized checkpoints. Preserved the matched-zero, citation, covariance, and estimation logic.
- Added the conceptual figure and the workspace's statistical figure renderer. The renderer accepts the packaged results directory or the historical ZIP.
