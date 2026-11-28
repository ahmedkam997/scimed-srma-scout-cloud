from scimed_scout.cloud.rct_worker import recovery_reasons
from scimed_scout.discovery.models import DiscoveryCandidateResult, DiscoveryEvidenceSnapshot
from scimed_scout.verification.coverage import VerificationCoverage
from scimed_scout.domain import CandidateStatus

def result(*,coverage=True,n=7,pending=None,status=CandidateStatus.PROVISIONAL_BACKUP):
    return DiscoveryCandidateResult("c",7,VerificationCoverage({},() if coverage else ("mandatory source unavailable",)),
        DiscoveryEvidenceSnapshot(7,7,1,("PubMed",),pico_audit={"pico_design_family_leads":n}),
        pending or [],"PROVISIONAL",status)

def test_manual_only_and_low_evidence_do_not_trigger_retry():
    meta={"rct_first_final_audit":{"family_leads":7},"discovery_gate_inputs":{"score":4}}
    assert recovery_reasons(result(pending=["independent eligibility requires human adjudication"]),meta)==[]
    assert recovery_reasons(result(n=6),{})==[]
    assert recovery_reasons(result(status=CandidateStatus.QUALIFIED),{})==[]

def test_recoverable_blockers_only():
    assert recovery_reasons(result(coverage=False),{})==["MANDATORY_SOURCE_COVERAGE"]
    m={"rct_first_final_audit":{"family_leads":7}}
    assert recovery_reasons(result(pending=["TYPE-A: competing published reviews are not fully assessed"]),m)==["COMPETITOR_BACKLOG","SCORING_UNFINISHED"]

def test_resume_sql_is_invoker_and_preserves_report():
    from pathlib import Path
    s=Path("sql/2026-11-26_rct_resume.sql").read_text()
    assert "security invoker set search_path=''" in s
    assert "and d.client_token_hash=v_hash" in s
    assert "result_json #> '{run_summary,resume_eligible}'='true'::jsonb" in s
    branch=s.split("elsif old.status='COMPLETED'")[1].split("elsif old.status='QUEUED'")[0]
    assert "new := old" in branch and "new.result_json" not in branch
    assert "result_json='{}'::jsonb" in s


def test_sql_function_delimiters_balanced():
    from pathlib import Path
    for p in ['sql/2026-11-26_rct_resume.sql','supabase/schema.sql']:
        s=Path(p).read_text()
        assert '\n$;\n' not in s
        assert s.count('$$') % 2 == 0


def test_oa_backlog_is_resume_eligible_but_not_qualification():
    m={"rct_first_final_audit":{"family_leads":8,"joint_comparison_pico_family_leads":7},
       "discovery_gate_inputs":{"score":75},"oa_evidence_audit":{"remaining_retryable":2}}
    assert recovery_reasons(result(),m)==["OA_EVIDENCE_BACKLOG"]
    m["oa_evidence_audit"]["remaining_retryable"]=0
    assert recovery_reasons(result(),m)==[]
    m["oa_evidence_audit"]["remaining_retryable"]=2
    m["oa_evidence_error"]="ValueError"
    assert recovery_reasons(result(),m)==[]
    m.pop("oa_evidence_error")
    m["rct_first_final_audit"]["joint_comparison_pico_family_leads"]=6
    assert recovery_reasons(result(),m)==[]

def test_oa_only_checkpoint_resume_no_search_or_model_recheck(monkeypatch):
    from types import SimpleNamespace
    from scimed_scout.cloud import rct_worker as w
    from scimed_scout.cloud.supabase import DiscoveryJob
    from scimed_scout.storage import CandidateRecord
    from scimed_scout.discovery.scientific_verification_v2 import TrustedDirectory
    from scimed_scout.discovery import scientific_verification_v2 as v2

    cid="candidate-oa"
    metadata={"rct_first":{"family_leads":7,"shortlist_eligible":True,
        "pair":["hypertension","renal denervation"],"comparison_records":[]},
        "rct_first_final_audit":{"family_leads":7,"joint_comparison_pico_family_leads":7},
        "discovery_gate_inputs":{"score":75},
        "oa_evidence_audit":{"remaining_retryable":2}}
    c=CandidateRecord(cid,"J","Renal denervation versus sham","Cardiology",
                      population="hypertension",intervention_exposure_index_test="renal denervation",
                      comparator_reference="sham",eligible_designs=["Randomized controlled trial"],metadata=metadata)
    from dataclasses import asdict
    seed={"version":w.VERSION,"status":"SAMPLED","queries":[],"cells":[],"candidates":[asdict(c)]}
    class Store:
        def __init__(self):
            self.steps={w.SEED:{"version":w.VERSION,"job_id":"J","report":seed},
                        w.SELECTION:{"version":1,"job_id":"J","candidate_ids":[cid]},
                        w.AUDIT+cid:{"placeholder":True}}
        def ensure_active(self,i):pass
        def recent_completed_jobs(self,**kw):return []
        def load_step(self,i,k):return self.steps.get(k)
        def save_step(self,i,k,v):self.steps[k]=v
        def update_job(self,*a,**kw):pass
    store=Store()
    def restored(ledger,previous,project_id,candidate_id):
        rec=ledger.get_candidate(cid)
        rec.metadata.update(metadata)
        rec.status=CandidateStatus.PROVISIONAL_BACKUP
        ledger.upsert_candidate(rec)
        return DiscoveryCandidateResult(cid,7,VerificationCoverage({},()),
            DiscoveryEvidenceSnapshot(7,7,1,("PubMed",),pico_audit={"pico_design_family_leads":7}),
            ["independent adjudication needed"],"PROVISIONAL",CandidateStatus.PROVISIONAL_BACKUP)
    def forbidden(*a,**kw):raise AssertionError("search/model verification must not run")
    calls=[]
    def oa(packet,*,previous,max_calls):
        calls.append((previous["remaining_retryable"],max_calls))
        return {"remaining_retryable":0,"qualification_granted":False}
    monkeypatch.setattr(w,"restore_audit",restored)
    monkeypatch.setattr(w,"ReviewDiscoveryOrchestrator",forbidden)
    monkeypatch.setattr(TrustedDirectory,"from_env",lambda:None)
    monkeypatch.setattr(v2,"snapshot",lambda ledger,candidate:{"candidate_id":cid})
    monkeypatch.setattr(w,"profile",lambda *a,**kw:{"priority_key":[1],"assessment":{}})
    monkeypatch.setattr(w,"compare_assessments",lambda *a,**kw:{})
    monkeypatch.setattr(w,"build_discovery_review_package",lambda *a,**kw:{"options":[],"provisional_options":[],"topic_review_prompt":""})
    def no_provider():raise RuntimeError("not configured")
    output=w.process_rct_job(DiscoveryJob("J","Cardiology","ALL"),store,collector=forbidden,
                             clients=[],router_factory=no_provider,oa_collector=oa)
    assert calls==[(2,2)]
    assert output["run_summary"]["resume_audit"]["oa_only_recoveries"]==1
    assert output["run_summary"]["resume_eligible"] is False
    assert output["package"]["options"]==[]
    assert output["run_summary"]["ai_telemetry"]["logical_requests"]==0
    assert store.steps[w.AUDIT+cid]["candidate"]["metadata"]["oa_evidence_audit"]["remaining_retryable"]==0
