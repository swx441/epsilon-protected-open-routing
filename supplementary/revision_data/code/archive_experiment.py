"""Capture the submitted ALNS search, then replay four archive policies."""
import argparse
import csv
import gzip
import json
import math
import platform
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from itertools import zip_longest
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parents[1]
OUT = DATA / 'archive_diagnostics'
REPO = DATA / 'reproduction_code'
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(REPO))
import baseline_adapters as baseline
from controlled_priority_instances import make_instance, scenarios
from delivery_routing import evaluate_route

EPSILON = 0.05
CAPACITY = 24
NUM_TOL = 1e-12
POLICIES = {'accepted_3d': (False, 3), 'accepted_4d': (False, 4),
            'all_3d': (True, 3), 'all_4d': (True, 4)}


def write_csv(path, rows):
    with path.open('w', newline='', encoding='utf-8-sig') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def score(route, inst):
    result = evaluate_route(route, inst)
    return tuple(float(result[m]) for m in ('J_WL', 'late_minutes', 'total_distance', 'total_travel_time'))


def capture(task):
    scenario, seed, budget = task
    inst = make_instance(24, scenario, seed)
    events = []
    original = baseline._RecordingHillClimbing

    class Recorder(original):
        def __call__(self, rng, best, current, candidate):
            accepted = super().__call__(rng, best, current, candidate)
            if candidate.unassigned:
                raise AssertionError('The repair returned an incomplete candidate')
            events.append((candidate.route, accepted))
            return accepted

    baseline._RecordingHillClimbing = Recorder
    try:
        start = time.perf_counter()
        route = baseline.solve_jwl_alns(inst, seed=seed, time_limit_sec=budget, priority_tolerance=EPSILON)
        runtime = time.perf_counter() - start
    finally:
        baseline._RecordingHillClimbing = original
    expected = inst.metadata['jwl_alns_priority_only']['archive']
    initial = tuple(baseline._best_insertion_route(inst))
    return scenario, seed, runtime, tuple(route), list(map(tuple, expected)), initial, events


def replay(case):
    scenario, seed, runtime, original_out, original_archive, initial, events = case
    inst = make_instance(24, scenario, seed)
    metrics = {route: score(route, inst) for route in {initial, *(route for route, _ in events)}}
    current = initial
    scalar_mismatches = scalar_primary_worsens = 0
    first = {initial: 0}
    ever_accepted = {initial}
    trace = []
    for i, (route, accepted) in enumerate(events, 1):
        before, after = metrics[current], metrics[route]
        scalar_mismatches += accepted != (after[:3] <= before[:3])
        scalar_primary_worsens += accepted and after[0] > before[0]
        first.setdefault(route, i)
        if accepted:
            ever_accepted.add(route)
            current = route
        trace.append([i, accepted, list(route)])
    policy_archives, truncations = {}, {}
    for name, (include_rejected, dims) in POLICIES.items():
        def key(route):
            return metrics[route][:dims]

        archive = [initial]
        cap_events = 0
        for route, accepted in events:
            if not accepted and not include_rejected:
                continue
            candidate_key = key(route)
            kept = [old for old in archive if not baseline._dominates(candidate_key, key(old))]
            if not any(baseline._dominates(key(old), candidate_key) or key(old) == candidate_key for old in kept):
                kept.append(route)
            cap_events += len(kept) > CAPACITY
            archive = sorted(kept, key=key)[:CAPACITY]
        policy_archives[name], truncations[name] = archive, cap_events
    assert policy_archives['accepted_3d'] == original_archive, (scenario, seed, 'archive mismatch')

    def final_key(route):
        jwl, late, distance, travel = metrics[route]
        return late, distance, travel, jwl

    def select(routes, best):
        band = [route for route in routes if metrics[route][0] <= (1 + EPSILON) * best + NUM_TOL]
        return min(band, key=final_key), len(band)

    original_best = min(metrics[route][0] for route in original_archive)
    assert select(original_archive, original_best)[0] == original_out, (scenario, seed, 'output mismatch')
    rows, routes_by_policy = [], {}
    for name, archive in policy_archives.items():
        native_best = min(metrics[route][0] for route in archive)
        for reference, best in [('own_archive', native_best), ('original_archive', original_best)]:
            route, band_size = select(archive, best)
            routes_by_policy[name + '/' + reference] = list(route)
            jwl, late, distance, travel = metrics[route]
            rows.append(dict(scenario=scenario, seed=seed, policy=name, band_reference=reference,
                             archive_size=len(archive), cap_events=truncations[name], band_size=band_size,
                             best_jwl=best, own_best_jwl=native_best, jwl=jwl, total_tardiness=late * 60,
                             distance=distance, travel_time=travel, route_changed=route != original_out,
                             metric_vector_changed=metrics[route] != metrics[original_out],
                             lex_better=final_key(route) < final_key(original_out),
                             lex_worse=final_key(route) > final_key(original_out),
                             selected_ever_accepted=route in ever_accepted, first_iteration=first[route],
                             route=' '.join(map(str, route))))
    oracle_route, _ = select(metrics, original_best)
    oracle_accepted_route, _ = select(sorted(ever_accepted), original_best)
    ci = dict(scenario=scenario, seed=seed, runtime_sec=runtime, candidates=len(events),
              accepted=sum(flag for _, flag in events), unique_routes=len(metrics),
              unique_never_accepted=len(metrics) - len(ever_accepted), scalar_tuple_mismatches=scalar_mismatches,
              scalar_accepted_primary_worsening=scalar_primary_worsens,
              any_candidate_oracle_improves=final_key(oracle_route) < final_key(original_out),
              accepted_candidate_oracle_improves=final_key(oracle_accepted_route) < final_key(original_out),
              oracle_route=' '.join(map(str, oracle_route)),
              accepted_oracle_route=' '.join(map(str, oracle_accepted_route)))
    return rows, ci, dict(scenario=scenario, seed=seed, initial=list(initial), events=trace,
                          selected=routes_by_policy, final_archives=policy_archives)


def summarize(rows):
    summary = []
    for scope in ('all', *scenarios()):
        group = [r for r in rows if scope == 'all' or r['scenario'] == scope]
        for reference in ('own_archive', 'original_archive'):
            for policy in POLICIES:
                selected = [r for r in group if r['policy'] == policy and r['band_reference'] == reference]
                metrics = ('jwl', 'total_tardiness', 'distance', 'travel_time', 'archive_size')
                means = {'mean_' + key: float(np.mean([r[key] for r in selected])) for key in metrics}
                summary.append(dict(scope=scope, policy=policy, band_reference=reference, n=len(selected),
                                    changed=sum(r['route_changed'] for r in selected),
                                    metric_changes=sum(r['metric_vector_changed'] for r in selected),
                                    lex_better=sum(r['lex_better'] for r in selected),
                                    lex_worse=sum(r['lex_worse'] for r in selected),
                                    selected_never_accepted=sum(not r['selected_ever_accepted'] for r in selected),
                                    cap_events=sum(r['cap_events'] for r in selected), **means))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--verify-trace', action='store_true', help='Recompute saved archive results without running a search')
    args = parser.parse_args()
    assert version('alns') == '6.0.0'
    if args.verify_trace:
        with (OUT / 'archive_instance_results.csv').open(encoding='utf-8-sig', newline='') as handle:
            expected = list(csv.DictReader(handle))
        with (OUT / 'archive_search_diagnostics.csv').open(encoding='utf-8-sig', newline='') as handle:
            expected_diagnostics = list(csv.DictReader(handle))
        rows, diagnostics = [], []
        with gzip.open(OUT / 'archive_candidate_stream.jsonl.gz', 'rt', encoding='utf-8') as traces:
            for line, original_stats in zip_longest(traces, expected_diagnostics):
                assert line is not None and original_stats is not None
                record = json.loads(line)
                assert (record['scenario'], record['seed']) == (original_stats['scenario'], int(original_stats['seed']))
                case = (record['scenario'], record['seed'], float(original_stats['runtime_sec']),
                        tuple(record['selected']['accepted_3d/own_archive']),
                        list(map(tuple, record['final_archives']['accepted_3d'])),
                        tuple(record['initial']), [(tuple(route), flag) for _, flag, route in record['events']])
                outputs, stats, rebuilt = replay(case)
                rows.extend(outputs)
                diagnostics.append(stats)
                assert json.loads(json.dumps(rebuilt)) == record
        assert len(diagnostics) == 60
        assert [{k: str(v) for k, v in row.items()} for row in rows] == expected
        assert [{k: str(v) for k, v in row.items()} for row in diagnostics] == expected_diagnostics
        print('ARCHIVE_TRACE_REPLAY_PASS', flush=True)
        return
    jobs = [(scenario, seed, 5.0) for scenario in scenarios() for seed in range(20)]
    metadata = dict(python=sys.version, platform=platform.platform(), numpy=np.__version__,
                    alns=version('alns'), scipy=version('scipy'), workers=args.workers,
                    release_commit='1220bfeab6984168a33a3a88bdc571502ec99b04',
                    epsilon=EPSILON, capacity=CAPACITY, search_budget_sec=5.0, n_cases=len(jobs))
    rows, counts = [], []
    with gzip.open(OUT / 'archive_candidate_stream.jsonl.gz', 'wt', encoding='utf-8') as traces:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            for i, case in enumerate(pool.map(capture, jobs), 1):
                outputs, stat, trace = replay(case)
                rows.extend(outputs)
                counts.append(stat)
                traces.write(json.dumps(trace, separators=(',', ':')) + '\n')
                if i % 4 == 0:
                    print(f'{i}/{len(jobs)} cases complete', flush=True)
    assert len(rows) == 8 * len(jobs) and all(row['candidates'] > 0 for row in counts)
    write_csv(OUT / 'archive_instance_results.csv', rows)
    write_csv(OUT / 'archive_summary.csv', summarize(rows))
    write_csv(OUT / 'archive_search_diagnostics.csv', counts)
    (OUT / 'archive_environment.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    print('ARCHIVE_EXPERIMENT_PASS', flush=True)


if __name__ == '__main__':
    main()
