#!/usr/bin/env python3
"""Check release integrity and model handoffs without accessing research inputs."""
import argparse
import ast
import csv
import hashlib
import importlib
import importlib.metadata
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODES = ("baseline", "abc", "thirdparty", "combined", "strict5")


def rows(path):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        yield from csv.DictReader(handle)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check_sources():
    for directory in ("scripts", "model"):
        for path in (ROOT / directory).glob("*.py"):
            compile(path.read_bytes(), str(path), "exec")
    runner = ROOT / "scripts/15_run_hypothesis_models.py"
    assignments = ast.parse(runner.read_text()).body
    markers = [
        i for i, node in enumerate(assignments)
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "out" for target in node.targets)
    ]
    require(len(markers) == 1, "Measurement reconstruction requires one top-level out assignment")
    compile(ast.Module(body=assignments[:markers[0]], type_ignores=[]), str(runner), "exec")


def check_archive():
    items = list(rows(ROOT / "docs/result_checksums.csv"))
    for item in items:
        path = ROOT / item["path"]
        require(path.is_file(), f"Missing release artifact: {item['path']}")
        require(hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"],
                f"Archive SHA-256 mismatch: {item['path']}")
    print(f"Verified {len(items)} byte-identical archived outputs")


def check_results():
    comparison = {
        row["adjustment"]: row
        for row in rows(ROOT / "results/comparison/h3_indirect_by_adjustment.csv")
    }
    shares = []
    for mode in MODES:
        h3 = comparison[mode]
        if mode == "baseline":
            baseline, = rows(ROOT / "results/baseline/19_h3_indirect_association.csv")
            for field in ("n", "a_path", "b_path", "total_c", "indirect_a_times_b"):
                require(math.isclose(float(baseline[field]), float(h3[field]), rel_tol=1e-10),
                        f"Baseline comparison mismatch: {field}")
        effect = float(h3["indirect_a_times_b"])
        require(math.isclose(effect, float(h3["a_path"]) * float(h3["b_path"]), rel_tol=1e-10),
                f"H3 product mismatch: {mode}")
        shares.append(100 * effect / float(h3["total_c"]))
    require(f"{min(shares):.2f}" == "0.35" and f"{max(shares):.2f}" == "0.89",
            "Unexpected manuscript H3 range")
    for row in rows(ROOT / "docs/output_mapping.csv"):
        for relative in row["archived_sources"].split("|"):
            if relative:
                require((ROOT / relative).is_file(), f"Missing mapped output: {relative}")
    print("Five H3 modes and mapped paths checked")


def check_shared_data():
    path = ROOT / "data/focal_research_data.csv"
    authors, refs, author_refs, pi_authors, links = set(), {}, set(), set(), set()
    institutions = set()
    for row in rows(path):
        kind = row["record_type"]
        author = row["openalex_author_id"]
        ref = row["icpsr_ref_id"]
        work = row["openalex_work_id"]
        study = row["icpsr_study_id"]
        if kind == "author":
            require(re.fullmatch(r"A[0-9]+", author) and author not in authors,
                    "Duplicate or malformed cohort author")
            require(row["ever_icpsr_pi"] in {"0", "1"}, "Invalid PI flag")
            authors.add(author)
            if row["ever_icpsr_pi"] == "1":
                pi_authors.add(author)
        elif kind == "author_institution":
            institution = row["openalex_institution_id"]
            require(author in authors and re.fullmatch(r"I[0-9]+", institution),
                    "Invalid author–institution link")
            require((author, institution) not in institutions, "Duplicate author–institution link")
            institutions.add((author, institution))
        elif kind == "pi_study":
            require(author in pi_authors and study.isdigit(), "Invalid PI-study link")
        elif kind == "author_publication":
            require(author in authors and ref.isdigit(), "Invalid author-publication link")
            author_refs.add(ref)
        elif kind == "publication_study":
            require(ref.isdigit() and study.isdigit(), "Invalid publication-study link")
            require((ref, study) not in links, "Duplicate publication-study link")
            links.add((ref, study))
        else:
            raise ValueError(f"Unexpected shared data record type: {kind}")
        if ref:
            require(not work or re.fullmatch(r"W[0-9]+", work), "Invalid OpenAlex work ID")
            require(refs.setdefault(ref, work) == work, "Inconsistent ICPSR reference resolution")
    require(len(authors) == 52471, "Unexpected focal cohort size")
    require(author_refs == {ref for ref, _ in links}, "Unlinked ICPSR reference")
    require(institutions, "Missing author–institution links")
    print("Shared cohort, institution, and ICPSR identifier links checked")


def check_runtime():
    failures = []
    for requirement in (ROOT / "requirements.txt").read_text().splitlines():
        package, expected = requirement.split("==", 1)
        try:
            importlib.import_module(package)
            version = importlib.metadata.version(package)
            print(f"{package} {version}")
            if version != expected:
                failures.append(f"{package} (expected {expected}, found {version})")
        except Exception as exc:
            failures.append(package)
            print(f"{package}: {type(exc).__name__}")
    require(not failures, f"Runtime requirements not met: {', '.join(failures)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-runtime", action="store_true")
    args = parser.parse_args()
    check_sources()
    check_archive()
    check_results()
    check_shared_data()
    if args.check_runtime:
        check_runtime()


if __name__ == "__main__":
    main()
