from __future__ import annotations

import json
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DECISION_CONFIG = PROJECT_ROOT / "config" / "review_decisions.default.json"
CONFIRMED_STATUSES = {"confirmed", "project_default", "adopted_default"}


def build_review_decisions(
    *,
    title: str,
    pdf_dir: str | Path,
    pdf_paths: list[str | Path],
    matrix: list[dict[str, Any]] | None = None,
    organization: dict[str, Any] | None = None,
) -> dict[str, Any]:
    matrix = matrix or []
    organization = organization or {}
    pdf_dir_path = Path(pdf_dir)
    source_count = len(pdf_paths)
    primary_axis = str(organization.get("primary_axis") or organization.get("recommended_structure") or "theme").replace("_", " ").strip()
    comparison_axes = [
        str(axis).replace("_", " ").strip()
        for axis in organization.get("comparison_axes", []) or []
        if str(axis).strip()
    ]
    tasks = _split_field(matrix, "tasks")
    contexts = _split_field(matrix, "datasets")
    methods = _split_field(matrix, "method_family")
    concept = ", ".join(tasks[:3]) if tasks else "pedestrian interaction and crossing behavior"
    context = ", ".join(contexts[:3]) if contexts else f"the local PDF corpus in {pdf_dir_path.name}"
    method_hint = ", ".join(methods[:3]) if methods else "mixed empirical and model-assisted evidence"
    template_context = {
        "title": title,
        "pdf_dir_name": pdf_dir_path.name,
        "pdf_dir": str(pdf_dir_path),
        "source_count": source_count,
        "concept": concept,
        "context": context,
        "method_hint": method_hint,
        "primary_axis": primary_axis or "theme",
        "comparison_axes": ", ".join(comparison_axes or ["method", "context", "metric", "sample"]),
    }

    config = _load_default_decision_config()
    ordered_ids = list(config.get("decision_order", []))
    config_items = dict(config.get("items", {}))
    items = [_build_item(decision_id, config_items.get(decision_id, {}), template_context) for decision_id in ordered_ids]

    confirmed_count = len([item for item in items if str(item.get("status") or "") in CONFIRMED_STATUSES])
    pending_items = [item for item in items if str(item.get("status") or "") not in CONFIRMED_STATUSES]
    pending_count = len(pending_items)

    return {
        "profile_id": str(config.get("profile_id") or "review_decisions_default"),
        "profile_label": str(config.get("profile_label") or "Review Decision Default"),
        "profile_status": str(config.get("profile_status") or "adopted_default"),
        "decision_count": len(items),
        "confirmed_count": confirmed_count,
        "pending_count": pending_count,
        "source_count": source_count,
        "primary_axis": primary_axis or "theme",
        "comparison_axes": comparison_axes,
        "current_defaults": {
            "concept": concept,
            "context": context,
            "methods_hint": method_hint,
            "source_mode": "manual_local_pdf_collection",
        },
        "next_confirmation_targets": [item["decision_id"] for item in pending_items[:3]],
        "items": items,
    }


def _load_default_decision_config() -> dict[str, Any]:
    if DEFAULT_DECISION_CONFIG.exists():
        try:
            return json.loads(DEFAULT_DECISION_CONFIG.read_text(encoding="utf-8-sig"))
        except Exception:
            pass
    return {"decision_order": [], "items": {}}


def _build_item(decision_id: str, payload: dict[str, Any], template_context: dict[str, Any]) -> dict[str, Any]:
    item = {
        "decision_id": decision_id,
        "label": str(payload.get("label") or decision_id.replace("_", " ").title()),
        "status": str(payload.get("status") or "project_default"),
        "current_default": _render_template(payload.get("current_default", ""), template_context),
        "why_it_matters": _render_template(payload.get("why_it_matters", ""), template_context),
        "recommended_default": _render_template(payload.get("recommended_default", ""), template_context),
        "decision_note": _render_template(payload.get("decision_note", ""), template_context),
        "project_value": _render_template(payload.get("project_value", ""), template_context),
        "confirmation_prompt": _render_template(payload.get("confirmation_prompt", ""), template_context),
    }
    extras = {}
    for key, value in payload.items():
        if key in item or key == "label":
            continue
        extras[key] = _render_value(value, template_context)
    item.update(extras)
    return item


def _render_value(value: Any, template_context: dict[str, Any]) -> Any:
    if isinstance(value, str):
        return _render_template(value, template_context)
    if isinstance(value, list):
        return [_render_value(item, template_context) for item in value]
    if isinstance(value, dict):
        return {str(key): _render_value(item, template_context) for key, item in value.items()}
    return value


def _render_template(value: str, template_context: dict[str, Any]) -> str:
    text = str(value or "")
    for key, replacement in template_context.items():
        text = text.replace(f"{{{key}}}", str(replacement))
    return text


def _split_field(rows: list[dict[str, Any]], field: str) -> list[str]:
    values: list[str] = []
    for row in rows:
        for part in str(row.get(field, "")).split(";"):
            cleaned = part.strip().replace("_", " ")
            if cleaned and cleaned.lower() not in {"none", "n/a"}:
                values.append(cleaned)
    return _dedupe(values)


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for item in items:
        key = item.lower().strip()
        if key and key not in seen:
            seen.add(key)
            output.append(item.strip())
    return output
