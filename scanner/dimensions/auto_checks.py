"""All automated checks. Each returns: {check_id: {"passed": bool|None, "evidence": str}}
passed=None means 'not assessable automatically' -> falls to manual or Not Assessed."""
from __future__ import annotations
import json, re
from ..crawler import CrawlResult, AI_AGENTS, CAPTCHA_MARKERS, WALLET_MARKERS

def _jsonld_blocks(html: str):
    out = []
    for m in re.finditer(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>',
                         html or "", re.S | re.I):
        raw = m.group(1).strip()
        try:
            data = json.loads(raw)
            out.extend(data if isinstance(data, list) else [data])
        except Exception:
            continue
    return out

def _find_product_node(blocks):
    def walk(node):
        if isinstance(node, dict):
            t = node.get("@type", "")
            types = t if isinstance(t, list) else [t]
            if any(str(x).lower() in ("product", "productmodel") for x in types):
                return node
            for v in node.values():
                r = walk(v)
                if r: return r
        elif isinstance(node, list):
            for v in node:
                r = walk(v)
                if r: return r
        return None
    for b in blocks:
        r = walk(b)
        if r: return r
    return None

def run_auto_checks(c: CrawlResult) -> dict:
    r: dict = {}
    page = c.product.text or c.home.text or ""
    page_low = page.lower()
    all_low = (c.home.text + " " + c.product.text).lower()

    # --- D1 catalog ---
    node = _find_product_node(_jsonld_blocks(page))
    if node:
        offers = node.get("offers") or {}
        if isinstance(offers, list): offers = offers[0] if offers else {}
        has_price = bool(offers.get("price") or offers.get("priceSpecification"))
        has_avail = bool(offers.get("availability"))
        r["jsonld_product"] = {
            "passed": has_price,
            "evidence": f"schema.org Product found on {c.product.url or c.home.url}; "
                        f"price={'yes' if has_price else 'NO'}, availability={'yes' if has_avail else 'no'}."}
    else:
        r["jsonld_product"] = {"passed": False,
            "evidence": f"No schema.org Product JSON-LD detected on {c.product.url or 'homepage'}."}

    og = bool(re.search(r'property=["\']og:price|itemprop=["\']price|product:price', page, re.I))
    r["og_or_microdata"] = {"passed": og,
        "evidence": "OpenGraph/microdata price markup present." if og else "No OG/microdata product price markup found."}

    sm_ok = c.sitemap.status == 200 and "<urlset" in (c.sitemap.text or "").lower() or "<sitemapindex" in (c.sitemap.text or "").lower()
    sm_products = sm_ok and any(h in c.sitemap.text.lower() for h in ["/product", "/p/", "-p-"])
    r["sitemap_products"] = {"passed": bool(sm_ok and (sm_products or len(c.sitemap.text) > 2000)),
        "evidence": f"Sitemap at {c.sitemap.url}: HTTP {c.sitemap.status}."
                    + (" Product URLs present." if sm_products else "")}

    feed = c.products_json.status == 200 and c.products_json.text.strip().startswith(("{", "["))
    r["product_feed"] = {"passed": bool(feed),
        "evidence": ("/products.json returns structured feed." if feed
                     else f"/products.json -> HTTP {c.products_json.status}; no public structured feed detected.")}

    # --- D2 access ---
    robots = c.robots.text or ""
    named = [a for a in AI_AGENTS if re.search(rf"(?i)user-agent:\s*{a}", robots)]
    blanket_block = bool(re.search(r"(?is)user-agent:\s*\*\s*[^#]*?disallow:\s*/\s*$", robots, re.M))
    r["robots_agent_policy"] = {
        "passed": bool(named) and not blanket_block,
        "evidence": (f"robots.txt names AI agents: {', '.join(named)}." if named
                     else "robots.txt has no explicit AI-agent policy.")
                    + (" Blanket Disallow:/ present." if blanket_block else "")}

    llms = c.llms.status == 200 and len(c.llms.text or "") > 40 and "<html" not in (c.llms.text or "").lower()[:200]
    r["llms_txt"] = {"passed": bool(llms),
        "evidence": "llms.txt published." if llms else f"/llms.txt -> HTTP {c.llms.status}; not present."}

    blocked = [n for n, f in c.agent_probes.items() if f.challenged or f.status in (401, 403, 429, 503)]
    allowed = [n for n, f in c.agent_probes.items() if f.status == 200 and not f.challenged]
    r["agents_not_challenged"] = {
        "passed": len(blocked) == 0 and len(allowed) > 0,
        "evidence": f"Agent UA probes — allowed: {', '.join(allowed) or 'none'}; "
                    f"blocked/challenged: {', '.join(blocked) or 'none'}."}

    # --- D3 checkout (automated signals only) ---
    cap = [m for m in CAPTCHA_MARKERS if m in all_low]
    r["no_captcha_wall"] = {"passed": not cap,
        "evidence": (f"CAPTCHA vendor scripts detected: {', '.join(sorted(set(cap)))}." if cap
                     else "No CAPTCHA vendor scripts detected on scanned pages (verify at checkout).")}

    app_wall = bool(re.search(r"(?i)(download|get)\s+(our|the)\s+app|smartbanner|app-?only", all_low)) and \
               not re.search(r"(?i)add\s+to\s+(cart|bag|basket)", all_low)
    r["no_forced_app"] = {"passed": not app_wall,
        "evidence": "Strong app-interstitial signals; web purchase path unclear." if app_wall
                    else "Web purchase path appears available."}

    # --- D4 verification ---
    sig = c.wellknown_sigdir.status == 200 or any(
        h in (c.home.headers or {}) for h in ("signature-agent", "accept-signature", "signature-input"))
    r["bot_auth_signals"] = {"passed": bool(sig),
        "evidence": "Web Bot Auth signals present." if sig
                    else "No Web Bot Auth / HTTP Message Signature support detected (expected: this is the frontier)."}
    acp = c.wellknown_acp.status == 200
    r["acp_tap_hints"] = {"passed": acp,
        "evidence": "Agentic-commerce well-known endpoint present." if acp
                    else "No ACP/TAP discovery endpoints found."}

    # --- D5 payment (automated signal) ---
    wallets = sorted({w for w in WALLET_MARKERS if w in all_low})
    r["tokenized_wallets"] = {"passed": bool(wallets),
        "evidence": (f"Wallet markers detected: {', '.join(wallets)}." if wallets
                     else "No Apple Pay / Google Pay / PaymentRequest markers detected on scanned pages.")}
    return r
