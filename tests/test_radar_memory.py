from datetime import date
from scimed_scout.discovery.radar_memory import fresh,run

D=date(2026,12,1)
def record(p):
    return {"pmid":p,"title":"Report "+p,"radar_sources":["RECENT_DP"]}
def fake(rows,reported=100,unresolved=()):
    def scan(query, corpus, *, today, check,date_windows,scheduled_protocol_ids,retry_pmids):
        return {"records":rows,"unresolved_pmids":list(unresolved),"registry_audit":[],
            "searches":[{"channel":"RECENT_"+f.upper(),"status":"SEARCHED_POSITIVE",
                         "reported":reported,"retrieved":len(rows)} for f in date_windows]}
    return scan

def test_persists_new_records_and_partitions_without_duplicate():
    m,r,a=run(fresh(),"TAVI","TAVI[tiab]",[],today=D,scanner=fake([record("1")],unresolved=["9"]))
    assert a["new_pmids"]==["1"]
    assert a["pending_windows"]=={"dp":2,"edat":2}
    assert a["pending_pmids"]==1
    m,r,a=run(m,"TAVI","TAVI[tiab]",[],today=D,scanner=fake([record("1"),record("9")],reported=2))
    assert a["new_pmids"]==["9"]
    assert a["pending_pmids"]==0
    assert a["cumulative_radar_reports"]==2
    assert a["pending_windows"]=={"dp":1,"edat":1}
    m,r,a=run(m,"other","other[tiab]",[],today=D,scanner=fake([],reported=0))
    assert set(m["diseases"]["TAVI"]["records"])=={"1","9"}
    assert not a["qualification_granted"]

def test_protocol_queue_fairness():
    corpus=[{"pmid":str(i+1),"title":"Trial protocol","types":["Clinical Trial Protocol"],
             "trial_registration_ids":["NCT%08d"%i]} for i in range(1,13)]
    calls=[]
    def scanner(query,corpus,*,today,check,date_windows,scheduled_protocol_ids,retry_pmids):
        calls.append(scheduled_protocol_ids)
        return {"records":[],"unresolved_pmids":[],"registry_audit":[{"nct":n,"status":"CHECKED","result_references":0} for n in scheduled_protocol_ids],
                "searches":[{"channel":"RECENT_"+f.upper(),"status":"SEARCHED_NEGATIVE","reported":0,"retrieved":0} for f in date_windows]}
    m,_,_=run(fresh(),"TAVI","TAVI",corpus,today=D,scanner=scanner)
    m,_,a=run(m,"TAVI","TAVI",[],today=D,scanner=scanner)
    assert len(set(calls[0]+calls[1]))==12
    assert a["protocols_tracked"]==12


def test_date_overlap_and_failed_retry_rotation():
    from scimed_scout.discovery.radar_memory import new_disease, plan, apply
    from datetime import timedelta
    state=new_disease("TAVI",D)
    state["pending_pmids"]=[str(i) for i in range(1,81)]
    planned=plan(state,[],D)
    assert planned["retry_pmids"]==[str(i) for i in range(1,61)]
    result={"records":[],"unresolved_pmids":planned["retry_pmids"],"registry_audit":[],
            "searches":[{"channel":"RECENT_"+f.upper(),"status":"SEARCHED_NEGATIVE","reported":0,"retrieved":0} for f in planned["date_windows"]]}
    apply(state,result,planned,D,[])
    assert state["pending_pmids"][:20]==[str(i) for i in range(61,81)]
    tomorrow=D+timedelta(days=1)
    next_plan=plan(state,[],tomorrow)
    assert next_plan["date_windows"]["dp"]["end"]==str(tomorrow)
    assert next_plan["date_windows"]["dp"]["start"]==str(D-timedelta(days=6))

def test_protocol_checked_not_repeated_same_day():
    from scimed_scout.discovery.radar_memory import new_disease, plan
    state=new_disease("TAVI",D)
    state["protocols"]={"NCT00000001":{"last_attempt":str(D),"attempts":1,"status":"CHECKED"}}
    assert plan(state,[],D)["scheduled_protocol_ids"]==[]

def test_radar_only_report_reaches_prompt():
    from scimed_scout.discovery.disease_corpus import corpus_prompt
    report={"disease":"TAVI","clusters":[],"new_evidence_radar":{"records":[record("123")]},
            "radar_memory_audit":{"new_pmids":["123"]}}
    assert '"pmid": "123"' in corpus_prompt(report)
    assert '"new_to_memory": true' in corpus_prompt(report)


def test_independent_anchor_schedule_does_not_wait_for_corpus_completion():
    from scimed_scout.discovery.radar_memory import next_watch_anchor
    memory=fresh()
    anchors=[("A","a"),("B","b"),("C","c")]
    assert next_watch_anchor(memory,anchors,"A")==("B","b")
    assert next_watch_anchor(memory,anchors,"A")==("C","c")
    assert next_watch_anchor(memory,anchors,"A")==("B","b")
    assert next_watch_anchor(memory,anchors,"B")==("C","c")
