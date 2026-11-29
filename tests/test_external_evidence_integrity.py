"""Regression for cross-source ID collision and supplementary review omission."""
from scimed_scout.storage import SQLiteLedger,ProjectRecord,CandidateRecord
from scimed_scout.sources.base import SearchRecord
from scimed_scout.discovery.orchestrator import ReviewDiscoveryOrchestrator
from scimed_scout.discovery.scientific_verification_v2 import snapshot

def test_same_identifier_different_sources_cannot_inherit_payload(tmp_path):
    with SQLiteLedger(tmp_path/"ledger.sqlite") as l:
        l.upsert_project(ProjectRecord("p","Cardiology","EFFECTIVENESS"))
        c=CandidateRecord("c","p","test","Cardiology")
        l.upsert_candidate(c)
        engine=ReviewDiscoveryOrchestrator(l,[])
        engine._store_record("c","PRIMARY_STUDY",SearchRecord("Europe PMC","123","A",doi="10.1234/one",url="https://example.org/a",metadata={"abstract":"A ONLY","unique":"foreign"}),"q","p")
        engine._store_record("c","PRIMARY_STUDY",SearchRecord("PubMed","123","B",metadata={"abstractText":"B ONLY"}),"q","p")
        by={r["source"]:r for r in l.list_external_evidence("c","PRIMARY_STUDY")}
        assert by["PubMed"]["payload"]["doi"]=="" and by["PubMed"]["payload"]["url"]==""
        assert "abstract" not in by["PubMed"]["payload"]["metadata"]
        assert "unique" not in by["PubMed"]["payload"]["metadata"]
        engine._store_record("c","PRIMARY_STUDY",SearchRecord("Europe PMC","123","A revised",metadata={"enriched":True}),"q2","p")
        by={r["source"]:r for r in l.list_external_evidence("c","PRIMARY_STUDY")}
        assert by["Europe PMC"]["payload"]["doi"]=="10.1234/one"
        assert by["Europe PMC"]["payload"]["metadata"]["enriched"]
        assert by["PubMed"]["title"]=="B"

def test_legacy_supplementary_ambiguous_hit_requires_competitor_disposition(tmp_path):
    with SQLiteLedger(tmp_path/"ledger.sqlite") as l:
        l.upsert_project(ProjectRecord("p","Cardiology","EFFECTIVENESS"))
        c=CandidateRecord("c","p","test","Cardiology");l.upsert_candidate(c)
        l.upsert_external_evidence("c","OTHER","1",source="PubMed",title="Systematic review protocol",payload={"originally_requested_evidence_type":"SUPPLEMENTARY_DISCOVERY","url":"https://pubmed.ncbi.nlm.nih.gov/1/"})
        pkt=snapshot(l,c)
        assert pkt["competitor_count"]==1
        assert pkt["competitor_index"][0]["kind"]=="UNCLASSIFIED"
        assert not pkt["qualification_granted"]
