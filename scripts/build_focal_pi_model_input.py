#!/usr/bin/env python3
"""Build the model engine's PI lookup for dyads in the released focal cohort."""

import argparse
import csv
import re
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("focal_data_csv", type=Path, help="Released focal_research_data.csv")
    parser.add_argument("output", type=Path, help="New model-ready PI lookup Parquet")
    args = parser.parse_args()

    with args.focal_data_csv.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if not {"record_type", "openalex_author_id", "ever_icpsr_pi"} <= set(reader.fieldnames or []):
            parser.error("Expected the author ID and binary PI flag columns.")
        flags = {}
        for row in reader:
            if row["record_type"] != "author":
                continue
            author = row["openalex_author_id"]
            flag = row["ever_icpsr_pi"]
            if not author or not re.fullmatch(r"A[0-9]+", author) or author in flags:
                parser.error("Expected a unique OpenAlex author ID on each row.")
            if flag not in {"0", "1"}:
                parser.error("PI flags must be 0 or 1.")
            flags[author] = flag
    if len(flags) != 52471:
        parser.error("Expected 52,471 unique focal authors.")

    positive = pa.array(sorted(author for author, flag in flags.items() if flag == "1"),
                        type=pa.string())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as handle:
        pq.write_table(pa.table({"authorid": positive}), handle, compression="zstd")


if __name__ == "__main__":
    main()
