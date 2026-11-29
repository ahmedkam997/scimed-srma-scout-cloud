# Research Academy
Ported from experimental commit f5fdf0d1634f9a2bf5d817836b34172a161cbcc6. Public nominations are development exposure only, not independent labels.
Use pinned external screening data, fixed-budget historical replay, and private casebook admission. Never publish reviewer keys, test labels or raw screening datasets.
The existing independent admission minimum is 30 signed test cases across three classes, not 20. Target 110 total for 60 training, 20 development and 30 test, with temporal and trial-family isolation. The empty public manifest does not satisfy readiness.
Run locally: python -m scimed_scout.academy.benchmark PRIVATE_CASEBOOK --reviewer-keys PRIVATE_KEYS --require-ready --output PRIVATE_REPORT.
ASReview screening simulations are oracle-assisted development exercises, not topic qualification. Existing gates unchanged. No model weights modified.
References: Cochrane Handbook ch4, Garner BMJ 2016 i3507, SYNERGY dataset (https://github.com/asreview/synergy-dataset), Trialstreamer PMID 32940710.

## Retrieval and screening comparison, November 29 2026

The exposed statins case recovered 12/12 known reference reports in 6,771 broad-query identifiers, compared with 3/12 in the 60-report dual-route pilot. The union had 6,812 unique identifiers. Full enumeration costs more downstream screening and does not establish eligibility or complete search coverage across sources.

The aspirin historical development case (baseline cutoff December 2012, later search November 1 2018) adds three source-linked 2018 references. The live narrow inventory recovered all three among 124 identifiers, and the broad inventory recovered all three among 1,455. The narrow 60-record response was PARTIAL; no recall estimate is assigned to it. The broad 60-record sample recovered all three. These are selected known references, not exhaustive eligible-trial denominators or private test cases. Their identities and registration aliases are excluded from independent testing through the public nomination queue.

NCBI ESearch supports up to 10,000 PubMed identifiers per query: https://www.ncbi.nlm.nih.gov/books/NBK25499/. The inventory splits excessive partitions by date and does not claim completion on access, storage or query failure. ASReview model documentation: https://asreview.readthedocs.io/en/stable/lab/models.html. Active learning prioritizes screening; a development WSS95 or relative report recall does not authorize exclusion or a clinical GO. See https://pubmed.ncbi.nlm.nih.gov/38429798/ for stopping heuristic research.

Live controls: https://github.com/ahmedkam997/scimed-srma-scout-cloud/actions/runs/46248999912 and https://github.com/ahmedkam997/scimed-srma-scout-cloud/actions/runs/46252745115.
