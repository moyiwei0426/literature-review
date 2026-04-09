#!/usr/bin/env python3
"""
run_local_review.py — End-to-end literature review from LOCAL PDFs.

Usage:
    python3 scripts/run_local_review.py --pdf-dir data/manual_uploads --title "Pedestrian Crossing Behavior Review"

Steps:
    1. Parse     (FallbackTextExtractor → chunks)
    2. Chart     (PaperExtractor → PaperProfile + charted study fields)
    3. Analysis  (coverage + matrix + contradictions)
    4. Gaps      (candidate + verify + score)
    5. Writing   (outline + sections + citation grounding + LaTeX)

Output: data/generated/review_{timestamp}/
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import signal
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.models import Draft, DraftTrack, PaperCandidate, PaperChunk, PaperMaster, PaperProfile
from services.analysis.coverage_analyzer import build_coverage_report
from services.analysis.contradiction_analyzer import detect_contradictions
from services.analysis.exporters import export_csv, export_docx, export_json, export_markdown_table
from services.analysis.gap_generator import generate_candidate_gaps
from services.analysis.gap_scorer import score_gaps
from services.analysis.gap_verifier import verify_gaps
from services.analysis.matrix_builder import build_claims_evidence_matrix
from services.analysis.synthesis_mapper import build_synthesis_map
from services.bib.bib_manager import apply_bib_autofix, build_bib_autofix_report, build_bib_entries, build_bib_quality_report, build_bib_review_queue_artifact, prune_bib_entries
from services.charting import (
    ChartingStorage,
    PaperChartingEngine as PaperExtractor,
    build_charting_claim_evidence_links as build_claim_evidence_links,
)
from services.latex.compiler import LatexCompiler
from services.latex.latex_composer import compose_latex
from services.llm.adapter import LLMAdapter
from services.llm.router import LLMRouter
from services.parsing.chunker import chunk_sections
from services.parsing.pymupdf_fallback import FallbackTextExtractor
from services.parsing.quality_scorer import score_parse_quality
from services.parsing.section_splitter import split_sections
from services.parsing.storage import ParsingStorage
from services.review import (
    build_eligibility_report,
    build_charted_studies,
    build_charting_process,
    build_charting_schema,
    build_funding_statement,
    build_prisma_flow,
    build_scoping_protocol,
    build_screening_metadata,
    build_search_metadata,
    exclusion_rows,
    flatten_charted_studies,
    screening_log_rows,
    validate_prisma_scr,
)
from services.writing.appendix_builder import build_appendix_artifact
from services.writing.abstract_builder import build_review_abstract
from services.writing.citation_grounder import ground_citations
from services.writing.conclusion_builder import build_conclusion_artifact
from services.writing.keywords_builder import build_review_keywords
from services.writing.markdown_composer import compose_review_markdown
from services.writing.organization_selector import select_organization
from services.writing.outline_planner import build_outline
from services.writing.review_validator import validate_review_writing
from services.writing.paragraph_validator import validate_paragraphs
from services.writing.section_level_validator import validate_section_tracks
from services.writing.version_selector import select_best_version
from services.writing.section_planner import build_section_plans
from services.writing.paragraph_planner import build_paragraph_plans
from services.writing.section_writer import write_sections
from services.writing.shadow_reviewer import ShadowReviewer
from services.writing.shadow_workflow import ShadowWorkflow
from services.writing.style_rewriter import rewrite_style
from storage.repositories.entities import PapersRepository, ChunksRepository, ProfilesRepository

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("run_local_review")


def _attach_run_log(output_dir: Path) -> Path:
    log_path = output_dir / "run.log"
    resolved = str(log_path.resolve())
    for handler in log.handlers:
        if isinstance(handler, logging.FileHandler) and getattr(handler, "baseFilename", None) == resolved:
            return log_path

    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setLevel(logging.INFO)
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    log.addHandler(handler)
    return log_path


class StepTimeout(Exception):
    pass


def _sigalrm_handler(signum, frame):
    raise StepTimeout()


def with_timeout(seconds: int, func, *args, **kwargs):
    if not hasattr(signal, "SIGALRM"):
        return func(*args, **kwargs)
    old = signal.signal(signal.SIGALRM, _sigalrm_handler)
    signal.alarm(seconds)
    try:
        return func(*args, **kwargs)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


def _metadata_from_filename(paper_id: str) -> dict[str, object]:
    parts = paper_id.split("_")
    year = None
    if len(parts) > 1 and parts[1].isdigit():
        year = int(parts[1])
    venue = " ".join(parts[3:]).replace("_", " ").strip() if len(parts) > 3 else None
    return {
        "year": year,
        "authors": [parts[2].capitalize()] if len(parts) > 2 and parts[2] else [],
        "venue": venue or None,
    }


def _extract_pdf_metadata(full_text: str, paper_id: str) -> dict[str, object]:
    meta = _metadata_from_filename(paper_id)
    lines = [line.strip() for line in full_text.splitlines() if line.strip()]
    first_page_text = "\n".join(lines[:40])

    if lines:
        title_candidates = []
        for line in lines[:12]:
            compact = " ".join(line.split())
            if len(compact) < 20 or len(compact) > 220:
                continue
            if re.search(r"^(abstract|keywords?|introduction|references)\b", compact, re.I):
                continue
            if re.search(r"@|doi|www\.|http", compact, re.I):
                continue
            title_candidates.append(compact)
        if title_candidates:
            meta["title"] = max(title_candidates, key=len)

    lowered = first_page_text.lower()
    if "transportation research part" in lowered and not meta.get("venue"):
        match = re.search(r"(Transportation Research Part\s+[A-Z][^\n]{0,80})", first_page_text, re.I)
        if match:
            meta["venue"] = match.group(1).strip(" .")
    elif not meta.get("venue"):
        match = re.search(r"\b(Accident Analysis and Prevention|Safety Science|Transportation Research Record)\b", first_page_text, re.I)
        if match:
            meta["venue"] = match.group(1)

    if not meta.get("year"):
        years = re.findall(r"\b(19\d{2}|20\d{2})\b", first_page_text)
        if years:
            meta["year"] = int(years[0])

    return meta


def _enrich_profile_metadata(profile: PaperProfile, metadata: dict[str, object], paper_id: str) -> PaperProfile:
    payload = profile.model_dump(mode="json")
    if not payload.get("title") or payload.get("title") == "Untitled":
        payload["title"] = metadata.get("title") or payload.get("title") or paper_id
    if not payload.get("authors"):
        payload["authors"] = metadata.get("authors") or []
    if not payload.get("year"):
        payload["year"] = metadata.get("year")
    if not payload.get("venue"):
        payload["venue"] = metadata.get("venue")
    return PaperProfile.model_validate(payload)


def _strip(obj):
    try:
        if hasattr(obj, "model_dump"):
            return {k: _strip(v) for k, v in obj.model_dump().items()}
        if hasattr(obj, "model_dump_json"):
            return json.loads(obj.model_dump_json())
        if isinstance(obj, list):
            return [_strip(i) for i in obj]
        if isinstance(obj, dict):
            return {k: _strip(v) for k, v in obj.items()}
        if hasattr(obj, "value") and isinstance(obj.value, (str, int, float, bool)):
            return obj.value
        if isinstance(obj, (str, int, float, bool, type(None))):
            return obj
        return str(obj)
    except Exception:
        return str(type(obj).__name__)


def _artifact_manifest(output_dir: Path, compile_result: dict | None = None) -> dict[str, dict[str, object]]:
    names = [
        "artifacts.json",
        "summary.json",
        "charting_failure_diagnostics.json",
        "llm_router_diagnostics.json",
        "coverage.json",
        "matrix.json",
        "matrix.csv",
        "matrix.md",
        "contradiction.json",
        "candidate_gaps.json",
        "verified_gaps.json",
        "scored_gaps.json",
        "synthesis_map.json",
        "organization.json",
        "protocol.json",
        "review_decisions.json",
        "information_sources.json",
        "eligibility_report.json",
        "search_metadata.json",
        "search_strategy.txt",
        "screening_metadata.json",
        "screening_log.csv",
        "exclusion_reasons.csv",
        "prisma_flow.json",
        "funding_statement.json",
        "charting_schema.json",
        "charting_process.json",
        "charted_studies.json",
        "charted_studies.csv",
        "charted_studies.md",
        "outline.json",
        "section_plans.json",
        "paragraph_plans.json",
        "sections.json",
        "validation_report.json",
        "shadow_report.json",
        "draft.json",
        "safe_sections.json",
        "polished_sections.json",
        "review.md",
        "review.docx",
        "review.tex",
        "bib.tex",
        "bib_quality_report.json",
        "bib_review_queue.json",
        "bib_autofix_report.json",
        "bib_autofix_applied.json",
        "abstract.json",
        "abstract.txt",
        "keywords.json",
        "keywords.txt",
        "appendix.json",
        "evidence_table.json",
        "evidence_table.md",
        "prisma_scr_compliance.json",
        "workflow/global_plan.json",
        "workflow/section_plans.json",
        "workflow/paragraph_plans.json",
        "workflow/revision_trace.json",
        "workflow/audit_report.json",
        "workflow/bib_quality_report.json",
        "workflow/bib_review_queue.json",
        "workflow/bib_autofix_report.json",
        "workflow/bib_autofix_applied.json",
        "workflow/selection_report.json",
        "workflow/role_map.json",
        "workflow/prisma_scr_compliance.json",
        "workflow/review_decisions.json",
        "workflow/workflow_degradations.json",
    ]
    if compile_result:
        names.append("review.pdf")

    manifest: dict[str, dict[str, object]] = {}
    for name in names:
        path = output_dir / name
        manifest[name] = {
            "path": str(path),
            "exists": path.exists(),
            "size_bytes": path.stat().st_size if path.exists() else 0,
        }
    return manifest


def _charting_failure_category(report: dict[str, object]) -> str | None:
    if str(report.get("provider") or "").strip().lower() != "stub":
        return None
    reason = str(report.get("fallback_reason") or "").lower()
    if not reason:
        return None
    if "401 unauthorized" in reason or "invalid api key" in reason or "forbidden" in reason:
        return "auth_failure"
    if "winerror 10013" in reason or "timed out" in reason or "timeout" in reason or "connection" in reason:
        return "network_failure"
    return "other_failure"


def _build_charting_failure_diagnostics(charting_reports: list[dict[str, object]]) -> dict[str, object]:
    processed_count = len(charting_reports)
    fallback_reports = [report for report in charting_reports if report.get("fallback_used")]
    live_success_count = len([report for report in charting_reports if str(report.get("provider") or "").strip().lower() != "stub"])
    category_counts = {"auth_failure": 0, "network_failure": 0, "other_failure": 0}
    samples: list[dict[str, object]] = []
    for report in fallback_reports:
        category = _charting_failure_category(report)
        if category:
            category_counts[category] += 1
            if len(samples) < 3:
                samples.append(
                    {
                        "paper_id": report.get("paper_id"),
                        "category": category,
                        "provider": report.get("provider"),
                        "primary_provider": report.get("primary_provider"),
                        "fallback_reason": report.get("fallback_reason"),
                    }
                )
    fatal_mode = ""
    if processed_count and live_success_count == 0 and len(fallback_reports) == processed_count:
        if category_counts["auth_failure"] == processed_count:
            fatal_mode = "auth_failure"
        elif category_counts["network_failure"] == processed_count:
            fatal_mode = "network_failure"
        elif category_counts["auth_failure"] + category_counts["network_failure"] == processed_count:
            fatal_mode = "live_unavailable"
    return {
        "processed_count": processed_count,
        "fallback_only_count": len(fallback_reports),
        "live_success_count": live_success_count,
        "category_counts": category_counts,
        "fatal_mode": fatal_mode,
        "sample_failures": samples,
    }


def _charting_failure_message(diagnostics: dict[str, object]) -> str:
    fatal_mode = str(diagnostics.get("fatal_mode") or "")
    if fatal_mode == "auth_failure":
        return "Live charting authentication failed for the configured executor/critic roles; all sampled sources fell back to stub output."
    if fatal_mode == "network_failure":
        return "Live charting network access failed for the configured executor/critic roles; all sampled sources fell back to stub output."
    if fatal_mode == "live_unavailable":
        return "Live charting was unavailable for the configured executor/critic roles; all sampled sources fell back to stub output."
    return "Live charting failed for the current run."


def parse_pdf(pdf_path: Path, extractor: FallbackTextExtractor) -> tuple[dict, list[dict], dict]:
    """Parse PDF and return (raw_parsed, chunks, quality_report)."""
    log.info("  Parsing: %s", pdf_path.name)
    parsed = extractor.extract(str(pdf_path))
    
    pseudo_parsed = {
        "abstract": None,
        "sections": [
            {
                "title": "Body",
                "text": parsed.get("full_text", ""),
                "page_start": 1,
                "page_end": parsed.get("page_count"),
            }
        ],
    }
    sections = split_sections(pseudo_parsed)
    paper_id = pdf_path.stem  # filename without extension
    chunks = chunk_sections(paper_id, sections)
    report = score_parse_quality({**pseudo_parsed, "sections": sections}, chunks)
    
    log.info("    → %d pages, %d chunks, quality=%.2f", 
              parsed.get("page_count", 0), len(chunks), report.get("overall_score", 0))
    return parsed, chunks, report


def chart_profile(
    paper_id: str,
    chunks: list[dict],
    extractor: PaperExtractor,
    *,
    parsed: dict | None = None,
    timeout_seconds: int = 180,
) -> tuple[PaperProfile, list[dict], dict]:
    """Chart a PaperProfile from parsed chunks."""
    log.info("  Charting: %s", paper_id)
    chunk_objs = [PaperChunk.model_validate(c) for c in chunks]
    metadata = _extract_pdf_metadata(str((parsed or {}).get("full_text") or ""), paper_id)

    try:
        profile, chart_report = with_timeout(timeout_seconds, extractor.chart, paper_id, chunk_objs)
        chart_report = {**chart_report, "fallback_used": False}
    except Exception as exc:
        primary_error = str(exc)
        primary_provider = getattr(extractor.llm, "provider", "unknown")
        primary_model = getattr(extractor.llm, "model", "unknown")
        log.warning("    primary charting failed for %s via %s/%s, retrying with critic role: %s", paper_id, primary_provider, primary_model, exc)
        router = LLMRouter()
        critic_adapter = router.build_adapter("critic")
        if getattr(critic_adapter, "provider", "stub") != "stub":
            try:
                critic_extractor = PaperExtractor(llm=critic_adapter)
                profile, chart_report = with_timeout(timeout_seconds, critic_extractor.chart, paper_id, chunk_objs)
                chart_report = {
                    **chart_report,
                    "fallback_used": True,
                    "fallback_reason": primary_error,
                    "primary_provider": primary_provider,
                    "primary_model": primary_model,
                    "fallback_provider": getattr(critic_adapter, "provider", "unknown"),
                    "fallback_model": getattr(critic_adapter, "model", "unknown"),
                }
                profile = _enrich_profile_metadata(profile, metadata, paper_id)
                links = build_claim_evidence_links(profile)
                log.info("    → %d claims, %d links", len(profile.main_claims), len(links))
                return profile, links, chart_report
            except Exception as critic_exc:
                log.warning("    critic charting retry failed for %s, retrying with stub LLM: %s", paper_id, critic_exc)
                primary_error = f"{primary_error} | critic_retry_failed: {critic_exc}"

        log.warning("    critic role unavailable or failed for %s, retrying with stub LLM", paper_id)
        stub_extractor = PaperExtractor(llm=LLMAdapter(provider="stub", model="stub-model"))
        profile, chart_report = with_timeout(timeout_seconds, stub_extractor.chart, paper_id, chunk_objs)
        chart_report = {
            **chart_report,
            "fallback_used": True,
            "fallback_reason": primary_error,
            "primary_provider": primary_provider,
            "primary_model": primary_model,
        }

    profile = _enrich_profile_metadata(profile, metadata, paper_id)
    links = build_claim_evidence_links(profile)
    log.info("    → %d claims, %d links", len(profile.main_claims), len(links))
    return profile, links, chart_report


extract_profile = chart_profile


def _workflow_hooks() -> dict[str, object]:
    return {
        "build_outline": build_outline,
        "build_section_plans": build_section_plans,
        "build_paragraph_plans": build_paragraph_plans,
        "write_sections": write_sections,
        "ground_citations": ground_citations,
        "rewrite_style": rewrite_style,
        "validate_review_writing": validate_review_writing,
        "validate_paragraphs": validate_paragraphs,
        "validate_section_tracks": validate_section_tracks,
        "build_bib_entries": build_bib_entries,
        "build_bib_quality_report": build_bib_quality_report,
        "prune_bib_entries": prune_bib_entries,
        "build_appendix_artifact": build_appendix_artifact,
        "build_conclusion_artifact": build_conclusion_artifact,
        "build_review_abstract": build_review_abstract,
        "build_review_keywords": build_review_keywords,
        "compose_latex": compose_latex,
        "compose_review_markdown": compose_review_markdown,
        "validate_prisma_scr": validate_prisma_scr,
        "shadow_reviewer": ShadowReviewer,
    }


def run_local_review(
    pdf_dir: Path,
    title: str,
    output_dir: Optional[Path] = None,
    skip_compile: bool = False,
    max_papers: Optional[int] = None,
    timeout_seconds: int = 180,
) -> dict:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = output_dir or PROJECT_ROOT / "data" / "generated" / f"local_review_{timestamp}"
    output_dir.mkdir(parents=True, exist_ok=True)
    run_log_path = _attach_run_log(output_dir)
    log.info("Output: %s", output_dir)
    log.info("Run log: %s", run_log_path)

    # Find PDFs
    exclude_names = {"cli-demo-paper"}
    pdfs = sorted([path for path in pdf_dir.glob("*.pdf") if path.stem not in exclude_names])
    if max_papers:
        pdfs = pdfs[:max_papers]
    log.info("Found %d PDFs in %s", len(pdfs), pdf_dir)

    if not pdfs:
        log.warning("No PDFs found!")
        return {"status": "error", "message": "No PDFs found"}

    extractor = FallbackTextExtractor()
    paper_extractor = PaperExtractor()
    router_diagnostics = LLMRouter().diagnostics()
    export_json(output_dir / "llm_router_diagnostics.json", router_diagnostics)
    parsing_storage = ParsingStorage()
    charting_storage = ChartingStorage()
    papers_repo = PapersRepository()
    chunks_repo = ChunksRepository()
    profiles_repo = ProfilesRepository()

    all_profiles = []
    all_matrix_rows = []
    processing_errors = []
    charting_reports = []
    charting_failure_diagnostics: dict[str, object] = {}
    parsed_count = 0
    charted_count = 0
    early_charting_abort = False

    for pdf_path in pdfs:
        try:
            # Step 1: Parse
            paper_id = pdf_path.stem
            parsed, chunks, report = with_timeout(timeout_seconds, parse_pdf, pdf_path, extractor)
            
            # Save parsed results
            parsing_storage.save_parsed(paper_id, parsed)
            parsing_storage.save_chunks(paper_id, chunks)
            parsing_storage.save_quality_report(paper_id, report)
            papers_repo.save(paper_id, {
                "paper_id": paper_id,
                "title": report.get("title", paper_id),
                "authors": report.get("authors", []),
                "sources": ["local"],
            })
            chunks_repo.save(paper_id, chunks)
            parsed_count += 1

            # Step 2: Chart
            profile, links, chart_report = extract_profile(
                paper_id,
                chunks,
                paper_extractor,
                parsed=parsed,
                timeout_seconds=timeout_seconds,
            )
            charting_storage.save_profile(paper_id, profile.model_dump(mode="json"))
            charting_storage.save_claims(paper_id, [c.model_dump(mode="json") for c in profile.main_claims])
            charting_storage.save_links(paper_id, [l.model_dump(mode="json") for l in links])
            charting_storage.save_report(paper_id, {"claim_count": len(profile.main_claims), "link_count": len(links)})
            profiles_repo.save(paper_id, profile.model_dump(mode="json"))
            all_profiles.append(profile)
            charting_reports.append({"paper_id": paper_id, **_strip(chart_report)})
            charted_count += 1
            charting_failure_diagnostics = _build_charting_failure_diagnostics(charting_reports)
            if (
                charting_failure_diagnostics.get("fatal_mode")
                and int(charting_failure_diagnostics.get("processed_count", 0) or 0) >= 2
            ):
                log.error("%s Aborting early after %d sampled paper(s).", _charting_failure_message(charting_failure_diagnostics), charted_count)
                early_charting_abort = True
                break

            # Add to matrix rows
            for chunk in chunks:
                all_matrix_rows.append({
                    "paper_id": paper_id,
                    "chunk_id": chunk.get("chunk_id", ""),
                    "text": chunk.get("text", "")[:500],
                    "section": chunk.get("section", ""),
                })

        except Exception as e:
            log.error("  Error processing %s: %s", pdf_path.name, e)
            processing_errors.append({"paper_id": pdf_path.stem, "pdf_path": str(pdf_path), "error": str(e)})
            continue

    if charting_reports and not charting_failure_diagnostics:
        charting_failure_diagnostics = _build_charting_failure_diagnostics(charting_reports)

    if charting_failure_diagnostics:
        export_json(output_dir / "charting_failure_diagnostics.json", charting_failure_diagnostics)

    if early_charting_abort:
        extraction_reports = [dict(report) for report in charting_reports]
        result = {
            "status": "error",
            "message": _charting_failure_message(charting_failure_diagnostics),
            "stage": "charting",
            "output_dir": str(output_dir),
            "run_log": str(run_log_path),
            "parsed": parsed_count,
            "charted": charted_count,
            "extracted": charted_count,
            "processing_errors": processing_errors,
            "charting_reports": charting_reports,
            "extraction_reports": extraction_reports,
            "charting_failure_diagnostics": charting_failure_diagnostics,
            "llm_router_diagnostics": router_diagnostics,
        }
        (output_dir / "summary.json").write_text(json.dumps(_strip(result), ensure_ascii=False, indent=2), encoding="utf-8")
        return result

    if not all_profiles:
        extraction_reports = [dict(report) for report in charting_reports]
        result = {
            "status": "error",
            "message": "No study profiles charted from local PDFs",
            "output_dir": str(output_dir),
            "run_log": str(run_log_path),
            "parsed": parsed_count,
            "charted": charted_count,
            "extracted": charted_count,
            "processing_errors": processing_errors,
            "charting_reports": charting_reports,
            "extraction_reports": extraction_reports,
            "charting_failure_diagnostics": charting_failure_diagnostics,
            "llm_router_diagnostics": router_diagnostics,
        }
        (output_dir / "summary.json").write_text(json.dumps(_strip(result), ensure_ascii=False, indent=2), encoding="utf-8")
        log.error("No study profiles charted; aborting review generation.")
        return result

    eligibility_report = build_eligibility_report(
        title=title,
        pdf_paths=pdfs,
        profiles=all_profiles,
    )
    export_json(output_dir / "eligibility_report.json", eligibility_report)
    included_paper_ids = set(eligibility_report.get("included_paper_ids", []))
    excluded_paper_ids = set(eligibility_report.get("excluded_paper_ids", []))
    filtered_profiles = [profile for profile in all_profiles if profile.paper_id in included_paper_ids]

    if not filtered_profiles:
        extraction_reports = [dict(report) for report in charting_reports]
        result = {
            "status": "error",
            "message": _charting_failure_message(charting_failure_diagnostics) if charting_failure_diagnostics.get("fatal_mode") else "All charted sources were excluded by eligibility filtering",
            "output_dir": str(output_dir),
            "run_log": str(run_log_path),
            "parsed": parsed_count,
            "charted": charted_count,
            "extracted": charted_count,
            "processing_errors": processing_errors,
            "charting_reports": charting_reports,
            "extraction_reports": extraction_reports,
            "eligibility": {
                "included_count": eligibility_report.get("included_count", 0),
                "excluded_count": eligibility_report.get("excluded_count", 0),
                "excluded_paper_ids": list(excluded_paper_ids),
            },
            "charting_failure_diagnostics": charting_failure_diagnostics,
            "llm_router_diagnostics": router_diagnostics,
        }
        (output_dir / "summary.json").write_text(json.dumps(_strip(result), ensure_ascii=False, indent=2), encoding="utf-8")
        log.error("All charted sources were excluded by eligibility filtering; aborting review generation.")
        return result

    log.info("\n=== Step 3: Analysis ===")
    coverage = build_coverage_report(filtered_profiles)
    matrix = build_claims_evidence_matrix(filtered_profiles)
    contradiction = detect_contradictions(filtered_profiles)

    export_json(output_dir / "coverage.json", coverage)
    export_json(output_dir / "matrix.json", matrix)
    export_csv(output_dir / "matrix.csv", matrix)
    export_markdown_table(output_dir / "matrix.md", matrix)
    export_json(output_dir / "contradiction.json", contradiction)

    log.info("  Coverage: %d papers, %d themes", coverage["paper_count"], len(coverage.get("themes", [])))
    log.info("  Matrix: %d rows", len(matrix))
    log.info("  Contradictions: %d", contradiction["contradiction_count"])

    log.info("\n=== Step 4: Gap Analysis ===")
    candidates = generate_candidate_gaps(matrix, coverage, contradiction)
    verified = verify_gaps(candidates, coverage, matrix)
    scored = score_gaps(verified)
    synthesis_map = build_synthesis_map(
        matrix,
        coverage,
        contradiction,
        verified_gaps=verified,
        scored_gaps=scored,
    )
    organization = select_organization(synthesis_map, matrix)

    export_json(output_dir / "candidate_gaps.json", candidates)
    export_json(output_dir / "verified_gaps.json", verified)
    export_json(output_dir / "scored_gaps.json", scored)
    export_json(output_dir / "synthesis_map.json", synthesis_map)
    export_json(output_dir / "organization.json", organization)
    protocol = build_scoping_protocol(
        title=title,
        pdf_dir=pdf_dir,
        pdf_paths=pdfs,
        matrix=matrix,
        organization=organization,
    )
    review_decisions = protocol.get("review_decisions", {})
    search_metadata = build_search_metadata(
        title=title,
        pdf_dir=pdf_dir,
        pdf_paths=pdfs,
    )
    screening_metadata = build_screening_metadata(
        pdf_paths=pdfs,
        included_paper_ids=[profile.paper_id for profile in filtered_profiles if getattr(profile, "paper_id", None)],
        processing_errors=processing_errors,
        eligibility_report=eligibility_report,
    )
    prisma_flow = build_prisma_flow(screening_metadata)
    screening_metadata["prisma_flow"] = prisma_flow
    funding_statement = build_funding_statement(matrix)
    charted_studies = build_charted_studies(matrix, profiles=filtered_profiles, verified_gaps=verified)
    charting_schema = build_charting_schema()
    charting_process = build_charting_process(protocol)
    flattened_charted_studies = flatten_charted_studies(charted_studies)
    export_json(output_dir / "protocol.json", protocol)
    export_json(output_dir / "review_decisions.json", review_decisions)
    export_json(output_dir / "information_sources.json", search_metadata.get("information_sources", []))
    export_json(output_dir / "search_metadata.json", search_metadata)
    (output_dir / "search_strategy.txt").write_text(str(search_metadata.get("search_strategy") or ""), encoding="utf-8")
    export_json(output_dir / "screening_metadata.json", screening_metadata)
    export_csv(output_dir / "screening_log.csv", screening_log_rows(screening_metadata))
    export_csv(output_dir / "exclusion_reasons.csv", exclusion_rows(screening_metadata))
    export_json(output_dir / "prisma_flow.json", prisma_flow)
    export_json(output_dir / "funding_statement.json", funding_statement)
    export_json(output_dir / "charting_schema.json", charting_schema)
    export_json(output_dir / "charting_process.json", charting_process)
    export_json(output_dir / "charted_studies.json", charted_studies)
    export_csv(output_dir / "charted_studies.csv", flattened_charted_studies)
    export_markdown_table(output_dir / "charted_studies.md", flattened_charted_studies)
    log.info("  %d candidates → %d verified → %d scored", len(candidates), len(verified), len(scored))
    log.info("  Organization: %s", organization.get("recommended_structure"))

    log.info("\n=== Step 5: Writing ===")
    workflow_runner = ShadowWorkflow(output_dir=output_dir, hooks=_workflow_hooks())
    workflow_result = workflow_runner.run(
        title=title,
        matrix=matrix,
        verified_gaps=verified,
        profiles=filtered_profiles,
        synthesis_map=synthesis_map,
        organization=organization,
        protocol=protocol,
        search_metadata=search_metadata,
        screening_metadata=screening_metadata,
        funding=funding_statement,
    )
    if workflow_result.get("status") == "error":
        extraction_reports = [dict(report) for report in charting_reports]
        result = {
            "status": "error",
            "message": workflow_result.get("message", "Workflow failed"),
            "stage": workflow_result.get("stage"),
            "output_dir": str(output_dir),
            "run_log": str(run_log_path),
            "parsed": parsed_count,
            "charted": charted_count,
            "extracted": charted_count,
            "processing_errors": processing_errors,
            "charting_reports": charting_reports,
            "extraction_reports": extraction_reports,
            "eligibility": {
                "included_count": eligibility_report.get("included_count", 0),
                "excluded_count": eligibility_report.get("excluded_count", 0),
                "excluded_paper_ids": list(excluded_paper_ids),
            },
        }
        (output_dir / "summary.json").write_text(json.dumps(_strip(result), ensure_ascii=False, indent=2), encoding="utf-8")
        return result

    outline = workflow_result["outline"]
    section_plans = workflow_result["section_plans"]
    paragraph_plans = workflow_result["paragraph_plans"]
    final_sections = workflow_result["sections"]
    safe_sections = workflow_result["safe_sections"]
    rewritten = workflow_result["polished_sections"]
    validation_report = workflow_result["validation_report"]
    draft = workflow_result["draft"]
    dual_track = workflow_result["dual_track"]
    abstract = workflow_result["abstract"]
    keywords = workflow_result["keywords"]
    appendix = workflow_result["appendix"]
    prisma_scr = workflow_result.get("prisma_scr", {})
    tex = workflow_result["tex"]
    markdown = workflow_result["markdown"]
    resolved_bib_entries = workflow_result["bib_entries"]
    bib_quality_report = workflow_result.get("bib_quality_report", {})
    bib_autofix_report = workflow_result.get("bib_autofix_report", build_bib_autofix_report(resolved_bib_entries, bib_quality_report))
    bib_autofix_applied = workflow_result.get("bib_autofix_applied")
    if bib_autofix_applied is None:
        _, bib_autofix_applied = apply_bib_autofix(
            resolved_bib_entries,
            bib_autofix_report,
            allow_review_then_apply=True,
        )
    shadow_report = workflow_result.get("shadow_report")
    audit_report = workflow_result.get("audit_report", {})
    workflow_summary = workflow_result.get("workflow", {})
    manuscript_title = workflow_result.get("manuscript_title", title)
    selection = workflow_result.get("selection", {})
    bib_tex_str = "\n\n".join(entry.get("entry", "") for entry in resolved_bib_entries)
    bib_review_queue_artifact = build_bib_review_queue_artifact(bib_quality_report)
    bib_review_queue = bib_review_queue_artifact.get("priority_review_queue", [])

    writing_strategy = {
        "mode": "workflow",
        "fallback_triggered": False,
        "fallback_adopted": False,
        "fallback_reason": None,
        "initial_validation": validation_report.get("summary", {}).get("overall_status", validation_report.get("status")),
        "final_validation": validation_report.get("summary", {}).get("overall_status", validation_report.get("status")),
        "selected_track": selection.get("selected_track"),
        "selection_report": selection.get("selection_report", {}),
        "audit_status": audit_report.get("status"),
        "degraded_stage_count": len(workflow_summary.get("degraded_stages", [])),
    }

    (output_dir / "outline.json").write_text(json.dumps(outline, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "section_plans.json").write_text(json.dumps(section_plans, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "paragraph_plans.json").write_text(json.dumps(paragraph_plans, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "sections.json").write_text(json.dumps(final_sections, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "draft.json").write_text(draft.model_dump_json(indent=2), encoding="utf-8")
    (output_dir / "safe_sections.json").write_text(json.dumps(safe_sections, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "polished_sections.json").write_text(json.dumps(rewritten, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "validation_report.json").write_text(json.dumps(validation_report, ensure_ascii=False, indent=2), encoding="utf-8")
    if shadow_report is not None:
        (output_dir / "shadow_report.json").write_text(json.dumps(shadow_report, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "bib.tex").write_text(bib_tex_str, encoding="utf-8")
    (output_dir / "bib_quality_report.json").write_text(json.dumps(bib_quality_report, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "bib_review_queue.json").write_text(json.dumps(bib_review_queue_artifact, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "bib_autofix_report.json").write_text(json.dumps(bib_autofix_report, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "bib_autofix_applied.json").write_text(json.dumps(bib_autofix_applied, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "abstract.json").write_text(json.dumps(abstract, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "abstract.txt").write_text(abstract.get("text", ""), encoding="utf-8")
    (output_dir / "keywords.json").write_text(json.dumps(keywords, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "keywords.txt").write_text("\n".join(keywords.get("keywords", [])), encoding="utf-8")
    (output_dir / "appendix.json").write_text(json.dumps(appendix, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "evidence_table.json").write_text(json.dumps(appendix.get("evidence_table", []), ensure_ascii=False, indent=2), encoding="utf-8")
    export_markdown_table(output_dir / "evidence_table.md", appendix.get("evidence_table", []))
    (output_dir / "prisma_scr_compliance.json").write_text(json.dumps(prisma_scr, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "review.md").write_text(markdown, encoding="utf-8")
    try:
        export_docx(output_dir / "review.md", output_dir / "review.docx")
    except Exception as exc:
        log.warning("  DOCX export skipped: %s", exc)
    (output_dir / "review.tex").write_text(tex, encoding="utf-8")
    log.info("  %d outline sections, %d bib entries", len(outline), len(resolved_bib_entries))
    log.info(
        "  Validation: %s (%d weak sections, %d findings)",
        validation_report.get("summary", {}).get("overall_status", validation_report.get("status", "unknown")),
        validation_report.get("summary", {}).get("weak_section_count", 0),
        validation_report.get("summary", {}).get("finding_count", 0),
    )

    compile_result = None
    if not skip_compile:
        log.info("\n=== Step 6: LaTeX Compilation ===")
        compiler = LatexCompiler()
        compile_result = compiler.compile(output_dir / "review.tex")
        log.info("  Compile: %s", compile_result.get("status", "unknown"))

    extraction_reports = [dict(report) for report in charting_reports]
    charting_strategy = {
        "mode": "live" if any(report.get("provider") not in {None, "stub"} for report in charting_reports) else "rule_based",
        "study_count": len(charting_reports),
        "fallback_study_count": len([report for report in charting_reports if report.get("fallback_used")]),
        "fallback_studies": [report["paper_id"] for report in charting_reports if report.get("fallback_used")],
        "recovered_after_retry_count": len([report for report in charting_reports if report.get("recovered_after_retry")]),
        "recovered_after_retry_studies": [report["paper_id"] for report in charting_reports if report.get("recovered_after_retry")],
    }
    extraction_strategy = {
        "mode": charting_strategy["mode"],
        "paper_count": charting_strategy["study_count"],
        "fallback_paper_count": charting_strategy["fallback_study_count"],
        "fallback_papers": list(charting_strategy["fallback_studies"]),
        "recovered_after_retry_count": charting_strategy["recovered_after_retry_count"],
        "recovered_after_retry_papers": list(charting_strategy["recovered_after_retry_studies"]),
    }

    warnings = []
    fallback_studies = charting_strategy["fallback_studies"]
    if fallback_studies:
        fallback_targets = []
        for report in charting_reports:
            if report.get("fallback_used") and report.get("fallback_provider"):
                fallback_targets.append(f"{report['paper_id']}->{report['fallback_provider']}/{report.get('fallback_model', '')}".rstrip("/"))
        warnings.append(
            "Charting fallback used for "
            f"{len(fallback_studies)} paper(s): "
            f"{', '.join(fallback_targets[:5] or fallback_studies[:5])}"
        )
    if processing_errors:
        warnings.append(f"{len(processing_errors)} paper(s) failed during processing.")
    if excluded_paper_ids:
        warnings.append(
            "Eligibility filter excluded "
            f"{len(excluded_paper_ids)} paper(s): {', '.join(sorted(list(excluded_paper_ids))[:5])}"
        )
    if writing_strategy.get("fallback_adopted"):
        warnings.append(
            "Rule-based writing fallback adopted after live writing validation failed."
        )

    result = {
        "status": "success",
        "output_dir": str(output_dir),
        "run_log": str(run_log_path),
        "parsed": parsed_count,
        "charted": charted_count,
        "extracted": charted_count,
        "processing_errors": processing_errors,
        "charting_reports": charting_reports,
        "extraction_reports": extraction_reports,
        "charting_failure_diagnostics": charting_failure_diagnostics,
        "llm_router_diagnostics": router_diagnostics,
        "coverage": coverage,
        "matrix_rows": len(matrix),
        "contradictions": contradiction["contradiction_count"],
        "gaps": {
            "candidates": len(candidates),
            "verified": len(verified),
            "scored": len(scored),
        },
        "synthesis_map": synthesis_map,
        "organization": organization,
        "eligibility": {
            "included_count": eligibility_report.get("included_count", 0),
            "excluded_count": eligibility_report.get("excluded_count", 0),
            "included_paper_ids": eligibility_report.get("included_paper_ids", []),
            "excluded_paper_ids": eligibility_report.get("excluded_paper_ids", []),
        },
        "protocol": {
            "review_type": protocol.get("review_type"),
            "primary_axis": (protocol.get("synthesis_method") or {}).get("primary_axis"),
        },
        "review_decisions": {
            "decision_count": review_decisions.get("decision_count", 0),
            "confirmed_count": review_decisions.get("confirmed_count", 0),
            "pending_count": review_decisions.get("pending_count", 0),
            "next_confirmation_targets": review_decisions.get("next_confirmation_targets", []),
        },
        "search_metadata": {
            "source_mode": search_metadata.get("source_mode"),
            "last_search_date": search_metadata.get("last_search_date"),
        },
        "screening": prisma_flow,
        "funding": funding_statement,
        "charting": {
            "study_count": len(charted_studies),
            "data_items": charting_process.get("data_items", []),
            "mode": charting_process.get("mode"),
        },
        "charting_strategy": charting_strategy,
        "extraction_strategy": extraction_strategy,
        "writing_strategy": writing_strategy,
        "shadow_review": shadow_report,
        "workflow": workflow_summary,
        "manuscript_title": manuscript_title,
        "prisma_scr": prisma_scr,
        "dual_track": dual_track,
        "abstract": abstract,
        "keywords": keywords,
        "outline_sections": len(outline),
        "bib_entries": len(resolved_bib_entries),
        "bib_quality": {
            "citation_ready_count": bib_quality_report.get("citation_ready_count", 0),
            "needs_manual_review_count": bib_quality_report.get("needs_manual_review_count", 0),
            "recommended_action_counts": bib_quality_report.get("recommended_action_counts", {}),
            "priority_review_count": bib_quality_report.get("priority_review_count", 0),
            "priority_level_counts": bib_quality_report.get("priority_level_counts", {}),
            "review_checklist_counts": bib_quality_report.get("review_checklist_counts", {}),
            "top_checklist_groups": [
                {
                    "group_key": item.get("group_key"),
                    "label": item.get("label"),
                    "entry_count": item.get("entry_count", 0),
                    "review_focus": item.get("review_focus"),
                    "completion_goal": item.get("completion_goal"),
                    "recommended_steps": item.get("recommended_steps", []),
                }
                for item in bib_quality_report.get("top_checklist_groups", [])
            ],
            "top_priority_entries": bib_quality_report.get("top_priority_entries", []),
        },
        "bib_autofix": {
            "candidate_count": bib_autofix_report.get("candidate_count", 0),
            "safe_apply_count": bib_autofix_report.get("safe_apply_count", 0),
            "review_then_apply_count": bib_autofix_report.get("review_then_apply_count", 0),
            "manual_only_count": bib_autofix_report.get("manual_only_count", 0),
            "review_gate_status_counts": bib_autofix_report.get("review_gate_status_counts", {}),
            "applied_count": bib_autofix_applied.get("applied_count", 0),
            "applied_safe_count": bib_autofix_applied.get("applied_safe_count", 0),
            "applied_review_gate_count": bib_autofix_applied.get("applied_review_gate_count", 0),
            "applied_field_counts": bib_autofix_applied.get("applied_field_counts", {}),
            "review_gate_applied_field_counts": bib_autofix_applied.get("review_gate_applied_field_counts", {}),
            "top_autofix_candidates": [
                {
                    "paper_id": item.get("paper_id"),
                    "autofix_status": item.get("autofix_status"),
                    "priority_level": item.get("priority_level"),
                    "priority_score": item.get("priority_score"),
                    "proposed_update_fields": item.get("proposed_update_fields", []),
                    "manual_follow_up_fields": item.get("manual_follow_up_fields", []),
                    "review_gate_status": item.get("review_gate_status"),
                    "review_gate_approved_fields": item.get("review_gate_approved_fields", []),
                    "review_gate_blocked_fields": item.get("review_gate_blocked_fields", []),
                }
                for item in bib_autofix_report.get("top_autofix_candidates", [])
            ],
        },
        "bib_review_queue_count": len(bib_review_queue),
        "validation": validation_report.get("summary", {}),
        "compile": compile_result,
        "warnings": warnings,
    }

    log.info(
        "  Bib quality: %d ready, %d manual review, %d complete metadata",
        result["bib_quality"].get("citation_ready_count", 0),
        result["bib_quality"].get("recommended_action_counts", {}).get("manual_review", 0),
        result["bib_quality"].get("recommended_action_counts", {}).get("complete_metadata", 0),
    )
    top_priority_entries = result["bib_quality"].get("top_priority_entries", [])
    if top_priority_entries:
        preview = ", ".join(
            f"{item.get('paper_id')}({item.get('priority_level')}:{item.get('priority_score')})"
            for item in top_priority_entries[:3]
        )
        log.info("  Bib review priority: %s", preview)
    top_checklist_groups = result["bib_quality"].get("top_checklist_groups", [])
    if top_checklist_groups:
        preview = ", ".join(
            f"{item.get('group_key')}({item.get('entry_count')})"
            for item in top_checklist_groups[:3]
        )
        log.info("  Bib checklist groups: %s", preview)
    autofix_summary = result.get("bib_autofix", {})
    if autofix_summary:
        log.info(
            "  Bib autofix: %d safe apply, %d review then apply, %d manual only",
            autofix_summary.get("safe_apply_count", 0),
            autofix_summary.get("review_then_apply_count", 0),
            autofix_summary.get("manual_only_count", 0),
        )
        log.info("  Bib autofix applied: %d entries", autofix_summary.get("applied_count", 0))
        gate_status_counts = autofix_summary.get("review_gate_status_counts", {})
        if gate_status_counts:
            log.info(
                "  Bib review gate: approved=%d partial=%d blocked=%d",
                gate_status_counts.get("approved", 0),
                gate_status_counts.get("partial", 0),
                gate_status_counts.get("blocked", 0),
            )
        top_autofix = autofix_summary.get("top_autofix_candidates", [])
        if top_autofix:
            preview = ", ".join(
                f"{item.get('paper_id')}({item.get('autofix_status')}/{item.get('review_gate_status')}:{','.join(item.get('proposed_update_fields', []))})"
                for item in top_autofix[:3]
            )
            log.info("  Bib autofix candidates: %s", preview)

    # Save summary
    summary_path = output_dir / "summary.json"
    summary_path.write_text(json.dumps(_strip(result), ensure_ascii=False, indent=2), encoding="utf-8")
    artifacts_path = output_dir / "artifacts.json"
    artifacts = _artifact_manifest(output_dir, compile_result=compile_result)
    artifacts_path.write_text(json.dumps(artifacts, ensure_ascii=False, indent=2), encoding="utf-8")
    artifacts = _artifact_manifest(output_dir, compile_result=compile_result)
    result["artifacts"] = artifacts
    artifacts_path.write_text(json.dumps(artifacts, ensure_ascii=False, indent=2), encoding="utf-8")
    summary_path.write_text(json.dumps(_strip(result), ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("\n=== Done! Output: %s ===", output_dir)
    return result


def main():
    parser = argparse.ArgumentParser(description="Run literature review on local PDFs")
    parser.add_argument("--pdf-dir", "-i", type=Path, required=True, help="Directory containing PDFs")
    parser.add_argument("--title", "-t", default="Local Literature Review", help="Review title")
    parser.add_argument("--output-dir", "-o", type=Path, default=None, help="Output directory")
    parser.add_argument("--no-compile", action="store_true", help="Skip LaTeX compilation")
    parser.add_argument("--max-papers", "-m", type=int, default=None, help="Max papers to process")
    parser.add_argument("--timeout", type=int, default=600, help="Timeout per paper (seconds)")
    
    args = parser.parse_args()
    
    result = run_local_review(
        pdf_dir=args.pdf_dir,
        title=args.title,
        output_dir=args.output_dir,
        skip_compile=args.no_compile,
        max_papers=args.max_papers,
        timeout_seconds=args.timeout,
    )
    print(json.dumps(_strip(result), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
