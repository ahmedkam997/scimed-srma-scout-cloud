import hashlib
import io
import json
from copy import deepcopy
from scimed_scout.discovery.strict_corpus_verification import evaluate, DriveArchiveVerifier
from scimed_scout.discovery.scientific_verification_v2 import signature, digest
from scimed_scout.discovery.opportunity_mcda import WEIGHTS
from scimed_scout.verification.policy import policy_for_question_type
from scimed_scout.verification.coverage import VerificationCoverage
from scimed_scout.domain import SourceStatus

KEYS = {"a": b"a"*32, "b": b"b"*32}

def sign(data):
    return {"submission": data, "approvals": [{"reviewer": k, "signature": signature(data,k,v)} for k,v in KEYS.items()]}

def fixture():
    primary, studies, outcomes, archive = [], [], [], []
    fields = {"factor":"sex","scale":"binary","reference":"male","outcome":"death",
              "timepoint":"1 year","measure":"LOG_HR","adjustment_set":"age and stage"}
    for i in range(1,8):
        pid, sid = "PubMed:"+str(i), str(i)
        url = "https://pubmed.ncbi.nlm.nih.gov/"+sid+"/"
        e = {"url":url,"locator":"Table 1","excerpt":"synthetic test only"}
        primary.append({"id":pid,"pmid":[sid],"url":url,"doi":[],"registration_ids":[]})
        studies.append({"study_id":sid,"report_ids":[pid],"registry_ids":[],"design":"COHORT",
            "full_text_checked":True,"pico_eligible":True,"independent_population_confirmed":True,
            "independence_basis":"synthetic independent cohorts","eligibility_evidence":e,"reviewers":["a","b"]})
        outcomes.append({**fields,"study_id":sid,"report_id":pid,"adjusted":True,"effect":.1,"se":.1,
                         "evidence":e,"reviewers":["a","b"]})
        archive.append({"report_id":pid,"file_id":"file"+sid,"folder_id":"folder","sha256":"a"*64,
                        "full_text_identity_confirmed":True,"identity_evidence":e,"reviewers":["a","b"]})
    e = studies[0]["eligibility_evidence"]
    judgments = {"design_framework_defined":True,"meaningful_synthesis_plausible":True,
                 "question_framework_coherent":True,"fatal_methodological_flaw":False,"fatal_redundancy":False,
                 "feasibility":"HIGH","editorial_grade":"A","clinical_question_novelty":4,"publication_potential":4}
    ratings = {k:{"rating":4,"status":"ADJUDICATED","rationale":"fixture","source_urls":[e["url"]],
                  "counterevidence":"fixture","uncertainty":"fixture"} for k in WEIGHTS}
    packet={"candidate_id":"c","primary_report_index":primary,"competitor_index":[],
            "verification_v2":{"project_id":"p","snapshot_sha256":"s","question_type":"PROGNOSIS",
                               "search_log":[],"legacy_evidence_collision_risk":False}}
    data={"project_id":"p","candidate_id":"c","snapshot_sha256":"s","question_type":"PROGNOSIS","route":"NOVEL",
          "independent_extraction_and_screening_attested":True,"clinical_scope_evidence":e,
          "search_scope_adjudication":{"actual_search_methods_and_results_verified":True,
             "unresolved_material_search_limits":False,"search_log_sha256":digest([]),"evidence":e},
          "studies":studies,"outcomes":outcomes,"pdf_archive":archive,"competitor_decisions":[],"excluded_reports":[],
          "synthesis":{**fields,"compatibility_evidence":e,"method_evidence":e,"confounding_evidence":e},
          "judgments":judgments,"judgment_evidence":{k:e for k in judgments},"mcda_ratings":ratings}
    policy=policy_for_question_type("PROGNOSIS")
    coverage=VerificationCoverage({k:SourceStatus.SEARCHED_POSITIVE for k in ("PubMed","Europe PMC","PROSPERO","OSF Registries")},())
    return packet,data,coverage,policy

def test_signed_synthetic_positive_and_optional_archive():
    packet,data,coverage,policy=fixture()
    result=evaluate(packet,sign(data),KEYS,coverage,policy,archive_verify=lambda row: True)
    assert result["qualification_granted"], result["blockers"]
    assert result["confirmed_independent_study_count"]==7
    assert result["verified_pdf_count"]==7
    assert len(result["gate_result"]["gates"])==15
    assert result["gate_result"]["gates"][1]["requirement"] == ">= 7"
    assert result["gate_result"]["gates"][5]["requirement"] == ">= 4/5"
    assert result["balanced_mcda"]["publication_oriented_score"]==80
    result=evaluate(packet,sign(data),KEYS,coverage,policy)
    assert result["qualification_granted"] and result["verified_pdf_count"]==0
    assert result["pdf_archive_required"] is False
    assert len(result["pdf_handoff"])==7
    assert all(r["status"]=="USER_VERIFICATION_PENDING" for r in result["pdf_handoff"])
    assert evaluate(packet,sign(data),KEYS,coverage,policy,archive_verify=lambda row: False)["qualification_granted"]
    del data["pdf_archive"]
    assert evaluate(packet,sign(data),KEYS,coverage,policy)["qualification_granted"]
    data["studies"][0]["full_text_checked"]=False
    assert not evaluate(packet,sign(data),KEYS,coverage,policy)["qualification_granted"]

def test_signed_mutation_and_three_point_novelty_fail():
    packet,data,coverage,policy=fixture()
    data["mcda_ratings"]["research_gap_novelty"]["rating"]=3
    assert not evaluate(packet,sign(data),KEYS,coverage,policy,archive_verify=lambda row: True)["qualification_granted"]
    data["mcda_ratings"]["research_gap_novelty"]["rating"]=4
    bundle=sign(data)
    bundle["submission"]["outcomes"][0]["effect"]=.9
    assert not evaluate(packet,bundle,KEYS,coverage,policy,archive_verify=lambda row: True)["qualification_granted"]

def test_drive_pdf_bytes_and_folder():
    data=b"%PDF-1.7\nsynthetic fixture\n%%EOF"
    digest_value=hashlib.sha256(data).hexdigest()
    meta={"id":"file","mimeType":"application/pdf","parents":["folder"],"trashed":False,
          "size":str(len(data)),"sha256Checksum":digest_value}
    def opener(req,timeout):
        return io.BytesIO(data if "alt=media" in req.full_url else json.dumps(meta).encode())
    verify=DriveArchiveVerifier("test-token","folder",opener=opener)
    row={"file_id":"file","folder_id":"folder","sha256":digest_value}
    assert verify(row)
    assert not verify({**row,"folder_id":"other"})
    assert not verify({**row,"sha256":"0"*64})
    meta["mimeType"]="text/html"
    assert not verify(row)


def route_fixture(route="UPDATE"):
    from scimed_scout.discovery.strict_update_readiness import pool
    packet,data,_,_=fixture()
    data["question_type"]=packet["verification_v2"]["question_type"]="EFFECTIVENESS"
    data["route"]=route
    coverage=VerificationCoverage({k:SourceStatus.SEARCHED_POSITIVE for k in
        ("PubMed","Europe PMC","PROSPERO","OSF Registries","ClinicalTrials.gov")},())
    policy=policy_for_question_type("EFFECTIVENESS")
    e=data["clinical_scope_evidence"]
    fields={"outcome":"death","definition":"all cause","timepoint":"1 year","measure":"LOG_HR","contrast":"A vs B"}
    for i,s in enumerate(data["studies"]):
        s.update(design="RCT",randomization_confirmed=True,first_report_date="2025-02-01",
                 first_report_date_evidence={**s["eligibility_evidence"],"excerpt":"First publication 2025-02-01"})
        data["outcomes"][i].update(fields,effect=0.0 if i<3 else 0.8)
    data["synthesis"]={**fields,"compatibility_evidence":e,"method_evidence":e,
        "model":"COMMON_EFFECT_INVERSE_VARIANCE","parallel_individual_randomization":True,
        "common_effect_justification":e}
    rid="REVIEW:PubMed:100"
    re={"url":"https://pubmed.ncbi.nlm.nih.gov/100/","locator":"Methods/Table 2","excerpt":"Searched through 2024-12-31"}
    packet["competitor_index"]=[{"id":rid,"kind":"REVIEW","pmid":["100"],"doi":[],"url":re["url"]}]
    baseline_ids=["1","2","3"] if route=="UPDATE" else [str(i) for i in range(1,8)]
    data["competitor_decisions"]=[{"record_id":rid,"decision":"UPDATE_REQUIRED" if route=="UPDATE" else "CORRECTION_REQUIRED",
        "scope_verified":True,"full_text_checked":True,"reason":"synthetic fixture only",
        "evidence":re,"last_search_date":"2024-12-31","included_study_ids":baseline_ids,"reviewers":["a","b"]}]
    a={"record_id":rid,"reviewers":["a","b"],"baseline_inventory_complete":True,"inclusion_crosswalk_verified":True,
        "baseline_evidence":re,"inclusion_list_evidence":re,"search_cutoff_evidence":re,
        "clinical_threshold_evidence":e,"impact_evidence":e,"baseline_model":"COMMON_EFFECT_INVERSE_VARIANCE",
        "synthesis_group":fields,"minimum_important_effect_change":0.2}
    if route=="CORRECTIVE":
        original=[{**o,"effect":0.0,"evidence":re} for o in data["outcomes"]]
        a.update(correction_type="INCORRECT_EFFECT_OR_VARIANCE_EXTRACTION",original_analysis_rows=original,
                 verified_flaw_evidence=e,correction_method_evidence=e)
    else:
        original=[o for o in data["outcomes"] if o["study_id"] in baseline_ids]
    old=pool(original)
    a["published_common_effect"]={"effect":old["effect"],"se":old["se"],"evidence":re}
    data["update_or_correction_audits"]=[a]
    return packet,data,coverage,policy

def verify_route(packet,data,coverage,policy):
    return evaluate(packet,sign(data),KEYS,coverage,policy,archive_verify=lambda row: True)

def test_strict_update_and_correction_keep_all_gates():
    for route in ("UPDATE","CORRECTIVE"):
        p,d,c,policy=route_fixture(route)
        result=verify_route(p,d,c,policy)
        assert result["qualification_granted"],result["blockers"]
        assert len(result["gate_result"]["gates"])==15
        assert result["balanced_mcda"]["publication_oriented_score"]==80
        assert result["confirmed_independent_study_count"]==7
        assert result["families_with_extractable_outcomes"]==7
        assert result["verified_pdf_count"]==7
        assert len(result["update_or_correction_audits"])==1
        a=result["update_or_correction_audits"][0]
        assert a["absolute_effect_change"]>0.4
        assert len(a["new_study_ids"] if route=="UPDATE" else a["corrected_study_ids"])==4
        assert evaluate(p,sign(d),KEYS,c,policy)["qualification_granted"]

def test_update_requires_chronology_baseline_impact_and_full_competition():
    p,d,c,policy=route_fixture()
    for mutation in ("old_report","unlinked_cutoff","publication_date_only","wrong_baseline",
                     "no_impact","unresolved_registration","unsupported_model","unverified_inclusion",
                     "novelty_below_4","unsupported_design","no_route_audit","overlapping_novel"):
        a,b=deepcopy(p),deepcopy(d)
        audit=b["update_or_correction_audits"][0]
        if mutation=="old_report":b["studies"][-1]["first_report_date"]="2024-01-01"
        if mutation=="unlinked_cutoff":audit["search_cutoff_evidence"]["url"]="https://example.org/other"
        if mutation=="publication_date_only":audit["search_cutoff_evidence"]["excerpt"]="Published 2024-12-31"
        if mutation=="wrong_baseline":audit["published_common_effect"]["effect"]=1.0
        if mutation=="no_impact":audit["minimum_important_effect_change"]=2.0
        if mutation=="unresolved_registration":
            a["competitor_index"].append({"id":"reg","kind":"REGISTRATION","url":"https://example.org/registration","pmid":[],"doi":[]})
        if mutation=="unsupported_model":b["synthesis"]["model"]="RANDOM_EFFECTS"
        if mutation=="unverified_inclusion":audit["baseline_inventory_complete"]=False
        if mutation=="novelty_below_4":b["mcda_ratings"]["research_gap_novelty"]["rating"]=3
        if mutation=="unsupported_design":a["verification_v2"]["question_type"]=b["question_type"]="NETWORK_META_ANALYSIS"
        if mutation=="no_route_audit":b["update_or_correction_audits"]=[]
        if mutation=="overlapping_novel":b["route"]="NOVEL"
        result=verify_route(a,b,c,policy)
        assert not result["qualification_granted"],mutation

def test_corrective_requires_same_study_set_and_real_discrepancy():
    p,d,c,policy=route_fixture("CORRECTIVE")
    a=d["update_or_correction_audits"][0]
    a["original_analysis_rows"]=[{**r,"evidence":a["baseline_evidence"]} for r in d["outcomes"]]
    assert not verify_route(p,d,c,policy)["qualification_granted"]


def test_trusted_directory_does_not_need_drive_credentials(tmp_path,monkeypatch):
    from scimed_scout.discovery.strict_corpus_verification import TrustedCorpusDirectory
    keys=tmp_path/"keys.json"
    keys.write_text(json.dumps({k:v.hex() for k,v in KEYS.items()}))
    monkeypatch.setenv("SCIMED_TRUSTED_CORPUS_ADJUDICATION_DIR",str(tmp_path))
    monkeypatch.setenv("SCIMED_TRUSTED_REVIEWER_KEYS_FILE",str(keys))
    monkeypatch.delenv("SCIMED_DRIVE_ACCESS_TOKEN",raising=False)
    monkeypatch.delenv("SCIMED_DRIVE_INCLUDED_FOLDER_ID",raising=False)
    assert TrustedCorpusDirectory.from_env().archive_verify is None
