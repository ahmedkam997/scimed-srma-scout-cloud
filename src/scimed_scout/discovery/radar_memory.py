"""Owner-scoped cumulative radar memory. Never infer scientific independence.

Use separate publication and indexing-date queues, partition bounded search
windows rather than repeatedly reading the same top hits, and retain failed
identities and protocol checks. All time and storage caps remain visible.
"""
from datetime import date, timedelta
from hashlib import sha256
from copy import deepcopy
import re

from .new_evidence_radar import scan, registrations, NCT, protocol_registrations

KEY = "new-evidence-memory:v1"
MAX_RECORDS = 2500  # per disease, explicit operational cap
MAX_PROTOCOLS = 2000
MAX_PENDING_PMIDS = 2500
MAX_WINDOWS = 512
FIELDS = ("dp","edat")

def fresh():
    return {"schema":1,"diseases":{},"qualification_granted":False}

def new_disease(query, today):
    start = today-timedelta(days=180)
    return {"query":query,"query_sha256":sha256(query.encode()).hexdigest(),
            "records":{},"protocols":{},"pending_pmids":[],
            "windows":{f:[{"start":str(start),"end":str(today),"attempts":0}] for f in FIELDS},
            "unresolved_windows":{f:[] for f in FIELDS},
            "covered_through":str(today),"runs":0,"storage_limit_reached":False}

def validate(memory):
    if not isinstance(memory,dict) or memory.get("schema")!=1 or memory.get("qualification_granted") is not False:
        raise ValueError("invalid radar memory")
    diseases=memory.get("diseases")
    if not isinstance(diseases,dict) or len(diseases)>20:
        raise ValueError("invalid disease memory")
    for state in diseases.values():
        if state["query_sha256"]!=sha256(state["query"].encode()).hexdigest():
            raise ValueError("radar query scope mismatch")
        if len(state["records"])>MAX_RECORDS or len(state["protocols"])>MAX_PROTOCOLS or len(state["pending_pmids"])>MAX_PENDING_PMIDS:
            raise ValueError("radar memory exceeds bounds")
        if any(p!=r.get("pmid") or not re.fullmatch(r"[1-9][0-9]*",p) for p,r in state["records"].items()):
            raise ValueError("radar record identity mismatch")
        if any(not NCT.fullmatch(n) for n in state["protocols"]):
            raise ValueError("invalid protocol registry identity")
        for f in FIELDS:
            for windows in (state["windows"][f],state["unresolved_windows"][f]):
                if len(windows)>MAX_WINDOWS:
                    raise ValueError("radar window limit")
                for w in windows:
                    if date.fromisoformat(w["start"])>date.fromisoformat(w["end"]):
                        raise ValueError("invalid window")
    return memory

def plan(state, corpus, today, *, protocol_limit=8):
    # Track all protocols encountered, not only those in this run's sample.
    observed=protocol_registrations(corpus+list(state["records"].values()))
    for n in sorted(observed):
        if n not in state["protocols"]:
            if len(state["protocols"])>=MAX_PROTOCOLS:
                state["storage_limit_reached"]=True
                break
            state["protocols"][n]={"last_attempt":None,"attempts":0,"status":"UNCHECKED"}
    end=date.fromisoformat(state.get("scheduled_through",state["covered_through"]))
    if today>end:
        for f in FIELDS:
            if len(state["windows"][f])>=MAX_WINDOWS:
                state["storage_limit_reached"]=True
                continue
            # New date range first, seven-day overlap for late indexing corrections.
            state["windows"][f].insert(0,{"start":str(end-timedelta(days=6)),"end":str(today),"attempts":0})
        if not state["storage_limit_reached"]:
            state["covered_through"]=str(today)
            state["scheduled_through"]=str(today)
    eligible=[n for n,v in state["protocols"].items()
              if not v["last_attempt"] or today-date.fromisoformat(v["last_attempt"]) >= timedelta(days=1 if v["status"]!="CHECKED" else 7)]
    chosen=sorted(eligible,key=lambda n:(state["protocols"][n]["last_attempt"] or "",state["protocols"][n]["attempts"],n))[:protocol_limit]
    return {"date_windows":{f:state["windows"][f][0] for f in FIELDS if state["windows"][f]},
            "scheduled_protocol_ids":chosen,"retry_pmids":state["pending_pmids"][:60]}

def apply(state, result, planned, today, corpus):
    known={r["pmid"] for r in corpus}
    known.update(state["records"])
    new=[]
    for r in result["records"]:
        p=r["pmid"]
        # Preserve all radar provenance and avoid counting rediscovered corpus rows as new.
        old=state["records"].get(p)
        if old:
            state["records"][p]={**old,**r,"radar_sources":sorted(set(old.get("radar_sources",[]))|set(r.get("radar_sources",[]))),
                                 "first_seen":old["first_seen"],"last_seen":str(today)}
        elif len(state["records"])<MAX_RECORDS:
            state["records"][p]={**r,"first_seen":str(today),"last_seen":str(today)}
            if p not in known:
                new.append(p)
        else:
            state["storage_limit_reached"]=True
    recovered={r["pmid"] for r in result["records"]}
    attempted=set(planned["retry_pmids"])
    # Unattempted IDs first; failed retries move to the tail. No starvation
    # when the first 60 permanently fail. A capped queue is visibly incomplete.
    pending=list(dict.fromkeys([p for p in state["pending_pmids"] if p not in attempted]+
        sorted(set(result["unresolved_pmids"])-set(state["pending_pmids"]))+
        [p for p in state["pending_pmids"] if p in attempted]))
    pending=[p for p in pending if p not in recovered]
    if len(pending)>MAX_PENDING_PMIDS:
        state["storage_limit_reached"]=True
    state["pending_pmids"]=pending[:MAX_PENDING_PMIDS]
    for row in result["registry_audit"]:
        n=row["nct"]
        if n in state["protocols"]:
            entry=state["protocols"][n]
            entry.update(last_attempt=str(today),attempts=entry["attempts"]+1,status=row["status"],
                         result_references=row.get("result_references"))
    for f,w in planned["date_windows"].items():
        matches=[a for a in result["searches"] if a["channel"]=="RECENT_"+f.upper()]
        if len(matches)!=1 or state["storage_limit_reached"]:
            continue
        a=matches[0]
        q=state["windows"][f]
        if not q or q[0]!=w:
            raise ValueError("date-window checkpoint changed")
        if a["status"] in ("SEARCHED_POSITIVE","SEARCHED_NEGATIVE") and isinstance(a.get("reported"),int):
            if a["reported"]==a["retrieved"]:
                q.pop(0)
                continue
            lo,hi=date.fromisoformat(w["start"]),date.fromisoformat(w["end"])
            if lo<hi and len(q)<MAX_WINDOWS:
                mid=lo+(hi-lo)//2
                q[:1]=[{"start":str(mid+timedelta(days=1)),"end":str(hi),"attempts":0},
                       {"start":str(lo),"end":str(mid),"attempts":0}]
                continue
        w={**w,"attempts":w["attempts"]+1}
        q[0]=w
        if w["attempts"]>=3 and len(state["unresolved_windows"][f])<MAX_WINDOWS:
            state["unresolved_windows"][f].append(w)
            q.pop(0)
    state["runs"]+=1
    return {"new_pmids":new,"cumulative_radar_reports":len(state["records"]),
            "protocols_tracked":len(state["protocols"]),"pending_pmids":len(state["pending_pmids"]),
            "pending_windows":{f:len(state["windows"][f]) for f in FIELDS},
            "unresolved_windows":{f:len(state["unresolved_windows"][f]) for f in FIELDS},
            "scheduled_through":state.get("scheduled_through",state["covered_through"]),
            "coverage_complete":False,
            "storage_limit_reached":state["storage_limit_reached"],"qualification_granted":False}

def run(memory, disease, query, corpus, *, today=None, scanner=None, check=None):
    memory=deepcopy(validate(memory))
    now=today or date.today()
    state=memory["diseases"].setdefault(disease,new_disease(query,now))
    if state["query"]!=query:
        raise ValueError("radar disease query changed; explicit migration required")
    planned=plan(state,corpus,now)
    union={r["pmid"]:r for r in corpus}
    union.update(state["records"])
    result=(scanner or scan)(query,list(union.values()),today=now,check=check,**planned)
    audit=apply(state,result,planned,now,corpus)
    return validate(memory),result,audit


def next_watch_anchor(memory, anchors, current_disease):
    """Independent round-robin radar schedule, even while a large corpus is building."""
    cursor=memory.get("watch_cursor",0)
    if type(cursor) is not int or cursor<0:
        raise ValueError("invalid radar cursor")
    if len(anchors)<2:
        return None
    for offset in range(len(anchors)):
        index=(cursor+offset)%len(anchors)
        name,query=anchors[index]
        if name!=current_disease:
            memory["watch_cursor"]=(index+1)%len(anchors)
            return name,query
    return None
