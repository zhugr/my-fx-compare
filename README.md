# MY FX Compare

MY FX Compare is a Malaysia-focused FX comparison workspace. The public site offers Frankfurter reference rates, an interactive reference history chart and manual comparisons. The loopback Dashboard adds Auto Quotes, issuer fee disclosures, local provider history and API Management.

## V1.0 Static Beta

**STATIC BETA RELEASED · Production API LOCKED.** The [public site](https://zhugr.github.io/my-fx-compare/) was released on 17 December 2026 as [`v1.0.0-beta.1`](https://github.com/zhugr/my-fx-compare/tree/v1.0.0-beta.1) from commit `d10d96bb34cb5282688c37a698f9d747631b9cbc`.

| Surface | Release scope |
| --- | --- |
| Public GitHub Pages | Currency and card-spending reference calculations, historical reference chart, dated Manual Quotes, English, 中文, Bahasa Melayu, light and dark modes, and mobile layout. All six providers display automatic quotes as unavailable. |
| Local Dashboard | Auto Quotes, issuer fee disclosures, Sandbox validation and SQLite provider history stay on loopback. Sandbox previews are excluded from public artifacts and real historical comparisons. |
| Production backend | The separate Uvicorn service defaults to disabled and has no live provider adapter. Cloud Run has not been deployed. |

The [main CI run](https://github.com/zhugr/my-fx-compare/actions/runs/49951357348) passed all 149 Python tests on Linux and built and smoke-tested the Docker image with external networking disabled. Windows passed 148 of 149 tests, with the accepted symlink permission skip (WinError 1314). The local Firestore Emulator verified shared quota, an over-budget rejection and authorization revocation across two clients. The [manual Pages run](https://github.com/zhugr/my-fx-compare/actions/runs/49951727836) deployed the six-file artifact, which was verified against the release commit.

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

Provider activation requires written permission for the exact product and intended data use, owner approval and validation against comparable quotes. The [Wise authorization inquiry](docs/wise-authorization-inquiry.md) remains an unsent draft. See the [roadmap](docs/roadmap.md) for V1.1 release gates and the [deployment and rollback procedure](docs/cloud-run-beta.md) for the optional backend.
