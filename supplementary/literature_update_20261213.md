# Literature update for the major revision

The revised manuscript now compares eight studies individually in Table 1, including four recent additions on soft deadlines, soft time windows, open routing, and latency--distance trade-offs. These are literature comparisons, not experimental baseline implementations. The manuscript describes the original studies' respective assumptions and distinguishes weighted service-start times from weighted tardiness.

The rescue model of Sun et al. permits unserved tasks with a penalty. Osorio-Mora and Gschwind use an epsilon-constraint method to explore latency--distance trade-offs; this differs from selecting a final route from a finite-budget archive using the relative weighted-latency tolerance and secondary ranking in this repository's manuscript. Yu et al. require customer service within hard time windows and allow routes to terminate without returning to the depot.

This note records the major-revision literature changes. The current bibliography is provided in `manuscript_references.bib`; the subsequent three additions are described in [the second-round update](minor_revision_update.md). This literature update does not modify experimental code or data. The versioned code and result snapshot is tag `revision-20261213` at commit `ef02db731614fc62994d45e387a0703b6d6f284f`.
