"""Published PubMed RCT filter, for supplemental retrieval only.
Cochrane Handbook chapter 4, Box 4.4.a (2008 sensitivity-maximizing).
No clinical eligibility, independent trial count or source clearance implied.
"""
HSSS_PUBMED="((randomized controlled trial[pt] OR controlled clinical trial[pt] OR randomized[tiab] OR placebo[tiab] OR drug therapy[sh] OR randomly[tiab] OR trial[tiab] OR groups[tiab]) NOT (animals[mh] NOT humans[mh]))"
HSSS_REFERENCE="https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-04"
def supplemental_query(clinical_query):
    if not isinstance(clinical_query,str) or not clinical_query.strip():
        raise ValueError("clinical scope required")
    return f"({clinical_query}) AND {HSSS_PUBMED}"
