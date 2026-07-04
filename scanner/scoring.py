"""Combine auto + manual results against the rubric. Rubric is the single source of truth."""
from __future__ import annotations
import yaml

def load_rubric(path: str = "config/rubric.yaml") -> dict:
    with open(path) as f:
        return yaml.safe_load(f)

def score(rubric: dict, auto: dict, manual: dict) -> dict:
    dims_out, total, total_possible = [], 0.0, 0.0
    for dim in rubric["dimensions"]:
        checks_out, dim_score = [], 0.0
        dim_possible = sum(ch["points"] for ch in dim["checks"])
        for ch in dim["checks"]:
            cid = ch["id"]
            result = manual.get(cid) if cid in manual else auto.get(cid)
            passed = result.get("passed") if result else None
            evidence = result.get("evidence", "") if result else "Not assessed."
            if passed is True:
                pts, status = ch["points"], "pass"
            elif passed is False:
                pts, status = 0.0, "fail"
            else:
                pts, status = 0.0, "not_assessed"
            dim_score += pts
            checks_out.append({"id": cid, "label": ch["label"], "points": ch["points"],
                               "earned": pts, "status": status, "evidence": evidence,
                               "recommendation": ch.get("recommendation", ""),
                               "manual": bool(ch.get("manual"))})
        weighted = (dim_score / dim_possible) * dim["weight"] if dim_possible else 0.0
        total += weighted
        total_possible += dim["weight"]
        dims_out.append({"id": dim["id"], "name": dim["name"], "weight": dim["weight"],
                         "score": round(weighted, 1), "raw": dim_score, "raw_possible": dim_possible,
                         "pct": round(100 * dim_score / dim_possible) if dim_possible else 0,
                         "checks": checks_out})
    total = round(total, 1)
    grade = next(b for b in sorted(rubric["grade_bands"], key=lambda b: -b["min"]) if total >= b["min"])
    fixes = sorted((c for d in dims_out for c in d["checks"] if c["status"] == "fail"),
                   key=lambda c: -c["points"])[:5]
    not_assessed = [c for d in dims_out for c in d["checks"] if c["status"] == "not_assessed"]
    return {"total": total, "total_possible": total_possible, "grade": grade["grade"],
            "grade_meaning": grade["meaning"], "dimensions": dims_out,
            "top_fixes": fixes, "not_assessed": not_assessed}
