"""Live NCBI acquisition canary; no user data, AI, queue or qualification."""
import json
from pathlib import Path
from scimed_scout.discovery.disease_corpus_resume import advance, fresh, report

def main():
    path = Path("disease-corpus-canary.json")
    state = advance(fresh(), max_records=30, max_steps=12)
    first = set(state["records"])
    audit1 = report(state)["source_audit"]
    state = json.loads(json.dumps(state))
    state = advance(state, max_records=30, max_steps=12)
    second = set(state["records"])
    audit2 = report(state)["source_audit"]
    success = bool(first) and first < second and audit2["materialized_records"] == len(second)
    result = {"first": audit1, "second": audit2, "first_records": len(first),
              "new_records": len(second-first), "retained_records": len(first & second),
              "live_resume_canary_passed": success, "qualification_granted": False}
    path.write_text(json.dumps(result, indent=2)+"\n")
    print(json.dumps(result))
    return 0 if success else 1

if __name__ == "__main__":
    raise SystemExit(main())
