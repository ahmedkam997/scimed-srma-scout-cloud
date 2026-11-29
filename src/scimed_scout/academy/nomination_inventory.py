"""Audit exact PubMed identities in the existing nomination queue."""
import argparse,json,re
from pathlib import Path
from urllib.parse import urlsplit
from scimed_scout.sources.pubmed import PubMedSource
from scimed_scout.sources.pubmed_abstracts import _fetch,parse_efetch
from .benchmark import NOMINATIONS_PATH,nomination_exposures

def inventory(data,fetch=None):
    nomination_exposures(data)
    ids={}
    for row in data["cases"]:
        cid=row["nomination_id"]
        if cid in ids or row.get("adjudication_status")!="PENDING" or row.get("verified_opportunity_label") is not None or row.get("split") is not None:
            raise ValueError("expected unique unadjudicated development nominations")
        refs=set()
        for url in row["source_urls"]:
            parsed=urlsplit(url)
            if parsed.hostname=="pubmed.ncbi.nlm.nih.gov" and re.fullmatch(r"/[1-9][0-9]*/?",parsed.path):
                refs.add(parsed.path.strip("/"))
        ids[cid]=refs
    requested=sorted(set().union(*ids.values()),key=int) if ids else []
    if len(requested)>180:raise ValueError("bounded acquisition limit")
    records={};errors=[]
    for start in range(0,len(requested),25):
        if fetch is None:break
        batch=requested[start:start+25]
        try:
            found,diag=parse_efetch(fetch(batch),batch);records.update(found)
            if any(diag.values()):errors.append({"batch":start//25,**diag})
        except Exception as exc:errors.append({"batch":start//25,"error_type":type(exc).__name__})
    complete=fetch is not None and len(records)==len(requested) and not errors
    return {"status":"EXACT_IDENTITIES_RETRIEVED" if complete else "PARTIAL_OR_NOT_SEARCHED",
       "nominations":len(ids),"unique_requested_pmids":len(requested),"exact_pmids_retrieved":len(records),
       "abstracts_retrieved":sum(bool(m["abstractText"]) for m in records.values()),
       "registration_id_records":sum(bool(m["trial_registration_ids"]) for m in records.values()),
       "nomination_rows":[{"nomination_id":cid,"requested_pmids":len(refs),
           "retrieved":len(refs&records.keys()),"missing_pmids":sorted(refs-records.keys(),key=int),
           "adjudication_status":"PENDING","qualified":False} for cid,refs in ids.items()],
       "errors":errors,"independently_admitted_cases":0,"qualification_granted":False}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--output",type=Path,required=True);p.add_argument("--live",action="store_true");a=p.parse_args()
    client=PubMedSource()
    r=inventory(json.loads(NOMINATIONS_PATH.read_text()),(lambda ids:_fetch(client,ids)) if a.live else None)
    a.output.write_text(json.dumps(r,indent=2)+"\n")
    print("ACADEMY_NOMINATIONS",json.dumps({k:v for k,v in r.items() if k not in ("nomination_rows","errors")}))
    if a.live and r["status"]!="EXACT_IDENTITIES_RETRIEVED":raise SystemExit(1)
if __name__=="__main__":main()
