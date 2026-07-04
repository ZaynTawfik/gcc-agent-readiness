"""Fetch layer: multi-user-agent probes, robots/llms/sitemap, product page discovery.
Gracefully degrades: Playwright optional, every fetch wrapped."""
from __future__ import annotations
import os, re
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

try:
    import httpx as _http
    _HTTPX = True
except ImportError:  # fallback: requests with an httpx-like adapter
    import requests as _requests
    _HTTPX = False

    class _Resp:
        def __init__(self, r):
            self.status_code, self.headers, self.text = r.status_code, r.headers, r.text

    class _ReqClient:
        def __init__(self, headers=None, follow_redirects=True, timeout=20):
            self.s = _requests.Session()
            self.s.headers.update(headers or {})
            self.timeout, self.redirects = timeout, follow_redirects
        def get(self, url):
            return _Resp(self.s.get(url, timeout=self.timeout, allow_redirects=self.redirects))
        def __enter__(self): return self
        def __exit__(self, *a): self.s.close()

CHROME_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
             "(KHTML, like Gecko) Chrome/125.0 Safari/537.36")
AI_AGENTS = {
    "GPTBot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; GPTBot/1.0; +https://openai.com/gptbot",
    "ClaudeBot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; ClaudeBot/1.0; +claudebot@anthropic.com",
    "PerplexityBot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; PerplexityBot/1.0; +https://perplexity.ai/perplexitybot",
}
CHALLENGE_MARKERS = ["just a moment", "cf-chl", "challenge-platform", "attention required",
                     "perimeterx", "px-captcha", "akamai", "access denied", "ddos protection",
                     "checking your browser", "__cf_chl", "turnstile"]
CAPTCHA_MARKERS = ["recaptcha", "hcaptcha", "h-captcha", "cf-turnstile", "geetest", "arkoselabs", "funcaptcha"]
PRODUCT_URL_HINTS = ["/product", "/p/", "/products/", "/item", "/buy", "-p-", "/dp/"]
WALLET_MARKERS = ["apple-pay", "applepay", "apple pay", "googlepay", "google pay", "gpay",
                  "payment-request", "paymentrequest"]

@dataclass
class Fetch:
    url: str = ""
    status: int = 0
    text: str = ""
    headers: dict = field(default_factory=dict)
    error: str = ""
    challenged: bool = False

@dataclass
class CrawlResult:
    base: str = ""
    home: Fetch = field(default_factory=Fetch)
    product: Fetch = field(default_factory=Fetch)
    robots: Fetch = field(default_factory=Fetch)
    llms: Fetch = field(default_factory=Fetch)
    sitemap: Fetch = field(default_factory=Fetch)
    products_json: Fetch = field(default_factory=Fetch)
    wellknown_sigdir: Fetch = field(default_factory=Fetch)
    wellknown_acp: Fetch = field(default_factory=Fetch)
    agent_probes: dict = field(default_factory=dict)   # name -> Fetch (homepage under AI UA)
    notes: list = field(default_factory=list)

def _client(ua: str):
    headers = {"User-Agent": ua, "Accept-Language": "en"}
    if _HTTPX:
        return _http.Client(headers=headers, follow_redirects=True, timeout=20)
    return _ReqClient(headers=headers, follow_redirects=True, timeout=20)

def _fetch(client: httpx.Client, url: str) -> Fetch:
    f = Fetch(url=url)
    try:
        r = client.get(url)
        f.status = r.status_code
        f.headers = {k.lower(): v for k, v in r.headers.items()}
        ctype = f.headers.get("content-type", "")
        if "text" in ctype or "json" in ctype or "xml" in ctype or ctype == "":
            f.text = r.text[:800_000]
        low = f.text.lower()
        f.challenged = (f.status in (403, 429, 503)) or any(m in low for m in CHALLENGE_MARKERS)
    except Exception as e:
        f.error = f"{type(e).__name__}: {e}"
    return f

def _is_not_product(u: str) -> bool:
    """URLs that match a product hint by coincidence but are never product detail pages."""
    ul = u.lower().split("?")[0]
    return ul.endswith((".xml", ".css", ".js", ".jpg", ".jpeg", ".png", ".webp", ".svg")) \
        or "/sitemap" in ul

def find_product_url(base: str, home_html: str, sitemap_xml: str) -> str:
    host = urlparse(base).netloc.replace("www.", "")
    same_host = lambda u: urlparse(u).netloc.replace("www.", "") == host

    # A <urlset> product sitemap lists real page URLs directly; its <loc>s are product
    # pages even when they carry no hint substring (e.g. Ounass's /shop-...html).
    if sitemap_xml and "<urlset" in sitemap_xml.lower():
        for m in re.finditer(r"<loc>\s*([^<\s]+)\s*</loc>", sitemap_xml, re.I):
            u = m.group(1).strip()
            if same_host(u) and not _is_not_product(u) and urlparse(u).path.strip("/"):
                return u.split("?")[0]

    for source in (sitemap_xml or "", home_html or ""):
        for m in re.finditer(r'https?://[^\s"\'<>]+', source):
            u = m.group(0)
            if not same_host(u) or _is_not_product(u):
                continue
            if any(h in u.lower() for h in PRODUCT_URL_HINTS):
                return u.split("?")[0]
    for m in re.finditer(r'href=["\']([^"\']+)["\']', home_html or ""):
        u = m.group(1)
        if u.startswith(("http", "/")) and any(h in u.lower() for h in PRODUCT_URL_HINTS):
            full = urljoin(base + "/", u).split("?")[0]
            if not _is_not_product(full):
                return full
    return ""

def _playwright_launch_opts() -> tuple[dict, list]:
    """Build launch kwargs/args that survive locked-down cloud egress.

    - executable_path: honour a pinned browser (PLAYWRIGHT_CHROMIUM_EXECUTABLE, or the
      image's pre-installed Chromium) so a Playwright/browser version skew doesn't force
      a re-download that the network policy blocks.
    - proxy: Chromium ignores HTTPS_PROXY; a CONNECT-only egress proxy must be passed
      explicitly or every navigation dies with ERR_CONNECTION_RESET.
    - --ssl-version-max=tls1.2: some egress proxies reset Chromium's TLS 1.3 passthrough
      handshake; cap TLS at 1.2 only when we're actually going through a proxy.
    """
    kwargs: dict = {"headless": True}
    exe = os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
    if not exe:
        default_exe = "/opt/pw-browsers/chromium"
        if os.path.exists(default_exe):
            exe = default_exe
    if exe and os.path.exists(exe):
        kwargs["executable_path"] = exe
    args = ["--no-sandbox", "--disable-gpu"]
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    if proxy:
        kwargs["proxy"] = {"server": proxy}
        args.append("--ssl-version-max=tls1.2")
    return kwargs, args

def _try_playwright(url: str) -> str:
    """Optional JS render for SPA storefronts; returns HTML or ''. Never raises."""
    try:
        from playwright.sync_api import sync_playwright
        kwargs, args = _playwright_launch_opts()
        with sync_playwright() as p:
            b = p.chromium.launch(args=args, **kwargs)
            page = b.new_page(user_agent=CHROME_UA)
            page.goto(url, wait_until="domcontentloaded", timeout=45_000)
            try:  # settle client-side hydration without blocking forever on ad/analytics traffic
                page.wait_for_load_state("networkidle", timeout=8_000)
            except Exception:
                pass
            html = page.content()
            b.close()
            return html
    except Exception:
        return ""

def _expand_sitemap_index(client, sitemap: Fetch) -> str:
    """If the sitemap is a <sitemapindex>, follow a nested product sitemap and return its
    XML so real product URLs can be discovered. Falls back to the original text."""
    text = sitemap.text or ""
    if "<sitemapindex" not in text.lower():
        return text
    locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", text, re.I)
    nested = sorted(locs, key=lambda u: 0 if "product" in u.lower() else 1)
    for u in nested[:3]:
        f = _fetch(client, u)
        if f.status == 200 and "<urlset" in (f.text or "").lower():
            return f.text
    return text

def crawl(base_url: str, use_playwright: bool = True) -> CrawlResult:
    base = base_url.rstrip("/")
    res = CrawlResult(base=base)
    with _client(CHROME_UA) as c:
        res.home = _fetch(c, base + "/")
        res.robots = _fetch(c, base + "/robots.txt")
        res.llms = _fetch(c, base + "/llms.txt")
        sm_url = base + "/sitemap.xml"
        m = re.search(r"(?im)^sitemap:\s*(\S+)", res.robots.text or "")
        if m:
            sm_url = m.group(1).strip()
        res.sitemap = _fetch(c, sm_url)
        res.products_json = _fetch(c, base + "/products.json")
        res.wellknown_sigdir = _fetch(c, base + "/.well-known/http-message-signatures-directory")
        res.wellknown_acp = _fetch(c, base + "/.well-known/agentic-commerce")
        if use_playwright and (res.home.challenged or len(res.home.text) < 5000):
            html = _try_playwright(base + "/")
            if html:
                res.home.text = html
                res.home.challenged = any(mk in html.lower() for mk in CHALLENGE_MARKERS)
                res.notes.append("Homepage rendered via headless browser (JS storefront).")
        sitemap_for_discovery = _expand_sitemap_index(c, res.sitemap)
        purl = find_product_url(base, res.home.text, sitemap_for_discovery)
        if purl:
            res.product = _fetch(c, purl)
            if use_playwright and (res.product.challenged or len(res.product.text) < 5000):
                html = _try_playwright(purl)
                if html:
                    res.product.text = html
                    res.notes.append("Product page rendered via headless browser.")
        else:
            res.notes.append("No product URL auto-discovered; product-level checks limited to homepage evidence.")
    for name, ua in AI_AGENTS.items():
        with _client(ua) as c:
            res.agent_probes[name] = _fetch(c, base + "/")
    return res
