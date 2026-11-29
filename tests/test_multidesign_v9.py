from scimed_scout.ai.models import normalize_question_type
from scimed_scout.ai.discovery import build_discovery_prompt
from scimed_scout.designs import ReviewQuestionType, SynthesisMode, StudyDesignFamily, StudyDesignProfile, recommended_appraisal_tool
from scimed_scout.discovery.evidence_first import _design_allowed
from scimed_scout.discovery.rct_first import should_route
from scimed_scout.verification.policy import policy_for_question_type

def test_explicit_network_scope():
    assert normalize_question_type("NMA") == "NETWORK_META_ANALYSIS"
    assert normalize_question_type("Network meta-analysis") == "NETWORK_META_ANALYSIS"
    assert SynthesisMode.NETWORK_META_ANALYSIS.value == "NETWORK_META_ANALYSIS"
    assert _design_allowed("NETWORK_META_ANALYSIS", "RCT_CUE")
    assert not _design_allowed("NETWORK_META_ANALYSIS", "OBSERVATIONAL_CUE")
    assert not should_route("Cardiology", "NETWORK_META_ANALYSIS")
    assert policy_for_question_type("NETWORK_META_ANALYSIS").require_pipeline_source
    assert "transitivity" in build_discovery_prompt(specialty="Cardiology", question_types=["NETWORK_META_ANALYSIS"])

def test_existing_routes_and_specialist_guidance():
    assert should_route("Cardiology", "ALL")
    assert should_route("Cardiology", "EFFECTIVENESS")
    for scope, cue, term in [("PROGNOSIS", "OBSERVATIONAL_CUE", "QUIPS"), ("DIAGNOSTIC_ACCURACY", "DTA_CUE", "TP/FP/FN/TN")]:
        assert not should_route("Cardiology", scope)
        assert _design_allowed(scope, cue)
        assert term in build_discovery_prompt(specialty="Cardiology", question_types=[scope])
    p = StudyDesignProfile(ReviewQuestionType.PROGNOSIS, SynthesisMode.PROGNOSTIC_META_ANALYSIS, StudyDesignFamily.COHORT, "cohort")
    assert "QUIPS" in recommended_appraisal_tool(p)


def test_specialist_generation_rejects_wrong_scope(tmp_path):
    import json
    import pytest
    from scimed_scout.ai import StaticAIProvider, CandidateDiscoveryService
    from scimed_scout.storage import ProjectRecord, SQLiteLedger
    payload = {"candidates":[{"title":"A single treatment comparison","question_type":"EFFECTIVENESS","review_question":"A vs B?","population":"Adults","intervention_exposure_index_test":"A","comparator_reference":"B","outcomes":["Mortality"],"eligible_designs":["RCT"]}]}
    with SQLiteLedger(tmp_path / "scope.sqlite3") as ledger:
        ledger.upsert_project(ProjectRecord("P1","Cardiology"))
        service = CandidateDiscoveryService(StaticAIProvider(json.dumps(payload)),ledger)
        with pytest.raises(RuntimeError, match="no complete candidate JSON"):
            service.generate_and_store(project_id="P1",specialty="Cardiology",question_types=["NETWORK_META_ANALYSIS"],count=1)
        assert any("outside the requested specialist scope" in warning for warning in service.generation_warnings)
