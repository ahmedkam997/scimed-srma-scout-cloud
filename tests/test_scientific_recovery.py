from scimed_scout.discovery.adjudication import VERSION
from scimed_scout.discovery.scientific_recovery import build_recovery_plan

def candidate(cid, *, families=7, score=80, blockers=(), population="p", route="NOVEL_REVIEW_ASSESSMENT"):
    packet={"schema":VERSION,"candidate_id":cid,"primary_report_index":[],"competitor_index":[],
        "submission_template":{"candidate_id":cid,"studies":[],"outcomes":[],"competitor_decisions":[]}}
    return {"candidate_id":cid,"title":cid,"source_blockers":list(blockers),"research_dossier":{
        "scientific_question":{"population":population,"intervention_exposure_index_test":"a","comparator_reference":"b","outcomes":["death"],"eligible_designs":["RCT"]},
        "study_centric_adjudication":packet,"rct_first_final_audit":{"family_leads":families},
        "bibliographic_counts_not_verified_eligible_studies":{"pico_design_audit":{"pico_design_family_leads":families}},
        "verification_and_quality":{"preliminary_scoring":{"publication_oriented_score":score}},
        "review_opportunity":{"route":route}}}

def report(*rows,date="2026-01-01T00:00:00Z",options=()):
    return {"generated_at":date,"options":list(options),"provisional_options":list(rows)}

def test_repeated_jobs_are_latest_snapshot_not_new_trials():
    plan=build_recovery_plan([report(candidate("x",families=9)),report(candidate("x",families=7),date="2026-01-02T00:00:00Z")])
    assert plan["snapshot_rows_seen"]==2 and plan["unique_packet_candidates"]==1
    assert plan["selected"][0]["family_leads_not_confirmed_trials"]==7
    assert plan["selected"][0]["confirmed_independent_eligible_trials"] is None
    assert not plan["qualification_granted"]

def test_prioritize_complete_scope_and_evidence_with_bounded_limit():
    plan=build_recovery_plan([report(candidate("blocked",blockers=["PROSPERO"]),candidate("weak",families=3),
       candidate("strong"),candidate("update",route="UPDATE_SIGNAL",score=78))],limit=2)
    assert [r["candidate_id"] for r in plan["selected"]]==["strong","update"]
    assert set(plan["deferred_candidate_ids"])=={"blocked","weak"}
    assert "VERIFY_REVIEW_CUTOFF_AND_INCREMENTAL_VALUE" in {t["task"] for t in plan["selected"][1]["tasks"]}

def test_scope_conflict_is_not_combined():
    plan=build_recovery_plan([report(candidate("x")),report(candidate("x",population="different"))])
    assert plan["scope_conflicts"]==["x"] and not plan["selected"]

def test_incomplete_candidate_and_already_qualified_are_not_repromoted():
    bad={"candidate_id":"bad","research_dossier":{}}
    plan=build_recovery_plan([report(bad,candidate("q"),options=[{"candidate_id":"q"}])])
    assert not plan["selected"] and plan["missing_or_invalid_packets"]==["bad"]

def test_source_failure_does_not_become_negative_result():
    r=build_recovery_plan([report(candidate("x",blockers=["PROSPERO incomplete"]))])["selected"][0]
    assert r["tasks"][0]["task"]=="RECOVER_SOURCE_COVERAGE"
    assert not r["qualification_granted"]


def test_invalid_packet_is_reported_and_new_provisional_not_hidden_by_old_result():
    bad=candidate("bad");bad["research_dossier"]["study_centric_adjudication"]["schema"]="invalid"
    plan=build_recovery_plan([report(bad),report(options=[{"candidate_id":"x"}]),report(candidate("x"),date="2026-01-02T00:00:00Z")])
    assert plan["missing_or_invalid_packets"]==["bad"]
    assert [r["candidate_id"] for r in plan["selected"]]==["x"]
