"""Actual PubMed memory replay, not scientific qualification or a production run."""
from datetime import date
import json
from pathlib import Path
from scimed_scout.discovery.new_evidence_radar import TAVI, compact
from scimed_scout.discovery.radar_memory import fresh, run
from scimed_scout.sources.pubmed import PubMedSource
from scimed_scout.sources.pubmed_abstracts import _fetch, parse_efetch

def main():
    client=PubMedSource()
    seed=["37634655","42669071"]
    found,diagnostics=parse_efetch(_fetch(client,seed),seed)
    if set(found)!=set(seed) or any(diagnostics.values()):
        raise RuntimeError("seed identity unresolved")
    corpus=[compact(p,r) for p,r in found.items()]
    today=date.today()
    memory,first,a1=run(fresh(),"TAVI",TAVI,corpus,today=today)
    # A genuine checkpoint serialization boundary, not just the same object.
    restored=json.loads(json.dumps(memory))
    memory,second,a2=run(restored,"TAVI",TAVI,corpus,today=today)
    target="42669043"  # holdout evaluation label; never an input seed
    one=restored["diseases"]["TAVI"]
    two=memory["diseases"]["TAVI"]
    passed=(target in a1["new_pmids"] and target in two["records"] and
            target not in a2["new_pmids"] and set(one["records"])<=set(two["records"])
            and two["records"][target]["first_seen"]==one["records"][target]["first_seen"]
            and a1["qualification_granted"] is False and a2["qualification_granted"] is False)
    out={"passed":passed,"acasa_first":target in a1["new_pmids"],
         "acasa_retained":target in two["records"],"acasa_repeated_as_new":target in a2["new_pmids"],
         "first":a1,"second":a2,"first_protocol_checks":first["registry_audit"],
         "second_protocol_checks":second["registry_audit"],"qualification_granted":False}
    Path("radar-memory-live.json").write_text(json.dumps(out,indent=2)+"\n")
    print("RADAR_MEMORY_LIVE "+json.dumps(out),flush=True)
    return 0 if passed else 1

if __name__=="__main__":
    raise SystemExit(main())
