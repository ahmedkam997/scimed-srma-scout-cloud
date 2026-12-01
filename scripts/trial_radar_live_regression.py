"""Regression: primary results missing from an incomplete TAVI corpus."""
import json
from pathlib import Path
from datetime import date
from scimed_scout.discovery.new_evidence_radar import TAVI, compact, scan
from scimed_scout.sources.pubmed import PubMedSource
from scimed_scout.sources.pubmed_abstracts import _fetch, parse_efetch

def main():
    client=PubMedSource()
    # Only the observed protocol and already-present result seed the scenario.
    # The missing ACASA primary PMID is used solely as the evaluation label.
    seed_ids=["37634655","42669071"]
    found,diagnostics=parse_efetch(_fetch(client,seed_ids),seed_ids)
    if set(found)!=set(seed_ids) or any(diagnostics.values()):
        raise RuntimeError("seed identity incomplete")
    corpus=[compact(p,row) for p,row in found.items()]
    result=scan(TAVI,corpus,client=client,days=180,recent_limit=30,protocol_limit=8)
    rows={r["pmid"]:r for r in result["records"]}
    recovered=rows.get("42669043",{})
    known=rows.get("42669071",{})
    passed=(bool(recovered) and not recovered.get("already_in_corpus") and
            any(s.startswith(("PROTOCOL_NCT:","REGISTRY_RESULT:")) for s in recovered["radar_sources"]) and
            (not known or known["already_in_corpus"]) and result["qualification_granted"] is False)
    output={"passed":passed,"acasa":recovered,"notion":known,"searches":result["searches"],
            "registry_audit":result["registry_audit"],"new_report_leads":result["new_report_leads"],
            "unresolved_pmids":result["unresolved_pmids"],"qualification_granted":False}
    Path("trial-radar-regression.json").write_text(json.dumps(output,indent=2))
    print("RADAR_REGRESSION "+json.dumps(output),flush=True)
    return 0 if passed else 1

if __name__=="__main__":
    raise SystemExit(main())
