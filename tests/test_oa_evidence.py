import json
from scimed_scout.discovery.oa_evidence import collect,extract_jats,extract_bioc

def record(rid="P:1"):
    return {"id":rid,"pmcid":"PMC1234567","pmid":["12345"],"doi":["10.1000/a"]}
def jats(pmid="12345",pmc="1234567"):
    return f'<article><front><article-meta><article-id pub-id-type="pmid">{pmid}</article-id><article-id pub-id-type="pmc">{pmc}</article-id><article-id pub-id-type="doi">10.1000/a</article-id></article-meta></front><body><sec><title>Methods</title><p>We randomized participants to placebo.</p><sec><title>Eligibility</title><p>Eligible patients were assigned.</p></sec></sec><sec><title>Results</title><p>Risk of an event was reported.</p></sec><sec><title>Discussion</title><p>Other trials randomized 999 patients.</p></sec></body></article>'.encode()

def packet(*rs):
    return {"candidate_id":"c","primary_report_index":list(rs)}

def test_jats_identity_and_section_scope():
    rows=extract_jats(record(),jats(),"https://example.org")
    assert {x["section"] for x in rows}=={"METHODS","RESULTS"}
    assert len(rows)==3 and all("999" not in r["excerpt"] for r in rows)
    assert extract_jats(record(),jats(pmid="99999"),"x") is None
    assert extract_jats(record(),jats(pmc="7654321"),"x") is None

def test_bioc_identity_conflict():
    data=[{"documents":[{"id":"1234567","passages":[{"infons":{"section_type":"METHODS","pmid":"99999"},"text":"Randomized participants."}]}]}]
    assert extract_bioc(record(),json.dumps(data).encode(),"x") is None
    data[0]["documents"][0]["passages"][0]["infons"]["pmid"]="12345"
    assert extract_bioc(record(),json.dumps(data).encode(),"x")

def test_no_duplicate_requests_or_false_clearance():
    calls=[]
    def fetch(url):calls.append(url);return jats()
    p=packet(record(),record("E:1"))
    r=collect(p,fetcher=fetch,max_calls=1)
    assert len(calls)==1 and len(r["records"])==1
    assert next(iter(r["records"].values()))["report_ids"]==["E:1","P:1"]
    assert not r["study_eligibility_confirmed"] and not r["qualification_granted"]
    s=collect(p,previous=r,fetcher=fetch,max_calls=1)
    assert s["source_calls"]==0 and len(calls)==1

def test_resume_uses_alternate_route_and_caps_requests():
    calls=[]
    def fetch(url):calls.append(url);raise TimeoutError()
    p=packet(record());r=collect(p,fetcher=fetch,max_calls=1)
    assert r["remaining_retryable"]==1
    r=collect(p,previous=r,fetcher=fetch,max_calls=1)
    assert len(calls)==2 and "BioC_json" in calls[1]
    assert not r["qualification_granted"]

def test_missing_oa_identity_is_not_exclusion():
    r=collect(packet({"id":"x","pmid":["12345"]}),fetcher=lambda u:None)
    assert r["reports_without_verified_oa_identity"]==["x"]
    assert r["source_calls"]==0 and not r["study_eligibility_confirmed"]

def test_xml_entity_payload_rejected():
    assert extract_jats(record(),b'<!DOCTYPE article [<!ENTITY e "abc">]><article/>',"x") is None
