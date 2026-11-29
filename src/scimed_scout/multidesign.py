"""Design-specific discovery guidance; never a verified eligibility decision."""
from __future__ import annotations
from typing import Iterable

_GUIDANCE = {
    "PROGNOSIS": "Use PROGNOSIS for prognostic factor questions: PICOTS, baseline factor definition and scale, outcome and time horizon, prospective/retrospective cohorts, adjusted HR/OR/RR with uncertainty and covariates, cohort overlap, QUIPS. Do not confuse with prediction-model validation or etiologic causation.",
    "DIAGNOSTIC_ACCURACY": "Use DIAGNOSTIC_ACCURACY: target condition, population, named index test, valid reference standard, thresholds, paired TP/FP/FN/TN, unit and dependence, QUADAS-3; consider bivariate/HSROC only when feasible. Do not require RCTs.",
    "NETWORK_META_ANALYSIS": "Use exact question_type NETWORK_META_ANALYSIS for a multi-intervention RCT network. Include at least three prespecified clinically comparable intervention nodes in intervention/comparator fields and separate search terms for direct comparison pairs; search all network edges. Evaluate outcome-specific connectivity, effect modifiers/transitivity, multi-arm trials, RoB 2 and CINeMA. Bibliographic cues are not verified edges or proof of transitivity.",
}

def design_guidance(question_types: Iterable[str]) -> str:
    keys = {str(q).strip().upper() for q in question_types}
    if not keys or "ALL" in keys:
        return " ".join(_GUIDANCE.values())
    return " ".join(_GUIDANCE[q] for q in sorted(keys) if q in _GUIDANCE) or "Use the existing question-specific eligibility rules."
