#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
python="${PYTHON:-python3}"
usage() {
  cat <<'EOF'
Usage: bash scripts/run_pipeline.sh STAGE [arguments]

Start here:
  quickstart OUTPUT_DIR   Verify included data and results, then render Figures 2–4
  verify                 Check the released data and results
  collect                Collect and export Works for the shared author cohort

Build variables from historical inputs:
  foundation, filter, works, export, prefill, citations
  histories, normalize, adc, covariates, prepare, thirdparty

Run analyses:
  model --mode MODE      baseline, abc, thirdparty, combined, or strict5
  compare, reconstruct, validate, nested
EOF
}
stage="${1:-}"
case "$stage" in
  ''|help|--help) usage; exit 0 ;;
  quickstart)
    [[ $# == 2 ]] || { usage >&2; exit 2; }
    "$python" "$repo/scripts/verify_release.py"
    exec "$python" "$repo/scripts/render_manuscript_figures.py" "$repo/results" --output "$2"
    ;;
  collect)
    [[ $# == 1 ]] || { usage >&2; exit 2; }
    bash "$repo/scripts/run_pipeline.sh" works --cohort-csv "$repo/data/focal_research_data.csv"
    ADC_EXPORT_SKIP_AUTHOR_PROFILES=1 exec bash "$repo/scripts/run_pipeline.sh" export
    ;;
  verify) shift; exec "$python" "$repo/scripts/verify_release.py" "$@" ;;
  foundation) script=01_prepare_icpsr_inputs ;;
  works) script=02_collect_openalex_works ;;
  filter) script=03_filter_focal_authors ;;
  export) script=04_export_openalex_metadata ;;
  prefill) script=05_prefill_citation_counts ;;
  citations) script=06_collect_annual_citations ;;
  histories) script=08_build_researcher_histories ;;
  normalize) script=09_normalize_citation_performance; marker=citation_metrics ;;
  adc) script=10_compute_author_data_coupling ;;
  covariates) script=12_compute_dataset_covariates ;;
  prepare) script=13_prepare_model_inputs; marker=v45_adapter ;;
  thirdparty) script=14_compute_third_party_adjusted_adc; marker=thirdparty_evidence ;;
  model) script=15_run_hypothesis_models ;;
  compare) script=16_compare_model_specifications ;;
  reconstruct) script=17_reconstruct_measurement_sample ;;
  validate) script=18_validate_proximity_measures ;;
  nested) script=19_run_nested_regressions ;;
  *) usage >&2; exit 2 ;;
esac
shift
: "${ADC_ROOT:?Set ADC_ROOT to a separate private run directory.}"
mkdir -p "$ADC_ROOT"
ADC_ROOT="$(cd "$ADC_ROOT" && pwd -P)"
export ADC_ROOT
case "$ADC_ROOT/" in "$repo/"*) echo "Run outputs must reside outside the release checkout." >&2; exit 2;; esac
if [[ "$stage" == works || "$stage" == citations ]]; then
  if [[ "${ADC_ENABLE_LIVE_API:-0}" != 1 && !( "$stage" == citations && " $* " == *" --max-requests 0 "* ) ]]; then
    echo "Set ADC_ENABLE_LIVE_API=1 to opt in to collection." >&2; exit 2
  fi
fi
for subdir in scripts model; do
  target="$ADC_ROOT/$subdir"
  if [[ ! -e "$target" && ! -L "$target" ]]; then
    ln -s "$repo/$subdir" "$target"
  elif [[ "$(cd "$target" && pwd -P)" != "$repo/$subdir" ]]; then
    echo "Use a private run directory linked to this release. Existing $subdir differs." >&2; exit 2
  fi
done
"$python" "$repo/scripts/$script.py" "$@"
# Reconstruction also verifies the actual files and third-party QC.
# An ABC checkpoint must be staged and confirmed as historical separately.
if [[ -n "${marker:-}" ]]; then
  mkdir -p "$ADC_ROOT/manifests"
  touch "$ADC_ROOT/manifests/.optimized_done_$marker"
fi
