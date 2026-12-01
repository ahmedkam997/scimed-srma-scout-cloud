"""New evidence can reopen a prior question for audit, never qualify or republish it.

This is a bounded title/abstract navigation signal. An unseen PMID, even with
an unseen registration ID, is not proof of a new independent eligible study.
"""
from .pico_matching import _pmid
from .trial_family import registration_signals
from .topic_diversity import _tokens
from .disease_corpus import _review_or_protocol
from .new_evidence_radar import registrations

def baseline(rows):
    ids=sorted({p for r in rows if (p:=_pmid(r))})
    regs=sorted({n for r in rows for n in registration_signals(r)})
    return {"pmids":ids[:2000],"registration_ids":regs[:2000],
            "truncated":len(ids)>2000 or len(regs)>2000}

def _match(field,text,threshold=.75):
    terms=_tokens(field)
    return bool(terms) and len(terms&text)/len(terms)>=threshold

def signals(prior_topics, report, *, limit=20):
    report=report or {}
    watch=report.get("independent_radar_watch") or {}
    pairs=[(report.get("new_evidence_radar") or {},report.get("radar_memory_audit") or {}),
           (watch,watch.get("audit") or {})]
    fresh={}
    for radar,audit in pairs:
        new=set(audit.get("new_pmids",[]))
        for r in radar.get("records",[]):
            if r.get("pmid") in new and not _review_or_protocol(r) and r.get("review_or_protocol") is not True:
                fresh[r["pmid"]]=r
    output=[]
    seen=set()
    for topic in prior_topics:
        cid=topic.get("candidate_id")
        if not cid or cid in seen or topic.get("status") not in {"PROVISIONAL_BACKUP","REJECTED","DEEP_VERIFYING"}:
            continue
        old=topic.get("radar_evidence_baseline") or {}
        if old.get("truncated") is not False or not old.get("pmids"):
            continue
        pmids=set(old["pmids"]); regs=set(old.get("registration_ids",[]))
        q=topic.get("question_type")
        required={"EFFECTIVENESS":"RCT","NETWORK_META_ANALYSIS":"RCT","PROGNOSIS":"PROGNOSIS","DIAGNOSTIC_ACCURACY":"DTA"}.get(q)
        if not required:
            continue
        leads=[]
        for p,r in fresh.items():
            if p in pmids or required not in r.get("design_cues",[]):
                continue
            new_regs=set(registrations(r))
            if regs & new_regs:
                continue  # likely a companion, not a new family signal
            terms=_tokens(r.get("title","")+" "+r.get("abstract",""))
            if not _match(topic.get("population"),terms,.6) or not _match(topic.get("intervention_exposure_index_test"),terms):
                continue
            if q in {"EFFECTIVENESS","DIAGNOSTIC_ACCURACY"} and not _match(topic.get("comparator_reference"),terms,.6):
                continue
            leads.append({"pmid":p,"title":r["title"],"registration_ids":sorted(new_regs),
                          "url":"https://pubmed.ncbi.nlm.nih.gov/"+p+"/",
                          "reason":"NEW_TO_RADAR_AND_NOT_IN_PRIOR_AUDIT"})
        if leads:
            output.append({"candidate_id":cid,"title":topic.get("title"),"question_type":q,
                "prior_status":topic["status"],"new_report_leads":leads[:8],
                "status":"RECHECK_REQUIRED_NOT_NEW_TOPIC","independent_study_confirmed":False,
                "qualification_granted":False})
            seen.add(cid)
        if len(output)>=limit:
            break
    return output
