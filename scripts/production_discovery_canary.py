"""One ordinary owner-scoped production discovery; reuse the existing REST canary.
No privileged writes, no automatic resume, no qualification overrides.
"""
import json,time
from pathlib import Path
from scripts import production_resume_canary as api

OUT=Path("production-discovery-canary.json")
TERMINAL={"COMPLETED","FAILED","CANCELLED"}

def summarize(row):
    result=row.get("result_json") or {}
    summary=result.get("run_summary") or {}
    pkg=result.get("package") or {}
    policy=pkg.get("selection_policy") or {}
    audits=summary.get("candidate_audits") or []
    # Output only aggregate metrics from the isolated job, not raw evidence,
    # owner tokens, other users' data, or raw response bodies.
    return {"job_status":row.get("status"),"mode":summary.get("mode"),
      "generated":summary.get("generated_candidates"),"verified":summary.get("verified_candidates"),
      "first_choice_count":len(pkg.get("options") or []),
      "provisional_count":len(pkg.get("provisional_options") or []),
      "selection_policy_shortfall":policy.get("shortfall"),
      "resume_eligible":summary.get("resume_eligible"),
      "audit_count":len(audits),
      "candidate_audits":[{"candidate_status":a.get("status") or a.get("candidate_status"),
          "pending":a.get("pending") or [],
          "coverage_blockers":a.get("coverage_blockers"),"source_statuses":a.get("source_statuses"),
          "scorecard":{k:v for k,v in (a.get("scorecard") or {}).items() if k in ("publication_potential","overall_novelty","new_information_gain")}} for a in audits],
      "has_full_report":bool(pkg and summary),
      "cross_run_recovery_status":(summary.get("cross_run_recovery") or {}).get("status")}

def main():
    out={"schema":"SCIMED_PROSPECTIVE_PRODUCTION_CANARY_V1","isolated_owner":True,"state":"STARTED","events":[]}
    start=time.monotonic()
    def save(**kwargs):
        out.update(kwargs);out["elapsed_seconds"]=round(time.monotonic()-start,2)
        OUT.write_text(json.dumps(out,indent=2)+"\n")
        print("PRODUCTION_CANARY",json.dumps({k:v for k,v in out.items() if k!="events"}),flush=True)
    save()
    try:
        # Same specialty, question type and deep budget as existing RCT canary.
        rows=api.api("/rest/v1/discovery_jobs?select=id,status",{"specialty":"Cardiology","question_type":"ALL",
          "candidate_count":4,"final_options":2,"min_verify":3,"max_verify":3,"limit_per_query":12,"revisit_days":30},True)
        job=rows[0]["id"];save(state="QUEUED",job_id=job)
        # RLS test without revealing either token.
        foreign=api.api("/rest/v1/discovery_jobs?id=eq."+job+"&select=id",owner=api.secrets.token_hex(32))
        if foreign!=[]:raise RuntimeError("isolated owner contract failed")
        save(foreign_owner_denied=True)
        api.wake(job)
        out["events"].extend(api.out["events"])
        previous=None
        deadline=time.monotonic()+1500
        while time.monotonic()<deadline:
            row=api.read(job)
            key=(row.get("status"),row.get("stage"))
            if key!=previous:
                out["events"].append({"status":key[0],"stage":key[1]});save(state="OBSERVED_"+str(key[0]));previous=key
            if row.get("status") in TERMINAL:break
            time.sleep(20)
        row=api.read(job);summary=summarize(row)
        # Scientific readiness is never inferred from successful execution.
        ok=row.get("status")=="COMPLETED" and summary["has_full_report"] and summary["mode"]=="RCT_FIRST_V1"
        save(state="END_TO_END_REPORT_OBSERVED" if ok else "END_TO_END_UNRESOLVED",result=summary)
        if not ok:raise SystemExit(1)
    except Exception as exc:
        save(state="CANARY_UNRESOLVED",error_type=type(exc).__name__);raise SystemExit(1)
if __name__=="__main__":main()
