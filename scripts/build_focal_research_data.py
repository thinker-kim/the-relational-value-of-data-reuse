#!/usr/bin/env python3
"""Build the focal researcher, PI, and ICPSR publication linkage CSV."""

import argparse
import csv
import re
from collections import defaultdict
from pathlib import Path

import pyarrow.parquet as pq

try:
    from orjson import loads as load_payload
except ImportError:
    from json import loads as load_payload


def short_id(value):
    return value.rstrip("/").rsplit("/", 1)[-1] if isinstance(value, str) else ""


def doi_key(value):
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", value.strip(" ")).lower() if value else ""


def add_institutions(institutions, author, authorship):
    for entry in authorship.get("institutions") or []:
        institution = short_id(entry.get("id"))
        if re.fullmatch(r"I[0-9]+", institution):
            key = (author, institution)
            name = (entry.get("display_name") or "").strip()
            institutions[key] = max(name, institutions.get(key, ""))


def scan_openalex_works(source, cohort, refs_by_doi, row_groups=None):
    names = {}
    works_by_ref = defaultdict(set)
    institutions = {}
    for batch in pq.ParquetFile(source).iter_batches(
            batch_size=512, row_groups=row_groups, columns=["id", "payload"]):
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
                    add_institutions(institutions, author, entry)
                    name = (profile.get("display_name") or "").strip()
                    if name:
                        candidate = (int(year) if year is not None else -1, name)
                        names[author] = max(candidate, names.get(author, candidate))
    resolved = {ref_id: next(iter(works)) for ref_id, works in works_by_ref.items()
                if len(works) == 1}
    return names, resolved, institutions


def read_cohort(path):
    values = pq.read_table(path, columns=["authorid"])["authorid"].to_pylist()
    if (len(values) != 52471 or len(set(values)) != 52471
            or any(not isinstance(value, str) or not re.fullmatch(r"A[0-9]+", value)
                   for value in values)):
        raise ValueError("Expected 52,471 unique historical OpenAlex author IDs.")
    return set(values)


def bibliography_links(matches, studies, cohort):
    refs_by_doi, studies_by_ref = defaultdict(set), defaultdict(set)
    author_refs = set()
    for row in pq.read_table(matches, columns=["ref_id", "authorid", "doi", "pub_year"]).to_pylist():
        ref, author, year = row["ref_id"], row["authorid"], row["pub_year"]
        if ref is None:
            continue
        key = doi_key(row["doi"])
        if key:
            refs_by_doi[key].add(ref)
        if author in cohort and year is not None and 1800 <= int(year) <= 2100:
            author_refs.add((author, ref))
    eligible = {ref for _, ref in author_refs}
    for row in pq.read_table(studies, columns=["ref_id", "study_id"]).to_pylist():
        if row["ref_id"] in eligible and row["study_id"] is not None:
            studies_by_ref[row["ref_id"]].add(row["study_id"])
    return refs_by_doi, studies_by_ref, {
        (author, ref) for author, ref in author_refs if ref in studies_by_ref
    }


def read_pi_links(pi_path, studies_path, cohort):
    series_by_study = defaultdict(set)
    with studies_path.open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            series = row["SERIES"].strip().removesuffix(".0")
            if series:
                series_by_study[int(row["STUDY"])].add(series)
    pi_authors, links = set(), set()
    for row in pq.read_table(pi_path, columns=["authorid", "study_no"]).to_pylist():
        author = (row["authorid"] or "").strip()
        if author in cohort:
            pi_authors.add(author)
            study = row["study_no"]
            if study is not None:
                links.update((author, study, series) for series in series_by_study.get(study, {""}))
    return pi_authors, links


INSTITUTION_FIELDS = ("openalex_institution_id", "institution_name")


def institution_rows(institutions):
    for (author, institution), name in sorted(institutions.items()):
        yield ("author_institution", author, "", "", "", "", "", "", institution, name)


def write_focal_data(output, cohort, names, pi_authors, pi_links, author_refs, studies, resolved,
                     institutions):
    with output.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["record_type", "openalex_author_id", "openalex_display_name", "ever_icpsr_pi",
                         "icpsr_ref_id", "openalex_work_id", "icpsr_study_id", "icpsr_series_id",
                         *INSTITUTION_FIELDS])
        for author in sorted(cohort):
            writer.writerow(("author", author, names.get(author, (None, ""))[1],
                             int(author in pi_authors), "", "", "", "", "", ""))
        for author, study, series in sorted(pi_links):
            writer.writerow(("pi_study", author, "", "", "", "", study, series, "", ""))
        for author, ref in sorted(author_refs):
            writer.writerow(("author_publication", author, "", "", ref, resolved.get(ref, ""), "", "", "", ""))
        for ref, study_ids in sorted(studies.items()):
            for study in sorted(study_ids):
                writer.writerow(("publication_study", "", "", "", ref, resolved.get(ref, ""), study, "", "", ""))
        writer.writerows(institution_rows(institutions))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cohort_parquet", type=Path)
    parser.add_argument("works_parquet", type=Path)
    parser.add_argument("pi_parquet", type=Path)
    parser.add_argument("study_metadata", type=Path)
    parser.add_argument("output_csv", type=Path)
    parser.add_argument("--bibliography-matches", type=Path, required=True)
    parser.add_argument("--bibliography-studies", type=Path, required=True)
    args = parser.parse_args()

    cohort = read_cohort(args.cohort_parquet)
    refs, studies, author_refs = bibliography_links(args.bibliography_matches, args.bibliography_studies, cohort)
    names, resolved, institutions = scan_openalex_works(args.works_parquet, cohort, refs)
    pi_authors, pi_links = read_pi_links(args.pi_parquet, args.study_metadata, cohort)
    write_focal_data(args.output_csv, cohort, names, pi_authors, pi_links, author_refs, studies, resolved, institutions)


if __name__ == "__main__":
    main()
