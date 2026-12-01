from datetime import date
from types import SimpleNamespace
from scimed_scout.discovery.new_evidence_radar import scan, compact
from scimed_scout.domain import SourceStatus

def test_missing_primary_recovered_and_existing_report_deduplicated():
    protocol={"pmid":"37634655","title":"Rationale and design of ACASA-TAVI",
              "types":["Clinical Trial Protocol"],"trial_registration_ids":["NCT05035277"]}
    known={"pmid":"42669071","title":"NOTION-4","types":["Randomized Controlled Trial"]}
    def search(q,limit):
        ids=["42669071"] if "[edat]" in q or "[dp]" in q else ["37634655","42669043"]
        return SimpleNamespace(records=[SimpleNamespace(record_id=p) for p in ids],
                               status=SourceStatus.SEARCHED_POSITIVE,total_count=len(ids))
    def fetch(ids):
        return ("<PubmedArticleSet>"+"".join("<PubmedArticle><MedlineCitation><PMID>"+p+"</PMID><Article><ArticleTitle>test "+p+"</ArticleTitle></Article></MedlineCitation></PubmedArticle>" for p in ids)+"</PubmedArticleSet>").encode()
    def lookup(n):
        return {"protocolSection":{"identificationModule":{"nctId":n},"referencesModule":{"references":[{"type":"RESULT","pmid":"42669043"}]}}}
    result=scan("TAVI[tiab]",[protocol,known],client=SimpleNamespace(search=search),fetcher=fetch,
                registry_lookup=lookup,today=date(2026,12,1))
    records={r["pmid"]:r for r in result["records"]}
    assert set(records)=={"37634655","42669043","42669071"}
    assert result["new_report_leads"]==1
    assert records["42669043"]["already_in_corpus"] is False
    assert records["42669071"]["already_in_corpus"] is True
    assert "REGISTRY_RESULT:NCT05035277" in records["42669043"]["radar_sources"]
    assert result["qualification_granted"] is False
    assert result["coverage_complete"] is False

def test_registration_preserved_beyond_abstract_excerpt():
    row={"pubmed_efetch_title":"Protocol","abstractText":"x"*1000+" Trial registration: NCT05035277",
         "pubtype":["Clinical Trial Protocol"],"mesh_headings":[],"trial_registration_ids":[]}
    result=compact("1",row)
    assert result["trial_registration_ids"]==["NCT05035277"]
    assert len(result["abstract"])==450
