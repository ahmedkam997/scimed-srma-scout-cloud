"""Mechanical design-specific checks for extracted data, not scientific certification.

The extracted rows must already have been screened independently. This module
never upgrades publication leads, model output or unsigned data to First Choice.
Unsupported synthesis methods remain unresolved, not forced into a wrong model.
"""
from collections import defaultdict
import math
from .adjudication import evidence, nonempty
from .opportunity_mcda import weighted_assessment

SUPPORTED = {"EFFECTIVENESS", "PROGNOSIS", "DIAGNOSTIC_ACCURACY", "NETWORK_META_ANALYSIS"}
MIN_FAMILIES = 7

def finite(value):
    return type(value) in (int, float) and math.isfinite(value)

def count(value):
    return type(value) is int and value >= 0

def norm(value):
    return str(value or "").strip().casefold()

def group_key(row, names):
    if not all(nonempty(row.get(k)) for k in names):
        return None
    return tuple(norm(row[k]) for k in names)

def connected(nodes, edges):
    seen = {next(iter(nodes))} if nodes else set()
    while True:
        new = seen | {b for a, b in edges if a in seen} | {a for a, b in edges if b in seen}
        if new == seen:
            return bool(nodes) and seen == nodes
        seen = new

def assess_design(question_type, studies, outcomes, synthesis):
    q = str(question_type).strip().upper()
    errors = []
    if q not in SUPPORTED:
        return {"status": "UNSUPPORTED_DESIGN", "blockers": ["Design-specific verifier not implemented"],
                "qualification_granted": False}
    if not isinstance(studies, list) or not isinstance(outcomes, list) or not isinstance(synthesis, dict):
        return {"status": "UNRESOLVED", "blockers": ["Invalid extraction packet"], "qualification_granted": False}
    by_id, reports = {}, set()
    permitted = {"EFFECTIVENESS": {"RCT"}, "NETWORK_META_ANALYSIS": {"RCT"},
                 "PROGNOSIS": {"COHORT", "PROSPECTIVE_COHORT", "RETROSPECTIVE_COHORT"},
                 "DIAGNOSTIC_ACCURACY": {"DTA", "COHORT", "CROSS_SECTIONAL", "CASE_CONTROL"}}[q]
    for s in studies:
        if not isinstance(s, dict):
            errors.append("Invalid study row")
            continue
        sid = s.get("study_id")
        ids = s.get("report_ids")
        if (not nonempty(sid) or sid in by_id or not isinstance(ids, list) or not ids or
            not all(nonempty(r) for r in ids) or len(set(ids)) != len(ids) or reports.intersection(ids) or
            s.get("design") not in permitted or s.get("full_text_checked") is not True or
            s.get("pico_eligible") is not True or s.get("independent_population_confirmed") is not True or
            not evidence(s.get("eligibility_evidence")) or not nonempty(s.get("independence_basis"))):
            errors.append("Study identity, design, independence or full-text eligibility unresolved: "+str(sid))
            continue
        if q in {"EFFECTIVENESS", "NETWORK_META_ANALYSIS"} and s.get("randomization_confirmed") is not True:
            errors.append("Randomization unresolved: "+sid)
            continue
        by_id[sid] = s
        reports.update(ids)
    fields = {
        "EFFECTIVENESS": ("outcome", "definition", "timepoint", "measure", "contrast"),
        "PROGNOSIS": ("factor", "scale", "reference", "outcome", "timepoint", "measure", "adjustment_set"),
        "DIAGNOSTIC_ACCURACY": ("index_test", "target_condition", "reference_standard", "threshold", "unit"),
        "NETWORK_META_ANALYSIS": ("outcome", "definition", "timepoint", "measure"),
    }[q]
    chosen = group_key(synthesis, fields)
    if not chosen or not evidence(synthesis.get("compatibility_evidence")) or not evidence(synthesis.get("method_evidence")):
        errors.append("Prespecified compatible synthesis and method evidence missing")
    groups = defaultdict(dict)
    for row in outcomes:
        if not isinstance(row, dict):
            errors.append("Invalid outcome row")
            continue
        sid = row.get("study_id")
        group = group_key(row, fields)
        if (not isinstance(sid, str) or sid not in by_id or row.get("report_id") not in by_id[sid]["report_ids"] or
            not group or not evidence(row.get("evidence"))):
            errors.append("Outcome provenance or definition unresolved: "+str(sid))
            continue
        valid = False
        if q == "PROGNOSIS":
            valid = (row["measure"] in {"LOG_HR", "LOG_OR", "LOG_RR"} and row.get("adjusted") is True
                     and finite(row.get("effect")) and finite(row.get("se")) and row["se"] > 0)
        elif q == "DIAGNOSTIC_ACCURACY":
            cells = [row.get(k) for k in ("tp", "fp", "fn", "tn")]
            valid = (all(count(x) for x in cells) and cells[0]+cells[2] > 0 and cells[1]+cells[3] > 0
                     and row.get("paired_reference_verified") is True)
        elif q == "EFFECTIVENESS":
            valid = (row["measure"] in {"LOG_HR", "LOG_OR", "LOG_RR", "MD", "SMD"} and
                     finite(row.get("effect")) and finite(row.get("se")) and row["se"] > 0)
        else:
            arms = row.get("arms")
            valid = (isinstance(arms, list) and len(arms) >= 2 and
                     all(isinstance(a, dict) and nonempty(a.get("node")) and count(a.get("n")) and
                         a["n"] > 0 and count(a.get("events")) and a["events"] <= a["n"] for a in arms)
                     and len({norm(a["node"]) for a in arms}) == len(arms) and row["measure"] in {"RR", "OR"})
        if not valid or sid in groups[group]:
            errors.append("Invalid or duplicate study outcome: "+sid)
            continue
        groups[group][sid] = row
    selected = groups.get(chosen, {})
    extractable = set().union(*(set(rows) for rows in groups.values())) if groups else set()
    if len(by_id) < MIN_FAMILIES:
        errors.append("Fewer than seven independently screened study families")
    if len(extractable) < MIN_FAMILIES:
        errors.append("Fewer than seven families with extractable outcomes")
    if len(selected) < (4 if q == "DIAGNOSTIC_ACCURACY" else 2):
        errors.append("Insufficient compatible rows for the selected synthesis")
    network = None
    if q == "NETWORK_META_ANALYSIS":
        declared = synthesis.get("nodes")
        nodes = {norm(n) for n in declared} if isinstance(declared, list) and all(nonempty(n) for n in declared) else set()
        observed, edges = set(), set()
        for row in selected.values():
            arms = sorted(norm(a["node"]) for a in row["arms"])
            observed.update(arms)
            edges.update((a,b) for i,a in enumerate(arms) for b in arms[i+1:])
        network = {"nodes": sorted(observed), "edges": sorted(edges), "connected": connected(nodes, edges)}
        if len(nodes) < 3 or observed != nodes or not network["connected"]:
            errors.append("Outcome-specific network disconnected or node coverage incomplete")
        if not evidence(synthesis.get("transitivity_evidence")) or not evidence(synthesis.get("multi_arm_method_evidence")):
            errors.append("Transitivity or multi-arm dependence assessment missing")
    if q == "DIAGNOSTIC_ACCURACY" and (not evidence(synthesis.get("threshold_method_evidence")) or not evidence(synthesis.get("dependence_evidence"))):
        errors.append("Threshold and dependence assessment missing")
    if q == "PROGNOSIS" and not evidence(synthesis.get("confounding_evidence")):
        errors.append("Adjustment compatibility and confounding assessment missing")
    return {"status": "STRUCTURALLY_READY_FOR_INDEPENDENT_REVIEW" if not errors else "UNRESOLVED",
            "question_type": q, "valid_study_rows": len(by_id), "extractable_family_rows": len(extractable),
            "selected_synthesis_family_rows": len(selected), "network": network, "blockers": errors,
            "qualification_granted": False, "scientific_truth_verified": False}

def assess_ratings(ratings, clinical_question_novelty, publication_potential):
    """Use all eight fixed weights. Never substitute preliminary/unknown ratings."""
    assessment = weighted_assessment(ratings)
    blockers = []
    domains = assessment["domains"]
    for k in ("clinical_importance", "research_gap_novelty", "information_gain", "editorial_relevance"):
        d = domains[k]
        if d["status"] != "ADJUDICATED_INPUT" or d["rating"] < 4:
            blockers.append(k + " below 4/5 or unadjudicated")
    for label, value in (("clinical_question_novelty", clinical_question_novelty),
                         ("publication_potential", publication_potential)):
        if not finite(value) or not 4 <= value <= 5:
            blockers.append(label + " below 4/5 or invalid")
    score = assessment["publication_oriented_score"]
    if score is None or score < 75:
        blockers.append("Balanced eight-domain MCDA below 75/100 or incomplete")
    return {"ratings_ready": not blockers, "blockers": blockers, "assessment": assessment,
            "qualification_granted": False}
