#!/usr/bin/env python3
"""Check release integrity and model handoffs without accessing research inputs."""
import argparse
import ast
import csv
import hashlib
import importlib
import importlib.metadata
import json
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
    for directory in ("scripts", "reference_v45"):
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
    for item in rows(ROOT / "docs/script_renames.csv"):
        dest = ROOT / ("reference_v45" if item["release"] == "model_engine.py" else "scripts")
        require((dest / item["release"]).is_file(), f"Missing renamed script: {item['release']}")


def check_archive():
    checked = 0
    for item in rows(ROOT / "docs/file_inventory.csv"):
        relative = item["repository_path"]
        if not relative:
            continue
        path = ROOT / relative
        require(path.is_file(), f"Missing release artifact: {relative}")
        if item["disposition"] == "included":
            require(hashlib.sha256(path.read_bytes()).hexdigest() == item["source_sha256"],
                    f"Archive SHA-256 mismatch: {relative}")
            checked += 1
    print(f"Verified {checked} byte-identical archived outputs")


def check_results():
    comparison = {
        row["adjustment"]: row
        for row in rows(ROOT / "results/comparison/h3_indirect_by_adjustment.csv")
    }
    shares = []
    for mode in MODES:
        folder = ROOT / "results" / f"v45_{mode}"
        h3, = rows(folder / "19_h3_indirect_association.csv")
        for field in ("n", "a_path", "b_path", "total_c", "indirect_a_times_b"):
            require(math.isclose(float(h3[field]), float(comparison[mode][field]), rel_tol=1e-10),
                    f"Comparison mismatch: {mode} {field}")
        effect = float(h3["indirect_a_times_b"])
        require(math.isclose(effect, float(h3["a_path"]) * float(h3["b_path"]), rel_tol=1e-10),
                f"H3 product mismatch: {mode}")
        shares.append(100 * effect / float(h3["total_c"]))
    require(f"{min(shares):.2f}" == "0.35" and f"{max(shares):.2f}" == "0.89",
            "Unexpected manuscript H3 range")
    with (ROOT / "manifests/historical/focal_profile_filter.json").open() as handle:
        focal = json.load(handle)
    require((focal["original"], focal["final_focal"]) == (53971, 52471), "Unexpected focal flow")
    with (ROOT / "manifests/historical/adc_qc.json").open() as handle:
        require(json.load(handle)["positive_dyads"] == 24263256, "Unexpected positive dyad count")
    for row in rows(ROOT / "docs/output_mapping.csv"):
        for relative in row["archived_sources"].split("|"):
            if relative:
                require((ROOT / relative).is_file(), f"Missing mapped output: {relative}")
    print("Five H3 modes, focal flow, positive dyad count, and mapped paths checked")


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
    if args.check_runtime:
        check_runtime()


if __name__ == "__main__":
    main()
