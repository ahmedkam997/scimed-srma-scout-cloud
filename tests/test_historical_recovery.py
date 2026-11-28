"""Synthetic regression checks for the owner-scoped recovery route."""
from copy import deepcopy
from scimed_scout.cloud.historical_recovery import rank_history,prepare,select_recovery
from scimed_scout.cloud.supabase import SupabaseJobStore,DiscoveryJob
import pytest

def example(cid="C",old="OLD",depth=0,date="2026-11-27T00:00:00+00:00",score=80):
    c={"candidate_id":cid,"project_id":old,"title":"Test versus control","specialty":"Cardiology","question_type":"EFFECTIVENESS",
       "population":"Adults","intervention_exposure_index_test":"A","comparator_reference":"B",
       "outcomes":["death"],"eligible_designs":["RCT"],"status":"PROVISIONAL_BACKUP",
       "metadata":{"rct_first":{"family_leads":8,"shortlist_eligible":True,"pair":["p","a"],"comparison_records":[{"source":"PubMed","source_record_id":"1"}]},
          "scientific_verification_v2":{"qualification_granted":False},"cross_run_recovery":{"depth":depth}}}
    a={"version":1,"candidate":c,"result":{"candidate_id":cid,"candidate_status":"PROVISIONAL_BACKUP","final_gate_result":{"old":True}},
       "evidence_identity_schema":4,"legacy_evidence_collision_risk":False,
       "evidence":[{"candidate_id":cid,"source":"PubMed","source_record_id":"1"}],
       "search_log":[{"project_id":old,"candidate_id":cid,"searched_at":"2026-11-26"}],"queries":[],
       "decisions":[{"project_id":old,"candidate_id":cid}]}
    report={"id":old,"mode":"RCT_FIRST_V1","completed_at":date,
       "topic_history":[{k:v for k,v in c.items() if k!="metadata"}],
       "candidate_audits":[{"candidate_id":cid,"status":"PROVISIONAL_BACKUP",
          "rct_first_final_audit":{"family_leads":8,"joint_comparison_pico_family_leads":7},
          "cross_run_recovery":{"depth":depth},"scorecard":{"publication_oriented_score":score},
          "review_opportunity":{"route":"UPDATE_SIGNAL"}}],
       "resume_queue":[{"candidate_id":cid,"reasons":["COMPETITOR_BACKLOG"]}]}
    return report,a

def test_history_ranking_deduplicates_latest_and_stops_depth():
    old,_=example(date="2026-11-25T00:00:00Z",score=100)
    latest,_=example(old="LATEST",date="2026-11-27T00:00:00Z",score=80)
    exhausted,_=example("X",depth=2)
    result=rank_history([old,latest,exhausted])
    assert len(result)==1 and result[0]["source_job_id"]=="LATEST"
    assert not result[0]["qualification_granted"]
    latest["candidate_audits"][0]["status"]="QUALIFIED"
    assert not rank_history([old,latest])

def test_rebind_exact_pico_preserves_dates_without_old_decisions():
    report,a=example()
    p=rank_history([report])[0]
    before=deepcopy(a)
    seed,checkpoint=prepare(p,a,"NEW")
    assert a==before and seed["project_id"]=="NEW"
    assert seed["metadata"]["cross_run_recovery"]["depth"]==1
    assert "scientific_verification_v2" not in seed["metadata"] and "scientific_verification_v2" not in checkpoint["candidate"]["metadata"]
    assert checkpoint["search_log"][0]["project_id"]=="NEW" and checkpoint["search_log"][0]["searched_at"]=="2026-11-26"
    assert checkpoint["result"]["candidate_status"]=="PROVISIONAL_BACKUP" and checkpoint["decisions"]==[]
    a["candidate"]["comparator_reference"]="changed"
    with pytest.raises(ValueError):prepare(p,a,"NEW")

def test_legacy_checkpoint_requires_fresh_retrieval():
    r,a=example();a.pop("evidence_identity_schema")
    seed,checkpoint=prepare(rank_history([r])[0],a,"NEW")
    assert checkpoint is None and seed["metadata"]["cross_run_recovery"]["mode"]=="FRESH_RETRIEVAL_LEGACY"
    assert "scientific_verification_v2" not in seed["metadata"]

def test_only_owner_and_same_scope_can_be_loaded(monkeypatch):
    store=SupabaseJobStore("https://example.org","anon","worker")
    calls=[]
    def select(params):calls.append(params);return []
    monkeypatch.setattr(store,"_select",select)
    monkeypatch.setattr(store,"load_step",lambda *a:pytest.fail("unauthorized checkpoint read"))
    job=DiscoveryJob("NEW","Cardiology","ALL",client_token_hash="a"*64)
    assert store.recent_recovery_reports(job)==[]
    assert store.load_owner_recovery_checkpoint(job,"OTHER","step") is None
    assert len(calls)==2
    for p in calls:
        assert p["client_token_hash"]=="eq."+("a"*64)
        assert p["specialty"]=="eq.Cardiology" and p["question_type"]=="eq.ALL"
        assert p["status"]=="eq.COMPLETED"
    assert calls[0]["limit"]=="5"
    no_owner=DiscoveryJob("NEW","Cardiology","ALL")
    assert store.recent_recovery_reports(no_owner)==[]
    assert store.load_owner_recovery_checkpoint(no_owner,"OTHER","step") is None
    assert len(calls)==2

def test_selection_skips_existing_id_and_attempts_next_valid_checkpoint():
    r,a=example();r2,a2=example("D",old="SECOND",score=76)
    class Store:
        def recent_recovery_reports(self,j):return [r,r2]
        def load_owner_recovery_checkpoint(self,j,source,key):
            assert source=="SECOND";return a2
    seed,checkpoint,plan=select_recovery(DiscoveryJob("NEW","Cardiology","ALL"),Store(),{"C"})
    assert seed["candidate_id"]=="D" and checkpoint is not None
    assert plan["status"]=="SELECTED"
