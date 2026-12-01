"""Conservative RCT update/correction qualification subgate.

Only compatible parallel individually randomized pairwise common-effect
analyses are currently supported. No extrapolation to DTA, NMA, sparse events,
random-effects baselines, or other correction types. The independently
adjudicated clinical importance threshold is in the original effect scale.
Mechanical reproduction is not independent confirmation of scientific truth.
"""
from datetime import date
import math
import re
from .adjudication import evidence, nonempty
from .scientific_verification_v2 import source_linked
from .review_opportunity import date_bounds
from .strict_design_readiness import finite, group_key

FIELDS=("outcome","definition","timepoint","measure","contrast")
SUPPORTED={"LOG_HR","LOG_OR","LOG_RR","MD","SMD"}

def linked(e,record):
    return any(source_linked(e,r) for r in [record,*record.get("source_variants",[])])

def pool(rows):
    if len(rows)<2 or len({r["study_id"] for r in rows})!=len(rows):
        raise ValueError("insufficient or duplicate compatible rows")
    if any(not finite(r.get("effect")) or not finite(r.get("se")) or r["se"]<=0 for r in rows):
        raise ValueError("invalid extracted effect or SE")
    w=[1/r["se"]**2 for r in rows]
    total=math.fsum(w)
    effect=math.fsum(a*r["effect"] for a,r in zip(w,rows))/total
    se=math.sqrt(1/total)
    q=math.fsum(a*(r["effect"]-effect)**2 for a,r in zip(w,rows))
    return {"k":len(rows),"effect":effect,"se":se,"ci95":[effect-1.95996398454*se,effect+1.95996398454*se],
            "q":q,"i2":max(0,1-(len(rows)-1)/q)*100 if q else 0.0,
            "method":"COMMON_EFFECT_INVERSE_VARIANCE"}

def check(data,primary,competitors,reviewers):
    route=data["route"]
    errors=[]; audits=[]
    def fail(message):errors.append(message)
    if route not in {"UPDATE","CORRECTIVE"} or data.get("question_type")!="EFFECTIVENESS":
        return {"blockers":["Update/correction route not yet validated for this design"],"audits":[]}
    synthesis=data.get("synthesis") or {}
    group=group_key(synthesis,FIELDS)
    if (not group or synthesis.get("measure") not in SUPPORTED or
        synthesis.get("model")!="COMMON_EFFECT_INVERSE_VARIANCE" or
        synthesis.get("parallel_individual_randomization") is not True or
        not evidence(synthesis.get("common_effect_justification"))):
        return {"blockers":["Unsupported synthesis or missing source-backed common-effect justification"],"audits":[]}
    studies={s["study_id"]:s for s in data["studies"]}
    selected=[r for r in data["outcomes"] if group_key(r,FIELDS)==group]
    try: combined=pool(selected)
    except (ValueError,ArithmeticError,KeyError,TypeError):
        return {"blockers":["Compatible quantitative synthesis cannot be reproduced"],"audits":[]}
    overlap=[r for r in data["competitor_decisions"] if r.get("decision")!="NON_OVERLAP"]
    expected="UPDATE_REQUIRED" if route=="UPDATE" else "CORRECTION_REQUIRED"
    if not overlap or any(r.get("decision")!=expected or competitors.get(r.get("record_id"),{}).get("kind")!="REVIEW" for r in overlap):
        fail("All material published competitors must support the same route; overlapping registrations remain blockers")
    items=data.get("update_or_correction_audits")
    if not isinstance(items,list) or not all(isinstance(a,dict) and isinstance(a.get("reviewers"),list) and set(a["reviewers"])==set(reviewers) for a in items):
        return {"blockers":[*errors,"Missing independently approved route audits"],"audits":[]}
    indexed={a.get("record_id"):a for a in items}
    if len(indexed)!=len(items) or set(indexed)!={d.get("record_id") for d in overlap}:
        fail("Exactly one audit is required for each material review")
    for d in overlap:
        rid=d.get("record_id")
        a=indexed.get(rid,{})
        record=competitors.get(rid,{})
        try:
            if (record.get("kind")!="REVIEW" or d.get("decision")!=expected or
                record.get("identifier_conflict") is True or d.get("full_text_checked") is not True or
                d.get("scope_verified") is not True or
                a.get("baseline_inventory_complete") is not True or a.get("inclusion_crosswalk_verified") is not True or
                not linked(a.get("baseline_evidence"),record) or not linked(a.get("inclusion_list_evidence"),record) or
                not evidence(a.get("clinical_threshold_evidence")) or not evidence(a.get("impact_evidence")) or
                a.get("baseline_model")!="COMMON_EFFECT_INVERSE_VARIANCE" or
                group_key(a.get("synthesis_group") or {},FIELDS)!=group):
                fail("Review scope, baseline inclusion list, model or clinical impact unresolved: "+str(rid));continue
            raw=d.get("last_search_date")
            cutoff=date_bounds(raw)
            cutoff_e=a.get("search_cutoff_evidence")
            if (not cutoff or cutoff[1]>date.today() or not linked(cutoff_e,record) or
                str(raw).casefold() not in cutoff_e["excerpt"].casefold() or
                not re.search(r"\bsearch(?:ed|es|ing)?\b",cutoff_e["excerpt"],re.I)):
                fail("Actual source-linked search cutoff unresolved: "+rid);continue
            ids=d.get("included_study_ids")
            if (not isinstance(ids,list) or len(ids)<2 or len(set(ids))!=len(ids) or not set(ids)<=set(studies)):
                fail("Outcome-level baseline study crosswalk unresolved: "+rid);continue
            baseline=[o for o in selected if o["study_id"] in ids]
            if {o["study_id"] for o in baseline}!=set(ids):
                fail("Baseline outcomes incomplete: "+rid);continue
            added=[];changed=[]
            if route=="UPDATE":
                added=[o for o in selected if o["study_id"] not in ids]
                if not added:
                    fail("No additional independent study in selected synthesis: "+rid);continue
                if any(not (b:=date_bounds(studies[o["study_id"]].get("first_report_date"))) or
                    b[0]<=cutoff[1] or b[1]>date.today() or
                    not evidence(studies[o["study_id"]].get("first_report_date_evidence")) or
                    str(studies[o["study_id"]].get("first_report_date")).casefold() not in studies[o["study_id"]]["first_report_date_evidence"]["excerpt"].casefold() or
                    not any(source_linked(studies[o["study_id"]].get("first_report_date_evidence"),primary[p])
                        for p in studies[o["study_id"]]["report_ids"] if p in primary)
                    for o in added):
                    fail("Post-cutoff first-report chronology or family identity unresolved: "+rid);continue
                old=pool(baseline)
            else:
                if a.get("correction_type")!="INCORRECT_EFFECT_OR_VARIANCE_EXTRACTION" or set(ids)!={o["study_id"] for o in selected}:
                    fail("Unsupported correction type or different study set: "+rid);continue
                original=a.get("original_analysis_rows")
                if (not isinstance(original,list) or len(original)!=len(ids) or
                    not all(isinstance(o,dict) and group_key(o,FIELDS)==group and linked(o.get("evidence"),record) for o in original) or
                    {o["study_id"] for o in original}!=set(ids)):
                    fail("Source-linked original analysis rows missing: "+rid);continue
                corrected={o["study_id"]:o for o in selected}
                changed=[o["study_id"] for o in original if abs(o["effect"]-corrected[o["study_id"]]["effect"])>1e-8 or
                         abs(o["se"]-corrected[o["study_id"]]["se"])>1e-8]
                if not changed or not evidence(a.get("verified_flaw_evidence")) or not evidence(a.get("correction_method_evidence")):
                    fail("Verified extraction discrepancy or correction evidence missing: "+rid);continue
                old=pool(original)
            published=a.get("published_common_effect") or {}
            if (not finite(published.get("effect")) or not finite(published.get("se")) or published["se"]<=0 or
                not linked(published.get("evidence"),record) or abs(old["effect"]-published["effect"])>0.001 or abs(old["se"]-published["se"])>0.001):
                fail("Published baseline not reproduced to 0.001 on declared scale: "+rid);continue
            threshold=a.get("minimum_important_effect_change")
            change=abs(combined["effect"]-old["effect"])
            if not finite(threshold) or threshold<=0 or change<threshold:
                fail("Predeclared clinically important effect change not demonstrated: "+rid);continue
            audits.append({"record_id":rid,"route":route,"cutoff_end":str(cutoff[1]),"baseline":old,"new":combined,
                "new_study_ids":[o["study_id"] for o in added],"corrected_study_ids":changed,
                "absolute_effect_change":change,"minimum_important_effect_change":threshold,
                "descriptive_variance_reduction":1-(combined["se"]/old["se"])**2})
        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):
            fail("Invalid or incomplete route evidence: "+str(rid))
    return {"blockers":errors,"audits":audits,"qualification_granted":False}
