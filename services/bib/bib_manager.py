from __future__ import annotations

import re
from typing import Any


DEFAULT_REVIEW_GATE_POLICY: dict[str, set[str]] = {
    "allowed_fields": {"doi", "volume", "issue", "pages", "venue"},
    "blocked_fields": {"authors", "title", "year"},
}


def _parse_filename_metadata(paper_id: str) -> dict[str, str]:
    parts = [part for part in str(paper_id or "").split("_") if part]
    year = next((part for part in parts if part.isdigit() and len(part) == 4), "")
    author_surname = ""
    for part in parts:
        if part.isdigit():
            continue
        if len(part) > 2:
            author_surname = part.capitalize()
            break
    return {"year": year, "author_surname": author_surname or "Unknown"}


def build_bib_entries(matrix: list[dict[str, Any]], profiles: list[Any] | None = None) -> list[dict[str, Any]]:
    grouped_rows = _group_rows_by_paper(matrix)
    profile_index = _build_profile_index(profiles or [])
    entries = []
    for paper_id, rows in grouped_rows.items():
        meta = _parse_filename_metadata(str(paper_id))
        profile_meta = profile_index.get(str(paper_id), {})

        title, title_source = _select_best_scalar(
            rows,
            ["title", "paper_title", "source_title"],
            _normalize_title,
            preferred_value=_normalize_title(profile_meta.get("title")),
            preferred_label="profile",
            fallback=_best_claim_text_title(rows) or f"Paper {paper_id}",
            fallback_label="claim_text_fallback",
        )
        year, year_source = _select_best_scalar(
            rows,
            ["year", "publication_year", "published_year", "publication_date", "date"],
            _normalize_year,
            preferred_value=_normalize_year(profile_meta.get("year")),
            preferred_label="profile",
            fallback=_normalize_year(meta["year"]),
            fallback_label="filename_metadata",
        )
        authors, author_flags, author_source = _select_best_authors(
            rows,
            meta["author_surname"],
            preferred_authors=profile_meta.get("authors"),
        )
        venue, venue_source = _select_best_scalar(
            rows,
            ["venue", "journal", "source", "container_title"],
            _normalize_venue,
            preferred_value=_normalize_venue(profile_meta.get("venue")),
            preferred_label="profile",
        )
        doi, doi_source = _select_best_scalar(rows, ["doi", "DOI"], _normalize_doi)
        volume, volume_source = _select_best_scalar(rows, ["volume"], _normalize_field)
        issue, issue_source = _select_best_scalar(rows, ["issue", "number"], _normalize_field)
        pages, pages_source = _select_best_scalar(rows, ["pages", "page_range"], _normalize_pages)

        quality_flags = list(author_flags)
        missing_fields: list[str] = []
        if not title:
            missing_fields.append("title")
            quality_flags.append("missing_title")
        if not authors:
            missing_fields.append("authors")
            quality_flags.append("missing_authors")
        if not year:
            missing_fields.append("year")
            quality_flags.append("missing_year")
        if not venue:
            missing_fields.append("venue")
            quality_flags.append("missing_venue")
        if _has_any_raw_value(rows, ["doi", "DOI"]):
            if not doi:
                quality_flags.append("invalid_doi")
        elif not doi:
            quality_flags.append("missing_doi")

        field_sources = {
            "title": title_source,
            "authors": author_source,
            "year": year_source,
            "venue": venue_source,
            "doi": doi_source,
            "volume": volume_source,
            "issue": issue_source,
            "pages": pages_source,
        }
        completion_summary = _build_completion_summary(field_sources)

        quality_flags = _dedupe_flags(quality_flags)
        needs_manual_review = bool(missing_fields or author_flags)
        source_validation = _build_source_validation(
            title=title,
            authors=authors,
            year=year,
            venue=venue,
            doi=doi,
            missing_fields=missing_fields,
            quality_flags=quality_flags,
            needs_manual_review=needs_manual_review,
        )

        entries.append(
            {
                "key": str(paper_id),
                "paper_id": str(paper_id),
                "year": year,
                "title": title,
                "authors": authors,
                "venue": venue,
                "doi": doi,
                "volume": volume,
                "issue": issue,
                "pages": pages,
                "missing_fields": missing_fields,
                "quality_flags": quality_flags,
                "needs_manual_review": needs_manual_review,
                "citation_ready": source_validation["has_minimum_citable_fields"],
                "source_validation": source_validation,
                "field_sources": field_sources,
                "completion_summary": completion_summary,
                "entry": _render_bib_entry(
                    {
                        "key": str(paper_id),
                        "authors": authors,
                        "title": title,
                        "year": year,
                        "venue": venue,
                        "doi": doi,
                        "volume": volume,
                        "issue": issue,
                        "pages": pages,
                    }
                ),
            }
        )
    return entries


def apply_bib_autofix(
    entries: list[dict[str, Any]],
    autofix_report: dict[str, Any] | None,
    *,
    allow_review_then_apply: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    autofix_report = autofix_report or {}
    candidate_index = {
        str(item.get("paper_id") or ""): item
        for item in autofix_report.get("autofix_candidates", []) or []
        if str(item.get("paper_id") or "").strip()
    }
    applied_entries: list[dict[str, Any]] = []
    applied_report_entries: list[dict[str, Any]] = []
    skipped_entries: list[dict[str, Any]] = []
    applied_field_counts: dict[str, int] = {}
    applied_safe_count = 0
    applied_review_gate_count = 0
    review_gate_applied_field_counts: dict[str, int] = {}

    for entry in entries:
        paper_id = str(entry.get("paper_id") or "")
        candidate = candidate_index.get(paper_id, {})
        updated = dict(entry)
        status = candidate.get("autofix_status")
        proposed_updates = dict(candidate.get("proposed_updates", {}))
        review_gate_status = str(candidate.get("review_gate_status") or "")
        review_gate_approved_fields = [
            str(field_name)
            for field_name in candidate.get("review_gate_approved_fields", []) or []
            if str(field_name).strip()
        ]
        review_gate_blocked_fields = [
            str(field_name)
            for field_name in candidate.get("review_gate_blocked_fields", []) or []
            if str(field_name).strip()
        ]
        applied_fields: list[str] = []
        applied_mode = "none"

        if status == "safe_apply":
            target_fields = sorted(proposed_updates.keys())
            for field_name in target_fields:
                value = proposed_updates[field_name]
                updated[field_name] = value
                applied_fields.append(field_name)
                applied_field_counts[field_name] = applied_field_counts.get(field_name, 0) + 1
            applied_safe_count += 1
            applied_mode = "safe_apply"
        elif allow_review_then_apply and status == "review_then_apply" and review_gate_status in {"approved", "partial"}:
            target_fields = [field_name for field_name in review_gate_approved_fields if field_name in proposed_updates]
            for field_name in target_fields:
                value = proposed_updates[field_name]
                updated[field_name] = value
                applied_fields.append(field_name)
                applied_field_counts[field_name] = applied_field_counts.get(field_name, 0) + 1
                review_gate_applied_field_counts[field_name] = review_gate_applied_field_counts.get(field_name, 0) + 1
            if applied_fields:
                applied_review_gate_count += 1
                applied_mode = "review_then_apply_gate"

        if applied_fields:
            updated["autofix_applied"] = True
            updated["autofix_status"] = status
            updated["autofix_applied_mode"] = applied_mode
            updated["autofix_applied_fields"] = sorted(applied_fields)
            updated["autofix_proposed_fields"] = sorted(proposed_updates.keys())
            updated["autofix_pending_review_fields"] = sorted(
                {
                    *review_gate_blocked_fields,
                    *[str(field) for field in candidate.get("manual_follow_up_fields", []) or [] if str(field).strip()],
                }
            )
            updated["autofix_review_gate_status"] = review_gate_status or "safe_apply"
            updated["entry"] = _render_bib_entry(updated)
            applied_report_entries.append(
                {
                    "paper_id": paper_id,
                    "autofix_status": status,
                    "autofix_applied_mode": applied_mode,
                    "applied_fields": sorted(applied_fields),
                    "priority_level": candidate.get("priority_level"),
                    "priority_score": candidate.get("priority_score", 0),
                    "autofix_reasons": candidate.get("autofix_reasons", []),
                    "review_gate_status": review_gate_status or "safe_apply",
                    "pending_review_fields": updated.get("autofix_pending_review_fields", []),
                }
            )
        else:
            updated["autofix_applied"] = False
            updated["autofix_status"] = status or "none"
            updated["autofix_applied_mode"] = "none"
            updated["autofix_applied_fields"] = []
            updated["autofix_proposed_fields"] = sorted(proposed_updates.keys())
            updated["autofix_pending_review_fields"] = sorted(
                {
                    *review_gate_blocked_fields,
                    *[str(field) for field in candidate.get("manual_follow_up_fields", []) or [] if str(field).strip()],
                }
            )
            updated["autofix_review_gate_status"] = review_gate_status or "none"
            if candidate:
                skipped_entries.append(
                    {
                        "paper_id": paper_id,
                        "autofix_status": updated["autofix_status"],
                        "priority_level": candidate.get("priority_level"),
                        "priority_score": candidate.get("priority_score", 0),
                        "proposed_update_fields": sorted(proposed_updates.keys()),
                        "manual_follow_up_fields": candidate.get("manual_follow_up_fields", []),
                        "review_gate_status": review_gate_status or "none",
                        "review_gate_approved_fields": review_gate_approved_fields,
                        "review_gate_blocked_fields": review_gate_blocked_fields,
                    }
                )
        applied_entries.append(updated)

    applied_report = {
        "total_entries": len(entries),
        "applied_count": len(applied_report_entries),
        "applied_safe_count": applied_safe_count,
        "applied_review_gate_count": applied_review_gate_count,
        "applied_field_counts": applied_field_counts,
        "review_gate_applied_field_counts": review_gate_applied_field_counts,
        "applied_entries": applied_report_entries,
        "skipped_count": len(skipped_entries),
        "skipped_entries": skipped_entries,
        "allow_review_then_apply": bool(allow_review_then_apply),
        "review_gate_status_counts": dict(autofix_report.get("review_gate_status_counts", {})),
    }
    return applied_entries, applied_report


def _group_rows_by_paper(matrix: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in matrix:
        paper_id = str(row.get("paper_id") or "").strip()
        if not paper_id:
            continue
        grouped.setdefault(paper_id, []).append(row)
    return grouped


def _build_profile_index(profiles: list[Any]) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for profile in profiles:
        payload = _profile_payload(profile)
        paper_id = str(payload.get("paper_id") or "").strip()
        if not paper_id:
            continue
        index[paper_id] = payload
    return index


def _select_best_scalar(
    rows: list[dict[str, Any]],
    field_names: list[str],
    normalizer,
    *,
    preferred_value: str = "",
    preferred_label: str = "preferred",
    fallback: str = "",
    fallback_label: str = "fallback",
) -> tuple[str, dict[str, Any]]:
    if preferred_value:
        return preferred_value, {"field": preferred_label, "row_index": None, "source": "profile"}
    for field_name in field_names:
        for row_index, row in enumerate(rows):
            value = normalizer(row.get(field_name))
            if value:
                return value, {"field": field_name, "row_index": row_index, "source": "matrix"}
    if fallback:
        return fallback, {"field": fallback_label, "row_index": None, "source": "derived"}
    return "", {"field": "", "row_index": None, "source": "missing"}


def _select_best_authors(
    rows: list[dict[str, Any]],
    fallback_surname: str,
    *,
    preferred_authors: Any = None,
) -> tuple[list[str], list[str], dict[str, Any]]:
    if _has_author_signal(preferred_authors):
        authors, flags = _normalize_authors(preferred_authors, fallback_surname)
        if authors:
            return authors, flags, {"field": "profile", "row_index": None, "source": "profile"}
    for field_name in ["authors", "paper_authors"]:
        for row_index, row in enumerate(rows):
            raw_value = row.get(field_name)
            if not _has_author_signal(raw_value):
                continue
            authors, flags = _normalize_authors(raw_value, fallback_surname)
            if authors:
                return authors, flags, {"field": field_name, "row_index": row_index, "source": "matrix"}
    fallback_authors = [f"{fallback_surname}, Unknown"]
    return fallback_authors, ["fallback_author"], {"field": "filename_metadata", "row_index": None, "source": "derived"}


def _best_claim_text_title(rows: list[dict[str, Any]]) -> str:
    for row in rows:
        title = _normalize_title(str(row.get("claim_text") or "")[:120])
        if title:
            return title
    return ""


def _has_any_raw_value(rows: list[dict[str, Any]], field_names: list[str]) -> bool:
    return any(str(row.get(field_name) or "").strip() for row in rows for field_name in field_names)


def _has_author_signal(value: Any) -> bool:
    if isinstance(value, list):
        return any(str(item or "").strip() for item in value)
    return bool(str(value or "").strip())


def _profile_payload(profile: Any) -> dict[str, Any]:
    if hasattr(profile, "model_dump"):
        return dict(profile.model_dump())
    if isinstance(profile, dict):
        return dict(profile)
    return {
        "paper_id": getattr(profile, "paper_id", None),
        "title": getattr(profile, "title", None),
        "authors": getattr(profile, "authors", None),
        "year": getattr(profile, "year", None),
        "venue": getattr(profile, "venue", None),
    }


def _build_completion_summary(field_sources: dict[str, dict[str, Any]]) -> dict[str, Any]:
    completed_from_secondary_rows = [
        field_name
        for field_name, source_meta in field_sources.items()
        if source_meta.get("row_index") not in {None, 0} and source_meta.get("source") == "matrix"
    ]
    derived_fields = [
        field_name
        for field_name, source_meta in field_sources.items()
        if source_meta.get("source") == "derived"
    ]
    return {
        "strategy": "matrix_row_aggregation",
        "completed_from_secondary_rows": completed_from_secondary_rows,
        "derived_fields": derived_fields,
    }


def _render_bib_entry(entry: dict[str, Any]) -> str:
    key = str(entry.get("key") or entry.get("paper_id") or "unknown")
    authors = list(entry.get("authors", []))
    title = str(entry.get("title") or "")
    year = str(entry.get("year") or "")
    venue = str(entry.get("venue") or "")
    doi = str(entry.get("doi") or "")
    volume = str(entry.get("volume") or "")
    issue = str(entry.get("issue") or "")
    pages = str(entry.get("pages") or "")

    entry_lines = [
        f"@article{{{key},",
        f"  author={{{' and '.join(authors)}}},",
        f"  title={{{title}}},",
    ]
    if year:
        entry_lines.append(f"  year={{{year}}},")
    if venue:
        entry_lines.append(f"  journal={{{venue}}},")
    if doi:
        entry_lines.append(f"  doi={{{doi}}},")
    if volume:
        entry_lines.append(f"  volume={{{volume}}},")
    if issue:
        entry_lines.append(f"  number={{{issue}}},")
    if pages:
        entry_lines.append(f"  pages={{{pages}}},")
    if entry_lines[-1].endswith(","):
        entry_lines[-1] = entry_lines[-1][:-1]
    entry_lines.append("}")
    return "\n".join(entry_lines)


def _review_gate_policy(policy: dict[str, Any] | None = None) -> dict[str, set[str]]:
    merged = {
        "allowed_fields": set(DEFAULT_REVIEW_GATE_POLICY["allowed_fields"]),
        "blocked_fields": set(DEFAULT_REVIEW_GATE_POLICY["blocked_fields"]),
    }
    if not isinstance(policy, dict):
        return merged
    for key in ["allowed_fields", "blocked_fields"]:
        if isinstance(policy.get(key), (list, set, tuple)):
            merged[key] = {str(item) for item in policy.get(key, []) if str(item).strip()}
    return merged


def _evaluate_review_gate(
    proposed_updates: dict[str, Any],
    *,
    recommended_action: str,
    unsafe_fields: list[str],
    missing_fields: list[str],
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    gate_policy = _review_gate_policy(policy)
    proposed_fields = [field for field in proposed_updates.keys() if str(field).strip()]
    if not proposed_fields:
        return {
            "review_gate_status": "not_applicable",
            "review_gate_reasons": [],
            "review_gate_approved_fields": [],
            "review_gate_blocked_fields": [],
        }

    allowed_fields = gate_policy["allowed_fields"]
    blocked_fields = gate_policy["blocked_fields"]
    approved_fields = [field for field in proposed_fields if field in allowed_fields]
    disallowed_fields = [
        field for field in proposed_fields if field in blocked_fields or field not in allowed_fields
    ]
    gate_reasons: list[str] = []
    if recommended_action == "manual_review":
        gate_reasons.append("manual_review_required")
    if unsafe_fields:
        gate_reasons.extend(f"unsafe_{field}" for field in unsafe_fields)
    if missing_fields:
        gate_reasons.extend(f"missing_{field}" for field in missing_fields)
    if disallowed_fields:
        gate_reasons.extend(f"blocked_{field}" for field in disallowed_fields)

    if approved_fields and disallowed_fields:
        gate_status = "partial"
    elif approved_fields:
        gate_status = "approved"
    else:
        gate_status = "blocked"

    return {
        "review_gate_status": gate_status,
        "review_gate_reasons": _dedupe_flags(gate_reasons),
        "review_gate_approved_fields": sorted(approved_fields),
        "review_gate_blocked_fields": sorted(disallowed_fields),
    }


def prune_bib_entries(entries: list[dict[str, Any]], used_keys: list[str]) -> list[dict[str, Any]]:
    used = {key for key in used_keys if key}
    if not used:
        return entries
    pruned = [entry for entry in entries if entry["key"] in used]
    return pruned or entries


def build_bib_quality_report(entries: list[dict[str, Any]], used_keys: list[str] | None = None) -> dict[str, Any]:
    used = {str(key) for key in (used_keys or []) if str(key).strip()}
    action_counts = {"ready": 0, "complete_metadata": 0, "manual_review": 0}
    field_gap_counts: dict[str, int] = {}
    reviewed_entries: list[dict[str, Any]] = []
    completion_entries: list[dict[str, Any]] = []
    priority_level_counts = {"high": 0, "medium": 0, "low": 0}
    priority_queue: list[dict[str, Any]] = []

    for entry in entries:
        action = ((entry.get("source_validation") or {}).get("recommended_action") or "ready").strip() or "ready"
        action_counts[action] = action_counts.get(action, 0) + 1
        for field_name in entry.get("missing_fields", []):
            field_gap_counts[field_name] = field_gap_counts.get(field_name, 0) + 1
        priority_score, priority_reasons = _bib_priority(entry, action=action, used_keys=used)
        priority_level = _priority_level(priority_score)
        row = {
            "paper_id": entry.get("paper_id"),
            "key": entry.get("key"),
            "title": entry.get("title"),
            "used_in_review": entry.get("key") in used if used else None,
            "citation_ready": bool(entry.get("citation_ready")),
            "missing_fields": list(entry.get("missing_fields", [])),
            "quality_flags": list(entry.get("quality_flags", [])),
            "recommended_action": action,
            "field_sources": dict(entry.get("field_sources", {})),
            "completion_summary": dict(entry.get("completion_summary", {})),
            "priority_score": priority_score,
            "priority_level": priority_level,
            "priority_reasons": priority_reasons,
        }
        row["checklist_categories"] = _review_checklist_categories(row)
        if action != "ready":
            priority_level_counts[priority_level] = priority_level_counts.get(priority_level, 0) + 1
            priority_queue.append(row)
        if action == "manual_review":
            reviewed_entries.append(row)
        elif action == "complete_metadata":
            completion_entries.append(row)

    priority_queue.sort(
        key=lambda item: (
            -int(item.get("priority_score", 0)),
            0 if item.get("used_in_review") else 1,
            str(item.get("paper_id") or ""),
        )
    )
    reviewed_entries = [item for item in priority_queue if item.get("recommended_action") == "manual_review"]
    completion_entries = [item for item in priority_queue if item.get("recommended_action") == "complete_metadata"]
    review_checklist_counts, review_checklist_groups = _build_review_checklist_groups(priority_queue)
    used_entries = [entry for entry in entries if entry.get("key") in used] if used else []
    return {
        "total_entries": len(entries),
        "used_entry_count": len(used_entries) if used else None,
        "unused_entry_count": (len(entries) - len(used_entries)) if used else None,
        "citation_ready_count": len([entry for entry in entries if entry.get("citation_ready")]),
        "needs_manual_review_count": len([entry for entry in entries if entry.get("needs_manual_review")]),
        "recommended_action_counts": action_counts,
        "field_gap_counts": field_gap_counts,
        "priority_review_count": len(priority_queue),
        "priority_level_counts": priority_level_counts,
        "priority_review_queue": priority_queue,
        "top_priority_entries": priority_queue[:5],
        "review_checklist_counts": review_checklist_counts,
        "review_checklist_groups": review_checklist_groups,
        "top_checklist_groups": review_checklist_groups[:5],
        "manual_review_entries": reviewed_entries,
        "complete_metadata_entries": completion_entries,
    }


def build_bib_review_queue_artifact(report: dict[str, Any] | None) -> dict[str, Any]:
    report = report or {}
    return {
        "priority_review_count": report.get("priority_review_count", 0),
        "priority_level_counts": report.get("priority_level_counts", {}),
        "review_checklist_counts": report.get("review_checklist_counts", {}),
        "top_checklist_groups": report.get("top_checklist_groups", []),
        "priority_review_queue": report.get("priority_review_queue", []),
        "review_checklist_groups": report.get("review_checklist_groups", []),
    }


def build_bib_autofix_report(entries: list[dict[str, Any]], quality_report: dict[str, Any] | None = None) -> dict[str, Any]:
    quality_report = quality_report or {}
    priority_index = {
        str(item.get("paper_id") or ""): item
        for item in quality_report.get("priority_review_queue", []) or []
        if str(item.get("paper_id") or "").strip()
    }
    candidates: list[dict[str, Any]] = []
    safe_apply_count = 0
    review_then_apply_count = 0
    manual_only_count = 0
    review_gate_status_counts = {"approved": 0, "partial": 0, "blocked": 0}
    review_gate_policy = _review_gate_policy()

    for entry in entries:
        paper_id = str(entry.get("paper_id") or "")
        source_validation = entry.get("source_validation") or {}
        field_sources = entry.get("field_sources") or {}
        completion_summary = entry.get("completion_summary") or {}
        quality_flags = list(entry.get("quality_flags", []))
        missing_fields = list(entry.get("missing_fields", []))
        priority_meta = priority_index.get(paper_id, {})

        proposed_updates: dict[str, Any] = {}
        autofix_reasons: list[str] = []
        unsafe_fields: list[str] = []
        for field_name in ["title", "authors", "year", "venue", "doi", "volume", "issue", "pages"]:
            value = entry.get(field_name)
            if not value:
                continue
            source_meta = field_sources.get(field_name) or {}
            source_kind = source_meta.get("source")
            row_index = source_meta.get("row_index")
            if field_name == "authors" and {"suspicious_author_block", "fallback_author"} & {str(flag) for flag in quality_flags}:
                unsafe_fields.append(field_name)
                continue
            if field_name == "doi" and "invalid_doi" in {str(flag) for flag in quality_flags}:
                unsafe_fields.append(field_name)
                continue

            if source_kind == "profile":
                proposed_updates[field_name] = value
                autofix_reasons.append(f"{field_name}_from_profile")
            elif source_kind == "matrix" and row_index not in {None, 0}:
                proposed_updates[field_name] = value
                autofix_reasons.append(f"{field_name}_from_secondary_row")
            elif field_name in {"doi", "volume", "issue", "pages"} and source_kind == "matrix":
                proposed_updates[field_name] = value
                autofix_reasons.append(f"{field_name}_normalized")
            elif field_name == "year" and source_kind == "derived" and "year" not in missing_fields:
                proposed_updates[field_name] = value
                autofix_reasons.append("year_from_filename_metadata")

        if not proposed_updates and not missing_fields and not quality_flags:
            continue

        if proposed_updates and not unsafe_fields and source_validation.get("recommended_action") != "manual_review":
            autofix_status = "safe_apply"
            safe_apply_count += 1
            gate_meta = {
                "review_gate_status": "safe_apply",
                "review_gate_reasons": [],
                "review_gate_approved_fields": sorted(proposed_updates.keys()),
                "review_gate_blocked_fields": [],
            }
        elif proposed_updates:
            autofix_status = "review_then_apply"
            review_then_apply_count += 1
            gate_meta = _evaluate_review_gate(
                proposed_updates,
                recommended_action=str(source_validation.get("recommended_action", "ready")),
                unsafe_fields=unsafe_fields,
                missing_fields=missing_fields,
                policy=review_gate_policy,
            )
            gate_status = str(gate_meta.get("review_gate_status") or "blocked")
            review_gate_status_counts[gate_status] = review_gate_status_counts.get(gate_status, 0) + 1
        else:
            autofix_status = "manual_only"
            manual_only_count += 1
            gate_meta = {
                "review_gate_status": "manual_only",
                "review_gate_reasons": _dedupe_flags(
                    [f"missing_{field}" for field in missing_fields] + [str(flag) for flag in unsafe_fields]
                ),
                "review_gate_approved_fields": [],
                "review_gate_blocked_fields": [],
            }

        candidate = {
            "paper_id": paper_id,
            "key": entry.get("key"),
            "autofix_status": autofix_status,
            "recommended_action": source_validation.get("recommended_action", "ready"),
            "priority_level": priority_meta.get("priority_level"),
            "priority_score": priority_meta.get("priority_score", 0),
            "proposed_updates": proposed_updates,
            "proposed_update_fields": sorted(proposed_updates.keys()),
            "autofix_reasons": _dedupe_flags(autofix_reasons),
            "manual_follow_up_fields": missing_fields,
            "manual_follow_up_reasons": _dedupe_flags(
                quality_flags + list(source_validation.get("critical_missing_fields", [])) + unsafe_fields
            ),
            "completion_summary": dict(completion_summary),
            "field_sources": dict(field_sources),
            "review_gate_status": gate_meta.get("review_gate_status"),
            "review_gate_reasons": gate_meta.get("review_gate_reasons", []),
            "review_gate_approved_fields": gate_meta.get("review_gate_approved_fields", []),
            "review_gate_blocked_fields": gate_meta.get("review_gate_blocked_fields", []),
        }
        candidates.append(candidate)

    candidates.sort(
        key=lambda item: (
            0 if item.get("autofix_status") == "safe_apply" else 1 if item.get("autofix_status") == "review_then_apply" else 2,
            -int(item.get("priority_score", 0)),
            str(item.get("paper_id") or ""),
        )
    )
    return {
        "total_entries": len(entries),
        "candidate_count": len(candidates),
        "safe_apply_count": safe_apply_count,
        "review_then_apply_count": review_then_apply_count,
        "manual_only_count": manual_only_count,
        "review_gate_policy": {
            "allowed_fields": sorted(review_gate_policy["allowed_fields"]),
            "blocked_fields": sorted(review_gate_policy["blocked_fields"]),
        },
        "review_gate_status_counts": review_gate_status_counts,
        "top_autofix_candidates": candidates[:5],
        "autofix_candidates": candidates,
    }


def _bib_priority(entry: dict[str, Any], *, action: str, used_keys: set[str]) -> tuple[int, list[str]]:
    score = 0
    reasons: list[str] = []
    source_validation = entry.get("source_validation") or {}
    quality_flags = {str(flag) for flag in entry.get("quality_flags", [])}
    missing_fields = {str(field) for field in entry.get("missing_fields", [])}
    field_sources = entry.get("field_sources") or {}
    key = str(entry.get("key") or "")
    if action == "manual_review":
        score += 100
        reasons.append("manual_review_required")
    elif action == "complete_metadata":
        score += 60
        reasons.append("metadata_completion_required")
    if key and key in used_keys:
        score += 40
        reasons.append("used_in_review")
    if not entry.get("citation_ready"):
        score += 35
        reasons.append("not_citation_ready")

    critical_missing = list(source_validation.get("critical_missing_fields", []))
    if critical_missing:
        score += 25 * len(critical_missing)
        reasons.append("missing_core_fields")

    if "suspicious_author_block" in quality_flags:
        score += 25
        reasons.append("suspicious_author_block")
    if "invalid_doi" in quality_flags:
        score += 18
        reasons.append("invalid_doi")
    if "fallback_author" in quality_flags:
        score += 12
        reasons.append("fallback_author")

    if "venue" in missing_fields:
        score += 8
        reasons.append("missing_venue")
    if "doi" in missing_fields or "missing_doi" in quality_flags:
        score += 5
        reasons.append("missing_doi")

    for field_name in ["title", "authors", "year", "venue"]:
        source_meta = field_sources.get(field_name) or {}
        if source_meta.get("source") == "derived":
            score += 6
            reasons.append(f"{field_name}_derived")
        elif source_meta.get("source") == "missing":
            score += 10
            reasons.append(f"{field_name}_missing")

    if not source_validation.get("has_recoverable_source", True):
        score += 8
        reasons.append("missing_recoverable_source")

    return score, _dedupe_flags(reasons)


def _priority_level(score: int) -> str:
    if score >= 120:
        return "high"
    if score >= 70:
        return "medium"
    return "low"


_CHECKLIST_GROUP_META: dict[str, dict[str, str]] = {
    "authors": {
        "label": "Author Metadata",
        "review_focus": "Verify author names, initials, and author order against the source record.",
        "completion_goal": "Restore a complete and citable author list.",
    },
    "title": {
        "label": "Title Metadata",
        "review_focus": "Confirm the exact study title and remove claim-text fallbacks.",
        "completion_goal": "Replace fallback titles with the exact source title.",
    },
    "year": {
        "label": "Publication Year",
        "review_focus": "Confirm the publication year or online-first year from the source record.",
        "completion_goal": "Normalize the citation to a single verified publication year.",
    },
    "venue": {
        "label": "Venue Metadata",
        "review_focus": "Add or confirm journal, conference, or source venue information.",
        "completion_goal": "Add a recoverable journal or conference source.",
    },
    "doi": {
        "label": "DOI Metadata",
        "review_focus": "Validate the DOI format and add a canonical DOI when available.",
        "completion_goal": "Attach a canonical DOI or confirm that none is available.",
    },
    "source_traceability": {
        "label": "Source Traceability",
        "review_focus": "Check entries that rely on derived metadata or lack a recoverable source trail.",
        "completion_goal": "Link each citation back to a stable source record or PDF.",
    },
    "other": {
        "label": "Other Metadata Checks",
        "review_focus": "Review remaining metadata warnings that do not fit the standard checklist groups.",
        "completion_goal": "Resolve remaining metadata issues that block clean citation export.",
    },
}


def _review_checklist_categories(entry: dict[str, Any]) -> list[str]:
    missing_fields = {str(field) for field in entry.get("missing_fields", [])}
    quality_flags = {str(flag) for flag in entry.get("quality_flags", [])}
    field_sources = entry.get("field_sources") or {}
    categories: list[str] = []

    if "authors" in missing_fields or {"suspicious_author_block", "fallback_author", "missing_authors"} & quality_flags:
        categories.append("authors")
    if "title" in missing_fields or "missing_title" in quality_flags:
        categories.append("title")
    if "year" in missing_fields or "missing_year" in quality_flags:
        categories.append("year")
    if "venue" in missing_fields or "missing_venue" in quality_flags:
        categories.append("venue")
    if "doi" in missing_fields or {"missing_doi", "invalid_doi"} & quality_flags:
        categories.append("doi")

    if (
        any((field_sources.get(field_name) or {}).get("source") == "derived" for field_name in ["title", "authors", "year", "venue"])
        or "missing_recoverable_source" in entry.get("priority_reasons", [])
    ):
        categories.append("source_traceability")

    return _dedupe_flags(categories or ["other"])


def _build_review_checklist_groups(priority_queue: list[dict[str, Any]]) -> tuple[dict[str, int], list[dict[str, Any]]]:
    groups: dict[str, dict[str, Any]] = {}
    for item in priority_queue:
        for group_key in item.get("checklist_categories", []) or ["other"]:
            meta = _CHECKLIST_GROUP_META.get(group_key, _CHECKLIST_GROUP_META["other"])
            group = groups.setdefault(
                group_key,
                {
                    "group_key": group_key,
                    "label": meta["label"],
                    "review_focus": meta["review_focus"],
                    "completion_goal": meta["completion_goal"],
                    "recommended_steps": _group_recommended_steps(group_key),
                    "entries": [],
                },
            )
            group["entries"].append(
                {
                    "paper_id": item.get("paper_id"),
                    "priority_level": item.get("priority_level"),
                    "priority_score": item.get("priority_score"),
                    "recommended_action": item.get("recommended_action"),
                    "used_in_review": item.get("used_in_review"),
                    "missing_fields": item.get("missing_fields", []),
                    "priority_reasons": item.get("priority_reasons", []),
                    "suggested_actions": _entry_suggested_actions(item, group_key),
                }
            )

    ordered_groups: list[dict[str, Any]] = []
    for group_key, payload in groups.items():
        entries = sorted(
            payload["entries"],
            key=lambda item: (
                -int(item.get("priority_score", 0)),
                0 if item.get("used_in_review") else 1,
                str(item.get("paper_id") or ""),
            ),
        )
        ordered_groups.append(
            {
                "group_key": group_key,
                "label": payload["label"],
                "review_focus": payload["review_focus"],
                "completion_goal": payload["completion_goal"],
                "recommended_steps": payload["recommended_steps"],
                "entry_count": len(entries),
                "entries": entries,
            }
        )
    ordered_groups.sort(key=lambda item: (-int(item.get("entry_count", 0)), str(item.get("group_key") or "")))
    counts = {group["group_key"]: group["entry_count"] for group in ordered_groups}
    return counts, ordered_groups


def _group_recommended_steps(group_key: str) -> list[str]:
    if group_key == "authors":
        return [
            "Open the source PDF or publisher page and verify the full author list in order.",
            "Replace fallback or suspicious initials with the exact author names shown on the source record.",
            "Update the bibliography entry only after the author line matches the source record.",
        ]
    if group_key == "title":
        return [
            "Check the first page title block or publisher metadata for the exact article title.",
            "Replace claim-text or derived fallback titles with the exact publication title.",
            "Confirm capitalization and subtitle punctuation before saving the corrected entry.",
        ]
    if group_key == "year":
        return [
            "Verify whether the study should use the print year or online-first year.",
            "Normalize the entry to a single four-digit publication year.",
            "Use the same verified year in both the bibliography entry and any in-text citation.",
        ]
    if group_key == "venue":
        return [
            "Open the publisher or indexing page and capture the journal or conference title.",
            "Add the normalized venue name to the bibliography entry.",
            "If the item is a preprint or report, label the source type explicitly instead of leaving venue blank.",
        ]
    if group_key == "doi":
        return [
            "Check the publisher landing page or Crossref record for a canonical DOI.",
            "Replace malformed DOI strings with the normalized identifier only, without URL prefixes.",
            "If no DOI exists, confirm that absence before clearing the warning.",
        ]
    if group_key == "source_traceability":
        return [
            "Trace the entry back to a stable PDF, publisher page, or curated profile record.",
            "Replace derived metadata with values copied from the recoverable source record.",
            "Keep a stable source link or note so the citation can be rechecked later.",
        ]
    return [
        "Inspect the source record and identify the metadata field causing the warning.",
        "Correct the affected metadata directly in the bibliography source.",
        "Re-run bibliography validation to confirm the warning is cleared.",
    ]


def _entry_suggested_actions(entry: dict[str, Any], group_key: str) -> list[str]:
    paper_id = str(entry.get("paper_id") or "unknown-paper")
    missing_fields = {str(field) for field in entry.get("missing_fields", [])}
    priority_reasons = {str(reason) for reason in entry.get("priority_reasons", [])}

    if group_key == "authors":
        actions = [f"Verify the author line for `{paper_id}` against the source PDF or publisher page."]
        if "fallback_author" in priority_reasons or "suspicious_author_block" in priority_reasons:
            actions.append(f"Replace fallback author text for `{paper_id}` with the exact given names and order.")
        return actions
    if group_key == "title":
        return [
            f"Confirm the exact published title for `{paper_id}` from the source title page.",
            f"Replace any derived title text for `{paper_id}` with the source title verbatim.",
        ]
    if group_key == "year":
        return [
            f"Confirm the correct publication year for `{paper_id}` from the publisher record.",
            f"Normalize `{paper_id}` to a single four-digit year in the bibliography entry.",
        ]
    if group_key == "venue":
        return [
            f"Add the journal or conference venue for `{paper_id}` from the source record.",
            f"Keep the venue format for `{paper_id}` consistent with the rest of the bibliography.",
        ]
    if group_key == "doi":
        actions = [f"Look up a canonical DOI for `{paper_id}` using the publisher page or Crossref."]
        if "missing_doi" in priority_reasons or "doi" in missing_fields:
            actions.append(f"If no DOI is available for `{paper_id}`, confirm that absence before clearing the warning.")
        if "invalid_doi" in priority_reasons:
            actions.append(f"Replace the malformed DOI currently stored for `{paper_id}` with a normalized DOI string.")
        return actions
    if group_key == "source_traceability":
        return [
            f"Link `{paper_id}` back to a recoverable PDF, publisher page, or curated profile source.",
            f"Replace any derived metadata for `{paper_id}` with values copied from that source.",
        ]
    return [f"Review the remaining metadata warnings for `{paper_id}` and update the entry from the source record."]


def _normalize_title(value: Any) -> str:
    text = str(value or "").strip()
    if not text or text.lower() == "untitled":
        return ""
    text = re.sub(r"\s+", " ", text)
    return text.rstrip(".")


def _normalize_venue(value: Any) -> str:
    text = str(value or "").strip()
    if not text or text.lower() in {"none", "n/a", "preprint"}:
        return ""
    return re.sub(r"\s+", " ", text).rstrip(".")


def _normalize_year(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    match = re.search(r"\b(19|20)\d{2}\b", text)
    return match.group(0) if match else ""


def _normalize_doi(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    text = text.removeprefix("https://doi.org/").removeprefix("http://doi.org/").removeprefix("doi:").strip()
    match = re.search(r"10\.\d{4,9}/\S+", text, flags=re.IGNORECASE)
    if not match:
        return ""
    return match.group(0).rstrip(".,);]")

def _normalize_field(value: Any) -> str:
    text = str(value or "").strip()
    if not text or text.lower() in {"none", "n/a"}:
        return ""
    return re.sub(r"\s+", " ", text)


def _normalize_pages(value: Any) -> str:
    text = _normalize_field(value)
    return text.replace("–", "--").replace("—", "--")


def _normalize_authors(value: Any, fallback_surname: str) -> tuple[list[str], list[str]]:
    authors = _author_list(value)
    flags: list[str] = []
    cleaned: list[str] = []
    for author in authors:
        normalized, author_flags = _clean_author_name(author)
        if normalized:
            cleaned.append(normalized)
        flags.extend(author_flags)
    cleaned = [author for author in cleaned if author]
    if cleaned:
        return cleaned, _dedupe_flags(flags)
    return [f"{fallback_surname}, Unknown"], _dedupe_flags(flags + ["fallback_author"])


def _author_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        if _looks_like_initial_sequence(text):
            return [text]
        parts = re.split(r";|\band\b", text)
        return [part.strip() for part in parts if part.strip()]
    return []


def _clean_author_name(author: str) -> tuple[str, list[str]]:
    text = re.sub(r"\s+", " ", str(author or "").strip())
    if not text:
        return "", ["empty_author"]
    if _looks_like_initial_sequence(text):
        return "", ["suspicious_author_block", "fallback_author"]
    if text.endswith("[surname only]"):
        text = text.replace("[surname only]", "").strip(" ,")
    if "," in text:
        surname, given = [part.strip() for part in text.split(",", 1)]
        if _suspicious_given_name_block(given):
            return f"{surname}, Unknown", ["suspicious_author_block", "fallback_author"]
        normalized_given = _normalize_given_names(given)
        return f"{surname}, {normalized_given}".strip().strip(","), []
    parts = text.split()
    if len(parts) == 1:
        return f"{parts[0].capitalize()}, Unknown", ["fallback_author"]
    surname = parts[-1]
    given = " ".join(parts[:-1])
    if len(re.sub(r"[^A-Za-z]", "", surname)) <= 2 and _looks_like_initial_sequence(text):
        return "", ["suspicious_author_block", "fallback_author"]
    if _suspicious_given_name_block(given):
        return f"{surname}, Unknown", ["suspicious_author_block", "fallback_author"]
    normalized_given = _normalize_given_names(given)
    return f"{surname}, {normalized_given}".strip().strip(","), []


def _normalize_given_names(text: str) -> str:
    tokens = re.findall(r"[A-Za-z]+\.?", str(text or ""))
    if not tokens:
        return "Unknown"
    normalized: list[str] = []
    for token in tokens:
        stripped = token.strip(".")
        if len(stripped) == 1:
            normalized.append(f"{stripped.upper()}.")
        else:
            normalized.append(stripped.capitalize())
    return " ".join(normalized)


def _suspicious_given_name_block(text: str) -> bool:
    compact = text.replace(" ", "")
    if not compact:
        return True
    letters = re.findall(r"[A-Za-z]", compact)
    if not letters:
        return True
    if len(letters) >= 6 and len({letter.lower() for letter in letters}) <= 4:
        return True
    return bool(re.fullmatch(r"(?:[A-Z]\.){3,}|(?:[A-Z]\.\s*){3,}", compact))


def _looks_like_initial_sequence(text: str) -> bool:
    tokens = [token for token in re.findall(r"[A-Za-z]+\.?", str(text or "")) if token]
    if len(tokens) < 4:
        return False
    return all(len(token.strip(".")) <= 2 for token in tokens)


def _dedupe_flags(flags: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for flag in flags:
        cleaned = str(flag or "").strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            output.append(cleaned)
    return output


def _build_source_validation(
    *,
    title: str,
    authors: list[str],
    year: str,
    venue: str,
    doi: str,
    missing_fields: list[str],
    quality_flags: list[str],
    needs_manual_review: bool,
) -> dict[str, Any]:
    field_quality = {
        "title": "present" if title else "missing",
        "authors": "present" if authors else "missing",
        "year": "present" if year else "missing",
        "venue": "present" if venue else "missing",
        "doi": "present" if doi else "missing",
    }
    has_minimum_citable_fields = bool(title and authors and year)
    has_recoverable_source = bool(venue or doi)
    critical_missing_fields = [field for field in missing_fields if field in {"title", "authors", "year"}]
    manual_review_flags = [
        flag for flag in quality_flags if flag not in {"missing_doi", "missing_venue", "missing_title", "missing_authors", "missing_year"}
    ]
    recommended_action = "ready"
    if critical_missing_fields:
        recommended_action = "complete_metadata"
    elif missing_fields and not has_recoverable_source:
        recommended_action = "complete_metadata"
    elif needs_manual_review or manual_review_flags:
        recommended_action = "manual_review"
    return {
        "field_quality": field_quality,
        "has_minimum_citable_fields": has_minimum_citable_fields,
        "has_recoverable_source": has_recoverable_source,
        "recommended_action": recommended_action,
        "critical_missing_fields": critical_missing_fields,
        "missing_fields": list(missing_fields),
        "quality_flags": list(quality_flags),
    }
