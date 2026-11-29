"""Prepare verified Cohen development corpora for ASReview, preserving rows.
No publication or trial eligibility inference; no training/test split claims.
"""
import argparse,csv,json
from pathlib import Path
from .datasets import audit_manifest

def prepare(stage,dataset,output):
    paths={"cohen-statins":"statins.csv","cohen-ace":"ace.csv"}
    if dataset not in paths:raise ValueError("unsupported corpus")
    report=audit_manifest(stage,dataset_ids=[dataset])
    if report["datasets"][dataset]["status"]!="VERIFIED":raise ValueError("unverified source corpus")
    src=stage/paths[dataset]
    with src.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f);cols={k.casefold():k for k in reader.fieldnames or []}
        def field(*names):
            return next((cols[n] for n in names if n in cols),None)
        title=field("title","articletitle","article_title");abstract=field("abstract","abstracttext","abstract_text")
        label=field("label_included")
        if not title or not abstract or not label:raise ValueError("missing title, abstract or label columns")
        rows=[{"title":r[title] or "","abstract":r[abstract] or "","label_included":r[label].strip()} for r in reader]
    if not rows or set(r["label_included"] for r in rows)!={"0","1"}:raise ValueError("invalid reference labels")
    # Retain every record including missing text; no hidden denominator changes.
    empty=sum(not (r["title"].strip() or r["abstract"].strip()) for r in rows)
    with output.open("x",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=["title","abstract","label_included"]);w.writeheader();w.writerows(rows)
    return {"dataset":dataset,"records":len(rows),"positive_records":sum(r["label_included"]=="1" for r in rows),
            "empty_text_records":empty,"scope":"DEVELOPMENT_ONLY","qualification_granted":False}

def main():
    p=argparse.ArgumentParser();p.add_argument("--stage",type=Path,required=True);p.add_argument("--dataset",required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    print("COHEN_INPUT",json.dumps(prepare(a.stage,a.dataset,a.output)))
if __name__=="__main__":main()
