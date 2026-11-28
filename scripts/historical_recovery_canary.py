"""Read-only production history and checkpoint transport control.

Uses existing worker credential. No database writes; prints only counts.
Never include owner hashes, research questions, raw records or job IDs in logs.
"""
import json,os,re,uuid
from pathlib import Path
from scimed_scout.cloud.supabase import SupabaseJobStore,DiscoveryJob
from scimed_scout.cloud.historical_recovery import rank_history,select_recovery

def main():
    config=Path("web/config.js").read_text()
    url=re.search(r'supabaseUrl:\s*"([^"]+)"',config).group(1)
    key=re.search(r'supabaseAnonKey:\s*"([^"]+)"',config).group(1)
    store=SupabaseJobStore(url,key,os.environ["SCIMED_WORKER_TOKEN"])
    out={"read_only":True,"qualification_granted":False}
    try:
        rows=store._select({"select":"id,specialty,question_type,client_token_hash,revisit_days",
            "status":"eq.COMPLETED","result_json->run_summary->>mode":"eq.RCT_FIRST_V1",
            "result_json->run_summary->>resume_eligible":"eq.true","order":"completed_at.desc,id.desc","limit":"5"})
        out["sampled_completed_jobs"]=len(rows)
        for row in rows:
            new_id=str(uuid.uuid4())
            job=DiscoveryJob(new_id,row["specialty"],row["question_type"],revisit_days=30,client_token_hash=row["client_token_hash"])
            reports=store.recent_recovery_reports(job);plans=rank_history(reports)
            if not plans:continue
            seed,checkpoint,audit=select_recovery(job,store,set())
            if seed is None:continue
            foreign=DiscoveryJob(new_id,job.specialty,job.question_type,client_token_hash=uuid.uuid4().hex+uuid.uuid4().hex)
            denied=store.load_owner_recovery_checkpoint(foreign,audit["selected"]["source_job_id"],"rct-first:audit:v1:"+seed["candidate_id"])
            assert denied is None
            assert seed["project_id"]==new_id
            assert seed["metadata"]["cross_run_recovery"]["qualification_granted"] is False
            out.update(status="LIVE_READ_ONLY_RECOVERY_PASSED",historical_reports=len(reports),ranked_candidates=len(plans),
                selected_mode=audit["selected"]["mode"],collision_safe_checkpoint_reused=checkpoint is not None,foreign_owner_denied=True)
            print(json.dumps(out),flush=True);return
        out["status"]="NO_RECOVERABLE_LIVE_CHECKPOINT"
    except Exception as exc:
        out.update(status="LIVE_CONTROL_FAILED",error_type=type(exc).__name__)
    print(json.dumps(out),flush=True)
    raise SystemExit(1)

if __name__=="__main__":main()
