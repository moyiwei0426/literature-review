from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any
from uuid import uuid4

from services.llm.adapter import LLMAdapter
from .gap_normalizers import normalize_gap_list


_DEF_PROMPT_PATH = Path(__file__).resolve().parents[2] / "prompts" / "gap" / "critic_system.txt"
_WORD_RE = re.compile(r"[a-z][a-z0-9_+-]{1,}")
_CONTEXT_TERMS = {
    "signalized",
    "unsignalized",
    "intersection",
    "midblock",
    "crosswalk",
    "urban",
    "suburban",
    "vr",
    "virtual",
    "simulator",
    "field",
    "street",
    "roadside",
    "lab",
    "campus",
    "roundabout",
}
_SAMPLE_TERMS = {
    "older",
    "elderly",
    "younger",
    "young",
    "adult",
    "adults",
    "child",
    "children",
    "adolescent",
    "student",
    "students",
    "participant",
    "participants",
    "pedestrian",
    "pedestrians",
    "female",
    "male",
}


def generate_candidate_gaps(matrix: list[dict[str, Any]], coverage: dict[str, Any], contradiction: dict[str, Any]) -> list[dict[str, Any]]:
    """Generate conservative, evidence-grounded candidate gaps."""
    return _generate_candidate_gaps_rule_based(matrix, coverage, contradiction)


def _generate_candidate_gaps_llm(llm: LLMAdapter, matrix: list[dict[str, Any]], coverage: dict[str, Any], contradiction: dict[str, Any]) -> list[dict[str, Any]]:
    system_prompt = _DEF_PROMPT_PATH.read_text(encoding="utf-8") + "\nReturn JSON with key candidate_gaps as a list of structured gaps."
    user_prompt = (
        "Generate evidence-grounded candidate literature-review gaps from the following signals. "
        "Prefer concrete heterogeneity gaps over generic observations.\n\n"
        f"Coverage:\n{json.dumps(coverage, ensure_ascii=False)}\n\n"
        f"Matrix:\n{json.dumps(matrix, ensure_ascii=False)}\n\n"
        f"Contradiction:\n{json.dumps(contradiction, ensure_ascii=False)}"
    )
    response = llm.generate_json(system_prompt, user_prompt)
    payload = response.content
    items = payload.get("candidate_gaps") if isinstance(payload, dict) else []
    normalized = normalize_gap_list(items, default_status="candidate")
    return normalized or _generate_candidate_gaps_rule_based(matrix, coverage, contradiction)


def _generate_candidate_gaps_rule_based(matrix: list[dict[str, Any]], coverage: dict[str, Any], contradiction: dict[str, Any]) -> list[dict[str, Any]]:
    gaps: list[dict[str, Any]] = []
    gaps.extend(_language_gap(coverage))
    gaps.extend(_context_heterogeneity_gap(matrix))
    gaps.extend(_metric_heterogeneity_gap(matrix))
    gaps.extend(_sample_heterogeneity_gap(matrix))
    gaps.extend(_methodological_heterogeneity_gap(matrix, contradiction))
    return gaps


def _language_gap(coverage: dict[str, Any]) -> list[dict[str, Any]]:
    language_distribution = coverage.get("language_distribution", {})
    chinese_context_count = coverage.get("chinese_coverage_count", 0)
    paper_count = coverage.get("paper_count", 0)
    if paper_count < 5 or chinese_context_count > 0:
        return []
    return [
        {
            "gap_id": str(uuid4()),
            "gap_statement": "Chinese-language and Chinese-context evidence remains weakly represented in the current review corpus.",
            "gap_type": "language",
            "supporting_evidence": [
                f"paper_count={paper_count}",
                f"language_distribution={language_distribution}",
                f"chinese_coverage_count={chinese_context_count}",
            ],
            "counter_evidence": [],
            "confidence": None,
            "novelty_value": None,
            "review_worthiness": None,
            "status": "candidate",
        }
    ]


def _context_heterogeneity_gap(matrix: list[dict[str, Any]]) -> list[dict[str, Any]]:
    context_counter = _context_signal_counter(matrix)
    dataset_counter = _value_counter(matrix, "datasets")
    if len(context_counter) < 2 and len(dataset_counter) < 2:
        return []
    top_contexts = [label for label, _ in context_counter.most_common(4)] or [label for label, _ in dataset_counter.most_common(4)]
    return [
        {
            "gap_id": str(uuid4()),
            "gap_statement": "Comparable findings remain difficult to interpret across study contexts such as signalized and unsignalized sites, intersections and midblock crossings, and field versus simulated settings.",
            "gap_type": "context_heterogeneity",
            "supporting_evidence": [
                f"context_clusters={len(context_counter)}",
                f"context_examples={top_contexts[:4]}",
                f"dataset_clusters={len(dataset_counter)}",
            ],
            "counter_evidence": [],
            "confidence": None,
            "novelty_value": None,
            "review_worthiness": None,
            "status": "candidate",
        }
    ]


def _metric_heterogeneity_gap(matrix: list[dict[str, Any]]) -> list[dict[str, Any]]:
    metric_counter = _value_counter(matrix, "metrics")
    total_rows = len(matrix)
    metric_rows = sum(1 for row in matrix if _split_values(row.get("metrics")))
    if total_rows == 0:
        return []
    if metric_rows == 0:
        statement = "Outcome measures are reported too inconsistently for rigorous cross-study comparison."
    elif len(metric_counter) < 2 and metric_rows >= max(2, total_rows // 2):
        return []
    else:
        statement = "Studies report non-equivalent outcome measures such as gaze indicators, waiting time, compliance, and willingness-to-cross metrics, which limits direct comparison."
    return [
        {
            "gap_id": str(uuid4()),
            "gap_statement": statement,
            "gap_type": "metric_heterogeneity",
            "supporting_evidence": [
                f"matrix_rows={total_rows}",
                f"metric_rows={metric_rows}",
                f"metric_clusters={len(metric_counter)}",
                f"metric_examples={[label for label, _ in metric_counter.most_common(4)]}",
            ],
            "counter_evidence": [],
            "confidence": None,
            "novelty_value": None,
            "review_worthiness": None,
            "status": "candidate",
        }
    ]


def _sample_heterogeneity_gap(matrix: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sample_counter = _sample_signal_counter(matrix)
    if len(sample_counter) < 2:
        return []
    return [
        {
            "gap_id": str(uuid4()),
            "gap_statement": "Participant groups are mixed across the literature, including older adults, younger adults, students, and general pedestrian samples, which weakens the transferability of pooled conclusions.",
            "gap_type": "sample_heterogeneity",
            "supporting_evidence": [
                f"sample_clusters={len(sample_counter)}",
                f"sample_examples={[label for label, _ in sample_counter.most_common(5)]}",
            ],
            "counter_evidence": [],
            "confidence": None,
            "novelty_value": None,
            "review_worthiness": None,
            "status": "candidate",
        }
    ]


def _methodological_heterogeneity_gap(matrix: list[dict[str, Any]], contradiction: dict[str, Any]) -> list[dict[str, Any]]:
    method_counter = _value_counter(matrix, "method_family")
    contradiction_count = contradiction.get("contradiction_count", 0) if isinstance(contradiction, dict) else 0
    if len(method_counter) < 2 and contradiction_count == 0:
        return []
    return [
        {
            "gap_id": str(uuid4()),
            "gap_statement": "The literature combines observational, experimental, simulation, eye-tracking, and modeling approaches whose evidence boundaries are not directly equivalent.",
            "gap_type": "methodological_heterogeneity",
            "supporting_evidence": [
                f"method_clusters={len(method_counter)}",
                f"method_examples={[label for label, _ in method_counter.most_common(5)]}",
                f"contradiction_count={contradiction_count}",
            ],
            "counter_evidence": [],
            "confidence": None,
            "novelty_value": None,
            "review_worthiness": None,
            "status": "candidate",
        }
    ]


def _value_counter(matrix: list[dict[str, Any]], field: str) -> Counter[str]:
    counter: Counter[str] = Counter()
    for row in matrix:
        counter.update(_split_values(row.get(field)))
    return counter


def _context_signal_counter(matrix: list[dict[str, Any]]) -> Counter[str]:
    counter: Counter[str] = Counter()
    for row in matrix:
        dataset_tokens = _tokenize(" ".join(_split_values(row.get("datasets"))))
        narrative_tokens = _tokenize(
            " ".join(
                [
                    str(row.get("title") or ""),
                    str(row.get("research_problem") or ""),
                    str(row.get("claim_text") or ""),
                    str(row.get("limitations") or ""),
                    str(row.get("notes") or ""),
                ]
            )
        )
        tokens = dataset_tokens | narrative_tokens
        for term in _CONTEXT_TERMS:
            if term in tokens:
                counter[term.replace("_", " ")] += 1
    return counter


def _sample_signal_counter(matrix: list[dict[str, Any]]) -> Counter[str]:
    counter: Counter[str] = Counter()
    for row in matrix:
        tokens = _tokenize(
            " ".join(
                [
                    str(row.get("title") or ""),
                    str(row.get("research_problem") or ""),
                    str(row.get("claim_text") or ""),
                    str(row.get("limitations") or ""),
                    str(row.get("notes") or ""),
                    str(row.get("datasets") or ""),
                ]
            )
        )
        for term in _SAMPLE_TERMS:
            if term in tokens:
                counter[term.replace("_", " ")] += 1
    return counter


def _split_values(value: Any) -> list[str]:
    if value is None:
        return []
    raw = value if isinstance(value, list) else str(value).split(";")
    values: list[str] = []
    for item in raw:
        cleaned = str(item).strip()
        if cleaned and cleaned.lower() not in {"none", "n/a"}:
            values.append(cleaned)
    return values


def _tokenize(value: Any) -> set[str]:
    text = str(value or "").lower().replace("e_hmi", "ehmi")
    return set(_WORD_RE.findall(text))
