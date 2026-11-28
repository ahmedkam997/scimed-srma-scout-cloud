import json
from dataclasses import asdict
from scimed_scout.storage import SQLiteLedger,ProjectRecord,CandidateRecord,SearchLogRecord
from scimed_scout.domain import SourceStatus
from scimed_scout.discovery.scientific_verification_v2 import snapshot,TrustedDirectory
from scimed_scout.discovery.scheduler_handoff import build
from scimed_scout.discovery.private_review import import_packet,adjudicate
import pytest

def fixture(tmp_path):
    project="autonomous-scientist";cid="synthetic"
    with SQLiteLedger(tmp_path/"source.sqlite") as l:
        c=CandidateRecord(cid,project,"Synthetic review","Cardiology","EFFECTIVENESS",
            population="Adults",intervention_exposure_index_test="A",comparator_reference="B",
            outcomes=["death"],eligible_designs=["RCT"])
        l.upsert_project(ProjectRecord(project,"Cardiology","EFFECTIVENESS"));l.upsert_candidate(c)
        l.upsert_external_evidence(cid,"PRIMARY_STUDY","1",source="PubMed",title="Synthetic article",payload={"url":"https://pubmed.ncbi.nlm.nih.gov/1/"})
        l.append_search_log(SearchLogRecord(project,cid,"PubMed","bounded",SourceStatus.PARTIAL,1))
        p=snapshot(l,c)
        raw={"packet":p,"candidate":asdict(c),"raw_source_rows":l.list_external_evidence(cid),
            "search_log":[asdict(x) for x in l.list_search_log(cid)]}
        report={"task":"packet","candidate_id":cid,"snapshot_sha256":p["verification_v2"]["snapshot_sha256"],
            "primary_report_count":p["primary_report_count"],"competitor_count":p["competitor_count"],
            "qualification_granted":False,"first_choice_count":0,"cycle":1}
    rp=tmp_path/"report.json";sp=tmp_path/"source.json";mp=tmp_path/"handoff.json"
    rp.write_text(json.dumps(report,default=str));sp.write_text(json.dumps(raw,default=str))
    mp.write_text(json.dumps(build(rp,sp,"a"*40,"1")))
    return rp,sp,mp

def test_roundtrip_exact_public_snapshot_no_qualification(tmp_path,monkeypatch):
    rp,sp,mp=fixture(tmp_path);db=tmp_path/"private.sqlite"
    p=import_packet(rp,sp,mp,db)
    assert p["verification_v2"]["snapshot_sha256"]==json.loads(mp.read_text())["snapshot_sha256"]
    assert not p["qualification_granted"]
    monkeypatch.setattr(TrustedDirectory,"from_env",lambda:None)
    r=adjudicate(db,"synthetic")
    assert not r["qualification_granted"] and "private trusted reviewer configuration missing" in r["blockers"]
    with pytest.raises(FileExistsError):import_packet(rp,sp,mp,db)

def test_changed_source_or_untrusted_coverage_rejected(tmp_path):
    rp,sp,mp=fixture(tmp_path);db=tmp_path/"private.sqlite"
    raw=json.loads(sp.read_text());raw["raw_source_rows"][0]["title"]="changed";sp.write_text(json.dumps(raw))
    with pytest.raises(ValueError):import_packet(rp,sp,mp,db)
    assert not db.exists()
    raw["search_log"][0]["status"]="SEARCHED_POSITIVE";sp.write_text(json.dumps(raw))
    with pytest.raises(ValueError):build(rp,sp,"a"*40,"1")

def test_nonpacket_never_imported(tmp_path):
    rp,sp,mp=fixture(tmp_path)
    rp.write_text(json.dumps({"task":"diagnostic","first_choice_count":0,"qualification_granted":False}))
    m=build(rp,sp,"a"*40,"1")
    assert m["status"]=="NOT_PACKET"
    mp.write_text(json.dumps(m))
    with pytest.raises(ValueError):import_packet(rp,sp,mp,tmp_path/"private.sqlite")

def test_manifest_cannot_claim_qualification(tmp_path):
    rp,sp,mp=fixture(tmp_path)
    r=json.loads(rp.read_text());r["qualification_granted"]=True;rp.write_text(json.dumps(r))
    with pytest.raises(ValueError):build(rp,sp,"a"*40,"1")
