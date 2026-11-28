# Cross-run scientific recovery and scheduled handoff

## Production discovery

New owner-authorized RCT jobs may automatically reserve one deep-verification slot
for a prior provisional topic from up to five completed jobs with the same owner,
specialty and question type, at most 30 days old. The worker never mutates the
earlier job and never copies a signed qualification into a new project. A maximum
of two cross-job recoveries per topic is an operational resource limit, not a
scientific exclusion. Existing same-job resume remains available when machine
work is pending. Legacy evidence identity checkpoints require fresh retrieval.
Current PICO and source ownership must match the historical audit exactly.

The live read-only control uses existing worker credentials to confirm the
actual historical transport and foreign-owner denial. It never prints owner
hashes, titles, job IDs or source records, and does not write the database.
The synthetic integration test verifies actual SQLite restore and worker control
flow. Neither establishes clinical validity.

## Scheduled researcher

The public scheduler stays advisory and retains its pinned worker version and
existing scientific fail-closed assertions. Its evidence artifact now includes
handoff.json containing the report and evidence hashes, scheduler run ID, pinned
worker commit and snapshot binding. This does not authenticate an independently
altered manifest; retrieve the files from the original verified GitHub run.

Private local operator workflow, from the repository root after installing the package:

    python -m scripts.scimed_private_review import-packet report.json source-evidence.json handoff.json private.sqlite --output imported.json
    python -m scripts.scimed_private_review recover private.sqlite CANDIDATE_ID --seconds 300 --output refreshed.json
    python -m scripts.scimed_private_review adjudicate private.sqlite CANDIDATE_ID --output decision.json

If the imported evidence inventory is truncated or has legacy collision risk,
start a fresh independent local ledger instead of clearing that flag.
Adjudication requires a real reconciled submission from two independently
acting reviewers, bound to the current evidence snapshot, and operator-provisioned
distinct keys via SCIMED_TRUSTED_ADJUDICATION_DIR and SCIMED_TRUSTED_REVIEWER_KEYS_FILE.
Do not commit keys, submissions or private ledgers. The scheduler cannot sign for
reviewers. The private verifier does not change the public scheduler or remote
production labels. Use the existing trusted directory adapter on the verified
ledger; a missing configuration yields a blocker, not a GO.

## Scientific gates

The minimum seven independent randomized trial populations, seven with
extractable outcomes, all 15 scientific gates, competitor and registration
assessment, and source completeness remain mandatory. Exact source-indexed PMC
locators are accepted for reviewer evidence. The canonical V2 exclusion field
is excluded_reports. Stale signed snapshots cannot be exported as current GO.
Update/correction audits report descriptive variance reduction and inverse
variance ratios in addition to the pre-existing effect-change gate. They do not
replace that gate or independently establish clinical importance. Multiple
publications or new follow-up of one trial do not create additional independent
RCT populations. Updated review opportunities still require source-backed
baseline reconstruction and the existing strict qualification rules.

Scientific references: Cochrane Handbook chapters 4 and 5;
Garner et al., BMJ 2016;354:i3507 (doi:10.1136/bmj.i3507).
A real qualified topic and independently adjudicated held-out validation are
not established by passing these software controls.
