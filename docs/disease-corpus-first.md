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


## V2 continuation and strict readiness

When the opt-in flag is active for Cardiology, the worker now starts with the disease corpus and does not run the legacy broad seed sample first. Existing RCT-first jobs with a saved RCT seed retain their original route. A new job with the opt-in flag can use the corpus route even when the general RCT-first flag is on.

The cloud acquisition stores a frozen date-bounded PubMed inventory plus compact records (title, MeSH, publication type, full-abstract design cues and the first 450 abstract characters). It advances by up to 600 records per invocation and saves after each batch; same-job recovery and recent matching owner/specialty/question-type job reuse are supported. The current inventory limit is 12,000 IDs, not an exhaustive search guarantee. Storage limits, failed partitions and missing records remain explicitly unresolved. A terminal partial corpus can move to the next disease without claiming completeness.

The strict corpus route cannot promote bibliographic leads to First Choice or re-use older discovery-only qualifications. A separate mechanical readiness checker accepts independently screened extraction rows for RCT effectiveness, prognostic factors, DTA and binary-outcome NMA, and verifies strict eight-domain MCDA inputs. It deliberately never grants scientific qualification. It is not a replacement for signed review, source-link validation, statistical synthesis, registry checking or Drive archive verification. The current signed V2 verifier remains RCT-only. Do not enable the experimental route in production until the new verifier and delivery audit are integrated and tested against actual full texts.
