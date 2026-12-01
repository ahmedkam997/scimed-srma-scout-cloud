"""Live breadth and retrieval regression. No private research topic output."""
import json
from pathlib import Path
from collections import Counter
from scimed_scout.discovery.competition_first import scan,AREAS
def main():
    m=scan()
    a=m["areas"]
    out={"areas_scanned":len(a),"review_searches":sum(r["kind"]=="REVIEW" for r in m["attempts"]),
         "primary_searches":sum(r["kind"]!="REVIEW" for r in m["attempts"]),
         "review_before_primary":all(r["kind"]=="REVIEW" for r in m["attempts"][:len(AREAS)]),
         "source_statuses":dict(Counter(r["status"] for r in m["attempts"])),
         "unique_records":m["unique_records"],"unresolved_pmids":len(m["unresolved_pmids"]),
         "areas_with_cells":sum(bool(x["cells"]) for x in a),
         "areas_with_cutoff_cues":sum(bool(x["review_cutoff_cues"]) for x in a),
         "area_metrics":[{k:x[k] for k in ("area","review_sample_count","review_cutoff_cues","primary_sample_counts")}|
                         {"lexical_cells":len(x["cells"])} for x in a],
         "cell_designs":dict(Counter(c["design"] for x in a for c in x["cells"])),
         "cell_routes":dict(Counter(c["route_hint"] for x in a for c in x["cells"])),
         "scientific_coverage_complete":False,"qualification_granted":False}
    out["passed"]=out["areas_scanned"]==len(AREAS) and out["review_before_primary"] and out["areas_with_cells"]>=3 and out["qualification_granted"] is False
    Path("competition-first-aggregate.json").write_text(json.dumps(out,indent=2))
    print("COMPETITION_FIRST_LIVE "+json.dumps(out),flush=True)
    return 0 if out["passed"] else 1
if __name__=="__main__":
    raise SystemExit(main())
