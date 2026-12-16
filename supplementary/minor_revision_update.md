# Second-round minor-revision synchronization

## Manuscript title and scope

The current title is **Open Vehicle Routing with Urgency-Weighted Service Latency and Tolerance-Constrained Route Selection**. Earlier titles remain in explicitly historical submission documents. The current Supplementary Material S1 PDF and LaTeX source have been synchronized with the second-round manuscript.

## Literature additions

The bibliography now contains 65 cited entries, up from 62 in the first-round clean manuscript. The following additions are discussed in Sections 2.1 and 2.2:

- Cassidey, T. B., and Dayarian, I. (2026). The k-Traveling Repairman Problem with Stochastic Service Request Times. Transportation Science 60(1), 22-45. https://doi.org/10.1287/trsc.2023.0478
- Cote, J.-F., Mansini, R., and Raffaele, A. (2024). Multi-period time window assignment for attended home delivery. European Journal of Operational Research 316(1), 295-309. https://doi.org/10.1016/j.ejor.2024.01.021
- Belhaiza, S., and Laporte, G. (2026). A data-driven heuristic for the dynamic vehicle routing problem with multiple soft time windows. Computers & Operations Research 187, 107341. https://doi.org/10.1016/j.cor.2025.107341

The discussion distinguishes stochastic request availability, advance time-window assignment, and dynamic routing from the present static setting, in which all stops, windows, and travel times are fixed within each solve. These are literature comparisons; the experimental baselines are unchanged.

## Presentation updates

- Targeted English clarifications in Sections 2.3, 3.4, 6.1, and 6.2.
- Photograph creator names and individual licenses in the Figure 2 caption.
- Panel markers (a) and (b) in Figure 5.
- Images and layouts of Figures 1 and 2 retained from the SuSy revision baseline.

The current clean manuscript has 36 pages. See [the current layout map](manuscript_layout_round2.md) and [the complete bibliography](manuscript_references.bib).

## Reproducibility and version boundaries

Solver code, analysis scripts, dependency locks, result records, and the source manifest in this repository are unchanged by this synchronization. No experiments were rerun. The `revision-20261213` tag remains at `ef02db731614fc62994d45e387a0703b6d6f284f`, and `manuscript-20261022` is retained independently. Existing historical documents keep their original title and numbering.

The local submission supplementary ZIP records an output-path-only adjustment to `code/make_fig7_amazon.py` separately from its published parent snapshot. This documentation synchronization does not apply that packaging-only script adjustment to the frozen repository code.
