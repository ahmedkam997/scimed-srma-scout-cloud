from types import SimpleNamespace
from scimed_scout.academy.inventory_replay import run
def test_inventory_replay_queries_do_not_contain_labels_and_deduplicate():
    calls=[]
    def get(url,params):
        assert "30834266" not in params["term"] and "9613910" not in params["term"]
        calls.append(params)
        return {"esearchresult":{"count":"2","idlist":["16899775","123"]}}
    r=run(SimpleNamespace(base="test/",http=SimpleNamespace(get_json=get),_params=lambda p:p))
    assert len(calls)==2 and r["union"]["unique_identifiers"]==2
    assert r["union"]["matched"]==1 and r["union"]["enumeration_complete"]
    assert not r["qualification_granted"]
def test_incomplete_inventory_has_no_recall_estimate():
    def get(*a):raise OSError("failed")
    r=run(SimpleNamespace(base="test/",http=SimpleNamespace(get_json=get),_params=lambda p:p))
    assert r["union"]["relative_reference_report_recall"] is None
    assert not r["union"]["enumeration_complete"]
