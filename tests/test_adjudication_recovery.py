"""Regression controls for the human adjudication recovery ledger.
Synthetic rows exercise mechanics only, not scientific qualification.
"""
from scimed_scout.discovery.adjudication import VERSION, validate

def fixture():
    packet={"schema":VERSION,"candidate_id":"c","primary_report_index":[
        {"id":f"P:{i}","registration_ids":[f"NCT{i:08d}"],"doi":[],"pmid":[str(i)]}
        for i in range(1,9)],"competitor_index":[{"id":"REVIEW:R:1"}]}
    e={"url":"https://example.org/report","locator":"Methods","excerpt":"Synthetic fixture"}
    reviewers=["reviewer1","reviewer2"]
    sub={"candidate_id":"c","studies":[],"outcomes":[],"competitor_decisions":[],"report_exclusions":[]}
    for i in range(1,8):
        sub["studies"].append({"study_id":f"s{i}","report_ids":[f"P:{i}"],
            "registry_ids":[f"NCT{i:08d}"],"design":"RCT","population":"p",
            "intervention_arm":"a","comparator_arm":"b","independence_basis":"synthetic",
            "eligibility_evidence":e,"reviewers":reviewers})
        sub["outcomes"].append({"study_id":f"s{i}","report_id":f"P:{i}","outcome":"death",
            "definition":"all cause","timepoint":"1 year","measure":"RR",
            "intervention_n":100,"comparator_n":100,"intervention_events":10,
            "comparator_events":12,"evidence":e,"reviewers":reviewers})
    sub["report_exclusions"].append({"report_id":"P:8","reason":"wrong design","evidence":e,"reviewers":reviewers})
    sub["competitor_decisions"].append({"record_id":"REVIEW:R:1","decision":"NON_OVERLAP","evidence":e,"reviewers":reviewers})
    return packet,sub

def test_complete_mechanical_packet_never_grants_go():
    p,s=fixture(); r=validate(p,s)
    assert r["mechanical_packet_complete"] and not r["recovery_tasks"]
    assert r["minimum_seven_with_extractable_outcomes"] and r["has_compatible_outcome_group"]
    assert r["independent_scientific_review_required"]
    assert not r["qualification_granted"] and not r["human_assertions_independently_verified"]

def test_missing_evidence_creates_specific_recovery():
    p,s=fixture();s["report_exclusions"]=[];s["outcomes"].pop();s["competitor_decisions"]=[]
    r=validate(p,s);assert not r["mechanical_packet_complete"]
    assert r["unresolved_report_ids"]==["P:8"]
    assert {x["task"] for x in r["recovery_tasks"]}=={"SCREEN_REPORT","EXTRACT_OUTCOME","ADJUDICATE_COMPETITOR"}

def test_exclusion_cannot_override_included_report():
    p,s=fixture();s["report_exclusions"][0]["report_id"]="P:1"
    r=validate(p,s);assert r["valid_excluded_report_rows"]==0
    assert r["errors"] and not r["mechanical_packet_complete"]

def test_distinct_outcome_labels_not_a_common_synthesis():
    p,s=fixture()
    for i,o in enumerate(s["outcomes"]):o["timepoint"]=str(i)
    r=validate(p,s);assert r["minimum_seven_with_extractable_outcomes"]
    assert not r["has_compatible_outcome_group"] and not r["mechanical_packet_complete"]

def test_single_reviewer_cannot_close_exclusion():
    p,s=fixture();s["report_exclusions"][0]["reviewers"]=["one"]
    r=validate(p,s);assert "P:8" in r["unresolved_report_ids"]
    assert not r["mechanical_packet_complete"]

def test_duplicate_registered_trial_does_not_count_twice():
    p,s=fixture()
    p["primary_report_index"][1]["registration_ids"]=p["primary_report_index"][0]["registration_ids"]
    s["studies"][1]["registry_ids"]=s["studies"][0]["registry_ids"]
    r=validate(p,s);assert r["valid_study_rows"]==6 and not r["minimum_seven_with_extractable_outcomes"]
    assert not r["mechanical_packet_complete"]
