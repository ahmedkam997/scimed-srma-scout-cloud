from copy import deepcopy
from scimed_scout.discovery.strict_design_readiness import assess_design, assess_ratings
from scimed_scout.discovery.opportunity_mcda import WEIGHTS

E = {"url": "https://example.invalid/source", "locator": "Table 1", "excerpt": "synthetic fixture"}

def fixture(design, fields):
    studies = [{"study_id": str(i), "report_ids": ["PubMed:"+str(i)], "design": design,
                "full_text_checked": True, "pico_eligible": True, "independent_population_confirmed": True,
                "randomization_confirmed": design == "RCT", "eligibility_evidence": E,
                "independence_basis": "synthetic independent cohorts"} for i in range(7)]
    rows = [{**fields, "study_id": str(i), "report_id": "PubMed:"+str(i), "evidence": E} for i in range(7)]
    return studies, rows

def test_prognostic_adjusted_data_and_no_qualification():
    fields = {"factor": "sex", "scale": "binary", "reference": "male", "outcome": "death",
              "timepoint": "1 year", "measure": "LOG_HR", "adjustment_set": "age, stage",
              "adjusted": True, "effect": 0.1, "se": 0.1}
    studies, rows = fixture("COHORT", fields)
    synthesis = {**fields, "compatibility_evidence": E, "method_evidence": E, "confounding_evidence": E}
    result = assess_design("PROGNOSIS", studies, rows, synthesis)
    assert result["status"] == "STRUCTURALLY_READY_FOR_INDEPENDENT_REVIEW"
    assert result["qualification_granted"] is False
    rows[0]["adjusted"] = False
    assert assess_design("PROGNOSIS", studies, rows, synthesis)["status"] == "UNRESOLVED"

def test_dta_wrong_denominators_and_duplicate_reports():
    fields = {"index_test": "strain", "target_condition": "HFpEF", "reference_standard": "invasive",
              "threshold": "10%", "unit": "patient", "tp": 10, "fp": 2, "fn": 2, "tn": 10,
              "paired_reference_verified": True}
    studies, rows = fixture("DTA", fields)
    synthesis = {**fields, "compatibility_evidence": E, "method_evidence": E,
                 "threshold_method_evidence": E, "dependence_evidence": E}
    assert assess_design("DIAGNOSTIC_ACCURACY", studies, rows, synthesis)["status"].startswith("STRUCTURALLY")
    rows[0]["fp"] = -1
    assert assess_design("DIAGNOSTIC_ACCURACY", studies, rows, synthesis)["status"] == "UNRESOLVED"
    rows[0]["fp"] = 2
    studies[1]["report_ids"] = studies[0]["report_ids"]
    assert assess_design("DIAGNOSTIC_ACCURACY", studies, rows, synthesis)["status"] == "UNRESOLVED"

def test_nma_connectivity_is_outcome_specific():
    fields = {"outcome": "death", "definition": "all cause", "timepoint": "1 year", "measure": "RR"}
    studies, rows = fixture("RCT", fields)
    for i, row in enumerate(rows):
        row["arms"] = [{"node": n, "n": 100, "events": 5} for n in (["A", "B"] if i < 4 else ["B", "C"])]
    synthesis = {**fields, "nodes": ["A", "B", "C"], "compatibility_evidence": E, "method_evidence": E,
                 "transitivity_evidence": E, "multi_arm_method_evidence": E}
    result = assess_design("NETWORK_META_ANALYSIS", studies, rows, synthesis)
    assert result["network"]["connected"] and result["status"].startswith("STRUCTURALLY")
    synthesis["nodes"].append("D")
    assert assess_design("NETWORK_META_ANALYSIS", studies, rows, synthesis)["status"] == "UNRESOLVED"

def test_strict_eight_domain_mcda():
    ratings = {k: {"rating": 4, "status": "ADJUDICATED", "rationale": "fixture", "source_urls": ["https://example.invalid/source"]} for k in WEIGHTS}
    result = assess_ratings(ratings, 4, 4)
    assert result["ratings_ready"] and result["assessment"]["publication_oriented_score"] == 80
    assert result["qualification_granted"] is False
    ratings["research_gap_novelty"]["rating"] = 3
    assert not assess_ratings(ratings, 4, 4)["ratings_ready"]
    ratings["research_gap_novelty"]["rating"] = 4
    del ratings["operational_feasibility"]
    assert not assess_ratings(ratings, 4, 4)["ratings_ready"]
