# Epsilon-protected output for budgeted open last-mile routing

## Current manuscript: second-round minor revision

**Open Vehicle Routing with Urgency-Weighted Service Latency and Tolerance-Constrained Route Selection**

Manuscript ID: `mathematics-4753458`, submitted to *Mathematics*. The title was shortened during the second-round minor revision. The current [supplementary material](supplementary/S1_merged.pdf) and its [LaTeX source](supplementary/S1_merged.tex) use this title.

The [current bibliography](supplementary/manuscript_references.bib) contains 65 cited entries, including three studies added in this round. See the [minor-revision update](supplementary/minor_revision_update.md) for the literature additions and the [current manuscript layout map](supplementary/manuscript_layout_round2.md) for locations in the 36-page clean manuscript. The revision also clarifies selected passages, adds Figure 2 photograph credits and Figure 5 panel markers, and retains the images and layouts of Figures 1 and 2.

This synchronization updates manuscript documentation and Supplementary Material S1. Solver code, experiment records, budgets, and seeds are unchanged. The frozen `revision-20261213` tag remains at commit `ef02db731614fc62994d45e387a0703b6d6f284f`; historical documents below retain the earlier manuscript title and numbering for provenance.

## Major revision: code and results

The manuscript literature review was subsequently updated to compare recent work and clarify route coverage and output-selection distinctions. The corresponding bibliography and a concise description are in [the literature update](supplementary/literature_update_20261213.md). These changes do not alter the algorithms, experiments, or result files in the published revision snapshot.

The [major-revision layout map](supplementary/manuscript_layout_20261213.md) is retained as a historical record. For current page locations and bibliography details, use the second-round links above. Documentation synchronization does not change the frozen solver or experiment records.

This repository includes the analysis scripts and records for the major revision of manuscript mathematics-4753458. Start with the [revision reproduction guide](supplementary/revision_data/README.md) and the [revised supplementary material](supplementary/S1_merged.pdf). The guide maps current manuscript tables and figures to the records, seeds, search budgets, and archive-reselection procedures. Historical filenames do not necessarily match the current table numbers.

The original solver Python files are unchanged from the submission snapshot. The revision adds analyses and a corrected Amazon replay after aligning stop IDs. Original Amazon result records remain available for provenance; the corrected records under `supplementary/revision_data/amazon_corrected_rerun/` support the revised Amazon results. The [original submission tag](https://github.com/swx441/epsilon-protected-open-routing/tree/manuscript-20261022) remains available independently.

The revision package includes urgency-group analyses, archive diagnostics, randomized urgency placement, weight sensitivity, and operational-cap archive reselection. The original Amazon input data and five saved road-network graph snapshots are not redistributed; see the reproduction guide for the implications for rerunning the replay. Saved records and code are provided for inspection; wall-clock-limited search reruns need not reproduce every result bit for bit.

The authors report that the experiments used Python 3.8.0 on a cloud host with 24 virtual CPUs and an NVIDIA L40S GPU. The routing solvers ran on CPU; the GPU did not accelerate the searches. The physical CPU model was not recorded. The package pins are in `supplementary/revision_data/reproduction_code/requirements.txt`.

The remainder of this README describes the original submission snapshot. For current table numbers and corrected records, use the revision guide above.

## Original submission snapshot

Repository: [epsilon-protected-open-routing](https://github.com/swx441/epsilon-protected-open-routing), release [manuscript-20261022](https://github.com/swx441/epsilon-protected-open-routing/releases/tag/manuscript-20261022).

Code and result records for the manuscript *A Large Neighborhood Search for the Open Vehicle Routing Problem with Urgency-Weighted Service Latency and Tolerance-Constrained Route Selection by Tardiness and Distance*, submitted to *Mathematics*.

The method in the manuscript is JWL-ALNS. The formal protection tolerance is `0.05`. A run that does not pass `--priority-tolerance` uses this value.

## What is in this repository

- The solver, the controlled-instance generator, the evaluator, and the experiment runners.
- `requirements.txt`, the dependency lock used for the manuscript tables.
- `supplementary/S1_computing_environment.md`, which maps each manuscript table to one file under `records/`.
- The result files named in that supplement, copied without rerunning the experiments.

## What is not in this repository

- The Amazon Last Mile Routing Research Challenge raw data, and the normalized route matrices derived from it. Obtain the evaluation split from the original release and its licence, then build the replay inputs with `prepare_amazon_normalized.py`. This repository does not redistribute those files.
- Third-party solver source. OR-Tools, ALNS, and PyVRP are installed from the versions pinned below.
- OpenStreetMap driving graphs used for the replay distance. Supplementary S1 records the OSMnx version and the snap distances.

## Software

The original package pins appear in `requirements.txt`. The experiment environment was subsequently clarified by the authors; see the major-revision note above and the revised supplement.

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

Do not expect a new run to reproduce the published tables bit for bit. Supplementary S1 states that Tables 9 and 10, together with Supplementary Tables S2 and S3, combine three separate runs, and that Table 13, Supplementary Tables S6 and S7, Section 6.6, and Table A1 were re-selected at `0.05` from archives saved at `0.06`. `reselect_tolerance.py` repeats that re-selection on the archives in `records/`.

## Table records

The following table is preserved for historical context and uses submitted-era numbering and records. Use the revision guide for current table numbers and the corrected Amazon results.

| Manuscript | File |
| --- | --- |
| JWL-ALNS rows of Tables 9, 10, and 12 | `records/table09_12_jwl_alns.csv` |
| Priority-Greedy, Weighted MLP-ILS, RLS | `records/table09_12_same_objective.csv` |
| OR-Tools, native ALNS, nearest neighbour | `records/table09_12_travel_time.csv` |
| Table 7 | `records/table07_tolerance_development.csv` |
| Table 8 | `records/table08_tolerance_confirmation.csv` |
| Supplementary Table S6 | `records/table17_curvature.csv` |
| Permutation in Section 6.5 | `records/section65_permutation.csv` |
| Table 13 and Supplementary Table S7 | `records/table18_weights.csv` |
| Table 14 | `records/table19_exact.csv` |
| Travel-time rows of Table 11 | `records/table14_travel_time_search.csv` |
| Section 6.6 and Table A1 | `records/section66_tableA1_scale.csv` |
| Section 6.7 and Table 15 | `records/section67_table20/` |

The archives used for the 0.05 re-selection are the `*_archive.csv` files in `records/`. The other methods in Section 6.7 are in `records/section67_other_methods/`.

## Licence

The source code is released under the MIT License. See `LICENSE`.

The MIT License does not apply to the Amazon Last Mile data, which are not included, or to result files derived from that evaluation set. Those files stay under the licence of the original data. The controlled-instance records were generated for this manuscript and are included so the tables can be checked.
