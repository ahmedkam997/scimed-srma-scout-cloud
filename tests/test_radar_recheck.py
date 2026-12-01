from scimed_scout.discovery.radar_recheck import signals

def test_new_trial_reopens_only_as_audit_signal():
    prior={"candidate_id":"c","title":"Anticoagulation after TAVI","question_type":"EFFECTIVENESS",
           "population":"TAVI","intervention_exposure_index_test":"anticoagulation",
           "comparator_reference":"aspirin","status":"PROVISIONAL_BACKUP",
           "radar_evidence_baseline":{"pmids":["1"],"registration_ids":["NCT00000001"],"truncated":False}}
    def row(p,n,title="Randomized anticoagulation versus aspirin after TAVI"):
        return {"pmid":p,"title":title,"design_cues":["RCT"],"trial_registration_ids":[n]}
    report={"new_evidence_radar":{"records":[row("1","NCT00000001"),row("2","NCT00000001"),
           row("3","NCT00000003"),row("4","NCT00000004","Anticoagulation versus aspirin after TAVI trial protocol")]},
           "radar_memory_audit":{"new_pmids":["1","2","3","4"]}}
    result=signals([prior],report)
    assert len(result)==1 and [r["pmid"] for r in result[0]["new_report_leads"]]==["3"]
    assert result[0]["status"]=="RECHECK_REQUIRED_NOT_NEW_TOPIC"
    assert not result[0]["qualification_granted"]
    assert not signals([{**prior,"status":"QUALIFIED"}],report)
    assert not signals([{**prior,"radar_evidence_baseline":{}}],report)
