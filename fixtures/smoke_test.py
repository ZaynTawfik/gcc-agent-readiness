"""Offline end-to-end test: mock a realistic mid-tier GCC storefront crawl,
run checks -> scoring -> report. No network needed."""
import sys; sys.path.insert(0, ".")
from scanner.crawler import CrawlResult, Fetch
from scanner.dimensions.auto_checks import run_auto_checks
from scanner.manual import load_manual
from scanner.scoring import load_rubric, score
from scanner.report import render

product_html = """
<html><head>
<script type="application/ld+json">
{"@context":"https://schema.org","@type":"Product","name":"Linen Shirt",
 "sku":"LN-401","offers":{"@type":"Offer","price":"189.00","priceCurrency":"AED",
 "availability":"https://schema.org/InStock"}}
</script>
<meta property="og:title" content="Linen Shirt">
</head><body>
<button>Add to cart</button>
<script src="https://www.google.com/recaptcha/api.js"></script>
<div class="apple-pay-button"></div>
</body></html>
"""

c = CrawlResult(base="https://demo-storefront.ae")
c.home = Fetch(url="https://demo-storefront.ae/", status=200, text="<html><a href='/product/linen-shirt'>x</a>Add to cart</html>")
c.product = Fetch(url="https://demo-storefront.ae/product/linen-shirt", status=200, text=product_html)
c.robots = Fetch(url=".../robots.txt", status=200, text="User-agent: *\nDisallow: /cart\nSitemap: https://demo-storefront.ae/sitemap.xml")
c.llms = Fetch(url=".../llms.txt", status=404, text="")
c.sitemap = Fetch(url=".../sitemap.xml", status=200, text="<urlset>" + "<url><loc>https://demo-storefront.ae/product/x</loc></url>"*80 + "</urlset>")
c.products_json = Fetch(status=404)
c.wellknown_sigdir = Fetch(status=404)
c.wellknown_acp = Fetch(status=404)
c.agent_probes = {
    "GPTBot": Fetch(status=200, text="ok"),
    "ClaudeBot": Fetch(status=403, text="Access denied", challenged=True),
    "PerplexityBot": Fetch(status=200, text="ok"),
}
c.notes = ["Fixture scan — demonstration data, not a real merchant."]

auto = run_auto_checks(c)
manual = load_manual("manual_assessments/demo.yaml")
rubric = load_rubric("config/rubric.yaml")
result = score(rubric, auto, manual)
print(f"TOTAL {result['total']}/100 — {result['grade']}")
for d in result["dimensions"]:
    print(f"  {d['name']:<40} {d['score']:>5}/{d['weight']} ({d['pct']}%)")
path = render(rubric, result, "Demo Storefront (Fixture)", "https://demo-storefront.ae", c.notes)
print("report:", path)
