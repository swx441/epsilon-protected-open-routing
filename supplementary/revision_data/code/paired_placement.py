"""Move identical urgency components between stops on each matched grid."""
import argparse
import csv
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "reproduction_code"))

from baseline_adapters import solve_jwl_alns
from controlled_priority_instances import make_instance
from delivery_routing import evaluate_route, urgency_from_components
from summarize_reviewer_experiments import route_group_metrics


def run_pair(seed):
    rows = []
    fixed = np.arange(1, 7)
    random = np.sort(np.random.default_rng(seed + 20261205).choice(
        np.arange(1, 24), size=6, replace=False))
    for label, hot in (("fixed", fixed), ("random", random)):
        instance = make_instance(24, "concentrated_urgency", seed)
        components = [instance.metadata[key].copy() for key in
                      ("waiting_time", "remaining_slack", "service_priority")]
        if label == "random":
            for values in components:
                source = values[fixed].copy()
                values[fixed] = values[7]
                values[hot] = source
            instance.urgency = urgency_from_components(*components)
        assert np.array_equal(np.flatnonzero(instance.urgency), hot)
        protected = solve_jwl_alns(instance, seed, 5.0, priority_tolerance=0.05)
        archive = instance.metadata["jwl_alns_priority_only"]
        for output, route in (("priority_only", archive["route"]), ("protected", protected)):
            score = evaluate_route(route, instance)
            group = {key.replace("_sec", "_model_units"): value for key, value in
                     route_group_metrics(instance, route).items()}
            rows.append(dict(seed=seed, placement=label, output=output,
                             urgency_nodes=" ".join(map(str, hot)), archive_size=archive["archive_size"],
                             jwl=score["J_WL"], tardiness_model_units=60 * score["late_minutes"],
                             distance_model_units=score["total_distance"],
                             travel_time_model_units=score["total_travel_time"],
                             **group, route=" ".join(map(str, route))))
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        with (HERE / "paired_placement_results.csv").open(
                "w", newline="", encoding="utf-8-sig") as handle:
            writer = None
            for pair in pool.map(run_pair, range(20)):
                if writer is None:
                    writer = csv.DictWriter(handle, fieldnames=list(pair[0]))
                    writer.writeheader()
                writer.writerows(pair)
                handle.flush()
                print("Finished pair", pair[0]["seed"], flush=True)
    print("PAIRED_PLACEMENT_COMPLETE")


if __name__ == "__main__":
    main()
