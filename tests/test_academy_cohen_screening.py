import csv
import pytest
from scimed_scout.academy import cohen_screening as c

def test_cohen_keeps_rows_and_reference_labels(tmp_path,monkeypatch):
    monkeypatch.setattr(c,"audit_manifest",lambda *a,**k:{"datasets":{"cohen-statins":{"status":"VERIFIED"}}})
    (tmp_path/"statins.csv").write_text("record_id,pubmedID,Title,Abstract,label_included\n1,10,A,B,1\n2,,,C,0\n3,30,,,1\n")
    out=tmp_path/"ready.csv";r=c.prepare(tmp_path,"cohen-statins",out)
    assert r["records"]==3 and r["positive_records"]==2 and r["empty_text_records"]==1
    assert not r["qualification_granted"]
    with out.open() as f:assert [r["label_included"] for r in csv.DictReader(f)]==["1","0","1"]
def test_unverified_input_not_processed(tmp_path,monkeypatch):
    monkeypatch.setattr(c,"audit_manifest",lambda *a,**k:{"datasets":{"cohen-statins":{"status":"INCOMPLETE"}}})
    with pytest.raises(ValueError,match="unverified"):c.prepare(tmp_path,"cohen-statins",tmp_path/"out.csv")
