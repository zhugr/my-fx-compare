# Data source status — 2026-12-07

| Source | v0.1 status | Important condition |
|---|---|---|
| Frankfurter | API request from browser | Independent central-bank reference feed, NOT any of the six card rates |
| Bank Negara Malaysia | Not integrated | Validate API access, licensing and effective dates |
| Wise Malaysia | Manual quotes only | Mid-market FX data is not equivalent to actual card conversion fees |
| Mastercard | Manual quotes only | Official rate access and usage rights need validation |
| Visa | Manual quotes only | Official access and issuer markup must be verified |
| YouTrip Malaysia | Manual quotes only | Verify if customer app quotes are available via an authorized API |
| TNG Visa Card | Manual quotes only | Need verified provider fee rules and settlement model |
| GXBank Debit Card | Manual quotes only | Need effective-dated fees and issuer policy verification |

## Data correctness rules

- **Never** synthesize a card quote using an independent reference rate and label it official.
- Do not substitute the request date for the source's actual observation date.
- `1 FROM = N TO` is the common rate direction. Spending cost is in `FROM` currency; exchanging proceeds in `TO` currency.
- Historical provider quotes require permitted, retained snapshots or authorized historical API support.
- Local manual entries must remain clearly identified and never silently promoted to official data.
- Before adding a provider adapter, validate API rights/CORS, rates, transaction fees, currency direction, provider-specific timing, weekends, holidays, cashbacks, effective-date policies, and sample calculations.

## Next phase

Validate authorized data sources for each provider. Where provider authentication requires a secret, put it in a server-side proxy or scheduled GitHub Actions workflow, never in static public JavaScript. Verify redistribution restrictions before collecting or publishing daily snapshots.
