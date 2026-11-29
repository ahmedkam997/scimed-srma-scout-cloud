from datetime import date
from types import SimpleNamespace
import pytest
from scimed_scout.discovery.rct_filters import supplemental_query
from scimed_scout.academy.rct_filter_comparison import run
from scimed_scout.domain import SourceStatus

def test_cochrane_filter_is_parenthesized_and_requires_scope():
    q=supplemental_query("aspirin OR acetylsalicylic acid")
    assert q.startswith("(aspirin OR acetylsalicylic acid) AND ((")
    assert "drug therapy[sh]" in q and "groups[tiab]" in q and "NOT (animals[mh] NOT humans[mh])" in q
    with pytest.raises(ValueError):supplemental_query("")

def test_paired_retrieval_uses_same_budget_and_no_labels():
    calls=[]
    def get(url,p):
        q=p["term"];assert "99991" not in q
        ids=["99991","99992"] if "groups[tiab]" in q else ["99992"]
        return {"esearchresult":{"count":str(len(ids)),"idlist":ids}}
    def search(q,limit):
        assert limit==60 and "99991" not in q;calls.append(q)
        return SimpleNamespace(records=[],status=SourceStatus.SEARCHED_NEGATIVE)
    c=SimpleNamespace(base="x",http=SimpleNamespace(get_json=get),_params=lambda x:x,search=search)
    r=run(c,[("example","test","random*[tiab]",date(2020,1,1),date(2021,1,1),{"99991"})])
    assert len(calls)==2 and r["cases"][0]["variants"]["legacy"]["matched_reference_reports"]==0
    assert r["cases"][0]["union"]["matched_reference_reports"]==1
    assert not r["qualification_granted"]
