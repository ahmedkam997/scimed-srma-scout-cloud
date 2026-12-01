from scimed_scout.discovery.disease_corpus import parse_nbib, make_map, corpus_prompt, collect_live

FIXTURE = """PMID- 101
TI  - Sex differences in cardiac amyloidosis
AB  - First line
      second line.
PT  - Journal Article
MH  - Sex Factors

PMID- 102
TI  - Sex differences and survival in cardiac amyloidosis
PT  - Journal Article
MH  - Sex Factors

PMID- 103
TI  - Sex differences in cardiac amyloidosis: a systematic review
PT  - Systematic Review
"""

def test_import_and_report_identity():
    rows = parse_nbib(FIXTURE)
    assert len(rows) == 3
    assert rows[0]["abstract"] == "First line second line."
    report = make_map(rows + rows, "cardiac amyloidosis")
    assert report["unique_report_count"] == 3
    assert report["review_or_protocol_leads"][0]["pmid"] == "103"
    assert any(c["pmids"] == ["101", "102"] for c in report["clusters"])
    assert report["qualification_granted"] is False
    assert report["confirmed_independent_eligible_studies"] is None
    assert report["novelty_confirmed"] is False
    assert "101" in corpus_prompt(report)
    assert "103" not in corpus_prompt(report)

def test_missing_identity_cannot_inflate():
    report = make_map([{"title": "sex differences"}, {"pmid": "4", "title": ""}], "amyloidosis")
    assert report["unique_report_count"] == 0
    assert report["clusters"] == []
    assert corpus_prompt(report) == ""

def test_live_bounded_export_is_partial():
    class Client:
        base = "https://example.invalid/"
        http = None
        def __init__(self):
            self.http = self
        def _params(self, params):
            return params
        def get_json(self, url, params):
            return {"esearchresult": {"count": "3", "idlist": ["101", "102", "103"]}}
    def fetch(ids):
        return ("<PubmedArticleSet>" + "".join(
            "<PubmedArticle><MedlineCitation><PMID>"+p+"</PMID><Article><ArticleTitle>Sex differences in amyloidosis</ArticleTitle></Article></MedlineCitation></PubmedArticle>"
            for p in ids) + "</PubmedArticleSet>").encode()
    result = collect_live("amyloidosis", "amyloidosis", client=Client(), fetcher=fetch, max_records=2)
    assert result["source_audit"]["inventory_complete_for_date_range"]
    assert result["source_audit"]["status"] == "PARTIAL_CORPUS"
    assert result["source_audit"]["materialized_records"] == 2
    assert not result["qualification_granted"]
