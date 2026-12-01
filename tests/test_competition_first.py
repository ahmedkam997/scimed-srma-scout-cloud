from types import SimpleNamespace
from datetime import date
from scimed_scout.discovery.competition_first import scan,prompt,AREAS
def test_review_first_all_areas_and_no_novelty_from_missing_review():
    calls=[]
    def search(q,limit):
        calls.append(q)
        is_review="NOT" not in q
        ids=["1"] if is_review else ["2","3"]
        return SimpleNamespace(records=[SimpleNamespace(record_id=p) for p in ids],
                               status=SimpleNamespace(value="SEARCHED_POSITIVE"),total_count=100)
    def fetch(ids):
        titles={"1":"Remote monitoring in cardiology: systematic review",
                "2":"Randomized remote monitoring with wearable sensors",
                "3":"Randomized remote monitoring using wearable sensors"}
        return ("<PubmedArticleSet>"+"".join(f"<PubmedArticle><MedlineCitation><PMID>{p}</PMID><Article><ArticleTitle>{titles[p]}</ArticleTitle></Article></MedlineCitation></PubmedArticle>" for p in ids)+"</PubmedArticleSet>").encode()
    m=scan(client=SimpleNamespace(search=search),fetcher=fetch,today=date(2026,12,1))
    assert len(m["areas"])==len(AREAS)
    assert all("NOT" not in q for q in calls[:len(AREAS)])
    assert all("NOT" in q for q in calls[len(AREAS):])
    assert m["unique_records"]==3
    assert not m["qualification_granted"]
    assert not m["scientific_coverage_complete"]
    cells=[c for a in m["areas"] for c in a["cells"]]
    assert cells and all(c["novelty_confirmed"] is False and c["independent_families_confirmed"] is None for c in cells)
    assert any(c["sample_review_matches"] for c in cells)
    assert "does not establish novelty" in prompt(m)
