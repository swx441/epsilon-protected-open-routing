"""Summarize targeted reviewer experiments without changing manuscript records."""
from __future__ import annotations

import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parent.parent
REPO = HERE / "reproduction_code"
sys.path.insert(0, str(REPO))
from controlled_priority_instances import make_instance  # noqa: E402


def read_csv(path: Path):
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows):
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def route_group_metrics(instance, route, count=6):
    clock = 0.0
    starts, tardiness = {}, {}
    for previous, node in zip(route, route[1:]):
        clock += float(instance.cost_matrix[previous, node])
        early, late = instance.time_windows[node]
        clock = max(clock, float(early))
        starts[node] = clock
        tardiness[node] = max(0.0, clock - float(late))
        clock += float(instance.service_times[node])
    urgent = sorted(route[1:], key=lambda node: (-float(instance.urgency[node]), node))[:count]
    return {
        "urgent_stops": len(urgent),
        "urgent_late_stops": sum(tardiness[node] > 0 for node in urgent),
        "urgent_miss_rate": sum(tardiness[node] > 0 for node in urgent) / len(urgent),
        "urgent_mean_tardiness_sec": sum(tardiness[node] for node in urgent) / len(urgent),
        "urgent_mean_service_start_sec": sum(starts[node] for node in urgent) / len(urgent),
    }


def summarize_randomized():
    folder = HERE / "randomized_concentration"
    rows = read_csv(folder / "concentrated_random_results.csv")
    archive_rows = read_csv(folder / "archives.csv")
    formal = [row for row in read_csv(REPO / "records" / "table09_12_jwl_alns.csv")
              if math.isclose(float(row.get("epsilon", 0.05)), 0.05, abs_tol=1e-12)]
    scenarios = {
        "random_location": "concentrated_random",
        "row_column_location": "concentrated_urgency",
    }
    outputs = {}
    detail = []
    for label, scenario in scenarios.items():
        if label == "random_location":
            source = rows
        else:
            source = [row for row in formal if row["scenario"] == scenario and
                      row["algorithm"] in ("JWL-ALNS", "JWL-ALNS priority-only")]
        for row in source:
            seed = int(row["seed"])
            instance = make_instance(24, scenario, seed)
            route = list(map(int, row["route"].split()))
            algorithm = "protected" if row["algorithm"] == "JWL-ALNS" else "priority_only"
            computed = route_group_metrics(instance, route)
            detail.append({"placement": label, "seed": seed, "algorithm": algorithm,
                           "J_WL": float(row["J_WL"]), "total_tardiness_sec": float(row["late_minutes"]) * 60,
                           "distance": float(row["total_distance"]),
                           "travel_time_sec": float(row["total_travel_time"]), **computed})
    for placement in scenarios:
        subset = [row for row in detail if row["placement"] == placement]
        by_alg = {}
        for algorithm in ("priority_only", "protected"):
            values = [row for row in subset if row["algorithm"] == algorithm]
            by_alg[algorithm] = {
                "n": len(values),
                "mean_J_WL": float(np.mean([row["J_WL"] for row in values])),
                "mean_total_tardiness_sec": float(np.mean([row["total_tardiness_sec"] for row in values])),
                "mean_distance": float(np.mean([row["distance"] for row in values])),
                "mean_travel_time_sec": float(np.mean([row["travel_time_sec"] for row in values])),
                "urgent_late_stops": sum(row["urgent_late_stops"] for row in values),
                "urgent_stops": sum(row["urgent_stops"] for row in values),
                "urgent_miss_rate": float(np.mean([row["urgent_miss_rate"] for row in values])),
                "urgent_mean_tardiness_sec": float(np.mean([row["urgent_mean_tardiness_sec"] for row in values])),
                "urgent_mean_service_start_sec": float(np.mean([row["urgent_mean_service_start_sec"] for row in values])),
            }
        route_by_seed = {}
        selected_source = source if placement == "random_location" else formal
        for row in selected_source:
            if row.get("scenario") != scenarios[placement]:
                continue
            if row.get("algorithm") not in ("JWL-ALNS", "JWL-ALNS priority-only"):
                continue
            route_by_seed[(int(row["seed"]), row["algorithm"])] = row["route"]
        changed = sum(route_by_seed.get((seed, "JWL-ALNS")) != route_by_seed.get((seed, "JWL-ALNS priority-only"))
                      for seed in range(20))
        outputs[placement] = {"methods": by_alg, "protected_route_reselected": changed,
                              "instances": 20}
    placement_differences = []
    for algorithm in ("priority_only", "protected"):
        random_rows = {(row["seed"]): row for row in detail
                       if row["placement"] == "random_location" and row["algorithm"] == algorithm}
        structured_rows = {(row["seed"]): row for row in detail
                           if row["placement"] == "row_column_location" and row["algorithm"] == algorithm}
        common = sorted(set(random_rows) & set(structured_rows))
        fields = ("urgent_miss_rate", "urgent_mean_tardiness_sec", "urgent_mean_service_start_sec",
                  "total_tardiness_sec", "J_WL", "distance", "travel_time_sec")
        placement_differences.append({"algorithm": algorithm, "paired_seeds": len(common),
                                      **{f"random_minus_row_column_{field}": float(np.mean([
                                          random_rows[seed][field] - structured_rows[seed][field]
                                          for seed in common])) for field in fields}})
    outputs["paired_placement_differences"] = placement_differences
    archive_sizes = defaultdict(list)
    for row in archive_rows:
        seed = int(row["key"].split("|")[1])
        archive_sizes[seed].append(int(row["archive_size"]))
    outputs["random_location"]["archive_size_mean"] = float(np.mean([max(v) for v in archive_sizes.values()]))
    outputs["random_location"]["archive_size_max"] = max(max(v) for v in archive_sizes.values())
    write_csv(HERE / "randomized_concentration_instance_metrics.csv", detail)
    (HERE / "randomized_concentration_summary.json").write_text(
        json.dumps(outputs, indent=2), encoding="utf-8")
    return outputs


def summarize_weights(path: Path, label: str):
    rows = read_csv(path)
    for row in rows:
        if "algorithm" not in row:
            row["algorithm"] = "JWL-ALNS" if row["output"] == "protected" else "JWL-ALNS priority-only"
    keys = sorted({row["parameter"] if "parameter" in row else row["lambda"] for row in rows})
    summaries = []
    paired = []
    for parameter in keys:
        pfield = "parameter" if "parameter" in rows[0] else "lambda"
        group = [row for row in rows if row[pfield] == parameter]
        algorithms = sorted({row["algorithm"] for row in group})
        for algorithm in algorithms:
            subset = [row for row in group if row["algorithm"] == algorithm]
            summaries.append({"source": label, "weight": parameter, "algorithm": algorithm,
                              "n": len(subset),
                              "mean_J_WL": float(np.mean([float(row["J_WL"]) for row in subset])),
                              "mean_tardiness_sec": float(np.mean([float(row["late_minutes"]) * 60 for row in subset])),
                              "mean_distance": float(np.mean([float(row["total_distance"]) for row in subset])),
                              "mean_travel_time_sec": float(np.mean([float(row["total_travel_time"]) for row in subset]))})
        if "JWL-ALNS" in algorithms and "JWL-ALNS priority-only" in algorithms:
            index = {(row["scenario"], int(row["seed"]), row["algorithm"]): row for row in group}
            cases = sorted({(row["scenario"], int(row["seed"])) for row in group})
            deltas = {metric: [] for metric in ("J_WL", "late_minutes", "total_distance", "total_travel_time")}
            rewrites = 0
            for case in cases:
                a = index[(*case, "JWL-ALNS")]
                b = index[(*case, "JWL-ALNS priority-only")]
                rewrites += a["route"] != b["route"]
                for metric in deltas:
                    deltas[metric].append(float(a[metric]) - float(b[metric]))
            paired.append({"source": label, "weight": parameter, "n_pairs": len(cases),
                           "rewritten": rewrites,
                           **{f"mean_protected_minus_priority_{metric}": float(np.mean(values))
                              for metric, values in deltas.items()}})
    write_csv(HERE / f"{label}_weight_sensitivity_summary.csv", summaries)
    write_csv(HERE / f"{label}_weight_sensitivity_paired.csv", paired)
    return summaries, paired


def summarize_amazon_cap():
    folder = REPO / "records" / "section67_table20"
    paths = sorted(folder.glob("jwl_alns_shard*.csv"))
    records = [row for path in paths for row in read_csv(path)]
    rows = [row for row in records if row["algorithm"] == "JWL-ALNS"]
    primary = {(row["route_id"], row["seed"]): row for row in records
               if row["algorithm"] == "JWL-ALNS priority-only"}
    candidates = defaultdict(set)
    archive = read_csv(folder / "jwl_alns_archive.csv")
    for row in archive:
        candidates[(row["route_id"], row["seed"])].add(row["route"])
    assert len(rows) == 500, len(rows)
    assert len(primary) == len(candidates) == 500
    assert all(len(candidates[key]) > 0 for key in primary)
    bounds = []
    for row in rows:
        key = row["route_id"], row["seed"]
        other = primary[key]
        cap = float(row["travel_time_limit"])
        assert math.isclose(cap, float(other["travel_time_limit"]), abs_tol=1e-8)
        for recorded in (row, other):
            expected = max(0., float(recorded["total_travel_time"]) - cap)
            assert math.isclose(expected, float(recorded["travel_time_violation"]), abs_tol=1e-8)
        scored = {recorded["route"]: recorded for recorded in (row, other)}
        assert set(scored) <= candidates[key]
        eligible = {route for route, recorded in scored.items()
                    if float(recorded["total_travel_time"]) <= cap + 1e-9}
        eligible_in_band = {route for route in eligible
                            if float(scored[route]["J_WL"]) <= 1.05 * float(other["J_WL"]) + 1e-12}
        unscored = len(candidates[key]) - len(scored)
        bounds.append(dict(route_id=key[0], seed=key[1], archive_candidates=len(candidates[key]),
                           candidates_with_stored_metrics=len(scored), candidates_without_metrics=unscored,
                           known_within_cap=len(eligible), known_within_cap_and_band=len(eligible_in_band),
                           submitted_output_within_cap=row["route"] in eligible,
                           priority_only_within_cap=other["route"] in eligible,
                           cap_and_band_status="confirmed_feasible" if eligible_in_band else
                           ("unresolved" if unscored else "confirmed_empty")))
    write_csv(HERE / "amazon_cap_archive_bounds.csv", bounds)
    over = [row for row in rows if float(row["travel_time_violation"]) > 1e-9]
    groups = {}
    for label, subset in (("over_cap", over), ("within_cap", [row for row in rows if row not in over])):
        groups[label] = {
            "n": len(subset),
            "mean_J_WL": float(np.mean([float(row["J_WL"]) for row in subset])) if subset else None,
            "mean_tardiness_min": float(np.mean([float(row["late_minutes"]) for row in subset])) if subset else None,
            "mean_distance": float(np.mean([float(row["total_distance"]) for row in subset])) if subset else None,
            "mean_travel_time_sec": float(np.mean([float(row["total_travel_time"]) for row in subset])) if subset else None,
            "mean_travel_time_cap_sec": float(np.mean([float(row["travel_time_limit"]) for row in subset])) if subset else None,
        }
    summary = {
        "source_rows": len(rows),
        "over_travel_time_cap": len(over),
        "within_travel_time_cap": len(rows) - len(over),
        "over_cap_rate": len(over) / len(rows),
        "mean_route_travel_time_sec": float(np.mean([float(row["total_travel_time"]) for row in rows])),
        "mean_cap_sec": float(np.mean([float(row["travel_time_limit"]) for row in rows])),
        "by_cap_status": groups,
        "candidate_archive_rows": len(archive),
        "candidate_archive_route_ids": len({row["route_id"] for row in archive}),
        "candidate_archive_routes_with_stored_metrics": sum(row["candidates_with_stored_metrics"] for row in bounds),
        "cap_and_band_status": {status: sum(row["cap_and_band_status"] == status for row in bounds)
                                for status in ("confirmed_feasible", "confirmed_empty", "unresolved")},
        "known_priority_only_rescues": sum(not row["submitted_output_within_cap"] and row["priority_only_within_cap"]
                                           for row in bounds),
        "candidate_archive_travel_times_recomputed": False,
        "reason": "Amazon normalized travel-time matrices are absent from the local workspace; archive CSV stores route sequences only.",
    }
    (HERE / "amazon_cap_audit.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main():
    result = {
        "randomized_concentration": summarize_randomized(),
        "existing_weight_scan": summarize_weights(REPO / "records" / "table18_weights.csv", "existing"),
        "amazon_cap": summarize_amazon_cap(),
    }
    new_weights = HERE / "lambda_sensitivity" / "lambda_reselected_epsilon_005.csv"
    if new_weights.exists():
        result["new_weight_scan"] = summarize_weights(new_weights, "new_seed20_39")
    (HERE / "reviewer_experiments_summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
