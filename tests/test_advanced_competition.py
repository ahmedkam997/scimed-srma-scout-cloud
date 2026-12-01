from scimed_scout.discovery.advanced_competition import audit_candidate
from scimed_scout.storage import CandidateRecord
from scimed_scout.sources.base import SearchRecord,SearchResult
from scimed_scout.domain import SourceStatus

def candidate():
    return CandidateRecord(candidate_id="c",project_id="p",title="Apical sparing for cardiac amyloidosis",
        specialty="Cardiology",question_type="DIAGNOSTIC_ACCURACY",population="cardiac amyloidosis",
        intervention_exposure_index_test="apical sparing",comparator_reference="biopsy",
        outcomes=["sensitivity","specificity"],eligible_designs=["DTA"])

class Source:
    def __init__(self,name,rows=(),status=SourceStatus.SEARCHED_POSITIVE,total=None):
        self.name=name;self.rows=list(rows);self.status=status;self.total=total
    def search(self,query,*,limit=20):
        return SearchResult(self.name,query,self.status,self.rows,len(self.rows) if self.total is None else self.total)

def test_identity_cutoff_protocol_and_unresolved_source():
    title="Apical sparing in cardiac amyloidosis: systematic review and meta-analysis"
    review=SearchRecord("PubMed","123",title,"https://pubmed.ncbi.nlm.nih.gov/123/",2026,"10.1234/test",
        {"abstractText":"We searched PubMed through December 2025."})
    alias=SearchRecord("Europe PMC","123",title,"https://europepmc.org/article/MED/123",2026,"10.1234/test",{"pmid":"123","source":"MED"})
    protocol=SearchRecord("Europe PMC","124","Apical sparing in cardiac amyloidosis: systematic review protocol",
        "https://europepmc.org/article/MED/124",2026,metadata={"pmid":"124","source":"MED"})
    reg=SearchRecord("PROSPERO","CRD123","Apical sparing for cardiac amyloidosis",
        "https://www.crd.york.ac.uk/PROSPERO/view/CRD123")
    a=audit_candidate(candidate(),[Source("PubMed",[review],total=30),Source("Europe PMC",[alias,protocol]),
        Source("PROSPERO",[reg]),Source("OSF",status=SourceStatus.ACCESS_FAILED)])
    assert a["review_identity_groups"]==1 and a["duplicate_review_variants"]==1
    assert a["high_title_review_signals"]==1
    assert len(a["registration_or_protocol_leads"])==2
    assert a["published_review_leads"][0]["search_cutoff"]["end"]=="2025-12-31"
    assert a["source_sample_incomplete"] and not a["scientific_novelty_confirmed"]
    assert "COMPARE_POST_CUTOFF_STUDY_FAMILIES" in a["routes"]
    assert not a["qualification_granted"]

def test_year_is_not_cutoff_and_zero_not_originality():
    title="Apical sparing in cardiac amyloidosis: systematic review"
    r=SearchRecord("PubMed","1",title,"https://pubmed.ncbi.nlm.nih.gov/1/",2025)
    a=audit_candidate(candidate(),[Source("PubMed",[r])])
    assert a["published_review_leads"][0]["search_cutoff"] is None
    assert "RECOVER_ACTUAL_SEARCH_CUTOFF" in a["routes"]
    assert not a["update_qualified"]
    b=audit_candidate(candidate(),[Source(n,status=SourceStatus.SEARCHED_NEGATIVE) for n in ("PubMed","Europe PMC","PROSPERO","OSF")])
    assert b["routes"]==["ORIGINALITY_UNRESOLVED"] and b["priority_penalty"]==0
    assert not b["scientific_coverage_complete"]


def test_preflight_competitor_cannot_disappear_from_final_inventory(tmp_path):
    from scimed_scout.discovery.advanced_competition import retain_preflight_competitors
    from scimed_scout.discovery.scientific_verification_v2 import snapshot
    from scimed_scout.storage import SQLiteLedger,ProjectRecord
    c=candidate()
    title="Apical sparing in cardiac amyloidosis: systematic review and meta-analysis"
    pub=SearchRecord("PubMed","123",title,"https://pubmed.ncbi.nlm.nih.gov/123/",2026,"10.1234/test")
    alias=SearchRecord("Europe PMC","123",title,"https://europepmc.org/article/MED/123",2026,"10.1234/test",
                       {"source":"MED","pmid":"123"})
    protocol=SearchRecord("Europe PMC","124","Apical sparing in cardiac amyloidosis: systematic review protocol",
                          "https://europepmc.org/article/MED/124",2026)
    result=audit_candidate(c,[Source("PubMed",[pub]),Source("Europe PMC",[alias,protocol])])
    ledger=SQLiteLedger(tmp_path/"ledger.db")
    ledger.upsert_project(ProjectRecord(project_id=c.project_id,specialty="Cardiology"))
    ledger.upsert_candidate(c)
    assert retain_preflight_competitors(ledger,c,result)==3
    assert retain_preflight_competitors(ledger,c,result)==0
    assert ledger.list_search_log(c.candidate_id)==[]
    p=snapshot(ledger,c)
    assert len(p["competitor_index"])==2
    assert {r["kind"] for r in p["competitor_index"]}=={"REVIEW","UNCLASSIFIED"}
    assert any(len(r["source_variants"])==2 for r in p["competitor_index"])
