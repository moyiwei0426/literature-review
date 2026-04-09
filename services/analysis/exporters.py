from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


def export_json(path: str | Path, payload: Any) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return output


def export_csv(path: str | Path, rows: list[dict]) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys()) if rows else []
    with output.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return output


def export_markdown_table(path: str | Path, rows: list[dict]) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        output.write_text("", encoding="utf-8")
        return output
    headers = list(rows[0].keys())
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(row.get(h, "")) for h in headers) + " |")
    output.write_text("\n".join(lines), encoding="utf-8")
    return output


def export_docx(source_path: str | Path, output_path: str | Path) -> Path:
    source = Path(source_path)
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        from docx import Document  # type: ignore

        document = Document()
        text = source.read_text(encoding="utf-8") if source.exists() else ""
        for block in text.split("\n\n"):
            block = block.strip()
            if block:
                document.add_paragraph(block)
        document.save(output)
        return output
    except Exception:
        text = source.read_text(encoding="utf-8") if source.exists() else ""
        output.write_text(text, encoding="utf-8")
        return output
