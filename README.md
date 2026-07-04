# Wakeel Scanner v0 — GCC Agent-Readiness Standard v0.1
Scores any public storefront on how ready it is to be bought from by an AI shopping agent.
Authored framework: **Thoufeek Hussain — GCC Agent-Readiness Standard v0.1**

## Setup
    pip install -r requirements.txt
    playwright install chromium   # optional but recommended for JS-heavy storefronts

## Run a scan
    python -m scanner.cli https://www.examplestore.ae --merchant "Example Store"

## Add manual assessment (checkout walkthrough, payments, post-purchase)
1. Copy manual_assessments/example.yaml -> manual_assessments/examplestore.yaml
2. Do the manual walkthrough, fill in answers.
3. Re-run with:
    python -m scanner.cli https://www.examplestore.ae --merchant "Example Store" --manual manual_assessments/examplestore.yaml

Report lands in ./output/<merchant>-<date>.html — print to PDF from the browser for the client deliverable.

## What's automated vs manual
- D1 Catalog machine-readability: automated
- D2 Agent access posture: automated
- D3 Checkout traversability: partial (CAPTCHA/app-wall signals automated; traversal manual)
- D4 Agent verification readiness: automated
- D5 Payment surface: partial (wallet/PSP markers automated; OTP dependency manual)
- D6 Post-purchase machine-readability: manual

## Tuning
All weights, checks and recommendation copy live in config/rubric.yaml — tune without touching code.
