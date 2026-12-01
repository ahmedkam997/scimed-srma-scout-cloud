"""Isolated live hybrid discovery pilot, real sources and configured free AI.

No production writes, no private topic history, no artificial signatures.
Public run output is aggregate only; this is a holdout engineering test,
not a new research recommendation or validated systematic search.
"""
from collections import Counter
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from types import SimpleNamespace
import json
import os
import tempfile
import time

from scimed_scout.ai import CandidateDiscoveryService
from scimed_scout.ai.adaptive_router import AdaptiveFreeRouter
from scimed_scout.competitors import SemanticCompetitorAssessor
from scimed_scout.discovery import DiscoveryNoveltyService,DiscoveryScoringService,ReviewDiscoveryOrchestrator
from scimed_scout.discovery.advanced_competition import AdvancedCompetitionPreflight,audit_candidate
from scimed_scout.discovery.disease_corpus import corpus_prompt,link_corpus_candidate
from scimed_scout.discovery.disease_corpus_resume import fresh,KEY,run_cloud
from scimed_scout.discovery.open_access_dates import OpenAccessSearchDateResolver
from scimed_scout.discovery.scientific_verification_v2 import snapshot
from scimed_scout.run_telemetry import MeteredDiscoveryProvider
from scimed_scout.sources import build_default_source_clients
from scimed_scout.sources.europe_pmc import EuropePMCSource
from scimed_scout.storage import SQLiteLedger,ProjectRecord,CandidateRecord

class IsolatedStore:
    def __init__(self):
        self.steps={KEY:fresh(index=4)}
    def load_step(self,job_id,key):
        return self.steps.get(key)
    def save_step(self,job_id,key,value):
        self.steps[key]=json.loads(json.dumps(value))
    def latest_disease_corpus_checkpoint(self,job,key):
        return None
    def ensure_active(self,job_id):
        return None

class BoundedProvider(MeteredDiscoveryProvider):
    def complete(self,request):
        if self.requests>=10:
            raise RuntimeError("Pilot logical model budget exhausted")
        return super().complete(request)

def main():
    started=time.monotonic()
    out={"status":"STARTED","qualification_granted":False,"pdf_archive_required":False,
         "production_written":False,"historical_duplicate_check_performed":False,
         "independent_scientific_adjudication_performed":False}
    path=Path("hybrid-scientific-pilot.json")
    def save():
        path.write_text(json.dumps(out,indent=2)+"\n")
        print("PILOT "+json.dumps(out),flush=True)
    save()
    try:
        sources=build_default_source_clients()
        pubmed=next(s for s in sources if s.name=="PubMed")
        # Actual disease-corpus and radar orchestration with an isolated store.
        report=run_cloud(SimpleNamespace(id="hybrid-pilot"),IsolatedStore())
        out["corpus"]={k:report["source_audit"].get(k) for k in
           ("status","inventoried_pmids","materialized_records","union_report_count","storage_limit_reached","pending_partitions")}
        out["radar"]={k:report["radar_memory_audit"].get(k) for k in
            ("cumulative_radar_reports","protocols_tracked","pending_pmids","pending_windows")}
        out["independent_radar_disease"]=(report.get("independent_radar_watch") or {}).get("disease")
        save()
        # Published PAH review used as a negative control, not as a new PICO.
        control=CandidateRecord(candidate_id="control",project_id="control-project",specialty="Cardiology",
            title="Prognostic value of TAPSE/sPAP in pulmonary arterial hypertension",
            question_type="PROGNOSIS",population="pulmonary arterial hypertension",
            intervention_exposure_index_test="TAPSE/sPAP",comparator_reference="higher versus lower ratio",
            outcomes=["mortality","clinical worsening"],eligible_designs=["COHORT"])
        result=audit_candidate(control,sources,limit=15,fulltext_budget=0)
        retrieved={v["record_id"] for r in result["published_review_leads"] for v in r["variants"]}
        out["control"]={"expected_review_retrieved":"42106158" in retrieved,
                        "review_groups":result["review_identity_groups"],"registry_leads":len(result["registration_or_protocol_leads"]),
                        "qualification_granted":result["qualification_granted"],"routes":result["routes"]}
        save()
        router=AdaptiveFreeRouter.from_env()
        if not router.primary.api_key:
            out.update(status="MODEL_CONFIGURATION_UNAVAILABLE")
            save();return 1
        provider=BoundedProvider(router)
        with tempfile.TemporaryDirectory() as folder:
            with SQLiteLedger(Path(folder)/"pilot.sqlite") as ledger:
                ledger.upsert_project(ProjectRecord("pilot","Cardiology",question_type="ALL"))
                # Suppress unpublished draft content on this public repository.
                with open(os.devnull,"w") as sink,redirect_stdout(sink),redirect_stderr(sink):
                    generator=CandidateDiscoveryService(provider,ledger)
                    candidates=generator.generate_and_store(project_id="pilot",specialty="Cardiology",
                        question_types=["EFFECTIVENESS","PROGNOSIS","DIAGNOSTIC_ACCURACY","NETWORK_META_ANALYSIS"],
                        count=3,additional_context=corpus_prompt(report)+
                        "\nUse new, coherent questions anchored in the observed evidence. Do not propose the published TAPSE/sPAP PAH control.")
                    for c in candidates:
                        c.metadata={**(c.metadata or {}),"disease_corpus_link":link_corpus_candidate(c,report)}
                        ledger.upsert_candidate(c)
                out["generated_drafts"]=len(candidates)
                out["corpus_linked_drafts"]=sum(bool((c.metadata or {}).get("disease_corpus_link",{}).get("links")) for c in candidates)
                out["model_logical_requests"]=provider.requests
                if not candidates:
                    out.update(status="NO_DRAFTS_GENERATED")
                    save();return 1
                preflight=AdvancedCompetitionPreflight(pubmed,sources,max_candidates=3,per_query=10,
                    max_competition_candidates=2,competition_limit=10,pause_seconds=.5,review_risk_preflight=True)
                novelty=DiscoveryNoveltyService(ledger,SemanticCompetitorAssessor(provider),
                    search_date_resolver=OpenAccessSearchDateResolver(),max_reviews=12,max_registrations=8,
                    max_fulltext_reviews=1,batch_size=3,enrichment_client=EuropePMCSource(),max_enrichment_lookups=1)
                engine=ReviewDiscoveryOrchestrator(ledger,sources,novelty_service=novelty,
                    scoring_service=DiscoveryScoringService(provider),evidence_preflight=preflight,
                    require_pico_signals=True,optimize_literature_queries=True,adaptive_search=True,
                    strict_first_choice=True,strict_corpus_verifier=None)
                save()
                with open(os.devnull,"w") as sink,redirect_stdout(sink),redirect_stderr(sink):
                    run=engine.run("pilot",min_verify=1,max_verify=2,final_options=1,limit_per_query=10,
                        adaptive_extra=0,recovery_pass=False)
                statuses=Counter(r.candidate_status.value for r in run.verified)
                out["deep_audits"]=len(run.verified)
                out["candidate_status_counts"]=dict(statuses)
                out["source_status_counts"]=dict(Counter(v.value for r in run.verified for v in r.coverage.source_statuses.values()))
                out["primary_report_lead_counts"]=[r.evidence.unique_primary_study_candidates for r in run.verified]
                out["signed_adjudication_packets"]=0
                out["candidate_packets_constructed"]=sum(bool(snapshot(ledger,ledger.get_candidate(r.candidate_id))) for r in run.verified)
                out["qualified_count"]=len(run.qualified_option_candidate_ids)
                out["model_logical_requests"]=provider.requests
                out["status"]="COMPLETED_NO_GO" if not out["qualified_count"] else "UNEXPECTED_QUALIFICATION"
    except Exception as exc:
        out.update(status="PILOT_FAILED",error_type=type(exc).__name__)
    out["elapsed_seconds"]=round(time.monotonic()-started,2)
    save()
    return 0 if out["status"]=="COMPLETED_NO_GO" and out.get("deep_audits",0)>0 and out.get("control",{}).get("expected_review_retrieved") else 1

if __name__=="__main__":
    raise SystemExit(main())
