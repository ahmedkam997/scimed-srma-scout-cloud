from types import SimpleNamespace
from scimed_scout.academy.competitor_replay import run
from scimed_scout.sources.base import SearchRecord,SearchResult
from scimed_scout.domain import SourceStatus
def test_competitor_replay_never_sends_known_reference_ids_or_clears_novelty():
    c={"id":"test","population":"A","intervention":"B","terms":["B","B alias"],"pop_terms":["A","A alias"],"references":["999999"]}
    def search(q,limit):
        assert "999999" not in q and limit==40
        return SearchResult("PubMed",q,SourceStatus.SEARCHED_POSITIVE,[SearchRecord("PubMed","999999","Review")],1)
    report=run([SimpleNamespace(name="PubMed",search=search)],[c])
    assert report["cases"][0]["variants"]["expanded"]["known_reference_recall"]==1
    assert not report["confirmed_absence_of_competitors"] and not report["qualification_granted"]
