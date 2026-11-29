# Research Academy
Ported from experimental commit f5fdf0d1634f9a2bf5d817836b34172a161cbcc6. Public nominations are development exposure only, not independent labels.
Use pinned external screening data, fixed-budget historical replay, and private casebook admission. Never publish reviewer keys, test labels or raw screening datasets.
The existing independent admission minimum is 30 signed test cases across three classes, not 20. Target 110 total for 60 training, 20 development and 30 test, with temporal and trial-family isolation. The empty public manifest does not satisfy readiness.
Run locally: python -m scimed_scout.academy.benchmark PRIVATE_CASEBOOK --reviewer-keys PRIVATE_KEYS --require-ready --output PRIVATE_REPORT.
ASReview screening simulations are oracle-assisted development exercises, not topic qualification. Existing gates unchanged. No model weights modified.
References: Cochrane Handbook ch4, Garner BMJ 2016 i3507, SYNERGY dataset (https://github.com/asreview/synergy-dataset), Trialstreamer PMID 32940710.
