from __future__ import annotations

import re
from typing import Any


_WORD_RE = re.compile(r"[a-z0-9]+")


def build_canonical_paper_id_map(matrix: list[dict[str, Any]]) -> dict[str, str]:
    signature_groups: dict[str, list[tuple[int, str, dict[str, Any]]]] = {}
    for index, row in enumerate(matrix):
        paper_id = str(row.get("paper_id") or "").strip()
        if not paper_id:
            continue
        signature = study_signature(row) or f"paper_id:{paper_id}"
        signature_groups.setdefault(signature, []).append((index, paper_id, row))

    canonical_map: dict[str, str] = {}
    for group in signature_groups.values():
        canonical = _choose_canonical_paper_id(group)
        for _, paper_id, _ in group:
            canonical_map[paper_id] = canonical
    return canonical_map


def canonicalize_paper_ids(paper_ids: list[str], canonical_map: dict[str, str] | None = None) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for paper_id in paper_ids:
        normalized = str(paper_id or "").strip()
        if not normalized:
            continue
        canonical = (canonical_map or {}).get(normalized, normalized)
        if canonical not in seen:
            seen.add(canonical)
            ordered.append(canonical)
    return ordered


def canonical_paper_count(matrix: list[dict[str, Any]], canonical_map: dict[str, str] | None = None) -> int:
    return len(canonicalize_paper_ids([str(row.get("paper_id") or "").strip() for row in matrix], canonical_map=canonical_map))


def study_signature(item: dict[str, Any]) -> str:
    title = normalize_study_title(item.get("title") or "")
    year = normalize_study_year(item.get("year"))
    venue = normalize_study_venue(item.get("venue") or "")
    if title and year:
        return f"{title}|{year}"
    if title and venue:
        return f"{title}|{venue}"
    if title:
        return title
    return ""


def normalize_study_title(value: Any) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return ""
    text = text.replace("e_hmi", "ehmi").replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def normalize_study_year(value: Any) -> str:
    text = str(value or "").strip()
    match = re.search(r"(19|20)\d{2}", text)
    return match.group(0) if match else ""


def normalize_study_venue(value: Any) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return ""
    text = re.sub(r"[^a-z0-9]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _choose_canonical_paper_id(group: list[tuple[int, str, dict[str, Any]]]) -> str:
    ranked = sorted(group, key=_canonical_sort_key)
    return ranked[0][1]


def _canonical_sort_key(item: tuple[int, str, dict[str, Any]]) -> tuple[int, int, int, str]:
    index, paper_id, row = item
    year = normalize_study_year(row.get("year"))
    normalized_id = str(paper_id or "").strip().lower()
    title = normalize_study_title(row.get("title") or "")
    title_tokens = [token for token in _WORD_RE.findall(title) if len(token) > 2][:3]

    year_match = 0 if year and year in normalized_id else 1
    title_match = 0 if any(token in normalized_id for token in title_tokens) else 1
    return (year_match, title_match, index, normalized_id)
