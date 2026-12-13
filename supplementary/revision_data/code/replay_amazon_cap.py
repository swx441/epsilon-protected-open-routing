"""Filter the original Amazon JWL-ALNS archives using verified replay inputs."""
import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

from summarize_reviewer_experiments import HERE, REPO, read_csv, write_csv
from amazon_delivery_adapter import load_normalized_instances
from delivery_routing import evaluate_route, operating_limits


METRICS = ("J_WL", "late_minutes", "total_distance", "total_travel_time")
LIMITS = dict(total_travel_time="travel_time_limit", total_distance="distance_limit",
              late_minutes="late_minutes_limit")
TIME_METRICS = ("J_WL", "late_minutes", "total_travel_time")
TIME_LIMITS = ("travel_time_limit", "late_minutes_limit", "model_horizon", "reference_horizon_nn")


def key(row):
    return row["route_id"], int(row["seed"])


def final_key(metrics):
    return tuple(metrics[field] for field in ("late_minutes", "total_distance", "total_travel_time", "J_WL"))


def scores_match(actual, saved, fields):
    return all(math.isclose(float(actual[field]), float(saved[field]), rel_tol=1e-9, abs_tol=1e-8)
               for field in fields)


def replay(input_dir, output_dir, time_cap_only=False, aligned_distance=False, corrected_run=None):
    source = REPO / "records" / "section67_table20"
    run_files = [corrected_run / "jwl_alns_corrected.csv"] if corrected_run else sorted(source.glob("jwl_alns_shard*.csv"))
    archive_file = corrected_run / "archives.csv" if corrected_run else source / "jwl_alns_archive.csv"
    records = [row for path in run_files for row in read_csv(path)]
    submitted = {key(row): row for row in records if row["algorithm"] == "JWL-ALNS"}
    primary = {key(row): row for row in records if row["algorithm"] == "JWL-ALNS priority-only"}
    archives = defaultdict(list)
    for row in read_csv(archive_file):
        archives[key(row)].append(row)
    if not (len(records) == 1000 and len(submitted) == 500 and submitted.keys() == primary.keys() == archives.keys()):
        raise ValueError("Expected paired outputs and archives for the same 500 runs")
    if any(row["status"] != "available" or row["route_valid"] != "True" for row in records):
        raise ValueError("One or more solver outputs were invalid")
    inputs = {str(instance.route_id): instance for instance in load_normalized_instances(input_dir)}
    missing = sorted({route_id for route_id, _ in submitted} - inputs.keys())
    if missing:
        raise ValueError(f"Normalized input is missing {len(missing)} submitted routes. First: {missing[0]}")
    results = []
    candidate_results = []
    check_recorded_distance = not (time_cap_only or aligned_distance)
    checked_metrics = METRICS if check_recorded_distance else TIME_METRICS
    checked_limits = tuple(LIMITS.values()) if check_recorded_distance else TIME_LIMITS
    for case, original in sorted(submitted.items()):
        instance = inputs[case[0]]
        limits = operating_limits(instance)
        if not scores_match(limits, original, checked_limits):
            raise ValueError(f"Original operating limits do not match normalized input for {case}")
        metrics_by_route = {}
        entries = sorted(archives[case], key=lambda item: int(item["route_index"]))
        if [int(row["route_index"]) for row in entries] != list(range(len(entries))) or any(
            int(row["archive_size"]) != len(entries) for row in entries
        ) or len({row["route"] for row in entries}) != len(entries):
            raise ValueError(f"Invalid archive entries for {case}")
        for row in entries:
            route = row["route"]
            metrics_by_route[route] = evaluate_route(list(map(int, route.split())), instance)
        for stored in (original, primary[case]):
            actual = metrics_by_route.get(stored["route"])
            if actual is None or not scores_match(actual, stored, checked_metrics):
                raise ValueError(f"Stored route metrics do not match the replay for {case} / {stored['algorithm']}")
        best = min(values["J_WL"] for values in metrics_by_route.values())
        if not math.isclose(best, float(primary[case]["J_WL"]), rel_tol=1e-9, abs_tol=1e-12):
            raise ValueError(f"Recorded priority-only output is not archive-best for {case}")
        band = [route for route, values in metrics_by_route.items() if values["J_WL"] <= 1.05 * best + 1e-12]
        if check_recorded_distance and final_key(metrics_by_route[min(band, key=lambda route: final_key(metrics_by_route[route]))]) != final_key(metrics_by_route[original["route"]]):
            raise ValueError(f"Original protected selection differs from replay for {case}")

        def under_cap(values):
            return values["total_travel_time"] <= limits["travel_time_limit"] + 1e-9

        def inside_envelope(values):
            return all(values[metric] <= limits[limit] + 1e-9 for metric, limit in LIMITS.items())

        if time_cap_only:
            candidate_results.extend(
                dict(route_id=case[0], seed=case[1], route=route, inside_band=route in band,
                     within_travel_cap=under_cap(metrics), **{field: metrics[field] for field in TIME_METRICS})
                for route, metrics in metrics_by_route.items())
            eligible = [metrics_by_route[route] for route in band if under_cap(metrics_by_route[route])]
            minimum_late = min((metrics["late_minutes"] for metrics in eligible), default=None)
            ties = [metrics for metrics in eligible if metrics["late_minutes"] == minimum_late]
            results.append(dict(route_id=case[0], seed=case[1], constraint="travel_cap",
                                archive_size=len(metrics_by_route), band_candidates=len(band),
                                capped_archive_candidates=sum(under_cap(m) for m in metrics_by_route.values()),
                                eligible_candidates=len(eligible),
                                original_feasible=under_cap(metrics_by_route[original["route"]]),
                                minimum_tardiness_minutes=minimum_late, routes_tied_at_minimum=len(ties),
                                minimum_tie_travel_sec=min((v["total_travel_time"] for v in ties), default=None),
                                maximum_tie_travel_sec=max((v["total_travel_time"] for v in ties), default=None)))
            continue

        candidate_results.extend(
            dict(route_id=case[0], seed=case[1], route=route, inside_band=route in band,
                 within_travel_cap=under_cap(metrics), inside_envelope=inside_envelope(metrics),
                 **{field: metrics[field] for field in METRICS})
            for route, metrics in metrics_by_route.items())

        for label, qualifies in (("travel_cap", under_cap), ("full_envelope", inside_envelope)):
            eligible = [route for route in band if qualifies(metrics_by_route[route])]
            selected = min(eligible, key=lambda route: final_key(metrics_by_route[route])) if eligible else ""
            results.append(dict(route_id=case[0], seed=case[1], constraint=label,
                                archive_size=len(metrics_by_route), band_candidates=len(band),
                                capped_archive_candidates=sum(qualifies(m) for m in metrics_by_route.values()),
                                eligible_candidates=len(eligible), original_feasible=qualifies(metrics_by_route[original["route"]]),
                                selected_route=selected,
                                **{field: metrics_by_route[selected][field] if selected else "" for field in METRICS},
                                **{f"delta_{field}": metrics_by_route[selected][field] - metrics_by_route[original["route"]][field]
                                   if selected else "" for field in METRICS}))
    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(output_dir / "amazon_candidate_metrics.csv", candidate_results)
    write_csv(output_dir / ("amazon_cap_eligibility.csv" if time_cap_only else "amazon_cap_reselection.csv"), results)
    summary = {}
    for label in (("travel_cap",) if time_cap_only else ("travel_cap", "full_envelope")):
        cases = [row for row in results if row["constraint"] == label]
        eligible = [row for row in cases if row["eligible_candidates"]]
        summary[label] = dict(runs=len(cases), with_eligible_candidate=len(eligible),
                              empty_eligible_set=len(cases) - len(eligible),
                              original_outputs_feasible=sum(row["original_feasible"] for row in cases),
                              rescues=sum(not row["original_feasible"] for row in eligible),
                              archive_entries=len(candidate_results),
                              runs_feasible_without_band=sum(bool(row["capped_archive_candidates"]) for row in cases))
        if time_cap_only:
            summary[label].update(cases_tied_at_minimum=sum(row["routes_tied_at_minimum"] > 1 for row in cases),
                                  all_feasible_routes_have_zero_tardiness=all(
                                      row["late_minutes"] == 0 for row in candidate_results
                                      if row["inside_band"] and row["within_travel_cap"]))
        else:
            summary[label]["mean_deltas"] = {field: (sum(row[f"delta_{field}"] for row in eligible) / len(eligible)
                                                     if eligible else None) for field in METRICS}
    (output_dir / "amazon_cap_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True, help="Original normalized Amazon/OSM bundle")
    parser.add_argument("--output-dir", type=Path, default=HERE / "amazon_archive_replay")
    parser.add_argument("--corrected-run", type=Path, help="Directory with the corrected run's CSV and archive")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--time-cap-only", action="store_true", help="Verify and compute travel cap eligibility without distance tie-breaking")
    mode.add_argument("--aligned-distance", action="store_true",
                      help="Re-evaluate the saved archive and its original outputs using aligned distances")
    args = parser.parse_args()
    replay(args.input_dir, args.output_dir, args.time_cap_only, args.aligned_distance, args.corrected_run)
