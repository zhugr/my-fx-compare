# MY FX Compare

- Work in this repository with one agent unless the owner requests delegation. Preserve existing changes and verify the baseline before applying handover files.
- Keep the existing layout, mobile behavior, English, 中文 and Bahasa Melayu, and light/dark modes. Auto Quotes is the default local comparison. Preserve Manual Quotes and the independent reference chart. Put developer controls in API Management.
- Keep issuer disclosures, reference rates, local observations, and Sandbox data identifiable. Require dated, permitted source evidence for provider data. Sandbox data must stay out of real comparisons and public artifacts.
- Store credentials server-side. Use the local request gateway for Sandbox activity and report only safe diagnostics. Ask the owner before activating a Production API, buying a service, pushing, or deploying.
- Run `python -m unittest discover -s tests -v`, `node tests/v02-smoke.cjs`, and verify a fresh `scripts/build_pages.py` artifact. Report actual counts and skip reasons.
- Follow the current [roadmap](docs/roadmap.md). Keep the Pages artifact limited to its explicit allowlist.
