# Disease-Corpus First experiment

Opt-in discovery pilot, not a replacement or a scientific certification.

- Manual export: `python -m scimed_scout.discovery.disease_corpus --disease "cardiac amyloidosis" --nbib export.nbib --output corpus.json`.
- Live search: `python -m scimed_scout.discovery.disease_corpus --disease "cardiac amyloidosis" --query 'cardiac amyloidosis[tiab]' --output corpus.json`.
- Cloud general-discovery worker: enable `SCIMED_DISEASE_CORPUS_FIRST=1` in an isolated worker. Default off. Existing RCT-first route takes precedence, including existing checkpoints; this pilot does not modify that route.
- The live path reuses the resumable identifier inventory and exact-PMID EFetch parser, but this bounded pilot does not persist its internal partition state across worker interruptions. It materializes at most 180 reports by default; date-restricted enumeration and any partial extraction are explicitly audited. A complete date-bounded inventory is not proof of complete review coverage.
- Repeated title terms and MeSH descriptors are leads only. Abstract excerpts are shown for context. PMID deduplication is not study-family linkage. Reviews/protocols are recorded separately.
- Existing candidate memory, independent study-family checks, competitor retrieval, final discovery gates, and trusted scientific adjudication are unchanged. No first-choice guarantee. No automatic weakening of the gates.
- Before enabling production: compare against the same historical benchmark and an independent holdout, measure unique eligible families and first choices per run, time and API requests. Validate registry and PDF archival requirements, and investigate design-specific qualification blockers. Do not deploy until CI and live canary pass.

- Stratify title/abstract screening cues into RCT, prognosis, DTA and other leads. These categories overlap and are not validated design classifications. RCT leads may nominate an NMA only after a separate network feasibility analysis.
