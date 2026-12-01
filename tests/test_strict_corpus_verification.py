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

def test_signed_synthetic_positive_and_missing_archive_negative():
    packet,data,coverage,policy=fixture()
    result=evaluate(packet,sign(data),KEYS,coverage,policy,archive_verify=lambda row: True)
    assert result["qualification_granted"], result["blockers"]
    assert result["confirmed_independent_study_count"]==7
    assert result["verified_pdf_count"]==7
    assert len(result["gate_result"]["gates"])==15
    assert result["gate_result"]["gates"][1]["requirement"] == ">= 7"
    assert result["gate_result"]["gates"][5]["requirement"] == ">= 4/5"
    assert result["balanced_mcda"]["publication_oriented_score"]==80
    assert not evaluate(packet,sign(data),KEYS,coverage,policy)["qualification_granted"]
    assert not evaluate(packet,sign(data),KEYS,coverage,policy,archive_verify=lambda row: False)["qualification_granted"]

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
