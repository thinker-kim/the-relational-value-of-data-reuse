#!/usr/bin/env python3
"""Export the ICPSR study and series IDs linked to focal researchers as PIs."""

import argparse
import csv
from pathlib import Path

import pyarrow.parquet as pq


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cohort_csv", type=Path)
    parser.add_argument("pi_parquet", type=Path)
    parser.add_argument("study_metadata", type=Path, help="MICA v1.0 ICPSR_STUDIES.csv")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    with args.cohort_csv.open(newline="", encoding="utf-8") as handle:
        cohort = {row["openalex_author_id"] for row in csv.DictReader(handle)}
    if len(cohort) != 52471:
        parser.error("Expected the 52,471-author analysis cohort.")

    series_by_study = {}
    with args.study_metadata.open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            study = int(row["STUDY"])
            series = row["SERIES"].strip().removesuffix(".0")
            if series:
                series_by_study.setdefault(study, set()).add(series)

    links = set()
    for row in pq.read_table(args.pi_parquet, columns=["authorid", "study_no"]).to_pylist():
        author = (row["authorid"] or "").strip()
        study = row["study_no"]
        if author in cohort and study is not None:
            links.update((author, study, series) for series in series_by_study.get(study, {""}))

    with args.output.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["openalex_author_id", "icpsr_study_id", "icpsr_series_id"])
        writer.writerows(sorted(links))


if __name__ == "__main__":
    main()
