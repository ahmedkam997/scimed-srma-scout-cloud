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


## Strict signed First Choice (experimental)

The new verifier `SCIENTIFIC_VERIFICATION_CORPUS_V1` is available only through operator-configured trusted inputs. It covers the NOVEL route for four question types, with all 15 gates, seven eligible families and seven extractable families, novelty >=4/5, information gain >=4/5, editorial relevance >=4/5, and balanced eight-domain MCDA >=75/100. It does not accept update/corrective questions until an equivalent validated design-specific route exists. Existing signed V2 RCT routes remain unchanged.

The dossier includes a blank strict submission template bound to the current evidence snapshot. Existing signature utility can sign the reconciled submission; two distinct trusted keys must approve the same data. Evidence rows must be source-linked and every indexed primary/competitor report resolved. The verifier checks Google Drive metadata and actual PDF bytes against the signed file IDs and SHA-256 hashes, and requires each included report in the authorized folder. It does not retrieve or upload full texts. It cannot independently validate the scientific truth of an attestation or run a full meta-analysis.

Operator configuration: `SCIMED_TRUSTED_CORPUS_ADJUDICATION_DIR`, `SCIMED_TRUSTED_REVIEWER_KEYS_FILE`, `SCIMED_DRIVE_ACCESS_TOKEN`, `SCIMED_DRIVE_INCLUDED_FOLDER_ID`. Credentials and private signed packets must never be committed. This read-only adapter expects an authorized, current Drive OAuth access token. Missing configuration or any failed check leaves the candidate provisional. Production flag remains off. Live PubMed canary and synthetic positive/negative controls are distinct from scientific validation on actual full texts; production activation requires the latter and an authorized real Drive test.


## Hybrid discovery and trial radar (experimental)

The TAVI corpus case exposed a protocol/results retrieval gap. The independent New Evidence Radar checks recent PubMed publication and Entrez entry dates, then follows exact registered NCT identities from protocol reports via PubMed secondary source IDs, title/abstract search and ClinicalTrials.gov RESULT references. Registry identifiers are preserved before abstract truncation. Radar-only report leads are unioned by exact PMID into the discovery map; no duplicate report or protocol is counted as a confirmed trial. The radar is a bounded, same-job checkpointed supplement, not a comprehensive journal/conference/registry surveillance system. Older checkpoints created before registry-ID preservation may lack identifiers, and radar-only leads are not yet carried cumulatively across jobs. Future work: persist registry surveillance state and recent records across jobs, add international registries, journal online-first and conference results, independent date watermarks, early competition preflight and candidate reactivation after a new independent study. Keep all V9.2 gates.

Regression uses ACASA-TAVI protocol PMID 37634655 and known NOTION-4 report PMID 42669071 as inputs. PMID 42669043 is only the held-out evaluation label. The live workflow checks whether the missing ACASA result is recovered through a protocol-ID or registry-result source; no successful test confers scientific eligibility or novelty.


## Cumulative radar memory

The owner-scoped checkpoint `new-evidence-memory:v1` keeps separate state per disease. It persists radar-only PMIDs and provenance, protocol check timestamps, failed EFetch IDs and pending date windows for publication and indexing dates. A date window that returns a bounded subset is subdivided instead of being treated as covered; exhausted retries remain unresolved. New date windows overlap the previous scheduled end by seven days. Protocol checks use a seven-day successful-check cooldown and one day after failure, with oldest unchecked registrations first. Failed PMIDs rotate behind unattempted IDs. The per-disease radar record cap is 2,500 and any storage cap prevents claims of coverage. Historical reuse is limited to the same owner, specialty and design scope and the existing bounded recent-job history. New radar leads enter the candidate prompt directly even if they have not formed a seven-report cluster. None of these changes grants novelty or eligibility. The current worker still requires an authorized queue run; it is not an always-on journal/conference monitor.


The independent round-robin watch scans a second Cardiology disease per job while the main disease corpus is still accumulating. TAVI/TAVR is an explicit eighth anchor (appended to preserve checkpoint indices). The secondary disease reports remain separately labeled rather than merged into the active disease corpus. The worker retains a compact primary-PMID/registry baseline after each strict candidate audit. New radar reports matching a prior unresolved question may create an internal `RECHECK_REQUIRED_NOT_NEW_TOPIC` queue entry; this is not an automated full rerun or evidence of independence, and never bypasses topic deduplication. Existing focused PubMed competitor preflight and final registry checks remain mandatory; comprehensive early competition audit and broader journal/conference surveillance are still pending.


## Advanced Competition Audit (early triage)

The experimental worker runs existing cheap PubMed primary/review preflight first and then multi-source competition preflight on five diverse high-priority PICOs. It uses existing PubMed, Europe PMC, PROSPERO and OSF adapters and the existing registry query builder, exact DOI/PMID grouping, bibliographic classification and source-linked cutoff extractor. Published reviews and registrations/protocol publications remain distinct. A small bounded title-overlap scheduling penalty avoids stacking the earlier review penalty; no automatic exclusion or novelty bonus. Unclassified hits, source failures and partial results remain visible. The output only identifies possible overlap, actual search-cutoff recovery, post-cutoff family comparison and methods-audit routes. The existing deep competition assessment and final scientific qualification still must run. Preflight does not supply authoritative source coverage, verified novelty, verified study independence, or qualified update/corrective verdicts. The early queries are not exhaustive, and the strict corpus verifier still lacks a qualified update/corrective route. The live negative control uses cardiac amyloidosis/apical sparing; reference PMIDs are evaluation labels only. Methodology: https://doi.org/10.1136/bmj.i3507 and https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-iv .


## Strict update/corrective subgate

A bounded independently approved route is supported for parallel individual RCT pairwise common-effect synthesis only. It requires material published-review scope adjudication, an outcome-level inclusion crosswalk, a source-linked real search cutoff, reproducibility of the reported baseline effect and SE to 0.001, additional independent extractable post-cutoff studies (update) or a verified original extraction discrepancy on the same study set (correction), and a predeclared clinically important effect change supported by evidence. Active overlapping registrations, unknown dates, missing baseline data, unsupported models/designs and insufficient change remain blockers. All seven-study/extractable-family, balanced MCDA, signed-review, live Drive PDF and 15 strict gates remain in force. This is a deliberately conservative computational subgate, not a validated general meta-analysis method. DTA, NMA, prognosis and random-effects update/correction routes still require separate validation.


## User policy amendment: optional PDF archive (2026-12-01)

Supersedes earlier mandatory physical PDF archive/Drive verification requirements in this experimental branch. Retrieval, download, checksum, folder and byte-level verification are optional, nonblocking delivery tasks. Missing credentials or an absent/failed optional archive cannot prevent scientific qualification. The handoff includes included-report identifiers, links and explicit USER_VERIFICATION_PENDING status for user review. Do not claim files were verified if they were not. Scientific full-text eligibility, independent study families, extractable outcomes, source-linked evidence, trusted independent adjudication, all 15 gates and balanced MCDA remain mandatory and unchanged. No artificial approval or assumption of unavailable full-text evidence is permitted.


## Cardiology-wide competition-first experiment

User-directed strategy: prefer broad evidence/competition mapping over exhausting single diseases. `SCIMED_COMPETITION_FIRST=1` opts into a bounded 14-area review-first sample, followed by separate RCT, prognosis and DTA primary report samples; NMA uses RCT comparison leads. Exact PMID EFetch, sampled lexical concept matches and actual abstract cutoff cues anchor generation across areas. This is not a comprehensive map, counts do not establish independent families, and absence of matching review titles never implies novelty. The final advanced competition audit, private history checks and strict design-specific gates are unchanged. Existing corpus/radar modes remain available; no production flag change. The live regression publishes only aggregate metrics, never new private topic drafts.
