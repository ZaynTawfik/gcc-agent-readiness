"""Load manual assessment YAML. Answers: true / false / null (not assessed)."""
from __future__ import annotations
import yaml

def load_manual(path: str | None) -> dict:
    if not path:
        return {}
    try:
        with open(path) as f:
            data = yaml.safe_load(f) or {}
        out = {}
        for check_id, item in (data.get("answers") or {}).items():
            if isinstance(item, dict):
                out[check_id] = {"passed": item.get("passed"),
                                 "evidence": item.get("evidence", "Manual assessment.")}
            else:
                out[check_id] = {"passed": item, "evidence": "Manual assessment."}
        return out
    except FileNotFoundError:
        raise SystemExit(f"Manual assessment file not found: {path}")
