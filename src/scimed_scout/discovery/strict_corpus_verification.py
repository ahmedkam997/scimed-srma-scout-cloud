"""Strict corpus First Choice: signed source-linked evidence; optional PDF archive.

The original V2 RCT update/correction verifier is not weakened or replaced.
This experimental verifier supports novel questions and a narrow pairwise RCT
update/correction subgate. Other update/correction designs fail closed. A human
approval is not software proof of clinical truth. The archive verifier checks
bytes, location and digest, not whether a PDF's scientific assertions are true.
"""
from __future__ import annotations
import hashlib
import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

from .adjudication import evidence, nonempty
from .scientific_verification_v2 import authenticated, digest, source_linked
from .strict_design_readiness import assess_design, assess_ratings
from .gates import final_discovery_decision
from scimed_scout.verification.coverage import DEFINITIVE

VERSION = "SCIENTIFIC_VERIFICATION_CORPUS_V1"
ID = re.compile(r"[A-Za-z0-9_-]{1,200}")
SHA = re.compile(r"[a-f0-9]{64}")

class DriveArchiveVerifier:
    """Read-only verification against an operator-authorized Included Studies folder."""
    def __init__(self, token, folder_id, *, opener=None, max_bytes=50_000_000):
        if not token or not ID.fullmatch(folder_id):
            raise ValueError("missing authorized Drive configuration")
        self.token, self.folder_id = token, folder_id
        self.opener = opener or urllib.request.urlopen
        self.max_bytes = max_bytes

    def _get(self, file_id, params, limit):
        if not ID.fullmatch(file_id):
            raise ValueError("invalid Drive file id")
        url = "https://www.googleapis.com/drive/v3/files/" + file_id + "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={"Authorization": "Bearer " + self.token})
        with self.opener(req, timeout=30) as response:
            content = response.read(limit + 1)
        if len(content) > limit:
            raise ValueError("Drive file exceeds verification limit")
        return content

    def __call__(self, row):
        if row.get("folder_id") != self.folder_id:
            return False
        file_id, expected = row.get("file_id", ""), row.get("sha256", "")
        if not isinstance(file_id, str) or not ID.fullmatch(file_id) or not isinstance(expected, str) or not SHA.fullmatch(expected):
            return False
        try:
            fields = "id,mimeType,parents,trashed,size,sha256Checksum"
            meta = json.loads(self._get(file_id, {"fields": fields, "supportsAllDrives": "true"}, 65536))
            size = int(meta.get("size", 0))
            if (meta.get("id") != file_id or meta.get("trashed") is not False or
                meta.get("mimeType") != "application/pdf" or self.folder_id not in meta.get("parents", []) or
                not 0 < size <= self.max_bytes or
                (meta.get("sha256Checksum") and meta["sha256Checksum"].lower() != expected)):
                return False
            data = self._get(file_id, {"alt": "media", "supportsAllDrives": "true"}, size)
            return (len(data) == size and data.startswith(b"%PDF-") and b"%%EOF" in data[-2048:]
                    and hashlib.sha256(data).hexdigest() == expected)
        except Exception:
            # Do not leak access tokens or transport URLs to a browser dossier.
            return False

def evaluate(packet, bundle, keys, coverage, policy, *, archive_verify=None):
    blockers = []
    def fail(reason):
        blockers.append(reason)
    try:
        data, reviewers = authenticated(bundle, keys)
        binding = packet["verification_v2"]
        q = binding["question_type"]
        if (data.get("project_id") != binding["project_id"] or data.get("candidate_id") != packet["candidate_id"]
                or data.get("snapshot_sha256") != binding["snapshot_sha256"] or data.get("question_type") != q):
            raise ValueError("submission does not bind to current evidence and design")
        route=data.get("route")
        if route not in {"NOVEL","UPDATE","CORRECTIVE"}:
            fail("Unknown scientific qualification route")
        if not coverage.complete or binding.get("legacy_evidence_collision_risk"):
            fail("Source coverage or evidence identity unresolved")
        search = data.get("search_scope_adjudication") or {}
        if (search.get("actual_search_methods_and_results_verified") is not True or
            search.get("unresolved_material_search_limits") is not False or
            search.get("search_log_sha256") != digest(binding["search_log"]) or not evidence(search.get("evidence"))):
            fail("Independent verification of source search methods and limits missing")
        if not evidence(data.get("clinical_scope_evidence")):
            fail("Source-backed clinical scope missing")
        for name in ("studies", "outcomes", "competitor_decisions", "excluded_reports"):
            if not isinstance(data.get(name), list) or not all(isinstance(r, dict) and isinstance(r.get("reviewers"), list)
                    and set(r["reviewers"]) == set(reviewers) for r in data[name]):
                raise ValueError("missing row-level independent approval: "+name)

        primary = {r["id"]: r for r in packet["primary_report_index"]}
        competitors = {r["id"]: r for r in packet["competitor_index"]}
        if len(primary) != len(packet["primary_report_index"]) or len(competitors) != len(packet["competitor_index"]):
            fail("Conflicting record identities")
        covered, excluded, registry, publications, study_ids = set(), set(), set(), set(), set()
        for s in data["studies"]:
            sid, ids, rids = s.get("study_id"), s.get("report_ids"), s.get("registry_ids", [])
            if (not nonempty(sid) or sid in study_ids or not isinstance(ids, list) or not ids
                    or not all(isinstance(i, str) and i in primary for i in ids)
                    or len(set(ids)) != len(ids) or covered.intersection(ids)
                    or not isinstance(rids, list) or not all(nonempty(r) for r in rids)):
                fail("Conflicting or unknown study/report identity"); continue
            reg = {r.strip().upper() for r in rids}
            observed = {r.upper() for i in ids for r in primary[i].get("registration_ids", [])}
            pub = {(k,v.lower()) for i in ids for k in ("doi","pmid") for v in primary[i].get(k, [])}
            if registry & reg or not observed <= reg or publications & pub:
                fail("Duplicate family or incomplete registry linkage")
            if not any(source_linked(s.get("eligibility_evidence"), primary[i]) for i in ids):
                fail("Study eligibility evidence not linked to indexed source")
            study_ids.add(sid); covered.update(ids); registry.update(reg); publications.update(pub)
        for o in data["outcomes"]:
            rid = o.get("report_id")
            if rid not in primary or not source_linked(o.get("evidence"), primary[rid]):
                fail("Outcome evidence not linked to indexed source")
        for row in data["excluded_reports"]:
            rid = row.get("report_id")
            if rid not in primary or rid in covered or rid in excluded or not nonempty(row.get("reason")) or not source_linked(row.get("evidence"), primary[rid]):
                fail("Unresolved or duplicate exclusion")
            else:
                excluded.add(rid)
        if covered | excluded != set(primary):
            fail("Primary report inventory not fully screened")
        seen = set()
        for row in data["competitor_decisions"]:
            rid = row.get("record_id")
            record = competitors.get(rid)
            allowed={"NON_OVERLAP"}
            if route=="UPDATE" and record and record.get("kind")=="REVIEW":
                allowed.add("UPDATE_REQUIRED")
            if route=="CORRECTIVE" and record and record.get("kind")=="REVIEW":
                allowed.add("CORRECTION_REQUIRED")
            if (not record or rid in seen or row.get("decision") not in allowed or
                not nonempty(row.get("reason")) or row.get("scope_verified") is not True or
                not any(source_linked(row.get("evidence"), variant) for variant in [record, *record.get("source_variants", [])])):
                fail("Material competitor or unverified competition decision")
            else:
                seen.add(rid)
        if seen != set(competitors):
            fail("Published and registered competitors not fully adjudicated")
        design = assess_design(q, data["studies"], data["outcomes"], data.get("synthesis") or {})
        blockers.extend(design["blockers"])
        route_audit={"blockers":[],"audits":[]}
        if route in {"UPDATE","CORRECTIVE"}:
            from .strict_update_readiness import check
            route_audit=check(data,primary,competitors,reviewers)
            blockers.extend(route_audit["blockers"])
        elif data.get("update_or_correction_audits"):
            fail("Novel route must not contain update/correction audits")
        judgments = data.get("judgments") or {}
        refs = data.get("judgment_evidence") or {}
        flags = ("design_framework_defined", "meaningful_synthesis_plausible", "question_framework_coherent")
        negative = ("fatal_methodological_flaw", "fatal_redundancy")
        for k in (*flags, *negative, "feasibility", "editorial_grade", "clinical_question_novelty", "publication_potential"):
            if not evidence(refs.get(k)):
                fail("Missing independent judgment evidence: "+k)
        if any(judgments.get(k) is not True for k in flags) or any(judgments.get(k) is not False for k in negative):
            fail("Required methodological or novelty judgments unresolved")
        rating_inputs = data.get("mcda_ratings") or {}
        assessment = assess_ratings(rating_inputs, judgments.get("clinical_question_novelty"), judgments.get("publication_potential"))
        blockers.extend(assessment["blockers"])
        domains = assessment["assessment"]["domains"]
        for k in domains:
            row = rating_inputs.get(k) or {}
            if not nonempty(row.get("counterevidence")) or not nonempty(row.get("uncertainty")):
                fail("Missing MCDA counterevidence or uncertainty: "+k)
        # User policy: physical PDF retrieval/Drive archiving and byte
        # verification are optional delivery tasks, not scientific gates.
        # Full-text scientific eligibility and extraction remain mandatory.
        archived, file_ids = set(), set()
        archive_warnings = []
        archive_rows = data.get("pdf_archive") or []
        if not isinstance(archive_rows, list):
            archive_warnings.append("Optional archive manifest malformed")
            archive_rows = []
        for row in archive_rows:
            if not isinstance(row,dict):
                archive_warnings.append("Invalid optional archive entry"); continue
            rid, fid = row.get("report_id"), row.get("file_id")
            if (not isinstance(rid,str) or rid not in covered or rid in archived or not nonempty(fid) or fid in file_ids or
                not isinstance(row.get("reviewers"),list) or set(row["reviewers"]) != set(reviewers) or
                row.get("full_text_identity_confirmed") is not True or not source_linked(row.get("identity_evidence"), primary[rid])):
                archive_warnings.append("Optional archive identity unresolved"); continue
            try:
                ok = archive_verify is not None and archive_verify(row) is True
            except Exception:
                ok = False
            if not ok:
                archive_warnings.append("Optional archived PDF not verified: "+rid); continue
            archived.add(rid); file_ids.add(fid)
        pdf_handoff = [{"report_id":rid,"title":primary[rid].get("title",""),
                        "url":primary[rid].get("url",""),"pmid":primary[rid].get("pmid",[]),
                        "doi":primary[rid].get("doi",[]),
                        "status":"VERIFIED_ARCHIVE" if rid in archived else "USER_VERIFICATION_PENDING"}
                       for rid in sorted(covered)]
        names = {n for n in policy.literature_sources if coverage.source_statuses.get(n) in DEFINITIVE}
        complete = len(names)
        if policy.require_prospero: names.add("PROSPERO")
        if policy.require_osf: names.add("OSF Registries")
        if policy.require_pipeline_source:
            names.update(n for n in policy.pipeline_sources if coverage.source_statuses.get(n) in DEFINITIVE)
        gate = final_discovery_decision({**judgments,
            "clinical_importance": domains["clinical_importance"]["rating"],
            "overall_novelty": domains["research_gap_novelty"]["rating"],
            "new_information_gain": domains["information_gain"]["rating"],
            "publication_oriented_score": assessment["assessment"]["publication_oriented_score"],
            "unique_primary_study_candidates": design.get("valid_study_rows", 0),
            "complete_literature_sources": complete,
            "sources": [{"source": n, "status": coverage.source_statuses[n].value} for n in sorted(names) if n in coverage.source_statuses],
            "unresolved_type_a": blockers}, strict_first_choice=True)
        gate["verification_method"] = VERSION
        gate["snapshot_sha256"] = binding["snapshot_sha256"]
        passed = gate["all_discovery_gates_passed"] and not blockers
        if not gate["all_discovery_gates_passed"]:
            blockers.extend("Gate failed: "+g["name"] for g in gate["gates"] if not g["passed"])
        return {"version": VERSION, "qualification_granted": passed, "blockers": blockers,
                "gate_result": gate, "snapshot_sha256": binding["snapshot_sha256"],
                "confirmed_independent_study_count": design.get("valid_study_rows", 0),
                "families_with_extractable_outcomes": design.get("extractable_family_rows", 0),
                "verified_pdf_count": len(archived), "pdf_archive_required": False,
                "pdf_archive_status":"VERIFIED" if covered and archived==covered else "OPTIONAL_USER_VERIFICATION_PENDING",
                "pdf_archive_warnings":archive_warnings,"pdf_handoff":pdf_handoff,
                "reviewers": reviewers, "design": design,
                "balanced_mcda": assessment["assessment"], "route":route,
                "update_or_correction_audits":route_audit["audits"], "human_review_attested": True,
                "scientific_truth_verified_by_software": False}
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        return {"version": VERSION, "qualification_granted": False,
                "blockers": [*blockers, "Invalid or incomplete strict submission: "+type(exc).__name__]}

class TrustedCorpusDirectory:
    def __init__(self, directory, keys, archive_verify=None):
        self.directory, self.keys, self.archive_verify = Path(directory), keys, archive_verify

    def __call__(self, packet, coverage, policy):
        project, candidate = packet["verification_v2"]["project_id"], packet["candidate_id"]
        if not ID.fullmatch(project) or not ID.fullmatch(candidate):
            raise ValueError("invalid scope path")
        path = self.directory / project / (candidate + ".json")
        if not path.is_file() or path.stat().st_size > 20_000_000:
            return {"version": VERSION, "qualification_granted": False, "blockers": ["No trusted signed corpus submission"]}
        return evaluate(packet, json.loads(path.read_text()), self.keys, coverage, policy, archive_verify=self.archive_verify)

    @classmethod
    def from_env(cls):
        directory = os.getenv("SCIMED_TRUSTED_CORPUS_ADJUDICATION_DIR")
        keyfile = os.getenv("SCIMED_TRUSTED_REVIEWER_KEYS_FILE")
        token = os.getenv("SCIMED_DRIVE_ACCESS_TOKEN")
        folder = os.getenv("SCIMED_DRIVE_INCLUDED_FOLDER_ID")
        if not all((directory, keyfile)):
            return None
        keys = {k: bytes.fromhex(v) for k,v in json.loads(Path(keyfile).read_text()).items()}
        archive_verify = DriveArchiveVerifier(token, folder) if token and ID.fullmatch(folder or "") else None
        return cls(directory, keys, archive_verify)
