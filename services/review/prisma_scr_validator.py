from __future__ import annotations

from typing import Any


PRISMA_SCR_ITEMS: list[dict[str, Any]] = [
    {"item_no": 1, "label": "Title", "optional": False, "expectation": "Identify the report as a scoping review."},
    {"item_no": 2, "label": "Structured Summary", "optional": False, "expectation": "Provide a structured abstract with background, objectives, methods, results, and conclusions."},
    {"item_no": 3, "label": "Rationale", "optional": False, "expectation": "Explain why the review question is suitable for a scoping review."},
    {"item_no": 4, "label": "Objectives", "optional": False, "expectation": "State explicit review objectives and key conceptual elements such as population, concept, and context."},
    {"item_no": 5, "label": "Protocol And Registration", "optional": False, "expectation": "Report whether a protocol exists and where it can be accessed."},
    {"item_no": 6, "label": "Eligibility Criteria", "optional": False, "expectation": "Specify inclusion and exclusion criteria used to select evidence sources."},
    {"item_no": 7, "label": "Information Sources", "optional": False, "expectation": "List all information sources and the date of the most recent search."},
    {"item_no": 8, "label": "Search", "optional": False, "expectation": "Present at least one reproducible search strategy."},
    {"item_no": 9, "label": "Selection Of Sources Of Evidence", "optional": False, "expectation": "Describe how sources of evidence were selected for the review."},
    {"item_no": 10, "label": "Data Charting Process", "optional": False, "expectation": "Describe how data were charted and whether calibration or duplicate charting was used."},
    {"item_no": 11, "label": "Data Items", "optional": False, "expectation": "List and define all variables for which data were sought and charted."},
    {"item_no": 12, "label": "Critical Appraisal Of Individual Sources", "optional": True, "expectation": "If critical appraisal was conducted, explain the rationale and methods."},
    {"item_no": 13, "label": "Synthesis Of Results Methods", "optional": False, "expectation": "Describe how charted data were handled, summarized, and synthesized."},
    {"item_no": 14, "label": "Selection Of Sources Results", "optional": False, "expectation": "Report the numbers of sources screened, assessed, included, and excluded, ideally with a flow diagram."},
    {"item_no": 15, "label": "Characteristics Of Sources Of Evidence", "optional": False, "expectation": "Present the characteristics of each included source of evidence."},
    {"item_no": 16, "label": "Critical Appraisal Within Sources", "optional": True, "expectation": "If critical appraisal was conducted, present the appraisal data."},
    {"item_no": 17, "label": "Results Of Individual Sources", "optional": False, "expectation": "Present the relevant charted data from each included source."},
    {"item_no": 18, "label": "Synthesis Of Results Findings", "optional": False, "expectation": "Summarize and present the charting results in relation to the review objectives."},
    {"item_no": 19, "label": "Summary Of Evidence", "optional": False, "expectation": "Summarize the main results and relate them back to the review objectives."},
    {"item_no": 20, "label": "Limitations", "optional": False, "expectation": "Discuss the limitations of the scoping review process and evidence base."},
    {"item_no": 21, "label": "Conclusions", "optional": False, "expectation": "Provide a general interpretation of the results and implications."},
    {"item_no": 22, "label": "Funding", "optional": False, "expectation": "Describe sources of funding for the included evidence and for the scoping review."},
]


def validate_prisma_scr(
    *,
    title: str,
    abstract: dict[str, Any] | str | None = None,
    outline: list[dict[str, Any]] | None = None,
    final_sections: list[dict[str, Any]] | None = None,
    appendix: dict[str, Any] | None = None,
    matrix: list[dict[str, Any]] | None = None,
    verified_gaps: list[dict[str, Any]] | None = None,
    synthesis_map: dict[str, Any] | None = None,
    organization: dict[str, Any] | None = None,
    protocol: dict[str, Any] | None = None,
    search_metadata: dict[str, Any] | None = None,
    screening_metadata: dict[str, Any] | None = None,
    funding: dict[str, Any] | None = None,
    critical_appraisal: dict[str, Any] | None = None,
) -> dict[str, Any]:
    outline = outline or []
    final_sections = final_sections or []
    appendix = appendix or {}
    matrix = matrix or []
    verified_gaps = verified_gaps or []
    synthesis_map = synthesis_map or {}
    organization = organization or {}
    protocol = protocol or {}
    search_metadata = search_metadata or {}
    screening_metadata = screening_metadata or {}
    funding = funding or {}
    critical_appraisal = critical_appraisal or {}

    abstract_text = _text_payload(abstract)
    section_map = _section_map(final_sections)
    outline_titles = [str(item.get("title") or "").strip() for item in outline if isinstance(item, dict)]
    evidence_table = appendix.get("evidence_table", []) if isinstance(appendix.get("evidence_table"), list) else []
    gap_index = appendix.get("gap_index", []) if isinstance(appendix.get("gap_index"), list) else []
    introduction_text = _section_text(section_map, "introduction", "background", "review scope")
    methods_text = _section_text(section_map, "review method", "analytical framework", "method")
    discussion_text = _section_text(section_map, "discussion", "research gaps", "limitations")
    conclusion_text = _section_text(section_map, "conclusion", "future research")

    checklist = [
        _item_result(
            1,
            *_title_status(title),
        ),
        _item_result(
            2,
            *_structured_summary_status(abstract_text),
        ),
        _item_result(
            3,
            *_rationale_status(introduction_text, abstract_text),
        ),
        _item_result(
            4,
            *_objectives_status(introduction_text, abstract_text, protocol),
        ),
        _item_result(
            5,
            *_protocol_status(protocol),
        ),
        _item_result(
            6,
            *_eligibility_status(protocol, search_metadata),
        ),
        _item_result(
            7,
            *_information_sources_status(search_metadata),
        ),
        _item_result(
            8,
            *_search_status(search_metadata),
        ),
        _item_result(
            9,
            *_selection_process_status(screening_metadata),
        ),
        _item_result(
            10,
            *_charting_process_status(protocol, appendix, evidence_table),
        ),
        _item_result(
            11,
            *_data_items_status(protocol, appendix, evidence_table),
        ),
        _item_result(
            12,
            *_critical_appraisal_methods_status(critical_appraisal),
        ),
        _item_result(
            13,
            *_synthesis_methods_status(methods_text, synthesis_map, organization),
        ),
        _item_result(
            14,
            *_selection_results_status(screening_metadata, evidence_table),
        ),
        _item_result(
            15,
            *_source_characteristics_status(evidence_table),
        ),
        _item_result(
            16,
            *_critical_appraisal_results_status(critical_appraisal),
        ),
        _item_result(
            17,
            *_individual_results_status(evidence_table),
        ),
        _item_result(
            18,
            *_synthesis_results_status(final_sections, synthesis_map, verified_gaps),
        ),
        _item_result(
            19,
            *_summary_of_evidence_status(conclusion_text, discussion_text, abstract_text),
        ),
        _item_result(
            20,
            *_limitations_status(conclusion_text, discussion_text),
        ),
        _item_result(
            21,
            *_conclusions_status(conclusion_text),
        ),
        _item_result(
            22,
            *_funding_status(funding, abstract_text, discussion_text, conclusion_text),
        ),
    ]

    core_items = [item for item in checklist if not item["optional"]]
    optional_items = [item for item in checklist if item["optional"]]
    core_missing = [item for item in core_items if item["status"] == "missing"]
    core_warn = [item for item in core_items if item["status"] == "warn"]
    core_pass = [item for item in core_items if item["status"] == "pass"]
    optional_pass = [item for item in optional_items if item["status"] == "pass"]
    optional_missing = [item for item in optional_items if item["status"] == "not_reported"]

    if not core_missing and not core_warn:
        overall_status = "aligned"
    elif len(core_missing) <= 4:
        overall_status = "partial"
    else:
        overall_status = "needs_work"

    headline_findings = [
        f"Core items passed: {len(core_pass)}/20",
        f"Core items needing work: {len(core_warn) + len(core_missing)}",
        f"Optional items reported: {len(optional_pass)}/2",
    ]
    if outline_titles:
        headline_findings.append(f"Current manuscript sections: {', '.join(outline_titles[:5])}")
    if evidence_table:
        headline_findings.append(f"Included source characteristics captured for {len(evidence_table)} studies.")
    if gap_index:
        headline_findings.append(f"Current appendix records {len(gap_index)} gap theme entries.")

    return {
        "standard": "PRISMA-ScR",
        "version": "2018",
        "overall_status": overall_status,
        "core_items": {
            "total": 20,
            "pass": len(core_pass),
            "warn": len(core_warn),
            "missing": len(core_missing),
        },
        "optional_items": {
            "total": 2,
            "pass": len(optional_pass),
            "not_reported": len(optional_missing),
        },
        "headline_findings": headline_findings,
        "missing_core_items": [
            {"item_no": item["item_no"], "label": item["label"], "recommendation": item["recommendation"]}
            for item in core_missing
        ],
        "warning_core_items": [
            {"item_no": item["item_no"], "label": item["label"], "recommendation": item["recommendation"]}
            for item in core_warn
        ],
        "checklist": checklist,
    }


def _title_status(title: str) -> tuple[str, list[str], str]:
    text = str(title or "").strip()
    if any(token in text.lower() for token in ("scoping review", "范围综述")):
        return "pass", [text], "Keep the scoping-review designation consistent in manuscript metadata and exported filenames."
    if text:
        return "missing", [text], "Revise the title so it explicitly identifies the manuscript as a scoping review."
    return "missing", [], "Provide a title that identifies the manuscript as a scoping review."


def _structured_summary_status(abstract_text: str) -> tuple[str, list[str], str]:
    if not abstract_text:
        return "missing", [], "Add a structured abstract covering background, objectives, methods, results, and conclusions."
    signals = {
        "background": _contains_any(abstract_text, "fragmented", "need", "expanded", "remains", "background"),
        "objective": _contains_any(abstract_text, "this review", "aim", "objective", "synthesizes", "maps", "clarify"),
        "methods": _contains_any(abstract_text, "included studies", "search", "sources", "grouped", "compared", "chart"),
        "results": _contains_any(abstract_text, "across the reviewed studies", "findings", "patterns", "themes", "results"),
        "conclusion": _contains_any(abstract_text, "future", "implication", "conclusion", "need for", "therefore"),
    }
    evidence = [name for name, present in signals.items() if present]
    if sum(signals.values()) >= 4:
        return "pass", evidence, "Maintain a clearly structured abstract and add explicit search details when available."
    return "warn", evidence, "Expand the abstract so it clearly states background, objective, methods, main findings, and conclusions."


def _rationale_status(introduction_text: str, abstract_text: str) -> tuple[str, list[str], str]:
    corpus = " ".join(part for part in (introduction_text, abstract_text) if part).lower()
    evidence = _matched_terms(corpus, "fragmented", "scope", "need", "review", "map", "heterogeneity", "compare")
    if len(evidence) >= 3:
        return "pass", evidence, "Keep the rationale tied to why scoping review methodology is appropriate."
    if evidence:
        return "warn", evidence, "Strengthen the introduction so it explicitly justifies why the question requires a scoping review."
    return "missing", [], "Add a rationale explaining why a scoping review is the appropriate review type for this topic."


def _objectives_status(introduction_text: str, abstract_text: str, protocol: dict[str, Any]) -> tuple[str, list[str], str]:
    pcc = protocol.get("pcc") if isinstance(protocol, dict) else None
    evidence: list[str] = []
    if isinstance(pcc, dict) and any(pcc.get(key) for key in ("population", "concept", "context")):
        evidence.append("protocol.pcc")
    corpus = " ".join(part for part in (introduction_text, abstract_text) if part).lower()
    evidence.extend(_matched_terms(corpus, "objective", "aim", "this review", "population", "concept", "context"))
    if "protocol.pcc" in evidence or len(set(evidence)) >= 3:
        return "pass", sorted(set(evidence)), "Keep the review objectives explicit and align them with PCC-style framing."
    if evidence:
        return "warn", sorted(set(evidence)), "State explicit scoping-review objectives and define the population, concept, and context."
    return "missing", [], "Add explicit review objectives and define the key elements of the review question."


def _protocol_status(protocol: dict[str, Any]) -> tuple[str, list[str], str]:
    evidence: list[str] = []
    if isinstance(protocol, dict) and "registered" in protocol:
        evidence.append(f"registered:{bool(protocol.get('registered'))}")
    evidence.extend(
        [
            key
            for key in (
                "registry",
                "protocol_url",
                "access_url",
                "identifier",
                "protocol_location",
                "protocol_status",
                "statement",
                "registration_statement",
            )
            if protocol.get(key)
        ]
    )
    if "registered:True" in evidence and any(
        item in evidence for item in ("registry", "protocol_url", "access_url", "identifier")
    ):
        return "pass", evidence, "Continue reporting the protocol location and registration details."
    if "registered:False" in evidence and any(
        item in evidence for item in ("protocol_status", "protocol_location", "statement", "registration_statement")
    ):
        return "pass", evidence, "Keep stating clearly that no external registration was completed and point readers to the local working protocol artifact."
    if evidence:
        return "warn", evidence, "Clarify whether a protocol exists, whether it was registered, and where readers can access it."
    return "missing", [], "Add protocol and registration metadata, or state clearly that no protocol was registered."


def _eligibility_status(protocol: dict[str, Any], search_metadata: dict[str, Any]) -> tuple[str, list[str], str]:
    evidence = [key for key in ("eligibility_criteria", "inclusion_criteria", "exclusion_criteria", "date_limits", "language_limits") if protocol.get(key) or search_metadata.get(key)]
    if "eligibility_criteria" in evidence or ("inclusion_criteria" in evidence and "exclusion_criteria" in evidence):
        return "pass", evidence, "Preserve explicit inclusion and exclusion criteria in the methods section and artifacts."
    if len(evidence) >= 2:
        return "pass", evidence, "Preserve explicit inclusion and exclusion criteria in the methods section and artifacts."
    if evidence:
        return "warn", evidence, "Expand the review methods so eligibility criteria cover source types, time range, language, and context boundaries."
    return "missing", [], "Add eligibility criteria that explain which evidence sources were included and excluded."


def _information_sources_status(search_metadata: dict[str, Any]) -> tuple[str, list[str], str]:
    sources = search_metadata.get("information_sources") or search_metadata.get("sources") or []
    last_search_date = search_metadata.get("last_search_date") or search_metadata.get("search_date")
    evidence: list[str] = []
    if sources:
        evidence.append(f"sources:{len(sources)}")
    if last_search_date:
        evidence.append(f"last_search_date:{last_search_date}")
    if sources and last_search_date:
        return "pass", evidence, "Keep listing all information sources and the date of the most recent search."
    if sources:
        return "warn", evidence, "Add the date of the most recent search for each information source."
    return "missing", [], "Record all databases, websites, and supplemental sources used in the scoping review."


def _search_status(search_metadata: dict[str, Any]) -> tuple[str, list[str], str]:
    evidence = [key for key in ("search_strategy", "search_string", "queries", "full_search_string") if search_metadata.get(key)]
    if evidence:
        return "pass", evidence, "Keep at least one full reproducible search strategy in the manuscript or appendix."
    return "missing", [], "Add a reproducible search strategy, including at least one complete search string."


def _selection_process_status(screening_metadata: dict[str, Any]) -> tuple[str, list[str], str]:
    evidence = [key for key in ("selection_process", "screening_steps", "screened_records", "full_text_reviewed", "excluded_with_reasons") if screening_metadata.get(key)]
    if len(evidence) >= 2:
        return "pass", evidence, "Keep the screening process and exclusion logic fully documented."
    if evidence:
        return "warn", evidence, "Expand screening metadata so the selection process can be reproduced."
    return "missing", [], "Add a screening and selection log that records how sources were screened and excluded."


def _charting_process_status(protocol: dict[str, Any], appendix: dict[str, Any], evidence_table: list[dict[str, Any]]) -> tuple[str, list[str], str]:
    evidence = [key for key in ("charting_process", "charting_form", "charting_reviewers", "pilot_charting") if protocol.get(key)]
    if evidence:
        return "pass", evidence, "Keep documenting how charting was performed and calibrated."
    if evidence_table or appendix.get("summary"):
        return "warn", ["appendix.evidence_table"], "The project already charts study characteristics, but it still needs an explicit description of the charting process."
    return "missing", [], "Add a data-charting process section describing how evidence was extracted and checked."


def _data_items_status(protocol: dict[str, Any], appendix: dict[str, Any], evidence_table: list[dict[str, Any]]) -> tuple[str, list[str], str]:
    evidence = [key for key in ("data_items", "charting_schema", "variables") if protocol.get(key)]
    if evidence:
        return "pass", evidence, "Keep the charting schema explicit so readers know which variables were collected."
    if evidence_table:
        row_keys = sorted({key for row in evidence_table for key in row.keys()})
        return "warn", row_keys[:8], "Convert the current appendix fields into an explicit charting schema with definitions for each item."
    if appendix.get("summary"):
        return "warn", ["appendix.summary"], "The appendix hints at charted variables, but the manuscript still needs a formal data-items definition."
    return "missing", [], "Add a charting schema that defines the variables collected from each source of evidence."


def _critical_appraisal_methods_status(critical_appraisal: dict[str, Any]) -> tuple[str, list[str], str]:
    evidence = [key for key in ("performed", "rationale", "tool", "method", "protocol") if critical_appraisal.get(key)]
    if evidence and critical_appraisal.get("performed"):
        return "pass", evidence, "Keep the appraisal rationale and method explicit if appraisal remains part of the scoping review."
    return "not_reported", [], "Optional item: add this only if the scoping review includes critical appraisal of sources."


def _synthesis_methods_status(methods_text: str, synthesis_map: dict[str, Any], organization: dict[str, Any]) -> tuple[str, list[str], str]:
    evidence: list[str] = []
    if methods_text:
        evidence.extend(_matched_terms(methods_text.lower(), "grouped", "organized", "compared", "synth", "mapped", "framework"))
    if synthesis_map:
        evidence.append("synthesis_map")
    if organization.get("recommended_structure"):
        evidence.append(f"organization:{organization.get('recommended_structure')}")
    if len(set(evidence)) >= 2:
        return "pass", sorted(set(evidence)), "Keep the synthesis logic explicit so readers understand how themes and comparisons were produced."
    if evidence:
        return "warn", sorted(set(evidence)), "Explain more explicitly how charted data were grouped, compared, and synthesized."
    return "missing", [], "Add a synthesis-methods description explaining how the charted evidence was summarized."


def _selection_results_status(screening_metadata: dict[str, Any], evidence_table: list[dict[str, Any]]) -> tuple[str, list[str], str]:
    evidence = [key for key in ("records_identified", "records_screened", "full_text_reviewed", "sources_included", "excluded_with_reasons", "prisma_flow") if screening_metadata.get(key)]
    if len(evidence) >= 3:
        return "pass", evidence, "Keep the screening totals and flow information available for the final scoping review report."
    if evidence_table:
        return "warn", [f"included_sources:{len(evidence_table)}"], "The project knows how many studies were included, but it still needs PRISMA-style screening counts and exclusion reasons."
    return "missing", [], "Add screening totals and exclusion reasons, ideally with a PRISMA flow diagram."


def _source_characteristics_status(evidence_table: list[dict[str, Any]]) -> tuple[str, list[str], str]:
    if not evidence_table:
        return "missing", [], "Add a table describing the characteristics of all included studies."
    coverage = {
        "title": any(row.get("title") for row in evidence_table),
        "year": any(row.get("year") for row in evidence_table),
        "authors": any(row.get("authors") for row in evidence_table),
        "methods": any(row.get("methods") for row in evidence_table),
        "topics": any(row.get("topics") for row in evidence_table),
    }
    evidence = [key for key, present in coverage.items() if present]
    if sum(coverage.values()) >= 4:
        return "pass", evidence, "Keep the study-characteristics appendix and align it with the future charting schema."
    return "warn", evidence, "Expand the included-studies table so it consistently reports study characteristics across all sources."


def _critical_appraisal_results_status(critical_appraisal: dict[str, Any]) -> tuple[str, list[str], str]:
    evidence = [key for key in ("results", "scores", "summary", "appraisals") if critical_appraisal.get(key)]
    if evidence and critical_appraisal.get("performed"):
        return "pass", evidence, "Keep the appraisal results tied to how they were used in interpretation."
    return "not_reported", [], "Optional item: report appraisal results only if the review actually performs critical appraisal."


def _individual_results_status(evidence_table: list[dict[str, Any]]) -> tuple[str, list[str], str]:
    if not evidence_table:
        return "missing", [], "Add charted findings for each included source."
    has_findings = any(row.get("key_findings") for row in evidence_table)
    has_outcomes = any(row.get("outcomes") for row in evidence_table)
    has_gap_themes = any(row.get("gap_themes") for row in evidence_table)
    evidence = [label for label, present in (("key_findings", has_findings), ("outcomes", has_outcomes), ("gap_themes", has_gap_themes)) if present]
    if has_findings and has_outcomes:
        return "pass", evidence, "Keep charted findings for each included study so readers can trace the synthesis back to individual sources."
    return "warn", evidence, "Expand the appendix so each source has clearly charted findings relevant to the review question."


def _synthesis_results_status(final_sections: list[dict[str, Any]], synthesis_map: dict[str, Any], verified_gaps: list[dict[str, Any]]) -> tuple[str, list[str], str]:
    evidence: list[str] = []
    if len(final_sections) >= 4:
        evidence.append(f"sections:{len(final_sections)}")
    if synthesis_map.get("top_themes"):
        evidence.append("synthesis_map.top_themes")
    if verified_gaps:
        evidence.append(f"verified_gaps:{len(verified_gaps)}")
    if len(evidence) >= 2:
        return "pass", evidence, "Keep presenting synthesized themes and make sure they are tied back to the review objectives."
    if evidence:
        return "warn", evidence, "Strengthen the results section so it synthesizes charted evidence more explicitly."
    return "missing", [], "Add a synthesis-of-results section that summarizes the mapped evidence in relation to the review objectives."


def _summary_of_evidence_status(conclusion_text: str, discussion_text: str, abstract_text: str) -> tuple[str, list[str], str]:
    corpus = " ".join(part for part in (conclusion_text, discussion_text, abstract_text) if part).lower()
    evidence = _matched_terms(corpus, "review", "evidence", "studies", "synth", "themes", "findings")
    if len(evidence) >= 3:
        return "pass", evidence, "Keep the discussion focused on the overall evidence map and its implications."
    if evidence:
        return "warn", evidence, "Strengthen the discussion so it clearly summarizes the mapped evidence and links it to the objectives."
    return "missing", [], "Add a summary-of-evidence discussion that interprets the main mapped findings."


def _limitations_status(conclusion_text: str, discussion_text: str) -> tuple[str, list[str], str]:
    corpus = " ".join(part for part in (conclusion_text, discussion_text) if part).lower()
    evidence = _matched_terms(corpus, "limitation", "however", "constraint", "boundary", "heterogeneity")
    if "limitation" in evidence or "constraint" in evidence:
        return "pass", evidence, "Keep a dedicated limitations discussion that addresses both evidence and review-process constraints."
    if evidence:
        return "warn", evidence, "Make the review limitations explicit instead of implying them indirectly."
    return "missing", [], "Add a limitations section that discusses boundaries of the scoping review process and evidence base."


def _conclusions_status(conclusion_text: str) -> tuple[str, list[str], str]:
    if not conclusion_text:
        return "missing", [], "Add a conclusion section with an interpretation of the mapped evidence and its implications."
    evidence = _matched_terms(conclusion_text.lower(), "future", "review", "studies", "contributes", "conclusion", "implication")
    if len(evidence) >= 2:
        return "pass", evidence, "Keep the conclusion tied to what the scoping review contributes and what it cannot yet claim."
    return "warn", evidence, "Strengthen the conclusion so it clearly states the contribution, boundaries, and implications of the review."


def _funding_status(funding: dict[str, Any], *texts: str) -> tuple[str, list[str], str]:
    evidence = [key for key in ("review_funding", "included_sources_funding", "statement", "source") if funding.get(key)]
    corpus = " ".join(texts).lower()
    if _contains_any(corpus, "funding", "funded", "supported by", "grant"):
        evidence.append("manuscript_text")
    if evidence:
        return "pass", sorted(set(evidence)), "Keep funding disclosures explicit for both the scoping review and the included evidence, when available."
    return "missing", [], "Add a funding statement for the scoping review and, when feasible, summarize funding information reported by included studies."


def _item_result(item_no: int, status: str, evidence: list[str], recommendation: str) -> dict[str, Any]:
    meta = next(item for item in PRISMA_SCR_ITEMS if item["item_no"] == item_no)
    return {
        "item_no": item_no,
        "label": meta["label"],
        "optional": meta["optional"],
        "status": status,
        "expectation": meta["expectation"],
        "evidence": evidence,
        "recommendation": recommendation,
    }


def _text_payload(payload: dict[str, Any] | str | None) -> str:
    if isinstance(payload, str):
        return " ".join(payload.split()).strip()
    if isinstance(payload, dict):
        return " ".join(str(payload.get(key) or "") for key in ("text", "summary", "abstract")).strip()
    return ""


def _section_map(final_sections: list[dict[str, Any]]) -> dict[str, str]:
    section_map: dict[str, str] = {}
    for section in final_sections:
        if not isinstance(section, dict):
            continue
        title = str(section.get("title") or section.get("section_title") or "").strip()
        text = str(section.get("text") or "").strip()
        if title:
            section_map[title.lower()] = text
    return section_map


def _section_text(section_map: dict[str, str], *keywords: str) -> str:
    for title, text in section_map.items():
        if any(keyword in title for keyword in keywords):
            return text
    return ""


def _contains_any(text: str, *keywords: str) -> bool:
    lowered = str(text or "").lower()
    return any(keyword in lowered for keyword in keywords)


def _matched_terms(text: str, *keywords: str) -> list[str]:
    lowered = str(text or "").lower()
    return [keyword for keyword in keywords if keyword in lowered]
