"""Collect OA evidence cues from an exported adjudication packet, resumably."""
import argparse,json
from pathlib import Path
from scimed_scout.discovery.oa_evidence import collect

def main():
    p=argparse.ArgumentParser()
    p.add_argument("packet",type=Path)
    p.add_argument("--previous",type=Path)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--max-calls",default=4,type=int)
    a=p.parse_args()
    if a.output.resolve() in {x.resolve() for x in (a.packet,a.previous) if x}:p.error("output must not overwrite evidence input")
    r=collect(json.loads(a.packet.read_text()),previous=json.loads(a.previous.read_text()) if a.previous else None,max_calls=a.max_calls)
    a.output.write_text(json.dumps(r,indent=2,ensure_ascii=False)+"\n")
if __name__=="__main__":main()
