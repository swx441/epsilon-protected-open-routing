"""Reselect all new weight-sensitivity archives at the manuscript epsilon=0.05."""
from __future__ import annotations

import ast
import csv
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parent.parent
REPO = HERE / "reproduction_code"
sys.path.insert(0, str(REPO))
from baseline_adapters import _protected_band_route  # noqa: E402
from controlled_priority_instances import make_instance  # noqa: E402
from delivery_routing import evaluate_route  # noqa: E402


def read_csv(path):
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    output = HERE / "lambda_sensitivity"
    source_results = output / "lambda_results.csv"
    source_archive = output / "archives.csv"
    runs = read_csv(source_results)
    archives = read_csv(source_archive)
    grouped = defaultdict(list)
    for row in archives:
        grouped[row["key"]].append((int(row["route_index"]), list(map(int, row["route"].split()))))
    case_keys = sorted({(row["scenario"], int(row["seed"]), row["parameter"]) for row in runs})
    if len(case_keys) != 240 or len(grouped) != 240:
        raise ValueError(f"Expected 240 cases and archives, found {len(case_keys)} and {len(grouped)}")
    result = []
    for scenario, seed, parameter_text in case_keys:
        parameter = ast.literal_eval(parameter_text)
        key = f"{scenario}|{seed}|{parameter_text}"
        candidates = [route for _, route in sorted(grouped[key])]
        instance = make_instance(24, scenario, seed, lambdas=parameter)
        primary, selected = _protected_band_route(candidates, instance, 0.05)
        for name, route in (("JWL-ALNS priority-only", primary), ("JWL-ALNS", selected)):
            metrics = evaluate_route(route, instance)
            result.append({"node_count": 24, "scenario": scenario, "seed": seed,
                           "budget_sec": 5.0, "parameter": parameter_text,
                           "algorithm": name, "status": "available", "route_valid": True,
                           "J_WL": metrics["J_WL"], "late_minutes": metrics["late_minutes"],
                           "total_distance": metrics["total_distance"],
                           "total_travel_time": metrics["total_travel_time"],
                           "archive_size": len(candidates), "epsilon": 0.05,
                           "route": " ".join(map(str, route))})
    target = output / "lambda_reselected_epsilon_005.csv"
    write_csv(target, result)
    provenance = {
        "source_search_results": hashlib.sha256(source_results.read_bytes()).hexdigest(),
        "source_archives": hashlib.sha256(source_archive.read_bytes()).hexdigest(),
        "cases": len(case_keys), "weight_settings": sorted({row["parameter"] for row in runs}),
        "seeds": sorted({int(row["seed"]) for row in runs}),
        "scenarios": sorted({row["scenario"] for row in runs}),
        "search_budget_sec": 5.0, "archive_capacity": 24,
        "archive_search_parameter_epsilon": 0.06,
        "posthoc_reselection_epsilon": 0.05,
        "outputs": len(result),
    }
    (output / "reselection_provenance.json").write_text(json.dumps(provenance, indent=2), encoding="utf-8")
    print(json.dumps(provenance, indent=2))


if __name__ == "__main__":
    main()
