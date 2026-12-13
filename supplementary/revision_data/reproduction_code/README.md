# Epsilon-protected output for budgeted open last-mile routing

Repository: [epsilon-protected-open-routing](https://github.com/swx441/epsilon-protected-open-routing), release [manuscript-20261022](https://github.com/swx441/epsilon-protected-open-routing/releases/tag/manuscript-20261022).

Code and result records for the manuscript *A Large Neighborhood Search for the Open Vehicle Routing Problem with Urgency-Weighted Service Latency and Tolerance-Constrained Route Selection by Tardiness and Distance*, submitted to *Mathematics*.

The method in the manuscript is JWL-ALNS. The formal protection tolerance is `0.05`. A run that does not pass `--priority-tolerance` uses this value.

## What is in this repository

- The solver, the controlled-instance generator, the evaluator, and the experiment runners.
- `requirements.txt`, the dependency lock used for the manuscript tables.
- The submitted-release supplementary files under `supplementary/`, retained as historical documents. The authoritative revised supplement is `../../S1_merged.tex` (and its PDF), and the revision guide is `../README.md`.
- The result files named in that supplement, copied without rerunning the experiments.

## What is not in this repository

- The Amazon Last Mile Routing Research Challenge raw data, and the normalized route matrices derived from it. Obtain the evaluation split from the original release and its licence, then build the replay inputs with `prepare_amazon_normalized.py`. This repository does not redistribute those files.
- Third-party solver source. OR-Tools, ALNS, and PyVRP are installed from the versions pinned below.
- OpenStreetMap driving graphs used for the replay distance. Supplementary S1 records the OSMnx version and the snap distances.

## Software

The formal comparisons, corrected Amazon replay, road-network preprocessing, and revision analyses reported in the revised manuscript used Python 3.8.0. Install the pinned packages in `requirements.txt` in a clean Python 3.8.0 environment before reproducing the runs. All experiments used a cloud host equipped with an NVIDIA L40S GPU and 24 virtual CPUs; the routing solvers used CPU computation, and the GPU did not accelerate the search. Supplementary S1 reports the host and timing details. The physical CPU model was not recorded.

```text
numpy==1.24.4
scipy==1.10.1
ortools==9.10.4067
pyvrp==0.6.3
alns==6.0.0
```

## Reproduce a controlled instance

From this directory:

```bash
python run_experiments.py --mode smoke --output-dir records/smoke
```

The manuscript comparison uses `--mode controlled`, seeds 0–19, a budget of 5 seconds, and:

```bash
python run_experiments.py --mode controlled --selection-mode priority_guarded --priority-tolerance 0.05
```

Do not expect a new run to reproduce the published tables bit for bit. Supplementary S1 states that Tables 9 and 10 combine separate runs, and that Table 13, Section 6.6, and Table A1 were re-selected at `0.05` from archives saved at `0.06`. `reselect_tolerance.py` repeats that re-selection on the archives in `records/`.

## Table records

Paths below are the ones named in Supplementary S1.

| Manuscript | File |
| --- | --- |
| JWL-ALNS rows of Tables 9, 10, and 11 | `records/table09_12_jwl_alns.csv` |
| Priority-Greedy, Weighted MLP-ILS, RLS | `records/table09_12_same_objective.csv` |
| OR-Tools, native ALNS, nearest neighbour | `records/table09_12_travel_time.csv` |
| Table 7 | `records/table07_tolerance_development.csv` |
| Table 8 | `records/table08_tolerance_confirmation.csv` |
| Supplementary Table S6 (curvature sensitivity) | `records/table17_curvature.csv` |
| Permutation in Section 6.5 | `records/section65_permutation.csv` |
| Table 13 (weight sensitivity) and Supplementary Table S7 | `records/table18_weights.csv` |
| Table 14 (exact-solution gaps) | `records/table19_exact.csv` |
| Table 11 (four-cell search/output attribution): travel-time-guided cells | `records/table14_travel_time_search.csv` |
| Section 6.6 and Table A1 | `records/section66_tableA1_scale.csv` |
| Section 6.7, Figure 7, Table 15, and Supplementary Table S11 | `../amazon_corrected_rerun/comparison_summary.json`, `comparison_route_means.csv`, `comparison_scored_runs.csv`, and `cap_reselection/` within that folder |

Revision-only additions are sibling folders of this source directory, under `../`: `urgent_group/` (S8), `archive_diagnostics/` (S9), `randomized_placement/` and `weight_sensitivity/` (S10), and `amazon_corrected_rerun/` (S11 and the revised Amazon results). Paths in the table above are relative to this directory. Historical filenames retain their numbering even when the current displayed table number differs.

The current manuscript tables are Table 1 (related work), Tables 2-8 (notation, design, and tolerance results), Table 9 (main means), Table 10 (scenario strata), Table 11 (search/output attribution), Table 12 (paired primary-objective comparisons), Table 13 (weights), Table 14 (exact references), and Table 15 (Amazon size strata). The revised Supplementary S1 and `../README.md` provide seeds, budgets, scripts, and the distinction between search reruns and archive reselection.

The controlled archives used for epsilon 0.05 reselection are the `*_archive.csv` files in `records/`. `records/section67_table20/` and `records/section67_other_methods/` are original submitted Amazon records retained for provenance; their scores are superseded by the corrected results for Figure 7 and Table 15. The corrected comparison reads five methods' original stop sequences from `records/section67_other_methods/` for rescoring. The CSV label `Priority-distance greedy heuristic` names the same implementation called Priority-Greedy in the manuscript. The historical filename `table09_12_same_objective.csv` does not imply that Priority-Greedy compares complete routes by weighted latency.

## Licence

The source code is released under the MIT License. See `LICENSE`.

The MIT License does not apply to the Amazon Last Mile data, which are not included, or to result files derived from that evaluation set. Those files stay under the licence of the original data. The controlled-instance records were generated for this manuscript and are included so the tables can be checked.
