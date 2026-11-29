"""Public development-only competitor retrieval controls with real published anchors.
Searches never receive reference IDs. No negative novelty assertion from any sample.
"""
import argparse,json,time
from pathlib import Path
from scimed_scout.sources.pubmed import PubMedSource
from scimed_scout.sources.europe_pmc import EuropePMCSource
from scimed_scout.discovery.competitor_records import identifiers
from scimed_scout.discovery.adaptive_retrieval import row
CASE=Path(__file__).resolve().parents[3]/"benchmarks/academy/competitor-2026-development.json"
def query(c,source,expanded):
    def term(t):return f'"{t}"[tiab]' if source=="PubMed" else f'TITLE_ABS:"{t}"'
    def group(xs):return "("+" OR ".join(term(t) for t in xs)+")"
    pop=c["pop_terms"] if expanded else [c["population"]]
    inter=c["terms"] if expanded else [c["intervention"]]
    review='(systematic[sb] OR meta-analysis[pt] OR "systematic review"[tiab] OR "meta-analysis"[tiab] OR protocol[tiab])' if source=="PubMed" else '(PUB_TYPE:"systematic review" OR PUB_TYPE:"meta-analysis" OR TITLE_ABS:"systematic review" OR TITLE_ABS:"meta-analysis" OR TITLE_ABS:protocol)'
    return group(pop)+" AND "+group(inter)+" AND "+review
def run(clients,cases):
    output=[]
    for c in cases:
        refs=set(c["references"]);variants={}
        for expanded in (False,True):
            name="expanded" if expanded else "literal"
            seen=set();hits=set();steps=[]
            for client in clients:
                q=query(c,client.name,expanded)
                t=time.monotonic();r=client.search(q,limit=40)
                for record in r.records:
                    ids=identifiers(row(record))["pmid"];seen.update(ids)
                    if ids&refs:hits.update(ids&refs)
                steps.append({"source":client.name,"status":r.status.value,"records":len(r.records),"total":r.total_count,"elapsed_seconds":round(time.monotonic()-t,3)})
            usable=all(s["status"] in ("SEARCHED_POSITIVE","SEARCHED_NEGATIVE") for s in steps)
            variants[name]={"unique_pmids":len(seen),"matched_positive_references":sorted(hits),
                "known_reference_recall":len(hits)/len(refs) if refs and usable else None,"steps":steps}
        output.append({"case":c["id"],"reference_reports":len(refs),"variants":variants})
    return {"scope":"EXPOSED_DEVELOPMENT_ONLY","cases":output,"qualification_granted":False,"confirmed_absence_of_competitors":False}
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    cases=json.loads(CASE.read_text())["cases"];r=run([PubMedSource(sort="relevance"),EuropePMCSource()],cases)
    a.output.write_text(json.dumps(r,indent=2)+"\n");print("COMPETITOR_REPLAY",json.dumps(r))
if __name__=="__main__":main()
