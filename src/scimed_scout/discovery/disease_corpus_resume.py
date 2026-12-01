"""Bounded, checkpointed corpus acquisition. Report leads never qualify a review."""
from __future__ import annotations
from hashlib import sha256
from .disease_corpus import ANCHORS, make_map, _design_cues
from .pubmed_id_inventory import initial, step
from scimed_scout.sources.pubmed import PubMedSource
from scimed_scout.sources.pubmed_abstracts import _fetch, parse_efetch, MAX_IDS

KEY = "disease-corpus-state:v1"
MAX_ROWS = 12000

def fresh(index=0, cycle=0):
    disease, query = ANCHORS[index]
    return {"schema": 1, "index": index, "cycle": cycle, "disease": disease,
            "inventory": initial(query), "records": {}, "failures": {},
            "terminal": False, "qualification_granted": False}

def validate(state):
    if state.get("schema") != 1 or state.get("qualification_granted") is not False:
        raise ValueError("invalid corpus checkpoint")
    index = state["index"]
    if type(index) is not int or not 0 <= index < len(ANCHORS):
        raise ValueError("invalid disease index")
    disease, query = ANCHORS[index]
    inv = state["inventory"]
    if state["disease"] != disease or inv["query"] != query or inv["query_sha256"] != sha256(query.encode()).hexdigest():
        raise ValueError("disease scope mismatch")
    ids = inv["ids"]
    if len(ids) > MAX_ROWS or len(ids) != len(set(ids)) or not set(state["records"]) <= set(ids) or not set(state["failures"]) <= set(ids):
        raise ValueError("invalid record identities")
    if any(row.get("pmid") != p or not row.get("title") for p, row in state["records"].items()):
        raise ValueError("record identity mismatch")
    if any(type(n) is not int or not 1 <= n <= 3 for n in state["failures"].values()):
        raise ValueError("invalid retries")
    return state

def next_cycle(state):
    validate(state)
    index = (state["index"] + 1) % len(ANCHORS)
    return fresh(index, state["cycle"] + int(index == 0))

def advance(state, *, client=None, fetcher=None, save=None, check=None, max_records=600, max_steps=12):
    validate(state)
    if not 1 <= max_records <= 600 or not 1 <= max_steps <= 48:
        raise ValueError("invalid budget")
    client = client or PubMedSource()
    persist = save or (lambda s: None)
    guard = check or (lambda: None)
    if state["terminal"]:
        return state
    inv = state["inventory"]
    for _ in range(max_steps):
        guard()
        if not inv["pending"] or inv.get("storage_limit_reached"):
            break
        event = step(inv, client, storage_limit=MAX_ROWS)
        persist(state)
        if event["status"] == "STORAGE_LIMIT":
            break
    pending = [p for p in inv["ids"] if p not in state["records"] and state["failures"].get(p, 0) < 3]
    pending.sort(key=lambda p: state["failures"].get(p, 0))
    selected = pending[:max_records]
    for offset in range(0, len(selected), MAX_IDS):
        guard()
        batch = selected[offset:offset+MAX_IDS]
        found = {}
        try:
            raw = (fetcher or (lambda ids: _fetch(client, ids)))(batch)
            rows, diagnostics = parse_efetch(raw, batch)
            if not any(diagnostics.values()):
                found = rows
        except Exception:
            pass
        for p in batch:
            row = found.get(p)
            if row and row.get("pubmed_efetch_title"):
                from .new_evidence_radar import compact
                record = compact(p, row)
                state["records"][p] = record
                state["failures"].pop(p, None)
            else:
                state["failures"][p] = min(3, state["failures"].get(p, 0) + 1)
        persist(state)
    remaining = [p for p in inv["ids"] if p not in state["records"] and state["failures"].get(p, 0) < 3]
    state["terminal"] = not remaining and (not inv["pending"] or bool(inv.get("storage_limit_reached")))
    persist(state)
    return state

def report(state):
    validate(state)
    inv = state["inventory"]
    total = len(inv["ids"])
    materialized = len(state["records"])
    unresolved = sum(n >= 3 for n in state["failures"].values())
    complete = inv["query_enumeration_complete"] and materialized == total and not unresolved
    result = make_map(list(state["records"].values()), state["disease"], source_audit={
        "source": "PubMed", "query": inv["query"], "date_range": inv["date_range"],
        "status": "DATE_BOUNDED_CORPUS_MATERIALIZED" if complete else "PARTIAL_CORPUS",
        "inventory_complete_for_date_range": inv["query_enumeration_complete"],
        "inventoried_pmids": total, "materialized_records": materialized,
        "unresolved_efetch_pmids": unresolved, "remaining_pmids": total-materialized-unresolved,
        "unresolved_partitions": len(inv["unresolved"]), "pending_partitions": len(inv["pending"]),
        "storage_limit_reached": bool(inv.get("storage_limit_reached")), "terminal": state["terminal"],
        "abstract_storage": "FIRST_450_CHARS_FULL_ABSTRACT_DESIGN_CUES",
        "systematic_review_coverage_confirmed": False})
    result["prompt_rotation"] = materialized // 60 + state["cycle"]
    result["concept_inventory_counts"] = {k: len(v) for k, v in result.pop("concept_inventory").items()}
    result["review_or_protocol_lead_count"] = len(result["review_or_protocol_leads"])
    result["review_or_protocol_leads"] = result["review_or_protocol_leads"][:30]
    return result

def run_cloud(job, store):
    current = store.load_step(job.id, KEY)
    if current is None:
        historical = store.latest_disease_corpus_checkpoint(job, KEY)
        current = next_cycle(historical) if historical and historical.get("terminal") else historical
        current = current or fresh()
    current = advance(current, save=lambda s: store.save_step(job.id, KEY, s),
                      check=lambda: store.ensure_active(job.id))
    result = report(current)
    from .radar_memory import KEY as MEMORY_KEY, fresh as fresh_memory, run as run_memory, next_watch_anchor
    # Publish memory and last scan together: interrupted saves cannot lose
    # either the retrieved records or the date-window acknowledgement.
    saved = store.load_step(job.id, MEMORY_KEY)
    if saved is None:
        prior = store.latest_disease_corpus_checkpoint(job, MEMORY_KEY)
        memory = prior["memory"] if prior else fresh_memory()
        memory, radar, memory_audit = run_memory(memory, current["disease"], current["inventory"]["query"],
            list(current["records"].values()), check=lambda: store.ensure_active(job.id))
        saved = {"memory":memory,"radar":radar,"memory_audit":memory_audit,"disease":current["disease"]}
        store.save_step(job.id, MEMORY_KEY, saved)
    if saved["disease"] != current["disease"]:
        raise ValueError("same-job radar scope mismatch")
    if "independent_watch" not in saved:
        from copy import deepcopy
        memory=deepcopy(saved["memory"])
        anchor=next_watch_anchor(memory,ANCHORS,current["disease"])
        if anchor:
            name,query=anchor
            # Separate disease memory and explicit provenance. No cross-disease
            # merge into the main corpus, and no claim of a new study family.
            memory,watch,watch_audit=run_memory(memory,name,query,[],
                check=lambda:store.ensure_active(job.id))
            fresh_ids=set(watch_audit["new_pmids"])
            watch_rows=sorted(watch["records"],key=lambda r:(r["pmid"] not in fresh_ids,r.get("review_or_protocol",False),r["pmid"]))
            saved={**saved,"memory":memory,"independent_watch":{"disease":name,"audit":watch_audit,
                "records":watch_rows[:30],"searches":watch["searches"],"qualification_granted":False}}
        else:
            saved={**saved,"independent_watch":{}}
        store.save_step(job.id,MEMORY_KEY,saved)
    radar, memory_audit = saved["radar"], saved["memory_audit"]
    cumulative = saved["memory"]["diseases"][current["disease"]]["records"]
    combined = {**current["records"], **{p:r for p,r in cumulative.items() if p not in current["records"]}}
    merged = make_map(list(combined.values()), current["disease"], source_audit=result["source_audit"])
    merged["prompt_rotation"] = result["prompt_rotation"]
    merged["concept_inventory_counts"] = {k:len(v) for k,v in merged.pop("concept_inventory").items()}
    merged["review_or_protocol_lead_count"] = len(merged["review_or_protocol_leads"])
    merged["review_or_protocol_leads"] = merged["review_or_protocol_leads"][:30]
    # Prioritize newly discovered reports, not merely records with low PMIDs.
    new_pmids=set(memory_audit["new_pmids"])
    radar_rows=sorted(radar["records"],key=lambda r:(r["pmid"] not in new_pmids,r.get("review_or_protocol",False),r["pmid"]))
    merged["new_evidence_radar"] = {**radar,"records":radar_rows[:100]}
    merged["radar_memory_audit"] = memory_audit
    merged["independent_radar_watch"] = saved["independent_watch"]
    merged["source_audit"]["union_report_count"] = len(combined)
    return merged
