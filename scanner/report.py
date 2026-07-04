"""Render the board-ready HTML report."""
from __future__ import annotations
import datetime, os, re
from jinja2 import Environment, FileSystemLoader, select_autoescape

def render(rubric: dict, result: dict, merchant: str, url: str, notes: list,
           out_dir: str = "output", template_dir: str = "templates") -> str:
    env = Environment(loader=FileSystemLoader(template_dir),
                      autoescape=select_autoescape(["html"]))
    tpl = env.get_template("report.html.j2")
    today = datetime.date.today()
    html = tpl.render(rubric=rubric, r=result, merchant=merchant, url=url,
                      notes=notes, date=today.strftime("%d %B %Y"))
    os.makedirs(out_dir, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", merchant.lower()).strip("-") or "report"
    path = os.path.join(out_dir, f"{slug}-{today.isoformat()}.html")
    with open(path, "w") as f:
        f.write(html)
    return path
