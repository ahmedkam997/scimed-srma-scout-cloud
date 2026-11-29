"""Curated supplemental competitor search routes, not PICO equivalence rules.

The three scopes originated in exposed 2026 competitor development controls.
Aliases expand review retrieval only; never apply to trial eligibility.
"""
import re
from .query_optimizer import normalize
# Each row contains trigger population/intervention, search population and
# intervention terms. Broader intervention classes are competitor cues only.
SCOPES=(
 (("atrial fibrillation",),("pulsed field ablation","pulse field ablation"),
  ("atrial fibrillation","paroxysmal atrial fibrillation"),("pulsed field ablation","pulsed-field ablation","pulse field ablation","PFA")),
 (("calcified coronary","coronary calcification"),("intravascular lithotripsy",),
  ("calcified coronary","coronary calcification","calcified coronary lesions"),("intravascular lithotripsy","IVL","coronary lithotripsy")),
 (("tricuspid regurgitation","tricuspid insufficiency"),("transcatheter edge to edge repair","t teer"),
  ("tricuspid regurgitation","tricuspid insufficiency"),("transcatheter edge-to-edge repair","tricuspid transcatheter intervention","T-TEER","tricuspid valve intervention")),
)
def query_terms(pop,inter,source):
    if source not in ("PubMed","Europe PMC"):raise ValueError("unsupported source")
    def term(t):return f'"{t}"[tiab]' if source=="PubMed" else f'TITLE_ABS:"{t}"'
    def group(xs):return "("+" OR ".join(term(t) for t in xs)+")"
    review='(systematic[sb] OR meta-analysis[pt] OR "systematic review"[tiab] OR "meta-analysis"[tiab] OR protocol[tiab])' if source=="PubMed" else '(PUB_TYPE:"systematic review" OR PUB_TYPE:"meta-analysis" OR TITLE_ABS:"systematic review" OR TITLE_ABS:"meta-analysis" OR TITLE_ABS:protocol)'
    return group(pop)+" AND "+group(inter)+" AND "+review
def expanded_review_query(candidate,source="PubMed"):
    pop=normalize(candidate.population);inter=normalize(candidate.intervention_exposure_index_test)
    if re.search(r"\b(?:or|without|not|except|excluding)\b",pop+" "+inter):return ""
    def has(text,term):return (" "+normalize(term)+" ") in (" "+text+" ")
    for ps,ins,pt,it in SCOPES:
        if any(has(pop,p) for p in ps) and any(has(inter,i) for i in ins):
            return query_terms(pt,it,source)
    return ""
