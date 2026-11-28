"""Combine saved SciMed JSON reports into a bounded, read-only rescue plan."""
import argparse
import json
from pathlib import Path
from scimed_scout.discovery.scientific_recovery import build_recovery_plan

def main():
    p=argparse.ArgumentParser()
    p.add_argument("reports",type=Path,nargs="+")
    p.add_argument("--limit",type=int,default=5)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if a.output.resolve() in {x.resolve() for x in a.reports}:
        p.error("output must not overwrite input evidence")
    result=build_recovery_plan([json.loads(x.read_text(encoding="utf-8")) for x in a.reports],limit=a.limit)
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
if __name__=="__main__":main()
