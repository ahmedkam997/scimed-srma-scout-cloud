"""Paired fixed-budget and full identifier comparisons on exposed development references.
Reference labels never enter source queries. No precision/sensitivity claim over unknown eligible reports.
"""
import argparse,json,time
from datetime import date
from pathlib import Path
from scimed_scout.discovery.rct_filters import supplemental_query,HSSS_REFERENCE
from scimed_scout.discovery.pubmed_id_inventory import initial,step
from scimed_scout.sources.pubmed import PubMedSource
from .historical_replay import DRUG,BROAD,RCT,REFERENCE
from .aspirin_replay import CASE

def cases():
    data=json.loads(CASE.read_text())
    return [
      ("statins",f"{DRUG} AND {BROAD}",RCT,date(1800,1,1),date.fromisoformat(REFERENCE["cutoff"].replace("/","-")),set(REFERENCE["linked_reports"])-set(REFERENCE["excluded_from_rct_oriented_report_metric"])),
      ("aspirin",'(aspirin[tiab] OR aspirin[MeSH Terms]) AND ("primary prevention"[tiab] OR "Primary Prevention"[MeSH Terms])',RCT,date.fromisoformat(data["replay"]["start"]),date.fromisoformat(data["replay"]["end"]),{r["pmid"] for r in data["known_reference_reports"]})
    ]

def run(client,examples=None):
    output=[]
    for cid,clinical,old,start,end,refs in (cases() if examples is None else examples):
        result={"case":cid,"reference_reports":len(refs),"variants":{}}
        all_ids=set();complete=True
        for name,query in (("legacy",f"({clinical}) AND {old}"),("cochrane_hsss",supplemental_query(clinical))):
            t=time.monotonic()
            bounded=client.search(f'({query}) AND ("{start:%Y/%m/%d}"[dp] : "{end:%Y/%m/%d}"[dp])',limit=60)
            bounded_ids={str(r.record_id) for r in bounded.records}
            state=initial(query,start=start,end=end);calls=0
            for _ in range(24):
                if not state["pending"]:break
                r=step(state,client);calls+=1
                if r["status"]=="STORAGE_LIMIT":break
            ids=set(state["ids"]);done=state["query_enumeration_complete"]
            all_ids|=ids;complete &= done
            result["variants"][name]={"query":query,"bounded_reports":len(bounded_ids),"bounded_status":bounded.status.value,
              "bounded_matched_reference_reports":len(bounded_ids&refs) if bounded.status.value in ("SEARCHED_POSITIVE","SEARCHED_NEGATIVE") else None,
              "identifiers":len(ids),"matched_reference_reports":len(ids&refs) if done else None,
              "relative_reference_report_recall":len(ids&refs)/len(refs) if refs and done else None,
              "enumeration_complete":done,"inventory_calls":calls,"elapsed_seconds":round(time.monotonic()-t,3)}
        result["union"]={"identifiers":len(all_ids),"matched_reference_reports":len(all_ids&refs) if complete else None,"enumeration_complete":complete}
        output.append(result)
    return {"scope":"EXPOSED_DEVELOPMENT_ONLY","filter_source":HSSS_REFERENCE,"cases":output,"qualification_granted":False,"independent_validation_passed":False}
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    report=run(PubMedSource(sort="relevance"));a.output.write_text(json.dumps(report,indent=2)+"\n")
    print("RCT_FILTER_COMPARISON",json.dumps(report))
    if not all(c["union"]["enumeration_complete"] for c in report["cases"]):raise SystemExit(1)
if __name__=="__main__":main()
