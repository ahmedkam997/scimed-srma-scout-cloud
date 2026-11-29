import json
from types import SimpleNamespace
from scimed_scout.academy.aspirin_replay import CASE,run
from scimed_scout.domain import SourceStatus
def test_aspirin_replay_uses_no_reference_labels_in_queries():
    data=json.loads(CASE.read_text());calls=[]
    def check(q):
        for x in data["known_reference_reports"]:assert x["pmid"] not in q
        assert data["followup"]["pmid"] not in q
        assert '"2013/01/01"[dp]' in q and '"2018/11/01"[dp]' in q
        calls.append(q)
    def get(url,p):
        check(p["term"]);return {"esearchresult":{"count":"3","idlist":["30146931","30158069","30221597"]}}
    def search(q,limit):
        check(q);assert limit==60
        return SimpleNamespace(status=SourceStatus.SEARCHED_POSITIVE,records=[SimpleNamespace(record_id="30146931")])
    client=SimpleNamespace(base="test/",_params=lambda p:p,http=SimpleNamespace(get_json=get),search=search)
    r=run(client,data)
    assert len(calls)==4 and all(v["relative_report_recall"]==1 and v["bounded_relative_report_recall"]==1/3 for v in r["routes"].values())
    assert not r["qualification_granted"] and not r["independent_validation_passed"]
