"""Replay a second exposed clinical question; compare bounded ranking and ID enumeration."""
import argparse,json
from datetime import date
from pathlib import Path
from scimed_scout.sources.pubmed import PubMedSource
from scimed_scout.discovery.pubmed_id_inventory import initial,step
CASE=Path(__file__).resolve().parents[3]/"benchmarks/academy/aspirin-2018-development.json"
QUERIES={
    "narrow":'(aspirin[tiab] OR aspirin[MeSH Terms]) AND ("primary prevention"[tiab] OR "Primary Prevention"[MeSH Terms]) AND (randomized controlled trial[pt] OR random*[tiab] OR placebo[tiab])',
    "broad":'(aspirin[tiab] OR aspirin[MeSH Terms]) AND (cardiovascular[tiab] OR coronary[tiab] OR myocardial[tiab] OR stroke[tiab] OR diabetes[tiab]) AND (randomized controlled trial[pt] OR random*[tiab] OR placebo[tiab])'}
def run(client,case):
    target={r["pmid"] for r in case["known_reference_reports"]}
    start=date.fromisoformat(case["replay"]["start"]);end=date.fromisoformat(case["replay"]["end"])
    if case["exposure"]!="PUBLIC_DEVELOPMENT_ONLY" or case["qualification_granted"] is not False:raise ValueError("development case required")
    results={}
    for key,q in QUERIES.items():
        query=f'({q}) AND ("{start:%Y/%m/%d}"[dp] : "{end:%Y/%m/%d}"[dp])'
        bounded=client.search(query,limit=60)
        bounded_ids={str(r.record_id) for r in bounded.records}
        sample_ok=bounded.status.value in ("SEARCHED_POSITIVE","SEARCHED_NEGATIVE")
        state=initial(q,start=start,end=end);attempts=0
        for _ in range(24):
            if not state["pending"]:break
            report=step(state,client);attempts+=1
            if report["status"]=="STORAGE_LIMIT":break
        ids=set(state["ids"]);complete=state["query_enumeration_complete"]
        results[key]={"bounded_report_count":len(bounded_ids),"bounded_status":bounded.status.value,
          "bounded_relative_report_recall":len(bounded_ids&target)/len(target) if target and sample_ok else None,
          "enumerated_ids":len(ids),"enumeration_complete":complete,"enumeration_requests":attempts,
          "relative_report_recall":len(ids&target)/len(target) if target and complete else None,
          "matched_reference_reports":len(ids&target),"missing_reference_pmids":sorted(target-ids) if complete else None}
    return {"case_id":case["case_id"],"reference_reports":len(target),"routes":results,
       "scope":"PUBLIC_EXPOSED_DEVELOPMENT_ONLY","qualification_granted":False,"independent_validation_passed":False}
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    r=run(PubMedSource(sort="relevance"),json.loads(CASE.read_text()));a.output.write_text(json.dumps(r,indent=2)+"\n")
    print("ASPIRIN_REPLAY",json.dumps(r))
    if not all(v["enumeration_complete"] for v in r["routes"].values()):raise SystemExit(1)
if __name__=="__main__":main()
