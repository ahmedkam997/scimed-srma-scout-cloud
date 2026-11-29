"""Development-only diagnosis of top-K versus full PubMed ID inventory.
No reference identifiers enter the query; no automatic screening/GO.
"""
import argparse,json
from datetime import date
from pathlib import Path
from scimed_scout.discovery.pubmed_id_inventory import initial,step
from scimed_scout.sources.pubmed import PubMedSource
from .historical_replay import DRUG,NARROW,BROAD,RCT,REFERENCE
def run(client):
    end=date.fromisoformat(REFERENCE["cutoff"].replace("/","-"))
    results={}
    for name,pop in (("narrow",NARROW),("broad",BROAD)):
        query=f"{DRUG} AND {pop} AND {RCT}"
        state=initial(query,end=end);attempts=[]
        for _ in range(24):
            if not state["pending"]:break
            result=step(state,client)
            attempts.append(result)
            if result["status"]=="STORAGE_LIMIT":break
        results[name]={"complete":state["query_enumeration_complete"],"ids":set(state["ids"]),"requests":len(attempts),
                       "pending":len(state["pending"]),"unresolved":len(state["unresolved"])}
    # Only evaluate known development labels after retrieval.
    target=set(REFERENCE["linked_reports"])-set(REFERENCE["excluded_from_rct_oriented_report_metric"])
    both=results["narrow"]["ids"]|results["broad"]["ids"]
    complete=all(x["complete"] for x in results.values())
    def summarize(ids,ok):
        return {"unique_identifiers":len(ids),"reference_reports":len(target),"matched":len(ids&target),
                "relative_reference_report_recall":len(ids&target)/len(target) if ok and target else None,
                "missing_reference_pmids":sorted(target-ids) if ok else None,"enumeration_complete":ok}
    return {"routes":{k:{**{j:v for j,v in x.items() if j!="ids"},**summarize(x["ids"],x["complete"])} for k,x in results.items()},
        "union":summarize(both,complete),"scope":"EXPOSED_DEVELOPMENT_ID_ENUMERATION_NOT_SCREENING",
        "qualification_granted":False,"scientific_accuracy_validated":False}
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    r=run(PubMedSource());a.output.write_text(json.dumps(r,indent=2)+"\n")
    print("ACADEMY_ID_REPLAY",json.dumps(r))
    if not r["union"]["enumeration_complete"]:raise SystemExit(1)
if __name__=="__main__":main()
