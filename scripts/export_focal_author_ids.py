#!/usr/bin/env python3
"""Export the historical, profile-filtered cohort as a one-column CSV."""

import argparse
import csv
import re
from pathlib import Path

import pyarrow.parquet as pq


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path, help="Historical staging/focal_authors.parquet")
    parser.add_argument("output", type=Path, help="Path to a new CSV")
    args = parser.parse_args()

    author_ids = pq.read_table(args.checkpoint, columns=["authorid"])["authorid"].to_pylist()
    if any(not isinstance(value, str) or not re.fullmatch(r"A[0-9]+", value)
           for value in author_ids):
        parser.error("The checkpoint contains a missing or malformed OpenAlex author ID.")
    if len(author_ids) != 52471 or len(set(author_ids)) != 52471:
        parser.error("Expected exactly 52,471 rows with unique OpenAlex author IDs.")

    with args.output.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["openalex_author_id"])
        writer.writerows((author_id,) for author_id in sorted(author_ids))


if __name__ == "__main__":
    main()
