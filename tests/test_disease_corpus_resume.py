from copy import deepcopy
import pytest
from scimed_scout.discovery.disease_corpus_resume import fresh, advance, report, next_cycle, validate
from scimed_scout.cloud.supabase import DiscoveryJob, SupabaseJobStore

class FakeClient:
    base = "https://example.invalid/"
    def __init__(self):
        self.http = self
    def _params(self, params):
        return params
    def get_json(self, url, params):
        return {"esearchresult": {"count": "4", "idlist": ["101", "102", "103", "104"]}}

def fetch(ids):
    return ("<PubmedArticleSet>" + "".join(
        "<PubmedArticle><MedlineCitation><PMID>"+p+"</PMID><Article><ArticleTitle>Sex differences in amyloidosis</ArticleTitle><Abstract><AbstractText>Mortality.</AbstractText></Abstract></Article></MedlineCitation></PubmedArticle>"
        for p in ids) + "</PubmedArticleSet>").encode()

def test_resume_no_refetch_and_complete():
    saved = []
    state = advance(fresh(), client=FakeClient(), fetcher=fetch, max_records=2,
                    save=lambda s: saved.append(deepcopy(s)))
    assert report(state)["source_audit"]["status"] == "PARTIAL_CORPUS"
    requested = []
    def track(ids):
        requested.extend(ids)
        return fetch(ids)
    resumed = advance(saved[-1], client=FakeClient(), fetcher=track, max_records=2)
    assert requested == ["103", "104"]
    assert report(resumed)["source_audit"]["status"] == "DATE_BOUNDED_CORPUS_MATERIALIZED"
    assert resumed["terminal"]
    assert next_cycle(resumed)["index"] == 1
    assert report(resumed)["qualification_granted"] is False

def test_repeated_fetch_failure_is_unresolved():
    state = fresh()
    for _ in range(3):
        state = advance(state, client=FakeClient(), fetcher=lambda ids: b"invalid")
    result = report(state)
    assert result["source_audit"]["unresolved_efetch_pmids"] == 4
    assert result["source_audit"]["status"] == "PARTIAL_CORPUS"
    assert state["terminal"]

def test_scope_integrity():
    state = fresh()
    state["inventory"]["query"] = "other"
    with pytest.raises(ValueError):
        validate(state)

def test_owner_scoped_lookup(monkeypatch):
    store = SupabaseJobStore("https://example.invalid", "anon", "worker")
    selected = []
    loaded = []
    monkeypatch.setattr(store, "_select", lambda params: selected.append(params) or [{"id": "old"}])
    monkeypatch.setattr(store, "load_step", lambda job, key: loaded.append((job, key)) or fresh())
    key = "disease-corpus-state:v1"
    assert store.latest_disease_corpus_checkpoint(DiscoveryJob("new", "Cardiology", "ALL"), key) is None
    assert not selected and not loaded
    job = DiscoveryJob("new", "Cardiology", "ALL", client_token_hash="a"*64)
    assert store.latest_disease_corpus_checkpoint(job, key)["disease"] == "cardiac amyloidosis"
    assert selected[0]["client_token_hash"] == "eq." + "a"*64
    assert selected[0]["specialty"] == "eq.Cardiology"
    assert selected[0]["question_type"] == "eq.ALL"
    assert loaded == [("old", key)]
