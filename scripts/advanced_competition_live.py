"""Live published-review and registry preflight, no scientific clearance."""
import json
from pathlib import Path
from scimed_scout.discovery.advanced_competition import audit_candidate
from scimed_scout.sources import PubMedSource,EuropePMCSource,ProsperoCliSource,OSFRegistrationsSource
from scimed_scout.storage import CandidateRecord

def main():
    candidate=CandidateRecord(candidate_id="live-negative-control",project_id="live-preflight",
        title="Diagnostic accuracy of apical sparing for cardiac amyloidosis",
        specialty="Cardiology",question_type="DIAGNOSTIC_ACCURACY",population="cardiac amyloidosis",
        intervention_exposure_index_test="apical sparing",comparator_reference="biopsy",
        outcomes=["sensitivity","specificity"],eligible_designs=["DTA"])
    result=audit_candidate(candidate,[PubMedSource(),EuropePMCSource(),ProsperoCliSource(max_pages=1),
        OSFRegistrationsSource(max_pages=1)],limit=20,fulltext_budget=0)
    expected={"39496393","41827103","42033274"}
    hits=[]
    for r in result["published_review_leads"]:
        ids={v["record_id"] for v in r["variants"]}
        if expected&ids:
            hits.append({"ids":sorted(ids),"title":r["record"]["title"],"cutoff":r["search_cutoff"],
                "risk":r["overlap_signal"]["risk"]})
    ok=(bool(hits) and result["high_title_review_signals"]>0 and
        not result["qualification_granted"] and not result["scientific_novelty_confirmed"])
    Path("advanced-competition-live.json").write_text(json.dumps(result,indent=2)+"\n")
    print("COMPETITION_LIVE "+json.dumps({"passed":ok,"hits":hits,"attempts":result["attempts"],
        "review_identity_groups":result["review_identity_groups"],"duplicate_variants":result["duplicate_review_variants"],
        "registration_leads":len(result["registration_or_protocol_leads"]),"routes":result["routes"],
        "scientific_coverage_complete":result["scientific_coverage_complete"]}),flush=True)
    return 0 if ok else 1

if __name__=="__main__":
    raise SystemExit(main())
