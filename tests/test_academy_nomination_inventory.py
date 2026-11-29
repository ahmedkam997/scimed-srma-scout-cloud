import json
import pytest
from scimed_scout.academy.benchmark import NOMINATIONS_PATH
from scimed_scout.academy.nomination_inventory import inventory

def test_inventory_without_network_is_not_a_qualification():
    d=json.loads(NOMINATIONS_PATH.read_text());r=inventory(d)
    assert r["nominations"]==30 and r["unique_requested_pmids"]>0
    assert r["exact_pmids_retrieved"]==0 and not r["qualification_granted"]
    assert r["independently_admitted_cases"]==0

def test_exact_transport_deduplication_and_failure():
    d=json.loads(NOMINATIONS_PATH.read_text());calls=[]
    def fetch(ids):
        calls.extend(ids)
        return ("<PubmedArticleSet>"+"".join(f"<PubmedArticle><MedlineCitation><PMID>{i}</PMID><Article><ArticleTitle>Test</ArticleTitle></Article></MedlineCitation></PubmedArticle>" for i in ids)+"</PubmedArticleSet>").encode()
    r=inventory(d,fetch)
    assert r["status"]=="EXACT_IDENTITIES_RETRIEVED" and len(calls)==len(set(calls))==r["exact_pmids_retrieved"]
    assert not r["qualification_granted"]
    def fail(ids):raise OSError("mock")
    r=inventory(d,fail);assert r["status"]=="PARTIAL_OR_NOT_SEARCHED" and r["errors"]

def test_unverified_nomination_cannot_be_promoted():
    d=json.loads(NOMINATIONS_PATH.read_text());d["cases"][0]["verified_opportunity_label"]="NOVEL"
    with pytest.raises(ValueError):inventory(d)
