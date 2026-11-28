"""Prioritize saved RCT dossiers for independent verification, never auto-GO.

No AI or network calls. Existing coverage and competitor judgments remain
unchanged. Repeated jobs are snapshots, not independent evidence.
"""
from __future__ import annotations
from datetime import datetime, timezone
from .adjudication import validate

VERSION="SCIENTIFIC_RECOVERY_V1"

def _timestamp(package):
    try:
        d=datetime.fromisoformat(str(package.get("generated_at","")).replace("Z","+00:00"))
        return d.timestamp() if d.tzinfo else d.replace(tzinfo=timezone.utc).timestamp()
    except (ValueError,TypeError,OverflowError):
        return 0

def _n(value):
    return value if type(value) is int and value>=0 else 0

def _scope(dossier):
    q=dossier.get("scientific_question") or {}
    def norm(v):
        return " ".join(str(v or "").casefold().split())
    return tuple(norm(q.get(k)) for k in ("population","intervention_exposure_index_test","comparator_reference")) + (tuple(sorted(norm(v) for v in q.get("outcomes",[]))),tuple(sorted(norm(v) for v in q.get("eligible_designs",[]))))

def build_recovery_plan(reports, *, limit=5):
    if type(limit) is not int or not 1<=limit<=12:
        raise ValueError("recovery limit must be 1..12")
    snapshots={};conflicts=set();terminal={};missing=[];invalid=[];seen=0
    for report in reports:
        package=report.get("package",report)
        stamp=_timestamp(package)
        for c in package.get("options",[]):
            if c.get("candidate_id"):
                terminal[c["candidate_id"]]=max(stamp,terminal.get(c["candidate_id"],0))
        for c in package.get("provisional_options",[]):
            cid=c.get("candidate_id")
            if not isinstance(cid,str) or not cid:
                continue
            seen+=1
            d=c.get("research_dossier") or {}
            packet=d.get("study_centric_adjudication")
            if not isinstance(packet,dict) or packet.get("candidate_id")!=cid:
                missing.append(cid);continue
            if not (d.get("rct_first_seed") or d.get("rct_first_final_audit")):
                continue
            scope=_scope(d)
            if cid in snapshots and scope!=snapshots[cid][1]:
                conflicts.add(cid);continue
            if cid not in snapshots or stamp>snapshots[cid][0]:
                snapshots[cid]=(stamp,scope,c,d,packet)
    rows=[]
    for cid,(_,scope,c,d,packet) in snapshots.items():
        if cid in conflicts or terminal.get(cid,-1)>=snapshots[cid][0]:
            continue
        quality=d.get("verification_and_quality") or {}
        source_blockers=list(c.get("source_blockers") or quality.get("source_blockers") or [])
        audit=d.get("rct_first_final_audit") or {}
        counts=d.get("bibliographic_counts_not_verified_eligible_studies") or {}
        pico=counts.get("pico_design_audit") or {}
        families=_n(audit.get("joint_comparison_pico_family_leads")) if "joint_comparison_pico_family_leads" in audit else min(_n(audit.get("family_leads")),_n(pico.get("pico_design_family_leads")))
        opportunity=d.get("review_opportunity") or {}
        route=opportunity.get("route","UNRESOLVED")
        score=(quality.get("preliminary_scoring") or {}).get("publication_oriented_score")
        score=score if type(score) in (int,float) and 0<=score<=100 else None
        try:
            mechanical=validate(packet,packet["submission_template"])
        except (ValueError,KeyError,TypeError):
            invalid.append(cid);continue
        tasks=[]
        if source_blockers:
            tasks.append({"task":"RECOVER_SOURCE_COVERAGE","blockers":source_blockers})
        competitors=quality.get("competing_review_screening") or {}
        if mechanical["competitors_pending"]:
            tasks.append({"task":"ASSESS_COMPETITOR_BACKLOG","count":mechanical["competitors_pending"]})
        if route in ("UPDATE_SIGNAL","CORRECTIVE_SIGNAL","UPDATE_AND_CORRECTIVE_SIGNAL","OVERLAP_NEEDS_ADJUDICATION","OVERLAP_NO_POST_CUTOFF_SIGNAL"):
            tasks.append({"task":"VERIFY_REVIEW_CUTOFF_AND_INCREMENTAL_VALUE","route":route})
        if families<7:
            tasks.append({"task":"RECOVER_COMPARISON_LINKED_TRIALS","family_leads":families,"not_eligible_trial_count":True})
        tasks.extend(mechanical["recovery_tasks"])
        # Preliminary scores never grant or deny qualification. Favor adequate
        # observed comparison leads and complete access before spending on
        # uncertain, heavily competing drafts.
        key=(families>=7,not source_blockers,score is not None and score>=75,
             route in ("NOVEL_REVIEW_ASSESSMENT","UPDATE_SIGNAL","CORRECTIVE_SIGNAL","UPDATE_AND_CORRECTIVE_SIGNAL"),
             min(families,7),score if score is not None else -1,-mechanical["competitors_pending"])
        rows.append((key,cid,{"candidate_id":cid,"title":c.get("title",""),"family_leads_not_confirmed_trials":families,
            "preliminary_score_not_final":score,"source_blockers":source_blockers,
            "opportunity_route_not_confirmed":route,"tasks":tasks,
            "confirmed_independent_eligible_trials":None,"qualification_granted":False}))
    rows.sort(key=lambda x:(tuple(-v for v in x[0]),x[1]))
    return {"version":VERSION,"snapshot_rows_seen":seen,"unique_packet_candidates":len(snapshots),
        "scope_conflicts":sorted(conflicts),"missing_or_invalid_packets":sorted((set(missing)-set(snapshots))|set(invalid)),
        "eligible_for_recovery_count":len(rows),"selected":[r[2] for r in rows[:limit]],
        "deferred_candidate_ids":[r[1] for r in rows[limit:]],
        "qualification_granted":False,"scope":"RECOVERY_PRIORITY_ONLY_NOT_SCIENTIFIC_APPROVAL"}
