"""Wakeel Scanner CLI.
Usage:
  python -m scanner.cli https://store.example --merchant "Store Name" [--manual file.yaml] [--no-playwright]
"""
from __future__ import annotations
import argparse, json
from .crawler import crawl
from .dimensions.auto_checks import run_auto_checks
from .manual import load_manual
from .scoring import load_rubric, score
from .report import render

def main() -> None:
    p = argparse.ArgumentParser(description="GCC Agent-Readiness scanner")
    p.add_argument("url")
    p.add_argument("--merchant", default=None)
    p.add_argument("--manual", default=None, help="Path to manual assessment YAML")
    p.add_argument("--rubric", default="config/rubric.yaml")
    p.add_argument("--no-playwright", action="store_true")
    p.add_argument("--json", action="store_true", help="Also dump raw result JSON")
    a = p.parse_args()

    merchant = a.merchant or a.url.split("//")[-1].split("/")[0]
    print(f"[wakeel] scanning {a.url} ...")
    c = crawl(a.url, use_playwright=not a.no_playwright)
    if c.home.status == 0 and c.home.error:
        raise SystemExit(
            f"[wakeel] could not reach {a.url} — {c.home.error}\n"
            "[wakeel] no page was fetched, so scoring would be meaningless. "
            "Check connectivity / egress policy and retry.")
    auto = run_auto_checks(c)
    manual = load_manual(a.manual)
    rubric = load_rubric(a.rubric)
    result = score(rubric, auto, manual)

    print(f"[wakeel] {merchant}: {result['total']}/100 — {result['grade']}")
    for d in result["dimensions"]:
        print(f"  {d['name']:<38} {d['score']:>5}/{d['weight']}  ({d['pct']}%)")
    if result["not_assessed"]:
        print(f"[wakeel] {len(result['not_assessed'])} checks not assessed — "
              f"fill the manual YAML to complete the audit.")
    path = render(rubric, result, merchant, a.url, c.notes)
    print(f"[wakeel] report -> {path}")
    if a.json:
        jpath = path.replace(".html", ".json")
        with open(jpath, "w") as f:
            json.dump(result, f, indent=2)
        print(f"[wakeel] json   -> {jpath}")

if __name__ == "__main__":
    main()
