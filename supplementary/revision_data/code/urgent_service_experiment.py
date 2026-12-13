"""Re-evaluate the submitted routes by urgency group and pair by seed."""
import csv
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from archive_experiment import DATA, REPO, write_csv

OUT = DATA / 'urgent_group'
OUT.mkdir(parents=True, exist_ok=True)
from controlled_priority_instances import make_instance, scenarios
from delivery_routing import evaluate_route

SOURCE_METHODS = {
    'table09_12_jwl_alns.csv': {'JWL-ALNS': 'protected', 'JWL-ALNS priority-only': 'priority_only'},
    'table09_12_same_objective.csv': {'Priority-distance greedy heuristic': 'priority_greedy',
                                    'Weighted Minimum-Latency ILS': 'weighted_mlp_ils',
                                    'Randomized Local Search comparator': 'rls'},
    'table09_12_travel_time.csv': {'Native ALNS': 'native_alns', 'OR-Tools Open-SVRPTW': 'or_tools',
                                  'Travel-time nearest-neighbour baseline': 'nearest_neighbor'},
}
METHODS = tuple(method for mapping in SOURCE_METHODS.values() for method in mapping.values())
METRICS = ('miss_rate', 'mean_tardiness', 'mean_service_start')
GROUPS = ('high_urgency', 'remaining')
BOOTSTRAP_SEED = 20261205


def stop_results(inst, route):
    starts, late = {}, {}
    clock = 0.0
    for prev, node in zip(route, route[1:]):
        start_window, end_window = inst.time_windows[node]
        clock = max(clock + float(inst.cost_matrix[prev, node]), float(start_window))
        starts[node] = clock
        late[node] = max(0.0, clock - float(end_window))
        clock += float(inst.service_times[node])
    ranked = sorted(route[1:], key=lambda node: (-float(inst.urgency[node]), node))
    count = math.ceil(len(ranked) * .25)
    return starts, late, (ranked[:count], ranked[count:])


def group_metrics(starts, late, nodes):
    n = len(nodes)
    late_count = sum(late[node] > 0 for node in nodes)
    return dict(stops=n, late_stops=late_count, miss_rate=late_count / n,
                mean_tardiness=sum(late[node] for node in nodes) / n,
                mean_service_start=sum(starts[node] for node in nodes) / n)


def restore_routes():
    instances = {(scenario, seed): make_instance(24, scenario, seed)
                 for scenario in scenarios() for seed in range(20)}
    result = []
    for name, mapping in SOURCE_METHODS.items():
        with (REPO / 'records' / name).open(newline='', encoding='utf-8-sig') as handle:
            for row in csv.DictReader(handle):
                method = mapping.get(row['algorithm'])
                if method is None or ('epsilon' in row and float(row['epsilon']) != 0.05):
                    continue
                assert row.get('status', 'available') == 'available'
                scenario, seed = row['scenario'], int(row['seed'])
                inst = instances[(scenario, seed)]
                route = list(map(int, row['route'].split()))
                score = evaluate_route(route, inst)
                for metric in ('J_WL', 'late_minutes', 'total_distance', 'total_travel_time'):
                    assert math.isclose(score[metric], float(row[metric]), rel_tol=1e-12, abs_tol=1e-8), (name, metric, scenario, seed)
                starts, late, node_groups = stop_results(inst, route)
                assert math.isclose(sum(late.values()), score['late_minutes'] * 60, abs_tol=1e-8)
                for group, nodes in zip(GROUPS, node_groups):
                    result.append(dict(scenario=scenario, seed=seed, method=method, group=group,
                                       **group_metrics(starts, late, nodes),
                                       nodes=' '.join(map(str, nodes)), jwl=score['J_WL'],
                                       total_route_tardiness=score['late_minutes'] * 60,
                                       source_file=name))
    index = {(r['scenario'], r['seed'], r['method'], r['group']): r for r in result}
    assert len(result) == len(index) == len(instances) * len(METHODS) * len(GROUPS)
    return result, index


def analyse(rows, index):
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    draws = rng.integers(0, 20, size=(20000, 20))
    signs = rng.choice([-1, 1], size=(100000, 20))
    summary, paired = [], []
    for scope in ('all', *scenarios()):
        selected_scenarios = scenarios() if scope == 'all' else (scope,)
        for group in GROUPS:
            for method in METHODS:
                subset = [r for r in rows if r['group'] == group and r['method'] == method
                          and r['scenario'] in selected_scenarios]
                summary.append(dict(scope=scope, group=group, method=method, n_instances=len(subset),
                                    stops=sum(r['stops'] for r in subset), late_stops=sum(r['late_stops'] for r in subset),
                                    **{metric: float(np.mean([r[metric] for r in subset])) for metric in METRICS}))
            for comparison in METHODS[1:]:
                for metric in METRICS:
                    # Same seed supplies a common grid across the three scenarios.
                    delta = np.array([[index[(s, seed, 'protected', group)][metric]
                                       - index[(s, seed, comparison, group)][metric]
                                       for s in selected_scenarios] for seed in range(20)])
                    by_seed = delta.mean(axis=1)
                    mean_diff = float(by_seed.mean())
                    lower, upper = np.quantile(by_seed[draws].mean(axis=1), [.025, .975])
                    p = ''
                    if scope == 'all' and group == 'high_urgency' and metric != 'mean_service_start':
                        simulated = np.abs(signs @ by_seed / 20)
                        p = (1 + np.count_nonzero(simulated >= abs(mean_diff) - 1e-12)) / (len(signs) + 1)
                    paired.append(dict(scope=scope, group=group, comparison=comparison, metric=metric,
                                       delta_protected_minus_comparison=mean_diff,
                                       ci95_low=float(lower), ci95_high=float(upper), seed_clusters=20,
                                       n_instance_pairs=delta.size, protected_lower=int(np.sum(delta < -1e-9)),
                                       tied=int(np.sum(np.abs(delta) <= 1e-9)),
                                       protected_higher=int(np.sum(delta > 1e-9)), p_signflip=p, p_holm=''))
    family = sorted((r for r in paired if r['p_signflip'] != ''), key=lambda r: r['p_signflip'])
    adjusted = 0
    for i, row in enumerate(family):
        adjusted = max(adjusted, min(1, (len(family) - i) * row['p_signflip']))
        row['p_holm'] = adjusted
    assert len(family) == 14
    return summary, paired


def archive_service_check(path):
    with path.open(newline='', encoding='utf-8-sig') as handle:
        selected = [row for row in csv.DictReader(handle) if row['band_reference'] == 'own_archive']
    assert len(selected) == 240
    result = []
    for row in selected:
        case = (row['scenario'], int(row['seed']))
        inst = make_instance(24, *case)
        route = list(map(int, row['route'].split()))
        starts, late, node_groups = stop_results(inst, route)
        assert math.isclose(sum(late.values()), float(row['total_tardiness']), abs_tol=1e-8)
        for group, nodes in zip(GROUPS, node_groups):
            result.append(dict(scenario=case[0], seed=case[1], policy=row['policy'], group=group,
                               **group_metrics(starts, late, nodes)))
    write_csv(OUT / 'archive_urgency_group_results.csv', result)


def main():
    rows, index = restore_routes()
    summary, paired = analyse(rows, index)
    write_csv(OUT / 'urgent_instance_results.csv', rows)
    write_csv(OUT / 'urgent_summary.csv', summary)
    write_csv(OUT / 'urgent_paired_differences.csv', paired)
    provenance = dict(source_sha256={name: hashlib.sha256((REPO / 'records' / name).read_bytes()).hexdigest()
                                    for name in SOURCE_METHODS}, bootstrap_seed=BOOTSTRAP_SEED,
                      bootstrap_resamples=20000, signflip_resamples=100000,
                      formal_cases=60, routes=len(rows) // 2, reconciled_metrics_per_route=4)
    (OUT / 'urgent_provenance.json').write_text(json.dumps(provenance, indent=2), encoding='utf-8')
    archive_results = OUT / 'archive_instance_results.csv'
    if archive_results.exists():
        archive_service_check(archive_results)
    print('URGENT_SERVICE_EXPERIMENT_PASS', flush=True)


if __name__ == '__main__':
    main()
