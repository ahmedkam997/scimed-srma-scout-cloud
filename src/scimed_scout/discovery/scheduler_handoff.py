"""Bind scheduled public evidence to exact bytes for local scientific review.
Integrity metadata is not authentication or scientific approval.
"""
import argparse,hashlib,json,re
from pathlib import Path

VERSION="SCIMED_SCHEDULER_HANDOFF_V1"
def load(path):
    raw=path.read_bytes()
    if not raw or len(raw)>10*1024*1024:raise ValueError("artifact size out of bounds")
    value=json.loads(raw)
    if not isinstance(value,dict):raise ValueError("artifact must contain an object")
    return value,hashlib.sha256(raw).hexdigest()

def build(report_path,source_path,worker_ref,run_id):
    if not re.fullmatch(r"[0-9a-f]{40}",worker_ref) or not re.fullmatch(r"[0-9]+",str(run_id)):
        raise ValueError("invalid worker/run provenance")
    report,rhash=load(report_path);source,shash=load(source_path)
    if report.get("qualification_granted") is not False or report.get("first_choice_count")!=0:
        raise ValueError("public scheduler cannot qualify a topic")
    m={"version":VERSION,"worker_ref":worker_ref,"run_id":str(run_id),
       "report_sha256":rhash,"source_evidence_sha256":shash,"cycle":report.get("cycle"),
       "task":report.get("task"),"qualification_granted":False,"status":"NOT_PACKET"}
    if report.get("task")!="packet":return m
    packet=source["packet"];c=source["candidate"];v=packet["verification_v2"]
    cid=report.get("candidate_id");snap=report.get("snapshot_sha256")
    if (not isinstance(cid,str) or not cid or not re.fullmatch(r"[0-9a-f]{64}",str(snap))
        or packet.get("qualification_granted") is not False or c.get("candidate_id")!=cid
        or packet.get("candidate_id")!=cid or v.get("snapshot_sha256")!=snap
        or c.get("project_id")!="autonomous-scientist" or v.get("project_id")!="autonomous-scientist"):
        raise ValueError("public packet scope or snapshot mismatch")
    logs=source["search_log"];rows=source["raw_source_rows"]
    if not isinstance(logs,list) or not isinstance(rows,list):raise ValueError("invalid packet inventory")
    if any(x.get("status") not in ("PARTIAL","ACCESS_FAILED","NOT_SEARCHED") or x.get("project_id")!=c["project_id"]
        or x.get("candidate_id")!=cid for x in logs):raise ValueError("public packet asserts invalid coverage or scope")
    if packet.get("primary_report_count")!=report.get("primary_report_count") or packet.get("competitor_count")!=report.get("competitor_count"):
        raise ValueError("packet inventory mismatch")
    m.update(status="PACKET_READY_FOR_PRIVATE_RECOVERY",candidate_id=cid,project_id=c["project_id"],
        snapshot_sha256=snap,primary_report_count=packet["primary_report_count"],competitor_count=packet["competitor_count"],
        blockers=list(report.get("blockers") or []))
    return m

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("report",type=Path);p.add_argument("source",type=Path)
    p.add_argument("--worker-ref",required=True);p.add_argument("--run-id",required=True)
    p.add_argument("--output",required=True,type=Path);a=p.parse_args()
    r=build(a.report,a.source,a.worker_ref,a.run_id)
    with a.output.open("x",encoding="utf-8") as f:json.dump(r,f,indent=2)
    print("HANDOFF_STATUS",r["status"],flush=True)
if __name__=="__main__":main()
