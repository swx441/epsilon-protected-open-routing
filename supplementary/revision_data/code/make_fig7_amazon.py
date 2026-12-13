"""Rebuild Figure 7 from corrected route-level Amazon comparison means."""

import csv
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "amazon_corrected_rerun" / "comparison_route_means.csv"
OUTPUT = ROOT.parents[1] / "干净修订稿_完整编译文件夹" / "figures" / "fig7_amazon.pdf"


def load_rows():
    with INPUT.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def main():
    rows = load_rows()
    by_method_route = {}
    route_sizes = {}
    for row in rows:
        method, route = row["algorithm"], row["route_id"]
        by_method_route[(method, route)] = row
        route_sizes[route] = int(row["node_count"])

    methods = list(dict.fromkeys(row["algorithm"] for row in rows))
    reference = "Historical driver route replay"
    metric_columns = {
        "Proxy $J_{\\rm WL}$": "J_WL",
        "Road distance": "total_distance",
        "Travel time": "total_travel_time",
    }
    changes = defaultdict(dict)
    for method in methods:
        for route in route_sizes:
            current = by_method_route.get((method, route))
            base = by_method_route.get((reference, route))
            if current is None or base is None:
                continue
            for label, column in metric_columns.items():
                ref_value = float(base[column])
                value = float(current[column])
                changes[method].setdefault(label, []).append(100.0 * (value / ref_value - 1.0))

    ours = "JWL-ALNS"
    ref_by_route = {route: by_method_route[(reference, route)] for route in route_sizes}
    our_by_route = {route: by_method_route[(ours, route)] for route in route_sizes}
    x = [100.0 * (float(our_by_route[r]["total_distance"]) / float(ref_by_route[r]["total_distance"]) - 1.0)
         for r in route_sizes]
    y = [100.0 * (float(our_by_route[r]["J_WL"]) / float(ref_by_route[r]["J_WL"]) - 1.0)
         for r in route_sizes]

    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["Times New Roman"],
        "mathtext.fontset": "custom",
        "mathtext.rm": "Times New Roman",
        "mathtext.it": "Times New Roman:italic",
        "mathtext.bf": "Times New Roman:bold",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "font.size": 16,
        "axes.titlesize": 19,
        "axes.titleweight": "bold",
        "axes.titlepad": 12,
        "axes.labelsize": 16,
        "axes.labelweight": "bold",
        "xtick.labelsize": 15,
        "ytick.labelsize": 15,
        "legend.fontsize": 14,
        "axes.spines.top": False,
        "axes.spines.right": False,
    })
    fig, (ax0, ax1) = plt.subplots(1, 2, figsize=(12.0, 5.6), gridspec_kw={"width_ratios": [1.0, 1.35]})
    ax0.axhline(0, color="#555555", linewidth=0.8, linestyle="--")
    ax0.axvline(0, color="#aaaaaa", linewidth=0.7, linestyle=":")
    points = ax0.scatter(x, y, c=[route_sizes[r] for r in route_sizes], cmap="viridis", s=48,
                         edgecolor="#28323b", linewidth=0.5, zorder=3)
    ax0.set_xlabel("Road-distance change vs. historical (%)")
    ax0.set_ylabel("Proxy $J_{\\rm WL}$ change vs. historical (%)")
    ax0.set_title("(a) JWL-ALNS by route")
    fig.colorbar(points, ax=ax0, label="Stops including station")
    ax0.grid(axis="both", color="#dddddd", linewidth=0.5)

    shown = ["JWL-ALNS", "JWL-ALNS priority-only", "Priority-distance greedy heuristic",
             "Weighted Minimum-Latency ILS", "Randomized Local Search comparator",
             "OR-Tools Open-SVRPTW", "Native ALNS", "Travel-time nearest-neighbour baseline",
             "AMW-MOPP priority-aware open path", "PyVRP-HGS Open-SVRPTW"]
    short = ["JWL-ALNS", "Priority-only", "Priority-Greedy", "Weighted MLP-ILS", "RLS",
             "OR-Tools", "Native ALNS", "Nearest neighbor", "AMW-MOPP", "PyVRP-HGS"]
    colors = {"Proxy $J_{\\rm WL}$": "#08758a", "Road distance": "#b95313", "Travel time": "#46559a"}
    for label, _ in metric_columns.items():
        means = [sum(changes[m][label]) / len(changes[m][label]) for m in shown]
        ax1.scatter(means, range(len(shown)), label=label,
                    color=colors[label], marker="o", s=64,
                    edgecolor="white", linewidth=0.6, zorder=3)
    ax1.axvline(0, color="#555555", linewidth=0.8, linestyle="--")
    ax1.set_yticks(range(len(shown)), short)
    ax1.invert_yaxis()
    ax1.set_xlabel("Mean change vs. historical (%)")
    ax1.set_title("(b) Route-level means by method")
    ax1.grid(axis="x", color="#dddddd", linewidth=0.5)
    ax1.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.18), ncol=3)
    fig.tight_layout()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT, bbox_inches="tight")
    plt.close(fig)
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()
