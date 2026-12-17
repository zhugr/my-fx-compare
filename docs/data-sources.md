# Public Beta data sources

The public site offers reference rates and manually entered provider quotes. Automatic provider quotes are unavailable. Frankfurter supplies the reference rates for the converter and chart, subject to the [Frankfurter terms and underlying data sources](https://frankfurter.dev/license/). Use the effective date shown beside the rate. Provider links are available from the Manual Quotes table.

## Initial data source review — 2026-12-07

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

## V0.2 findings (2026-12-07)

The six provider connections are **not yet live** and this iteration adds no fictional provider rate. Official publicly available documentation shows:

- Wise Platform rates: https://docs.wise.com/api-reference/rate/rateget . Bearer authentication is required for non-affiliate access, and a reference rate alone is not an actual Wise Malaysia card conversion. Wise's unauthenticated **transfer** quote endpoint is described at https://docs.wise.com/guides/product/send-money/quotes and is not a Wise Card quote. License, CORS, Malaysia product scope and live deployment rights must be established.
- Mastercard Enhanced Currency Conversion Calculator: https://www.postman.com/mastercard/mastercard-developers/documentation/fr8p7gx/mastercard-enhanced-currency-conversion-calculator-api . Documented subscription-based access with OAuth 1.0 credentials; not appropriate for a credential-free public browser app.
- Visa Foreign Exchange API: https://developer.visa.com/docs/foreign_exchange and https://developer.visa.com/capabilities/foreign_exchange/docs-authentication . Mutual TLS, credentials and production onboarding are required. This is not an unrestricted public JSON endpoint.
- YouTrip Malaysia, TNG Visa and GXBank: no verified authorized live customer-card quote feeds, issuer-specific historical fee schedules, or redistribution grants have been established.

### V0.2 functional additions

- Selected *rate date* and *observed provider rate date* are now separate inputs. A manual rate enters ranking **only if its observed date exactly matches the selected date**. This avoids silently comparing two observations from different days.
- A reference rate returned for the nearest business day displays an explicit warning when its effective date differs from the requested date.
- Each provider now links to an official organization/card-information starting point, labeled as **not connected**. These links are not evidence of an API integration or that the linked page has an exact rate for the selected date.
- Original saved quotes without an observed date remain stored but are not ranked until the user provides the observation date.
- Browser-local data is not a verified quotation log or payment record.

Potential next release requires verified access credentials and redistribution rights; secrets should be held in a server-side service, never stored in a public GitHub Pages repository. A safe fallback is a manual quote with source/date, never a guessed network exchange rate.
