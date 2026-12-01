"""Independent recent-publication and protocol-to-results discovery.

Positive matches are report leads only. A registry link is not a study count.
The recent queries use both publication and Entrez entry dates, independently
of the frozen disease inventory. No negative inference from bounded results.
"""
from datetime import date, timedelta
import re
from .trial_family import registration_signals
from .disease_corpus import _review_or_protocol
from scimed_scout.sources.pubmed import PubMedSource
from scimed_scout.sources.pubmed_abstracts import _fetch, parse_efetch, MAX_IDS
from scimed_scout.sources.http import JsonHttpClient

VERSION = "NEW_EVIDENCE_RADAR_V1"
NCT = re.compile(r"NCT[0-9]{8}")
TAVI = '"Transcatheter Aortic Valve Replacement"[MeSH Terms] OR TAVI[tiab] OR TAVR[tiab] OR "transcatheter aortic valve implantation"[tiab] OR "transcatheter aortic valve replacement"[tiab]'

def registrations(row):
    return sorted(registration_signals({"payload": {"metadata": {
        "trial_registration_ids": row.get("trial_registration_ids", []),
        "abstractText": row.get("abstract", "")}}}))

def compact(pmid, row):
    from .disease_corpus import _design_cues
    record = {"pmid": pmid, "title": row["pubmed_efetch_title"], "abstract": row["abstractText"],
              "types": row["pubtype"], "mesh": [m["descriptor"] for m in row["mesh_headings"]],
              "trial_registration_ids": row["trial_registration_ids"]}
    record["trial_registration_ids"] = registrations(record)
    record["design_cues"] = _design_cues(record)
    record["abstract"] = record["abstract"][:450]
    return record

def protocol_registrations(corpus):
    result=set()
    for row in corpus:
        title=str(row.get("title",""))
        types=[str(t).casefold() for t in row.get("types",[])]
        if "clinical trial protocol" in types or re.search(r"\b(?:protocol|rationale and design|design and rationale|rationale, design)\b",title,re.I):
            result.update(n for n in registrations(row) if NCT.fullmatch(n))
    return result

def scan(query, corpus, *, client=None, fetcher=None, registry_lookup=None, today=None,
         days=180, recent_limit=60, protocol_limit=8, rotation=0, check=None,
         date_windows=None, scheduled_protocol_ids=None, retry_pmids=()):
    if not 1 <= days <= 730 or not 1 <= recent_limit <= 100 or not 0 <= protocol_limit <= 20:
        raise ValueError("invalid radar budget")
    client = client or PubMedSource()
    guard = check or (lambda: None)
    now = today or date.today()
    start = now-timedelta(days=days)
    known = {str(r["pmid"]) for r in corpus}
    sources, ids = {}, set()
    audit, registry_audit = [], []
    def add(pmid, source):
        if re.fullmatch(r"[1-9][0-9]*", str(pmid)):
            p = str(pmid)
            ids.add(p)
            sources.setdefault(p, set()).add(source)
    def search(term, limit, label):
        guard()
        result = client.search(term, limit=limit)
        for row in result.records:
            add(row.record_id, label)
        audit.append({"channel":label, "query":term, "status":result.status.value,
                      "reported":result.total_count, "retrieved":len(result.records),
                      "bounded":True})
    # Independently rescue new and newly indexed records. Do not require RCT indexing:
    # the broader date arm can recover observational and diagnostic reports too.
    for field in ("dp", "edat"):
        if date_windows is not None and field not in date_windows:
            continue
        window=(date_windows or {}).get(field)
        lo=date.fromisoformat(window["start"]) if window else start
        hi=date.fromisoformat(window["end"]) if window else now
        term = f'({query}) AND ("{lo:%Y/%m/%d}"[{field}] : "{hi:%Y/%m/%d}"[{field}])'
        search(term, recent_limit, "RECENT_"+field.upper())
    for p in retry_pmids:
        add(p,"RETRY_EXACT_PMID")
    protocol_ids=protocol_registrations(corpus)
    ordered=sorted(protocol_ids)
    if scheduled_protocol_ids is not None:
        ordered=list(dict.fromkeys(n for n in scheduled_protocol_ids if NCT.fullmatch(n)))[:protocol_limit]
    elif ordered:
        offset=rotation % len(ordered)
        ordered=(ordered+ordered)[offset:offset+min(protocol_limit,len(ordered))]
    if registry_lookup is None:
        http = JsonHttpClient(service="ctgov",timeout=10,retries=0,min_interval=.2)
        registry_lookup = lambda n:http.get_json("https://clinicaltrials.gov/api/v2/studies/"+n)
    for n in ordered:
        # Exact NCT query deliberately has no disease, date, or RCT filter.
        search(f'("{n}"[si] OR "{n}"[tiab])', 30, "PROTOCOL_NCT:"+n)
        guard()
        try:
            reg = registry_lookup(n).get("protocolSection") or {}
            if (reg.get("identificationModule") or {}).get("nctId") != n:
                raise ValueError("registry identity mismatch")
            refs = (reg.get("referencesModule") or {}).get("references") or []
            for row in refs:
                if row.get("type")=="RESULT":
                    add(row.get("pmid"),"REGISTRY_RESULT:"+n)
            registry_audit.append({"nct":n,"status":"CHECKED","result_references":sum(r.get("type")=="RESULT" for r in refs)})
        except Exception as exc:
            registry_audit.append({"nct":n,"status":"UNRESOLVED","error":type(exc).__name__})
    # Fetch all discovered identities, including known reports, for family-link audit.
    rows, errors = [], []
    ordered_ids = sorted(ids)
    for offset in range(0,len(ordered_ids),MAX_IDS):
        guard()
        batch = ordered_ids[offset:offset+MAX_IDS]
        try:
            found, diagnostics = parse_efetch((fetcher or (lambda b:_fetch(client,b)))(batch),batch)
            if any(diagnostics.values()):
                errors.append({"batch":offset,"diagnostics":diagnostics})
            for p,row in found.items():
                if row["pubmed_efetch_title"]:
                    record = compact(p,row)
                    record["radar_sources"] = sorted(sources[p])
                    record["already_in_corpus"] = p in known
                    record["review_or_protocol"] = _review_or_protocol(record)
                    rows.append(record)
        except Exception as exc:
            errors.append({"batch":offset,"error":type(exc).__name__})
    return {"version":VERSION,"query":query,"searches":audit,"registry_audit":registry_audit,
            "protocol_ids_found":len(protocol_ids),"protocol_ids_checked":len(ordered),
            "records":rows,"new_report_leads":sum(not r["already_in_corpus"] for r in rows),
            "unresolved_pmids":sorted(ids-{r["pmid"] for r in rows}),"errors":errors,
            "coverage_complete":False,"qualification_granted":False}
