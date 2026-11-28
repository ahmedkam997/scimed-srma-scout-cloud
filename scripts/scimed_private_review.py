"""Local-only import, recovery and trusted adjudication of scheduled packets.

Fetch original public artifacts from verified GitHub runs. Hashes detect
accidental mutation, not malicious replacement. Never publish reviewer keys.
"""
import argparse,json,os,time
from pathlib import Path
from scimed_scout.storage import SQLiteLedger,ProjectRecord,CandidateRecord,SearchLogRecord
from scimed_scout.domain import SourceStatus,CandidateStatus
from scimed_scout.discovery.scientific_verification_v2 import snapshot,TrustedDirectory
from scimed_scout.verification.policy import policy_for_question_type
from scimed_scout.verification.coverage import evaluate_coverage
from scripts.scimed_scheduler_handoff import build,load

def import_packet(report,source,manifest,db):
    expected,_=load(manifest)
    observed=build(report,source,expected["worker_ref"],expected["run_id"])
    if expected!=observed or observed["status"]!="PACKET_READY_FOR_PRIVATE_RECOVERY":
        raise ValueError("handoff integrity check failed or not a packet")
    raw,_=load(source)
    cdata=dict(raw["candidate"]);cdata["status"]=CandidateStatus.DISCOVERED
    c=CandidateRecord(**cdata);c.metadata={}
    fd=os.open(db,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    try:
        with SQLiteLedger(db) as ledger:
            ledger.upsert_project(ProjectRecord(c.project_id,c.specialty,c.question_type))
            ledger.upsert_candidate(c)
            seen=set()
            for r in raw["raw_source_rows"]:
                k=(r["evidence_type"],r["source"],str(r["source_record_id"]))
                if (k in seen or not k[1] or not k[2] or k[0] not in {"PRIMARY_STUDY","PUBLISHED_REVIEW","REGISTRATION","OTHER","ONGOING_STUDY"}
                        or r.get("candidate_id",c.candidate_id)!=c.candidate_id):raise ValueError("invalid or duplicate source record")
                seen.add(k)
                ledger.upsert_external_evidence(c.candidate_id,k[0],k[2],source=k[1],title=r["title"],payload=r["payload"])
            for row in raw["search_log"]:
                x=dict(row);x["status"]=SourceStatus(x["status"])
                ledger.append_search_log(SearchLogRecord(**x))
            if raw["packet"]["verification_v2"]["legacy_evidence_collision_risk"]:
                ledger.mark_legacy_evidence(c.candidate_id)
            result=snapshot(ledger,c)
            if result["verification_v2"]["snapshot_sha256"]!=observed["snapshot_sha256"]:
                raise ValueError("reconstructed evidence snapshot mismatch")
            result.update(qualification_granted=False,handoff_run_id=observed["run_id"])
            return result
    except Exception:
        db.unlink(missing_ok=True)
        raise

def recover_private(db,cid,seconds=300):
    """Bounded local source recovery, no AI or reviewer keys, no automatic GO."""
    from scimed_scout.discovery.orchestrator import ReviewDiscoveryOrchestrator
    from scimed_scout.sources import build_default_source_clients
    if not db.is_file():raise ValueError("existing private ledger required")
    if not 30<=seconds<=900:raise ValueError("invalid recovery budget")
    deadline=time.monotonic()+seconds
    def check():
        if time.monotonic()>deadline:raise TimeoutError("bounded recovery checkpoint")
    with SQLiteLedger(db) as ledger:
        c=ledger.get_candidate(cid)
        if c is None:raise ValueError("candidate not found")
        if ledger.evidence_identity_legacy_risk(cid):
            return {"qualification_granted":False,"recovery_status":"FRESH_LEDGER_REQUIRED",
                    "blockers":["legacy or bounded inventory risk requires fresh independent retrieval"]}
        runner=ReviewDiscoveryOrchestrator(ledger,build_default_source_clients(),
            strict_rct_minimum=7,require_pico_signals=True,adaptive_search=True,
            adaptive_retrieval=True,cancellation_check=check)
        status="RECOVERY_COMPLETED"
        try:runner.verify_candidate(cid,limit_per_query=40,recover_only=True)
        except TimeoutError:status="TIME_BUDGET_CHECKPOINT"
        result=snapshot(ledger,ledger.get_candidate(cid))
        result.update(recovery_status=status,qualification_granted=False)
        return result

def adjudicate(db,cid):
    """Verify frozen local evidence without searching or changing its hash."""
    if not db.is_file():raise ValueError("existing private ledger required")
    with SQLiteLedger(db) as ledger:
        c=ledger.get_candidate(cid)
        if c is None:raise ValueError("candidate not found")
        packet=snapshot(ledger,c);policy=policy_for_question_type(c.question_type)
        coverage=evaluate_coverage(ledger.list_search_log(cid),policy)
        trusted=TrustedDirectory.from_env()
        if trusted is None:
            return {"qualification_granted":False,"blockers":["private trusted reviewer configuration missing",*coverage.blockers]}
        return trusted(packet,coverage,policy)

def write_private(path,result):
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(result,f,indent=2,ensure_ascii=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    a=sub.add_parser("import-packet");a.add_argument("report",type=Path);a.add_argument("source",type=Path)
    a.add_argument("manifest",type=Path);a.add_argument("db",type=Path);a.add_argument("--output",type=Path,required=True)
    for name in ("recover","adjudicate"):
        b=sub.add_parser(name);b.add_argument("db",type=Path);b.add_argument("candidate_id");b.add_argument("--output",type=Path,required=True)
        if name=="recover":b.add_argument("--seconds",type=int,default=300)
    args=p.parse_args()
    if args.output.exists():raise ValueError("refusing to overwrite a previous result")
    if args.command=="import-packet":result=import_packet(args.report,args.source,args.manifest,args.db)
    elif args.command=="recover":result=recover_private(args.db,args.candidate_id,args.seconds)
    else:result=adjudicate(args.db,args.candidate_id)
    write_private(args.output,result)
    print("qualification_granted",result.get("qualification_granted",False))

if __name__=="__main__":main()
