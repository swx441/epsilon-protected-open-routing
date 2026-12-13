"""Run the four independent-seed urgency-weight checks and save all archives."""
from __future__ import annotations

import argparse
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
REPO = HERE / "reproduction_code"
OUT = HERE / "weight_sensitivity" / "lambda_sensitivity"
sys.path.insert(0, str(REPO))

from baseline_adapters import solve_jwl_alns  # noqa: E402
from controlled_priority_instances import make_instance, scenarios  # noqa: E402
from delivery_routing import evaluate_route  # noqa: E402

WEIGHTS = ((0.0, 1.0, 0.0), (0.2, 0.2, 0.6),
           (0.2, 0.6, 0.2), (1 / 3, 1 / 3, 1 / 3))
SEARCH_EPSILON = 0.06


def run_case(case):
    scenario, seed, weights = case
    instance = make_instance(24, scenario, seed, lambdas=weights)
    selected = solve_jwl_alns(instance, seed=seed, time_limit_sec=5.0,
                              priority_tolerance=SEARCH_EPSILON)
    primary = instance.metadata["jwl_alns_priority_only"]["route"]
    archive = instance.metadata["jwl_alns_priority_only"]["archive"]
    metrics = evaluate_route(selected, instance)
    key = f"{scenario}|{seed}|{weights}"
    result = {"node_count": 24, "scenario": scenario, "seed": seed,
              "budget_sec": 5.0, "parameter": str(weights),
              "algorithm": "JWL-ALNS", "status": "available", "route_valid": True,
              "J_WL": metrics["J_WL"], "late_minutes": metrics["late_minutes"],
              "total_distance": metrics["total_distance"],
              "total_travel_time": metrics["total_travel_time"],
              "archive_size": len(archive), "epsilon": SEARCH_EPSILON,
              "route": " ".join(map(str, selected)),
              "priority_only_route": " ".join(map(str, primary))}
    archives = [{"key": key, "route_index": index, "route": " ".join(map(str, route))}
                for index, route in enumerate(archive)]
    return result, archives


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    cases = [(scenario, seed, weights) for weights in WEIGHTS
             for scenario in scenarios() for seed in range(20, 40)]
    results, archives = [], []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for index, (result, candidates) in enumerate(pool.map(run_case, cases), 1):
            results.append(result)
            archives.extend(candidates)
            if index % 12 == 0:
                print(f"Finished {index}/{len(cases)} searches", flush=True)
    with (OUT / "lambda_results.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    with (OUT / "archives.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(archives[0]))
        writer.writeheader()
        writer.writerows(archives)
    metadata = {"cases": len(results), "archive_candidates": len(archives),
                "weights": [str(weight) for weight in WEIGHTS], "seeds": "20-39",
                "scenarios": scenarios(), "budget_sec": 5.0,
                "archive_search_epsilon": SEARCH_EPSILON,
                "priority_reselection_epsilon": 0.05,
                "archive_capacity": 24}
    (OUT / "search_provenance.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print("WEIGHT_SENSITIVITY_COMPLETE", json.dumps(metadata), flush=True)


if __name__ == "__main__":
    main()
