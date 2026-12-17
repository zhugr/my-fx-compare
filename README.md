# MY FX Compare

MY FX Compare is a Malaysia-focused FX comparison workspace. The public site offers Frankfurter reference rates, an interactive reference history chart and manual comparisons. The loopback Dashboard adds Auto Quotes, issuer fee disclosures, local provider history and API Management.

## Local Dashboard

Use the existing Python environment with the dependencies in `requirements.txt`.

```powershell
python -m local_dashboard.server
```

Open [MY FX Compare](http://127.0.0.1:5050/) or [API Management](http://127.0.0.1:5050/api-management). Auto Quotes opens by default. The Dashboard shares a rolling Sandbox request budget across connected providers. API Management exposes configuration status, provider switches and explicit validation controls. Sandbox credentials are used only server-side. See [the V0.6-C/D setup notes](V0.6-CD-SETUP.md) for the original Sandbox and budget controls.

- **Manual Quotes** holds browser-local, dated user entries for the existing comparison.
- **Provider history** saves manually observed provider app quotes or settled amounts to local SQLite. Select the matching converter date, currency pair, amount, mode and method. Add a separate fee only if it is excluded from the observed amount and denominated in the result currency.
- **Independent reference and chart** use Frankfurter. The effective reference date can differ from the date selected, especially on weekends and holidays.

The three issuer policy rows show dated fee disclosures and source links. Sandbox previews stay in the local Dashboard. See the [development roadmap](docs/roadmap.md) for product coverage, data rights and current blockers.

## Checks and public artifact

Install the local and backend test dependencies before running the full suite.

```powershell
python -m pip install -r requirements.txt -r production_backend/requirements.txt httpx==0.28.1
python -m unittest discover -s tests -v
node tests/v02-smoke.cjs
$outputPath = Join-Path $env:TEMP ('my-fx-pages-' + [guid]::NewGuid())
python scripts/build_pages.py --output $outputPath
python scripts/build_pages.py --output $outputPath --verify-only
```

The [public website](https://zhugr.github.io/my-fx-compare/) uses the [GitHub Actions Pages workflow](.github/workflows/pages.yml) and its six-file allowlist. Serve that artifact for a local preview of the public site. Keep local database files, credentials, Dashboard code and provider responses outside public web roots. Consult [AGENTS.md](AGENTS.md) for the repository workflow.

The Beta candidate keeps the reference and manual tools available while automatic provider quotes await authorization. The separate Cloud Run backend defaults to inactive. See the [Beta readiness report](docs/v1.0-beta-preparation.md) and [deployment and rollback procedure](docs/cloud-run-beta.md).
