"""Identity-checked, bounded open-access evidence collection.

Uses only official Europe PMC JATS and PMC BioC OA endpoints. Returns brief
source-linked Methods/Results cues, not eligibility or extracted effect sizes.
An inaccessible full text never excludes a study.
"""
from __future__ import annotations
import json
import re
import hashlib
import xml.etree.ElementTree as ET
from .open_access_dates import _fetch_xml
from .registration_enrichment import LIMIT

VERSION="OA_EVIDENCE_V1"
PMCID=re.compile(r"PMC\d{4,12}\Z")
METHODS=re.compile(r"\b(?:methods?|study design|trial design|participants|randomization|randomisation)\b",re.I)
RESULTS=re.compile(r"\b(?:results?|findings|clinical outcomes)\b",re.I)
OTHER=re.compile(r"\b(?:discussion|background|introduction|conclusions?|references|acknowledg|limitations)\b",re.I)
CUE=re.compile(r"\b(?:randomi[sz]|placebo|sham|control|participant|outcome|hazard|confidence interval|follow.up|eligible|assign|group|risk|event|baseline|enrolled)\w*",re.I)

def _clean(s):
    return " ".join(str(s or "").split())

def _identity(record):
    pmcid=str(record.get("pmcid") or "").upper()
    pmids={str(v).strip() for v in record.get("pmid",[]) if v}
    dois={str(v).strip().casefold() for v in record.get("doi",[]) if v}
    if not PMCID.fullmatch(pmcid) or len(pmids)>1 or len(dois)>1 or not (pmids or dois):
        return None
    return pmcid,pmids,dois

def _fingerprint(record):
    i=_identity(record)
    if i is None:return None
    return hashlib.sha256(json.dumps([i[0],sorted(i[1]),sorted(i[2])],separators=(",",":")).encode()).hexdigest()

def _valid_ids(record,pmcs,pmids,dois,*,allow_document_pmc=False):
    i=_identity(record)
    if i is None:return False
    expected,p,d=i
    observed={str(v).upper().removeprefix("PMC") for v in pmcs if v}
    if observed!={expected.removeprefix("PMC")}:return False
    if p and pmids and p!=pmids:return False
    if d and dois and d!=dois:return False
    # BioC document ID is a PMCID resolved by the original bibliographic
    # record; JATS requires an additional matching PMID or DOI.
    return bool((p and p==pmids) or (d and d==dois) or allow_document_pmc)

def _section(label,parent=""):
    if OTHER.search(label):return ""
    if METHODS.search(label):return "METHODS"
    if RESULTS.search(label):return "RESULTS"
    return parent

def _cue(section,locator,text,url):
    text=_clean(text)
    match=CUE.search(text)
    if not match:return None
    # Short literal passage for navigation; no whole article or full table.
    start=max(0,match.start()-30);end=min(len(text),start+140)
    return {"section":section,"locator":locator,"excerpt":text[start:end],"source_url":url}

def extract_jats(record,raw,url):
    if not isinstance(raw,bytes) or len(raw)>LIMIT or b"<!ENTITY" in raw.upper() or re.search(br"<!DOCTYPE[^>]*\[",raw,re.I):
        return None
    try:root=ET.fromstring(raw)
    except (ET.ParseError,ValueError):return None
    if root.tag!="article":return None
    ids={}
    for x in root.findall("./front/article-meta/article-id"):
        ids.setdefault(x.get("pub-id-type"),set()).add(_clean(x.text))
    pmcs=ids.get("pmc",set())|ids.get("pmcid",set())
    if not _valid_ids(record,pmcs,ids.get("pmid",set()),{v.casefold() for v in ids.get("doi",set())}):
        return None
    body=root.find("body")
    if body is None:return None
    rows=[]
    def walk(node,parent="",path="body"):
        heading=_clean(" ".join(node.find("title").itertext())) if node.find("title") is not None else ""
        section=_section(heading,parent)
        # A discussion/reference subsection cannot inherit Methods status.
        if heading and OTHER.search(heading):return
        if section:
            for n,p in enumerate(node.findall("p"),1):
                q=_cue(section,f"{path}/p[{n}]", "".join(p.itertext()),url)
                if q:rows.append(q)
            for n,t in enumerate(node.findall("table-wrap"),1):
                caption=t.find("caption")
                if caption is not None:
                    q=_cue(section,f"{path}/table[{n}]/caption","".join(caption.itertext()),url)
                    if q:rows.append(q)
        for n,child in enumerate(node.findall("sec"),1):
            walk(child,section,f"{path}/sec[{n}]")
    walk(body)
    return rows

def extract_bioc(record,raw,url):
    if not isinstance(raw,bytes) or len(raw)>LIMIT:return None
    try:
        data=json.loads(raw);cols=data if isinstance(data,list) else [data]
        docs=[d for c in cols for d in c.get("documents",[])]
        if len(docs)!=1:return None
        doc=docs[0];ps=doc.get("passages",[])
        pmcs=set();pmids=set();dois=set()
        if not isinstance(ps,list):return None
        for p in ps:
            info=p.get("infons",{})
            for key,target in (("article-id_pmid",pmids),("pmid",pmids),("article-id_pmc",pmcs),("article-id_pmcid",pmcs),("pmcid",pmcs),("article-id_doi",dois),("doi",dois)):
                if info.get(key):target.add(_clean(info[key]))
        expected=_identity(record)
        if not expected:return None
        docid=_clean(doc.get("id")).upper().removeprefix("PMC")
        if docid!=expected[0].removeprefix("PMC"):return None
        pmcs.add(docid)
        if not _valid_ids(record,pmcs,pmids,{x.casefold() for x in dois},allow_document_pmc=True):return None
        rows=[]
        for n,p in enumerate(ps):
            section=str(p.get("infons",{}).get("section_type","")).upper()
            if section not in ("METHODS","RESULTS"):continue
            q=_cue(section,f"passage[{n}]",p.get("text",""),url)
            if q:rows.append(q)
        return rows
    except (ValueError,TypeError,AttributeError,KeyError,UnicodeError):return None

def _routes(pmcid):
    return [
        ("EUROPE_PMC_JATS",f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML",extract_jats),
        ("NCBI_PMC_BIOC",f"https://www.ncbi.nlm.nih.gov/research/bionlp/RESTful/pmcoa.cgi/BioC_json/{pmcid}/unicode",extract_bioc)]

def collect(packet,*,previous=None,max_calls=4,fetcher=None):
    """Resume by exact article identity, never re-fetch a successful record.
    Limit API use per call; transient failures remain explicitly recoverable.
    """
    if type(max_calls) is not int or not 1<=max_calls<=12:raise ValueError("max_calls must be 1..12")
    cid=packet.get("candidate_id")
    if not isinstance(cid,str) or not cid:raise ValueError("candidate missing")
    if previous is not None and (previous.get("version")!=VERSION or previous.get("candidate_id")!=cid):
        raise ValueError("checkpoint scope mismatch")
    fetcher=fetcher or _fetch_xml
    records={r["id"]:r for r in packet["primary_report_index"]}
    saved=(previous or {}).get("records",{})
    # Deduplicate API work across databases using exact bibliographic identity.
    by_key={};unresolved=[]
    for rid,r in records.items():
        key=_fingerprint(r)
        if key is None:unresolved.append(rid);continue
        if key not in by_key:by_key[key]={"record":r,"report_ids":[]}
        by_key[key]["report_ids"].append(rid)
    state={}
    for key,item in by_key.items():
        old=saved.get(key,{})
        state[key]={"report_ids":sorted(item["report_ids"]),"attempts":list(old.get("attempts",[])),
            "status":old.get("status","PENDING"),"cues":list(old.get("cues",[]))}
    calls=0
    pending=sorted((k for k in by_key if state[k]["status"]!="CUES_RETRIEVED"),key=lambda k:(len(state[k]["attempts"]),k))
    for key in pending:
        if calls>=max_calls:break
        item=state[key];record=by_key[key]["record"]
        routes=_routes(_identity(record)[0])
        if len(item["attempts"])>=4:continue
        route,url,parser=routes[len(item["attempts"])%len(routes)]
        calls+=1
        try:
            cues=parser(record,fetcher(url),url)
            if cues:
                # Preserve both sections even if Methods has many matches.
                item["cues"]=[q for s in ("METHODS","RESULTS") for q in [x for x in cues if x["section"]==s][:6]]
                item["status"]="CUES_RETRIEVED"
            else:item["status"]="NO_VERIFIED_CUES"
        except Exception as exc:
            item["status"]="ACCESS_UNRESOLVED"
            item["error_type"]=type(exc).__name__
        item["attempts"].append({"route":route,"status":item["status"]})
    return {"version":VERSION,"candidate_id":cid,"source_calls":calls,"records":state,
        "reports_without_verified_oa_identity":sorted(unresolved),"remaining_retryable":sum(x["status"]!="CUES_RETRIEVED" and len(x["attempts"])<4 for x in state.values()),
        "manual_recovery_required":sum(x["status"]!="CUES_RETRIEVED" and len(x["attempts"])>=4 for x in state.values()),
        "study_eligibility_confirmed":False,"qualification_granted":False}
