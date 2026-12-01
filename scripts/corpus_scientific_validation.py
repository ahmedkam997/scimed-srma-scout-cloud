"""Live scientific discovery benchmark; no production queue, no synthetic qualification."""
import json
from pathlib import Path
from time import monotonic
from scimed_scout.discovery.disease_corpus_resume import fresh, advance, report
from scimed_scout.discovery.evidence_first import collect_evidence_map
from scimed_scout.sources.pubmed import PubMedSource

def main():
    start = monotonic()
    state = fresh()
    path = Path("corpus-validation-state.json")
    # Complete the frozen query when feasible; retain each successful batch.
    for _ in range(16):
        state = advance(state, max_records=600, save=lambda s: path.write_text(json.dumps(s)))
        print(json.dumps({"retrieved":len(state["records"]),"inventory":len(state["inventory"]["ids"]),
                          "terminal":state["terminal"]}),flush=True)
        if state["terminal"] or monotonic()-start > 720:
            break
    r = report(state)
    Path("corpus-validation-report.json").write_text(json.dumps(r,indent=2))
    print("CORPUS_SUMMARY "+json.dumps({"audit":r["source_audit"],"counts":r["design_report_lead_counts"],
        "concept_inventory_counts":r["concept_inventory_counts"],"elapsed_seconds":round(monotonic()-start)}),flush=True)
    # Use actual article titles and IDs as lead evidence, never as study counts.
    for design, clusters in r["design_clusters"].items():
        print("CLUSTERS "+json.dumps({"design":design,"clusters":[{"concept":c["concept"],"n":c["report_lead_count"],
             "titles":[{"pmid":x["pmid"],"title":x["title"]} for x in c["examples"][:2]]} for c in clusters[:16]]}),flush=True)
    before=monotonic()
    baseline=collect_evidence_map("Cardiology","ALL",rotation_index=0)
    Path("corpus-validation-baseline.json").write_text(json.dumps(baseline,indent=2))
    print("BASELINE "+json.dumps({"status":baseline.get("status"),"retrieved":baseline.get("retrieved_records"),
        "clusters":len(baseline.get("clusters",[])),"elapsed_seconds":round(monotonic()-before),
        "comparability":"Different search scopes and budgets; no superiority inference"}),flush=True)
    return 0 if len(state["records"]) else 1

if __name__=="__main__":
    raise SystemExit(main())
