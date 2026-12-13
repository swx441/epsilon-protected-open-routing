"""Paired analysis of fixed versus randomized high-urgency placement."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np


METRICS = {
    "J_WL": "jwl",
    "urgent_miss_rate": "urgent_miss_rate",
    "urgent_mean_tardiness": "urgent_mean_tardiness_model_units",
    "urgent_mean_service_start": "urgent_mean_service_start_model_units",
}


def holm_adjust(p_values):
    order = sorted(range(len(p_values)), key=p_values.__getitem__)
    adjusted = [0.0] * len(p_values)
    running = 0.0
    count = len(p_values)
    for rank, index in enumerate(order):
        running = max(running, (count - rank) * p_values[index])
        adjusted[index] = min(1.0, running)
    return adjusted


def paired_sign_flip_p(differences):
    differences = np.asarray(differences, dtype=float)
    n = len(differences)
    observed = abs(float(differences.mean()))
    total = 1 << n
    count = 0
    bit_positions = np.arange(n, dtype=np.uint32)
    for start in range(0, total, 65536):
        masks = np.arange(start, min(start + 65536, total), dtype=np.uint32)
        bits = ((masks[:, None] >> bit_positions) & 1).astype(np.int8)
        signs = (bits * 2 - 1).astype(float)
        permuted = np.abs(signs @ differences / n)
        count += int(np.count_nonzero(permuted >= observed - 1e-15))
    return count / total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path(__file__).resolve().parents[1]
                        / "randomized_placement" / "paired_placement_results.csv")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--bootstrap", type=int, default=20000)
    parser.add_argument("--seed", type=int, default=20261208)
    args = parser.parse_args()

    with args.input.open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    keyed = {(int(row["seed"]), row["placement"], row["output"]): row for row in rows}
    seeds = sorted({int(row["seed"]) for row in rows})
    if seeds != list(range(20)) or len(keyed) != 80:
        raise ValueError("Expected 20 paired seeds x 2 placements x 2 output rules")

    fixed = [keyed[(seed, "fixed", "protected")] for seed in seeds]
    random = [keyed[(seed, "random", "protected")] for seed in seeds]
    rng = np.random.default_rng(args.seed)
    sample_indices = rng.integers(0, len(seeds), size=(args.bootstrap, len(seeds)))
    results = []
    raw_p = []
    for label, column in METRICS.items():
        fixed_values = np.array([float(row[column]) for row in fixed])
        random_values = np.array([float(row[column]) for row in random])
        differences = random_values - fixed_values
        bootstrap_means = differences[sample_indices].mean(axis=1)
        p_value = paired_sign_flip_p(differences)
        raw_p.append(p_value)
        results.append({
            "metric": label,
            "fixed_protected_mean": float(fixed_values.mean()),
            "random_protected_mean": float(random_values.mean()),
            "paired_difference_random_minus_fixed": float(differences.mean()),
            "bootstrap_95pct_ci": [float(x) for x in np.quantile(bootstrap_means, [0.025, 0.975])],
            "sign_flip_p": p_value,
        })

    adjusted = holm_adjust(raw_p)
    for result, p_adj in zip(results, adjusted):
        result["holm_adjusted_p"] = p_adj

    rewrites = {}
    for placement in ("fixed", "random"):
        changed = sum(keyed[(seed, placement, "priority_only")]["route"]
                      != keyed[(seed, placement, "protected")]["route"] for seed in seeds)
        rewrites[placement] = {"changed_routes": changed, "instances": len(seeds)}

    summary = {
        "pairing": "same seed, same grid/window/service-time instance; only the six urgent labels are relocated",
        "protected_output_comparison": True,
        "n_pairs": len(seeds),
        "bootstrap": {"resamples": args.bootstrap, "seed": args.seed, "interval": "percentile 95%"},
        "test": "exact two-sided paired sign-flip test on the mean difference; Holm adjustment across four metrics",
        "output_rewrite_counts": rewrites,
        "results": results,
    }
    output = args.output or args.input.with_name("paired_placement_paired_summary.json")
    output.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
