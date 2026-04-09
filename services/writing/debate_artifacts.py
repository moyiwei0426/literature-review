from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


class DebateArtifacts:
    def __init__(self, workflow_dir: Path) -> None:
        self.workflow_dir = workflow_dir
        self.debates_dir = workflow_dir / "debates"
        self.cache_dir = workflow_dir / "cache"
        self.debates_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def write_json(self, name: str, payload: Any) -> Path:
        path = self.workflow_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def write_debate_round(self, filename: str, payload: Any) -> Path:
        path = self.debates_dir / filename
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def prompt_cache_key(self, stage: str, payload: Any) -> str:
        raw = json.dumps({"stage": stage, "payload": payload}, ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def read_cache(self, cache_key: str) -> Any | None:
        path = self.cache_dir / f"{cache_key}.json"
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def write_cache(self, cache_key: str, payload: Any) -> Path:
        path = self.cache_dir / f"{cache_key}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path
