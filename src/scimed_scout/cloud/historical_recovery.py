"""Owner-scoped, bounded cross-run RCT recovery.

Historical source logs retain their original dates. Only worker-authored,
collision-safe provisional checkpoints with an exact unchanged PICO are
reused. Prior signatures and decisions never authorize a new job. Legacy
checkpoints supply search hypotheses only, and must be searched afresh.
"""
from __future__ import annotations
from copy import deepcopy
from datetime import datetime

VERSION="CROSS_RUN_RCT_RECOVERY_V1"
MAX_DEPTH=2
MAX_PLAN=5
ALLOWED_REASONS={"MANDATORY_SOURCE_COVERAGE","COMPETITOR_BACKLOG","SCORING_UNFINISHED","OA_EVIDENCE_BACKLOG"}
SCOPE=("title","specialty","question_type","population","intervention_exposure_index_test",
       "comparator_reference","outcomes","eligible_designs")

def _n(value):
    return value if type(value) is int and value>=0 else 0

def _stamp(row):
    try:
        return datetime.fromisoformat(str(row["completed_at"]).replace("Z","+00:00")).timestamp()
    except (KeyError,ValueError,TypeError,OverflowError):
        return 0

def rank_history(reports, *, limit=MAX_PLAN):
    """Latest snapshot per candidate; machine recovery is not qualification."""
    if type(limit) is not int or not 1<=limit<=MAX_PLAN:raise ValueError("invalid history limit")
    seen=set();ranked=[]
    for report in sorted(reports,key=lambda r:(_stamp(r),str(r.get("id",""))),reverse=True):
        source=report.get("id")
        if not isinstance(source,str) or not source or report.get("mode")!="RCT_FIRST_V1":continue
        reasons={r.get("candidate_id"): sorted(set(r.get("reasons") or []) & ALLOWED_REASONS)
                 for r in report.get("resume_queue") or [] if isinstance(r,dict)}
        topics={r.get("candidate_id"):r for r in report.get("topic_history") or [] if isinstance(r,dict)}
        for audit in report.get("candidate_audits") or []:
            if not isinstance(audit,dict):continue
            cid=audit.get("candidate_id")
            if not isinstance(cid,str) or not cid or cid in seen:continue
            seen.add(cid)
            if audit.get("status")!="PROVISIONAL_BACKUP" or not reasons.get(cid) or cid not in topics:continue
            scope={k:topics[cid].get(k) for k in SCOPE}
            if any(not isinstance(scope[k],str) or not scope[k].strip() for k in SCOPE[:6]):continue
            if any(not isinstance(scope[k],list) or not scope[k] for k in SCOPE[6:]):continue
            depth=_n((audit.get("cross_run_recovery") or {}).get("depth"))
            if depth>=MAX_DEPTH:continue
            family=audit.get("rct_first_final_audit") or {}
            joint=_n(family.get("joint_comparison_pico_family_leads")) if "joint_comparison_pico_family_leads" in family else min(_n(family.get("family_leads")),_n(audit.get("pico_design_family_leads")))
            route=(audit.get("review_opportunity") or {}).get("route","UNRESOLVED")
            score=(audit.get("scorecard") or {}).get("publication_oriented_score")
            score=score if type(score) in (int,float) and 0<=score<=100 else None
            if joint<7 and "MANDATORY_SOURCE_COVERAGE" not in reasons[cid]:continue
            promising=route in {"NOVEL_REVIEW_ASSESSMENT","UPDATE_SIGNAL","CORRECTIVE_SIGNAL","UPDATE_AND_CORRECTIVE_SIGNAL"}
            key=(joint>=7,promising,not audit.get("coverage_blockers"),score is not None and score>=75,
                 min(joint,7),score if score is not None else -1,-depth,_stamp(report))
            ranked.append((key,cid,{"source_job_id":source,"candidate_id":cid,"scope":scope,
                "reasons":reasons[cid],"depth":depth,"family_leads_not_confirmed_trials":joint,
                "opportunity_route_not_confirmed":route,"preliminary_score_not_final":score,
                "qualification_granted":False}))
    ranked.sort(key=lambda x:(tuple(-float(v) for v in x[0]),x[1]))
    return [x[2] for x in ranked[:limit]]

def prepare(plan, audit, job_id):
    """Return fresh seed and optional re-bound provisional audit. No writes."""
    if not isinstance(audit,dict) or audit.get("version")!=1:raise ValueError("invalid historical audit")
    old=plan["source_job_id"];cid=plan["candidate_id"]
    raw=audit["candidate"];res=audit["result"]
    if (old==job_id or raw.get("project_id")!=old or raw.get("candidate_id")!=cid
            or res.get("candidate_id")!=cid or raw.get("status")!="PROVISIONAL_BACKUP"
            or res.get("candidate_status")!="PROVISIONAL_BACKUP"):
        raise ValueError("historical candidate scope/status mismatch")
    if any(raw.get(k)!=plan["scope"][k] for k in SCOPE):raise ValueError("historical PICO changed")
    if _n(plan.get("depth"))>=MAX_DEPTH:raise ValueError("historical recovery limit reached")
    meta=raw.get("metadata") or {};rct=meta.get("rct_first") or {}
    if _n((meta.get("cross_run_recovery") or {}).get("depth"))!=_n(plan.get("depth")):
        raise ValueError("historical recovery depth mismatch")
    if (not rct.get("shortlist_eligible") or _n(rct.get("family_leads"))<7
            or not isinstance(rct.get("pair"),(tuple,list)) or len(rct["pair"])<2
            or not isinstance(rct.get("comparison_records"),list) or not rct["comparison_records"]):
        raise ValueError("no reusable source-linked RCT seed")
    marker={"version":VERSION,"source_job_id":old,"depth":_n(plan.get("depth"))+1,
            "historical_reasons":list(plan["reasons"]),"qualification_granted":False}
    # Candidate seed carries no scientific verdict, no signatures, no prior
    # coverage clearance, and no decision from an earlier project.
    seed=deepcopy(raw);seed["project_id"]=job_id;seed["status"]="DISCOVERED"
    seed["metadata"]={"rct_first":deepcopy(rct),"evidence_preflight":deepcopy(meta.get("evidence_preflight") or {}),
                      "cross_run_recovery":marker}
    from .checkpoints import payload_identity_uncertain
    if (audit.get("evidence_identity_schema")!=4 or audit.get("legacy_evidence_collision_risk") is not False
            or payload_identity_uncertain(audit)):
        marker["mode"]="FRESH_RETRIEVAL_LEGACY"
        return seed,None
    for row in audit.get("search_log",[]):
        if row.get("project_id")!=old or row.get("candidate_id")!=cid:raise ValueError("historical search scope mismatch")
    for row in audit.get("evidence",[]):
        if row.get("candidate_id",cid)!=cid:raise ValueError("historical evidence scope mismatch")
    for row in audit.get("queries",[]):
        if row.get("project_id",old)!=old or row.get("candidate_id",cid)!=cid:raise ValueError("historical query scope mismatch")
    marker["mode"]="REUSE_VERIFIED_IDENTITY_CHECKPOINT"
    copied=deepcopy(audit)
    copied["candidate"]["project_id"]=job_id
    copied["candidate"]["metadata"].pop("scientific_verification_v2",None)
    copied["candidate"]["metadata"]["cross_run_recovery"]=deepcopy(marker)
    copied["candidate"]["metadata"]["discovery_scoring_preliminary_only"]=True
    copied["result"]["final_gate_result"]={}
    copied["decisions"]=[]
    for row in copied.get("search_log",[]):row["project_id"]=job_id
    for row in copied.get("queries",[]):
        if "project_id" in row:row["project_id"]=job_id
    return seed,copied

def select_recovery(job,store,existing_ids,*,check=lambda:None):
    """One historical candidate per new, explicitly requested job."""
    if not callable(getattr(store,"recent_recovery_reports",None)) or not callable(getattr(store,"load_owner_recovery_checkpoint",None)):
        return None,None,{"status":"NOT_CONFIGURED","selected":None,"plan":[]}
    try:
        plans=rank_history(store.recent_recovery_reports(job))
    except (RuntimeError,ValueError,TypeError,KeyError,AttributeError) as exc:
        return None,None,{"status":"HISTORY_UNAVAILABLE","error_type":type(exc).__name__,"selected":None,"plan":[]}
    errors=[]
    for plan in plans:
        if plan["candidate_id"] in existing_ids:continue
        check()
        try:
            audit=store.load_owner_recovery_checkpoint(job,plan["source_job_id"],"rct-first:audit:v1:"+plan["candidate_id"])
            seed,checkpoint=prepare(plan,audit,job.id)
        except (RuntimeError,ValueError,TypeError,KeyError,AttributeError) as exc:
            errors.append({"candidate_id":plan["candidate_id"],"error_type":type(exc).__name__})
            continue
        return seed,checkpoint,{"status":"SELECTED","plan":plans,"selected":seed["metadata"]["cross_run_recovery"],"unresolved":errors}
    return None,None,{"status":"NO_RECOVERABLE_CHECKPOINT","plan":plans,"selected":None,"unresolved":errors}
