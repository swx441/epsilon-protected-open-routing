# Revision Data and Reproduction Guide

This directory contains the revision-only scripts and result records. The solver and experiment Python source snapshot is under `reproduction_code/` and corresponds to tag `manuscript-20261022`, commit `1220bfeab6984168a33a3a88bdc571502ec99b04`. Its README is updated for current table numbers; the documents under `reproduction_code/supplementary/` retain submitted-era content and are explicitly marked historical. The current supplement is `../S1_merged.tex` and its compiled PDF. The scripts under `code/` are the revision analysis scripts; their path setup has been made relative to this directory so the package can be moved as a unit.

The code snapshot is frozen by `revision_code_manifest.json`, which records SHA256 hashes of the original solver Python files, revision Python scripts, and dependency lock. The manifest describes the source snapshot as it was prepared locally; The public revision snapshot is GitHub tag revision-20261213, commit ef02db731614fc62994d45e387a0703b6d6f284f, at https://github.com/swx441/epsilon-protected-open-routing/tree/revision-20261213. Documentation was updated for the revision while the original solver Python files were retained.

## Second-round documentation synchronization

The current manuscript title is *Open Vehicle Routing with Urgency-Weighted Service Latency and Tolerance-Constrained Route Selection*. The accompanying `../S1_merged.tex` and PDF use this title. The current bibliography and manuscript page map are `../manuscript_references.bib` and `../manuscript_layout_round2.md`. This documentation update leaves the frozen source manifest, solver and analysis scripts, and recorded results unchanged. The submission ZIP separately records an output-path-only adjustment to `code/make_fig7_amazon.py`; that packaging adjustment is not applied to this frozen repository snapshot.

## Recorded results

- `urgent_group/` contains the 480-route re-evaluation of both urgency groups, paired differences, summary, and input hashes.
- `archive_diagnostics/` contains the saved candidate stream, search records, and four archive-policy replays for 60 controlled instances.
- `randomized_placement/` contains the matched fixed-versus-random urgency placement experiment.
- `weight_sensitivity/` contains the independent-seed runs, saved archives, and the epsilon 0.05 reselection results for four weight vectors.
- `amazon_corrected_rerun/` contains the corrected 500-run search, all 11 method summaries and route-level records, the saved candidate archive, cap reselection, and completeness marker. Each corrected JWL-ALNS search produces both priority-only and protected outputs. Four comparison methods that use road distance during search or ordering were rerun. Five other methods were rescored from their original stop sequences after stop-ID alignment.

The corrected Amazon raw data and five original OSMnx GraphML network snapshots are not redistributed. Their original data statements and licenses continue to apply. The distance reconstruction needs the five files named `metro_<city>.graphml`.

## Environment

All experiments reported in the revised manuscript used the same L40S cloud host and Python 3.8.0. The routing solvers use CPU computation; the GPU was not used to accelerate the search. For reproduction, use Python 3.8.0 and the pinned package versions in `reproduction_code/requirements.txt`, and set up the packages in a clean environment before running the commands. The NVIDIA H200 NVL mentioned in one review report was not used.

## Checks and reruns

From this directory, the saved archive trace can be checked without starting a new search:

```powershell
python code/archive_experiment.py --verify-trace
```

To regenerate the urgency placement check and its saved output:

```powershell
python code/paired_placement.py --workers 4
```

To rerun the 240 independent-seed weight searches and reselect their saved candidate archives at epsilon 0.05:

```powershell
python code/run_weight_sensitivity.py --workers 4
python code/reselect_lambda_archives.py
```

This reselection command writes into the same output folder. Preserve or copy the included records before regenerating them.

To reconstruct the normalized Amazon matrices, obtain the authorized source files and use the five saved GraphML snapshots from the original preprocessing run. The raw downloader is a historical script and writes to its hard-coded Windows path `D:\amazon_mathematics_replay_20261205`. Inspect or adapt that path before running it on another machine:

```powershell
python code/download_amazon_raw.py
python code/restore_amazon_inputs.py --raw D:\amazon_mathematics_replay_20261205 --target <normalized-inputs> --graph-dir <saved-osm-graphml-dir> --stage all
```

The corrected JWL-ALNS search and the four methods that use road distance during search or ordering can then be run from the tagged source snapshot. Each command uses the same five seeds and 30-second budget:

```powershell
python reproduction_code/run_amazon_experiments.py --input-dir <normalized-inputs> --output amazon_corrected_rerun/jwl_alns_corrected.csv --seeds 0,1,2,3,4 --budget-sec 30 --selection-mode priority_guarded --priority-tolerance 0.05 --methods jwl_alns --save-archive
python reproduction_code/run_amazon_experiments.py --input-dir <normalized-inputs> --output amazon_corrected_rerun/comparators/amw.csv --seeds 0,1,2,3,4 --budget-sec 30 --methods amw
python reproduction_code/run_amazon_experiments.py --input-dir <normalized-inputs> --output amazon_corrected_rerun/comparators/pyvrp.csv --seeds 0,1,2,3,4 --budget-sec 30 --methods pyvrp
python reproduction_code/run_amazon_experiments.py --input-dir <normalized-inputs> --output amazon_corrected_rerun/comparators/static_alns.csv --seeds 0,1,2,3,4 --budget-sec 30 --methods static_alns
python reproduction_code/run_amazon_experiments.py --input-dir <normalized-inputs> --output amazon_corrected_rerun/comparators/weighted_mlp_ils.csv --seeds 0,1,2,3,4 --budget-sec 30 --methods weighted_mlp_ils
```

The corrected route comparison and cap analysis are regenerated from the normalized inputs and those search outputs:

```powershell
python code/summarize_corrected_amazon.py --input-dir <authorized-normalized-inputs> --run-dir amazon_corrected_rerun --require-all
```

The cap audit can be replayed from the normalized inputs, aligned distance matrices, and corrected archive:

```powershell
python code/replay_amazon_cap.py --input-dir <authorized-normalized-inputs> --output-dir amazon_corrected_rerun/cap_reselection --aligned-distance --corrected-run amazon_corrected_rerun
```

Do not substitute newly downloaded road graphs for the five saved snapshots when claiming exact reproduction. A newly fetched OSM network can differ over time. If those snapshots are unavailable, rerunning with a new network is a new sensitivity analysis and should be labeled accordingly. The route-level results included here remain the source for the submitted revision tables and figure.

## Current manuscript and supplementary result map

Paths below are relative to this directory. Filenames retain original numbering.

| Current result | Records | Seeds and nominal budget | Computation |
| --- | --- | --- | --- |
| Tables 9-10; S2-S5 | `reproduction_code/records/table09_12_*.csv` | 0-19 in each of three scenarios; 5 s for stochastic searches | Original controlled runs, separate method batches; deterministic constructions assessed directly |
| Table 11, search/output attribution | `reproduction_code/records/table09_12_jwl_alns.csv`, `table14_travel_time_search.csv` in the same folder | Same 60 instances; 5 s | Matched search objectives and archive outputs |
| Table 12, primary paired statistics | The three `table09_12_*.csv` inputs above | Same 60 instance pairs | Saved-result statistics |
| Table 13 and S7, policy weights | `reproduction_code/records/table18_weights.csv`, `table18_weights_archive.csv` | 0-19 in three scenarios; 5 s | Epsilon 0.05 reselection from saved 0.06 archives |
| Table 14, exact reference | `reproduction_code/records/table19_exact.csv` | Seeds 0-29, three sizes and three scenarios; 270 instances; 0.20 s heuristic, unrestricted exact reference | Saved exact/heuristic comparison |
| Table A1, scale/budget | `reproduction_code/records/section66_tableA1_scale.csv` and its archive | Five seeds per scenario and size; 1, 5, 10, 30 s | Epsilon 0.05 archive reselection |
| S8, both urgency groups | `urgent_group/urgent_summary.csv`, `urgent_paired_differences.csv`, `urgent_instance_results.csv` | Original 60 instances and eight methods, 480 saved routes | Route re-evaluation and seed-cluster paired summaries, no new search |
| S9, archive policy and acceptance | `archive_diagnostics/` | 60 local instances; 5 s; capacity 24 | Same-candidate-stream archive replays and decision audit |
| S10, paired placement | `randomized_placement/paired_placement_results.csv`, `paired_placement_paired_summary.json` | Seeds 0-19; 20 grid pairs; 5 s per search | Fixed/random placement searches, paired statistics, archive output comparison |
| S10, independent-seed weights | `weight_sensitivity/` | Seeds 20-39; 240 searches; 5 s | Separate weight searches and epsilon 0.05 archive reselection |
| Section 6.7, Figure 7, Table 15; S11 | `amazon_corrected_rerun/comparison_summary.json`, `comparison_method_means.csv`, `comparison_route_means.csv`, `comparison_scored_runs.csv` | Same 100 routes and seeds 0-4; 30 s stochastic searches | Corrected search plus original-sequence re-evaluation, as specified by the `source` column |
| S11, operational-cap policy | `amazon_corrected_rerun/cap_reselection/amazon_cap_reselection.csv`, `amazon_cap_summary.json` | Same corrected 500 runs and saved archives | Archive reselection only; report empty sets separately |

The original Amazon folders under `reproduction_code/records/section67_*` and the submitted-era supplementary documents retain the original record. The corrected comparison reads five methods' original stop sequences from `section67_other_methods` and computes new scores. Priority-Greedy and the CSV label `Priority-distance greedy heuristic` refer to one implementation. Figures are generated with `code/make_fig7_amazon.py` from the corrected records.
