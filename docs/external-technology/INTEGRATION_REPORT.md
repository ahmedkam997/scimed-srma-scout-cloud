# Integration report
Baseline/checkpoint: 1e46e2517386aee9924f41be844ee2da445caccf (PR #44). Branch research/external-evidence-integrity.
- 3bea4a6c8fb7bc988fb9922c51125dcc4f7e7489, 7f38111f7b009d9aa72bc793bf269e4b9d7cc01f: source-scoped payload storage, conservative old checkpoint quarantine, all review request provenance. Production worker and same-job resume paths changed; no DB schema or external credentials changed.
- ea8cef1875253cb14bcd4f962634eda55c5bca83: Cochrane filter benchmark and live workflow. No replacement of production filter; measured cost not justified as default.
- 8fd762d5312c76aa24e4c47b3621f8c5c0c676bd: source-linked three-topic competitor development replay and known-exposure guard. Live run 46253947409: 6/9 literal versus 8/9 expanded known references; not a true sensitivity estimate.
- New dependency count: zero in this phase. Existing ASReview academy dependency unchanged, no paid services.
- Rollback: baseline commit above, changes isolated until verified; use PR revert rather than destructive reset after merge.
Reproducible commands from repository root:
```sh
python -m pip install -e '.[dev]'
python -m pytest -q
python -m scimed_scout.academy.rct_filter_comparison --output rct-filter-comparison.json
python -m scimed_scout.academy.competitor_replay --output competitor-replay.json
```
Scientific verification and test case admission require independent signed reviewer evidence; none fabricated.

- eb6e56b5de53d8f2619de9330d61f7090af4552b: bounded review-only alias supplement and production-path live comparison. Run 46254500696 passed, but no marginal known references (6/9 both), 68 to 104 records across three scopes, three to six source search calls. Therefore disable by default; retain explicit experimental flag for reproducibility. No default query or eligibility change. 
