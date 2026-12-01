#!/usr/bin/env python3
"""Export focal names, PI flags, and publication-to-study links from historical data."""

import argparse
import csv
import re
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import pyarrow.parquet as pq

try:
    from orjson import loads as load_payload
except ImportError:
    from json import loads as load_payload


def short_id(value):
    return value.rstrip("/").rsplit("/", 1)[-1] if isinstance(value, str) else ""


def doi_key(value):
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", value.strip(" ")).lower() if value else ""


def scan_openalex_works(source, cohort, refs_by_doi):
    names = {}
    works_by_ref = defaultdict(set)
    for batch in pq.ParquetFile(source).iter_batches(batch_size=2048, columns=["id", "payload"]):
        for work_id, payload in zip(batch.column(0).to_pylist(), batch.column(1).to_pylist()):
            work = load_payload(payload)
            paper = short_id(work_id)
            year = work.get("publication_year")
            for ref_id in refs_by_doi.get(doi_key(work.get("doi")), ()):
                works_by_ref[ref_id].add(paper)
            for entry in work.get("authorships") or []:
                profile = entry.get("author") or {}
                author = short_id(profile.get("id"))
                if author in cohort:
                    name = (profile.get("display_name") or "").strip()
                    if name:
                        candidate = (int(year) if year is not None else -1, name)
                        names[author] = max(candidate, names.get(author, candidate))
    resolved = {ref_id: next(iter(works)) for ref_id, works in works_by_ref.items()
                if len(works) == 1}
    return names, resolved


def write_csv(path, header, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def bibliography_links(matches, studies, cohort):
    refs_by_doi, studies_by_ref = defaultdict(set), defaultdict(set)
    eligible = set()
    for row in pq.read_table(matches, columns=["ref_id", "authorid", "doi", "pub_year"]).to_pylist():
        key = doi_key(row["doi"])
        if key:
            refs_by_doi[key].add(row["ref_id"])
        if row["authorid"] in cohort and row["pub_year"] is not None:
            if 1800 <= int(row["pub_year"]) <= 2100:
                eligible.add(row["ref_id"])
    for row in pq.read_table(studies, columns=["ref_id", "study_id"]).to_pylist():
        if row["ref_id"] in eligible and row["study_id"] is not None:
            studies_by_ref[row["ref_id"]].add(row["study_id"])
    return refs_by_doi, studies_by_ref


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cohort_csv", type=Path)
    parser.add_argument("works_parquet", type=Path)
    parser.add_argument("pi_parquet", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--bibliography-matches", type=Path, required=True)
    parser.add_argument("--bibliography-studies", type=Path, required=True)
    args = parser.parse_args()

    with args.cohort_csv.open(newline="", encoding="utf-8") as handle:
        cohort = {row["openalex_author_id"] for row in csv.DictReader(handle)}
    if len(cohort) != 52471:
        parser.error("Expected the 52,471-author analysis cohort.")
    pi_authors = {
        value.strip() for value in pq.read_table(args.pi_parquet, columns=["authorid"])["authorid"].to_pylist()
        if isinstance(value, str) and value.strip().lower() not in {"", "nan", "none", "null", "<na>"}
    }

    args.output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output_dir) as temporary:
        staging = Path(temporary)
        refs, studies = bibliography_links(args.bibliography_matches, args.bibliography_studies, cohort)
        names, resolved = scan_openalex_works(args.works_parquet, cohort, refs)
        write_csv(staging / "focal_author_names.csv", ["openalex_author_id", "openalex_display_name"],
                  ((author, names.get(author, (None, ""))[1]) for author in sorted(cohort)))
        write_csv(staging / "focal_pi_experience.csv", ["openalex_author_id", "ever_icpsr_pi"],
                  ((author, int(author in pi_authors)) for author in sorted(cohort)))
        linked = {(resolved[ref], study) for ref, study_ids in studies.items() if ref in resolved
                  for study in study_ids}
        write_csv(staging / "focal_icpsr_publication_ids.csv", ["openalex_work_id"],
                  ((work,) for work in sorted({work for work, _ in linked})))
        write_csv(staging / "focal_publication_study_links.csv",
                  ["openalex_work_id", "icpsr_study_id"], sorted(linked))
        for file in staging.iterdir():
            file.replace(args.output_dir / file.name)


if __name__ == "__main__":
    main()
