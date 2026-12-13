"""Validate the corrected Amazon results and produce route-paired summaries."""
import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import wilcoxon

from replay_amazon_cap import key, scores_match
from summarize_reviewer_experiments import HERE, REPO, read_csv, route_group_metrics, write_csv
from amazon_delivery_adapter import load_normalized_instances
from delivery_routing import constraint_summary, evaluate_route

PRIMARY = "JWL-ALNS"
HISTORICAL = "Historical driver route replay"
DISTANCE_DEPENDENT = {
    "amw": "AMW-MOPP priority-aware open path",
    "pyvrp": "PyVRP-HGS Open-SVRPTW",
    "static_alns": "Randomized Local Search comparator",
    "weighted_mlp_ils": "Weighted Minimum-Latency ILS",
}
DISTANCE_INDEPENDENT = {
    HISTORICAL, "Native ALNS", "OR-Tools Open-SVRPTW",
    "Priority-distance greedy heuristic", "Travel-time nearest-neighbour baseline",
}
METRICS = ("J_WL", "late_minutes", "total_distance", "total_travel_time")
BASE_FIELDS = ("J_WL", "late_minutes", "total_travel_time", "travel_time_limit", "late_minutes_limit")


def check_coverage(rows, cases, name):
    if len(rows) != len(cases) or set(map(key, rows)) != cases:
        raise ValueError(f"{name}: expected one row for each of the {len(cases)} cases")
    if any(row["algorithm"] != name or row["status"] != "available"
           or row["route_valid"] != "True" or float(row["budget_sec"]) != 30 for row in rows):
        raise ValueError(f"{name}: invalid or incompatible solver records")


def score(rows, instances, source, verify_distance):
    checked = BASE_FIELDS + ("total_distance", "distance_limit") if verify_distance else BASE_FIELDS
    for row in rows:
        instance = instances[row["route_id"]]
        route = list(map(int, row["route"].split()))
        if row["algorithm"] == HISTORICAL and route != instance.historical_route:
            raise ValueError(f"{key(row)}: historical route mismatch")
        metrics = evaluate_route(route, instance)
        limits = constraint_summary(metrics, instance)
        if not scores_match({**metrics, **limits}, row, checked):
            raise ValueError(f"{key(row)}: stored metrics inconsistent for {row['algorithm']}")
        urgent = route_group_metrics(instance, route, count=(instance.node_count + 2) // 4)
        yield dict(algorithm=row["algorithm"], route_id=key(row)[0], seed=key(row)[1],
                   node_count=instance.node_count, source=source,
                   **{name: metrics[name] for name in METRICS},
                   **{name: limits[name] for name in ("operationally_feasible", "travel_time_limit",
                                                      "travel_time_violation", "distance_violation",
                                                      "late_minutes_violation")},
                   **urgent)


def paired_statistics(values, reference, fields=METRICS):
    result = {}
    for field in fields:
        x = np.asarray([values[route_id][field] for route_id in values])
        y = np.asarray([reference[route_id][field] for route_id in values])
        percentages = 100 * (x[y != 0] / y[y != 0] - 1)
        result[field] = dict(method_mean=float(x.mean()), reference_mean=float(y.mean()),
                             pct_change=100 * (float(x.mean() / y.mean()) - 1) if y.mean() else None,
                             improved=int((x < y - 1e-9).sum()),
                             median_pct=float(np.median(percentages)) if len(percentages) else None,
                             p10_pct=float(np.quantile(percentages, .1)) if len(percentages) else None,
                             p90_pct=float(np.quantile(percentages, .9)) if len(percentages) else None)
        if field == "J_WL":
            result[field]["wilcoxon_p"] = float(wilcoxon(x, y).pvalue) if np.any(x != y) else 1.0
    return result


def summarize(input_dir, run_dir, require_all):
    instances = {i.route_id: i for i in load_normalized_instances(input_dir)}
    cases = {(route_id, seed) for route_id in instances for seed in range(5)}
    if len(cases) != 500:
        raise ValueError("Expected the 100 Amazon routes and five seeds")
    scored = []
    corrected = read_csv(run_dir / "jwl_alns_corrected.csv")
    for name in (PRIMARY, PRIMARY + " priority-only"):
        rows = [row for row in corrected if row["algorithm"] == name]
        check_coverage(rows, cases, name)
        scored.extend(score(rows, instances, "corrected_search", True))

    saved = [row for path in sorted((REPO / "records" / "section67_other_methods").glob("shard*.csv"))
             for row in read_csv(path)]
    for name in sorted(DISTANCE_INDEPENDENT):
        rows = [row for row in saved if row["algorithm"] == name]
        check_coverage(rows, cases, name)
        scored.extend(score(rows, instances, "submitted_route_rescored", False))

    pending = []
    for alias, name in DISTANCE_DEPENDENT.items():
        path = run_dir / "comparators" / f"{alias}.csv"
        rows = read_csv(path) if path.exists() else []
        if len(rows) < 500:
            pending.append(name)
            continue
        check_coverage(rows, cases, name)
        scored.extend(score(rows, instances, "corrected_search", True))
    if require_all and pending:
        raise ValueError(f"Missing corrected baseline results: {pending}")

    by_algorithm = defaultdict(list)
    per_route = {}
    means, route_means = [], []
    for row in scored:
        by_algorithm[row["algorithm"]].append(row)
    for name, rows in by_algorithm.items():
        by_route = defaultdict(list)
        for row in rows:
            by_route[row["route_id"]].append(row)
        per_route[name] = {}
        for route_id, route_rows in sorted(by_route.items()):
            metrics = {field: float(np.mean([row[field] for row in route_rows])) for field in METRICS}
            per_route[name][route_id] = metrics
            route_means.append(dict(algorithm=name, route_id=route_id, node_count=route_rows[0]["node_count"],
                                    **metrics))
        urgent_total = sum(row["urgent_stops"] for row in rows)
        mean = dict(algorithm=name, source=rows[0]["source"], runs=len(rows),
                    envelope_pass=sum(bool(row["operationally_feasible"]) for row in rows),
                    travel_cap_fail=sum(row["travel_time_violation"] > 0 for row in rows),
                    distance_cap_fail=sum(row["distance_violation"] > 0 for row in rows),
                    late_cap_fail=sum(row["late_minutes_violation"] > 0 for row in rows),
                    urgent_misses=sum(row["urgent_late_stops"] for row in rows), urgent_stops=urgent_total,
                    **{field: float(np.mean([row[field] for row in rows])) for field in METRICS})
        mean["urgent_miss_pct"] = 100 * mean["urgent_misses"] / urgent_total
        means.append(mean)

    jwl = per_route[PRIMARY]
    hist = per_route[HISTORICAL]
    comparisons = {name: paired_statistics(jwl, ref)
                   for name, ref in per_route.items() if name != PRIMARY}
    groups = []
    for low, high in ((20, 39), (40, 59), (60, 80)):
        filtered = {rid: values for rid, values in jwl.items() if low <= instances[rid].node_count <= high}
        groups.append(dict(low=low, high=high, routes=len(filtered),
                           **paired_statistics(filtered, hist, ("J_WL", "total_distance"))))
    fallback_ids = {row["route_id"] for row in read_csv(input_dir / "distance_diagnostics_all.csv")
                    if int(row["fallback_pairs"])}
    fallback_free = paired_statistics({rid: v for rid, v in jwl.items() if rid not in fallback_ids},
                                      hist, ("total_distance",))

    report = dict(pending_baselines=pending, methods=means, placements=groups,
                  jwl_alns_vs=comparisons, distance_excluding_fallback_routes=fallback_free,
                  archive_cap=json.loads((run_dir / "cap_reselection" / "amazon_cap_summary.json").read_text()))
    write_csv(run_dir / "comparison_scored_runs.csv", scored)
    write_csv(run_dir / "comparison_route_means.csv", route_means)
    write_csv(run_dir / "comparison_method_means.csv", means)
    (run_dir / "comparison_summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(dict(pending_baselines=pending, jwl_vs_historical=comparisons[HISTORICAL],
                          jwl_vs_priority_only=comparisons[PRIMARY + " priority-only"]), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, default=HERE / "amazon_corrected_rerun")
    parser.add_argument("--require-all", action="store_true")
    options = parser.parse_args()
    summarize(options.input_dir, options.run_dir, options.require_all)
