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


def test_design_strata_are_leads_not_family_counts():
    rows = [
        {"pmid": "11", "title": "Renal function and mortality in amyloidosis",
         "abstract": "Diagnostic sensitivity was also reported.", "types": ["Journal Article"]},
        {"pmid": "12", "title": "Renal function and survival in amyloidosis",
         "abstract": "A prognostic cohort.", "types": ["Journal Article"]},
        {"pmid": "13", "title": "Renal function after randomized therapy",
         "types": ["Randomized Controlled Trial"]},
    ]
    report = make_map(rows, "amyloidosis")
    assert report["design_report_lead_counts"] == {"RCT": 1, "PROGNOSIS": 2, "DTA": 1, "OTHER": 0}
    assert report["design_leads_nonexclusive"] is True
    assert report["design_clusters"]["PROGNOSIS"][0]["pmids"] == ["11", "12"]
    assert report["confirmed_independent_eligible_studies"] is None


def test_review_sized_cells_not_drowned_by_generic_terms():
    rows = [{"pmid": str(i + 100), "title": ("Sex differences" if i < 7 else "Other topic") +
             " in amyloidosis", "abstract": "Mortality", "mesh": ["Generic heading"]}
            for i in range(100)]
    report = make_map(rows, "amyloidosis")
    clusters = report["design_clusters"]["PROGNOSIS"]
    assert clusters[0]["pmids"] == [str(i+100) for i in range(7)]
    assert any(x["concept"] == "sex differences" for x in report["concept_inventory"]["PROGNOSIS"])
    assert not report["qualification_granted"]


def test_corpus_link_keeps_design_and_leads_separate():
    from types import SimpleNamespace
    from scimed_scout.discovery.disease_corpus import link_corpus_candidate
    cluster = {"concept": "sex differences", "report_lead_count": 7, "pmids": ["1", "2"]}
    report = {"disease": "amyloidosis", "design_clusters": {"PROGNOSIS": [cluster], "RCT": []}}
    candidate = SimpleNamespace(question_type="PROGNOSIS", title="Sex differences in amyloidosis",
                                population="amyloidosis", intervention_exposure_index_test="sex",
                                comparator_reference="male")
    result = link_corpus_candidate(candidate, report)
    assert result["links"][0]["pmids"] == ["1", "2"]
    assert result["priority_signal"] == 7
    assert result["eligibility_confirmed"] is False
    candidate.question_type = "EFFECTIVENESS"
    assert not link_corpus_candidate(candidate, report)["links"]
