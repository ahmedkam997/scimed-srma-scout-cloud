"""Live production-path supplemental review retrieval on exposed examples.
Reports marginal known-reference matches and retains every baseline hit.
"""
import argparse,json
from pathlib import Path
from scimed_scout.storage import CandidateRecord
from scimed_scout.sources.pubmed import PubMedSource
from scimed_scout.discovery.adaptive_retrieval import collect
from scimed_scout.discovery.competitor_records import identifiers
from scimed_scout.discovery.adaptive_retrieval import row
from .competitor_replay import CASE
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    out=[]
    for c in json.loads(CASE.read_text())["cases"]:
        candidate=CandidateRecord(c["id"],"development",c["id"],"Cardiology",population=c["population"],intervention_exposure_index_test=c["intervention"],comparator_reference=c["comparator"])
        audit,records=collect(candidate,"REVIEW",(),[],PubMedSource(sort="relevance"),review_alias_supplement=True)
        refs=set(c["references"]);baseline=set();all_ids=set()
        for r in records:
            ids=identifiers(row(r))["pmid"];all_ids.update(ids)
            if (r.metadata.get("adaptive_pubmed") or {}).get("query")==audit.get("query"):baseline.update(ids)
        out.append({"case":c["id"],"reference_reports":len(refs),"baseline_matches":len(baseline&refs),
            "union_matches":len(all_ids&refs),"baseline_records":len(baseline),"union_records":len(all_ids),
            "attempts":audit["attempts"],"source_calls":audit["source_calls"],"status":audit["status"]})
    report={"scope":"EXPOSED_DEVELOPMENT_ONLY_PRODUCTION_PATH","cases":out,"qualification_granted":False}
    a.output.write_text(json.dumps(report,indent=2)+"\n");print("REVIEW_ALIAS_LIVE",json.dumps(report))
if __name__=="__main__":main()
