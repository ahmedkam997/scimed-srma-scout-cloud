"""Bounded multi-source competition preflight. Scheduling cues, never clearance.

Reuse the existing registry query builder, conservative review identity
grouping and source-linked search-date extractor. Keep this preflight separate
from authoritative search logs: a sampled query cannot satisfy final gates.
"""
from datetime import date
import re
from .candidate_preflight import FocusedEvidencePreflight, review_search_query, _anchor, _tokens
from .competitor_records import groups, abstract
from .evidence_classification import classify_review_search_hit, classify_registration_search_hit
from .open_access_dates import extract_search_date, OpenAccessSearchDateResolver
from .review_opportunity import _correction_cues, date_bounds
from .topic_diversity import select_diverse_ranked
from scimed_scout.ranking import preliminary_rank, RankingResult
from scimed_scout.verification.queries import build_search_plan

VERSION="ADVANCED_COMPETITION_PREFLIGHT_V1"
REGISTRIES={"PROSPERO","OSF"}
SOURCES=("PubMed","Europe PMC","PROSPERO","OSF")
DEFINITIVE={"SEARCHED_POSITIVE","SEARCHED_NEGATIVE"}
PROTOCOL=re.compile(r"\b(?:protocol (?:for|of)|review protocol|meta.analysis protocol|registered report)\b",re.I)
NOISE=set("adult adults patient patients people human humans diagnosis diagnostic accuracy test detecting evaluation assessing suspected clinical disease diseases using study studies".split())

def _source_name(name):
    return "OSF" if name.casefold().startswith("osf") else name

def _record(row, category):
    meta=row.metadata if isinstance(row.metadata,dict) else {}
    # Keep only useful source passages/identity fields. Preserve original
    # abstract/description within a bounded preflight budget.
    selected={k:meta[k] for k in ("pmid","pmcid","source","doi","articleids","articleIds",
        "firstPublicationDate","pubdate","epubdate","registrationDate","date_registered","dateCreated",
        "pubtype","publicationTypes","pubTypeList","abstract","abstractText","summary","description",
        "externalIds","ids","type") if k in meta}
    for field in ("abstract","abstractText","summary","description"):
        if isinstance(selected.get(field),str):
            selected[field]=selected[field][:6000]
    return {"evidence_type":category,"source":row.source,"source_record_id":str(row.record_id),
            "title":str(row.title or ""),"payload":{"url":str(row.url or ""), "doi":str(row.doi or ""),
            "year":row.year,"metadata":selected}}

def _terms(value):
    return set(_tokens(value))-NOISE

def _signal(candidate, record):
    meta=record["payload"]["metadata"]
    title=_terms(record["title"])
    text=title|_terms(" ".join(str(meta.get(k) or "") for k in ("abstract","abstractText","summary","description")))
    intervention=set(_anchor(candidate))-NOISE
    population=_terms(candidate.population)
    comparator=_terms(candidate.comparator_reference)
    outcomes=_terms(" ".join(candidate.outcomes or []))
    def fraction(terms, observed):
        return round(len(terms&observed)/len(terms),3) if terms else None
    i,p=fraction(intervention,text),fraction(population,text)
    it,pt=fraction(intervention,title),fraction(population,title)
    c,o=fraction(comparator,text),fraction(outcomes,text)
    # A review title may omit comparator or outcome. Never interpret missing
    # words as exclusion, nor use shared words as confirmed clinical overlap.
    high=bool(it is not None and pt is not None and it>=.5 and pt>=.5)
    possible=bool(i is not None and p is not None and i>=.5 and p>=.5)
    return {"intervention":i,"population":p,"comparator":c,"outcomes":o,
            "title_intervention":it,"title_population":pt,
            "risk":"HIGH_TITLE_SIGNAL" if high else "POSSIBLE_OVERLAP" if possible else "UNRESOLVED",
            "clinical_overlap_verified":False}

def _source_cutoff(variants, resolver=None):
    found=[]
    for row in variants:
        raw=abstract(row)
        extracted=extract_search_date(raw)
        url=row["payload"]["url"]
        if not url and row["payload"]["doi"]:
            url="https://doi.org/"+row["payload"]["doi"]
        if extracted and url:
            bounds=date_bounds(extracted["date"])
            year=row["payload"]["year"]
            if bounds and bounds[0]<=date.today() and (not year or bounds[0].year<=year):
                found.append({"reported_date":extracted["date"],"start":str(bounds[0]),"end":str(bounds[1]),
                    "evidence_quote":extracted["quote"],"source_url":url,"level":"ABSTRACT_CUE_NOT_VERIFIED"})
    if resolver:
        # Only one bounded full-text methods retrieval per selected review.
        for row in variants:
            resolved=resolver.resolve(row)
            if resolved:
                bounds=date_bounds(resolved["date"])
                if bounds:
                    found.append({"reported_date":resolved["date"],"start":str(bounds[0]),"end":str(bounds[1]),
                        "evidence_quote":resolved["quote"],"source_url":resolved["source_url"],
                        "level":resolved["source_type"]})
                break
    return max(found,key=lambda x:(x["end"],x["level"]!="ABSTRACT_CUE_NOT_VERIFIED")) if found else None

def audit_candidate(candidate, clients, *, limit=15, check=None, resolver=None, fulltext_budget=1):
    if not 1<=limit<=30:
        raise ValueError("invalid preflight budget")
    guard=check or (lambda:None)
    clients={_source_name(c.name):c for c in clients}
    plan=build_search_plan(candidate,max_queries=2)
    queries={"PubMed":[review_search_query(candidate)],
             "Europe PMC":list(plan.review_queries[:2]),
             "PROSPERO":list(plan.registry_queries[:1]),"OSF":list(plan.registry_queries[:1])}
    reviews,registrations,other,attempts={},{},{},[]
    for source in SOURCES:
        client=clients.get(source)
        if not client or not any(queries[source]):
            attempts.append({"source":source,"status":"NOT_SEARCHED","complete_sample":False})
            continue
        for query in dict.fromkeys(q for q in queries[source] if q):
            guard()
            try:
                result=client.search(query,limit=limit)
                rows=list(result.records)
                status=result.status.value
                total=result.total_count
                exact=type(total) is int and total>=0 and len(rows)==total and len({str(r.record_id) for r in rows})==len(rows)
                complete=status in DEFINITIVE and exact and all(r.title.strip() for r in rows)
                attempts.append({"source":source,"query":query,"status":status,"reported":total,
                    "retrieved":len(rows),"complete_sample":complete,"scientific_coverage":False})
                for row in rows:
                    if source in REGISTRIES:
                        kind=classify_registration_search_hit(row)
                        category="REGISTRATION" if kind=="REVIEW_REGISTRATION_CUE" else "UNCLASSIFIED"
                    else:
                        kind=classify_review_search_hit(row)
                        category=("PUBLISHED_REVIEW" if kind=="CONFIRMED_REVIEW_CUE" else
                                  "PROTOCOL_PUBLICATION" if PROTOCOL.search(row.title or "") else "UNCLASSIFIED")
                    target=reviews if category=="PUBLISHED_REVIEW" else registrations if category in {"REGISTRATION","PROTOCOL_PUBLICATION"} else other
                    entry=_record(row,category)
                    entry["classification"]=kind
                    key=(row.source,str(row.record_id))
                    if key not in target or len(abstract(entry))>len(abstract(target[key])):
                        target[key]=entry
            except Exception as exc:
                attempts.append({"source":source,"query":query,"status":"ACCESS_FAILED",
                    "error_type":type(exc).__name__,"complete_sample":False})
    grouped=groups(list(reviews.values()))
    ranked=[]
    for group in grouped:
        row=group["representative"]
        signal=_signal(candidate,row)
        ranked.append((signal["risk"],row,group,signal))
    order={"HIGH_TITLE_SIGNAL":0,"POSSIBLE_OVERLAP":1,"UNRESOLVED":2}
    ranked.sort(key=lambda x:(order[x[0]],-(x[1]["payload"]["year"] or 0),x[1]["source_record_id"]))
    review_leads=[]
    budget=fulltext_budget
    for risk,row,group,signal in ranked:
        guard()
        cutoff=_source_cutoff(group["variants"])
        if risk=="HIGH_TITLE_SIGNAL" and cutoff is None and resolver and budget>0:
            budget-=1
            cutoff=_source_cutoff(group["variants"],resolver)
        review_leads.append({"record":row,"overlap_signal":signal,"search_cutoff":cutoff,
            "variants":[{"source":v["source"],"record_id":v["source_record_id"],"url":v["payload"]["url"]} for v in group["variants"]],
            "identity_conflict":group["identifier_conflict"],"source_records":group["variants"]})
    registry_leads=[{"record":r,"overlap_signal":_signal(candidate,r)} for r in registrations.values()]
    high=[r for r in review_leads if r["overlap_signal"]["risk"]=="HIGH_TITLE_SIGNAL"]
    registry_high=[r for r in registry_leads if r["overlap_signal"]["risk"]=="HIGH_TITLE_SIGNAL"]
    # Explicitly distinguish an apparent update route from its qualification.
    # Review publication age is never used as a cutoff or sufficient novelty.
    routes=[]
    if high or registry_high:
        routes.append("MATERIAL_COMPETITION_CHECK_REQUIRED")
    if high and all(r["search_cutoff"] for r in high):
        routes.append("COMPARE_POST_CUTOFF_STUDY_FAMILIES")
    if high and any(not r["search_cutoff"] for r in high):
        routes.append("RECOVER_ACTUAL_SEARCH_CUTOFF")
    corrections=_correction_cues([r["record"] for r in high])
    if corrections:
        routes.append("VERIFY_POTENTIAL_METHODS_LIMITATIONS")
    if not routes:
        routes.append("ORIGINALITY_UNRESOLVED")
    partial=any(not a.get("complete_sample") for a in attempts)
    # A small priority penalty only for observed, strongly matching titles.
    # Never discard candidates or reward empty/inaccessible registries.
    penalty=min(8,3*len(high)+2*len(registry_high))
    return {"version":VERSION,"attempts":attempts,"source_sample_incomplete":partial,
        "published_review_leads":review_leads,"registration_or_protocol_leads":registry_leads,
        "unclassified_records":list(other.values()),"review_identity_groups":len(grouped),
        "duplicate_review_variants":len(reviews)-len(grouped),"routes":routes,
        "high_title_review_signals":len(high),"high_title_registry_signals":len(registry_high),
        "potential_methodological_limitations":corrections,"priority_penalty":penalty,
        "scientific_coverage_complete":False,"scientific_novelty_confirmed":False,
        "update_qualified":False,"corrective_qualified":False,"qualification_granted":False}


def retain_preflight_competitors(ledger,candidate,result):
    """Persist positive competitor cues; never create definitive search logs.

    Deep retrieval may use different query formulations or capped samples.
    Retain known leads so a later empty search cannot erase a discovered
    competitor. Preserve richer existing evidence rather than replacing it.
    """
    existing={(r["evidence_type"],r["source"],str(r["source_record_id"]))
              for r in ledger.list_external_evidence(candidate.candidate_id)}
    rows=[]
    for lead in result.get("published_review_leads",[]):
        rows.extend(("PUBLISHED_REVIEW","PUBLISHED_REVIEW",r) for r in lead.get("source_records",[lead["record"]]))
    for lead in result.get("registration_or_protocol_leads",[]):
        r=lead["record"]
        # Protocol publications are competition candidates, not confirmed
        # registry entries. Keep their actual evidence type unresolved.
        kind="REGISTRATION" if r.get("evidence_type")=="REGISTRATION" else "OTHER"
        rows.append((kind,"REGISTRATION" if kind=="REGISTRATION" else "PUBLISHED_REVIEW",r))
    for r in result.get("unclassified_records",[]):
        request="REGISTRATION" if _source_name(r["source"]) in REGISTRIES else "PUBLISHED_REVIEW"
        rows.append(("OTHER",request,r))
    retained=0
    for kind,request,r in rows:
        key=(kind,r["source"],str(r["source_record_id"]))
        if key in existing or not r.get("title") or not key[2]:
            continue
        payload={**r["payload"],"purpose":"advanced competition positive lead",
            "discovery_preflight_origin":VERSION,"discovery_preflight_only":True,
            "originally_requested_evidence_type":request,"requested_evidence_type_history":[request],
            "citation_classification":r.get("classification","UNCLASSIFIED")}
        ledger.upsert_external_evidence(candidate.candidate_id,kind,key[2],
            source=key[1],title=r["title"],payload=payload)
        existing.add(key)
        retained+=1
    return retained

class AdvancedCompetitionPreflight(FocusedEvidencePreflight):
    def __init__(self,pubmed,clients,*,max_competition_candidates=5,competition_limit=12,**kwargs):
        super().__init__(pubmed,**kwargs)
        self.clients=clients
        self.max_competition_candidates=max(0,min(10,int(max_competition_candidates)))
        self.competition_limit=competition_limit

    def annotate(self,ledger,project_id,*,cancellation_check=None):
        summary=super().annotate(ledger,project_id,cancellation_check=cancellation_check)
        candidates=ledger.list_candidates(project_id)
        by_id={c.candidate_id:c for c in candidates}
        def priority(c):
            m=c.metadata or {}
            return int((m.get("evidence_preflight") or {}).get("priority_signal") or 0)+int((m.get("disease_corpus_link") or {}).get("priority_signal") or 0)
        ranked=sorted((preliminary_rank(c) for c in candidates if c.status.value not in {"REJECTED","QUALIFIED"}),
            key=lambda r:(-priority(by_id[r.candidate_id]),-r.score,r.candidate_id))
        chosen,_=select_diverse_ranked(ranked,by_id,limit=self.max_competition_candidates)
        for item in chosen:
            if cancellation_check:cancellation_check()
            candidate=by_id[item.candidate_id]
            result=audit_candidate(candidate,self.clients,limit=self.competition_limit,
                check=cancellation_check,resolver=OpenAccessSearchDateResolver())
            # Positive leads must survive subsequent capped searches. No
            # definitive search-log entry is created by this preflight.
            result["retained_competitor_records"]=retain_preflight_competitors(ledger,candidate,result)
            candidate.metadata={**(candidate.metadata or {}),"advanced_competition_preflight":result}
            ledger.upsert_candidate(candidate)
        return {**summary,"advanced_competition_candidates":len(chosen),
                "competition_preflight_only":True,"scientific_novelty_confirmed":False}
