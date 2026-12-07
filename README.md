# MY FX Compare

A responsive Malaysia-focused currency exchange reference and **manual provider quote** comparison website, deployable as a static GitHub Pages site without a build step.

## Implemented in v0.1

- Date picker, Today/Yesterday/7D/30D shortcuts; exchange and card-spending calculations.
- Currencies including MYR, JPY, SGD, USD, CNY, THB, EUR and others.
- Automatic *reference rates only* through [Frankfurter API](https://frankfurter.dev/) (central-bank observations). Effective rate date is displayed separately from requested date.
- Historical **reference** line chart (7/30/90/180/365 days).
- Six named providers with **manual quote entry**: YouTrip Malaysia, Wise Malaysia, Mastercard, Visa, TNG Visa Card and GXBank Debit Card. Rate fields remain empty until the user enters an observed quote. Simple, user-entered percentage fee assumptions are supported; rankings use the manual inputs only.
- Browser-local per-date/per-pair quote saving, light/dark mode, English/Chinese/Malay basic translations, mobile-friendly design.

## Running

Open `index.html` through a local static server, e.g. `python -m http.server 8000`, then visit http://localhost:8000/ (API requires an internet connection). No packages or secrets required.

## GitHub Pages

Upload the files to the root of the `zhugr/my-fx-compare` repository, keeping `index.html`, `app.js` and `style.css` together. In **Settings → Pages → Build and deployment**, choose **Deploy from a branch**, `main`, `/ (root)`, then save. Site: https://zhugr.github.io/my-fx-compare/ . The repository also includes a basic HTML/JS syntax CI workflow.

## Important limitations

**There is currently no direct API integration with any of the six card providers.** Do not interpret their rows or user-entered fee assumptions as official issuer rates, actual settlement rates, or historical quotes. The independent reference feed is not BNM's own website and is not a card transaction feed. Holiday/weekend observations may use an earlier date. Use the effective date displayed.

The fee model is intentionally a simplified illustrative percentage: exchange mode returns `amount * rate * (1-fee/100)`; spending mode returns `amount / rate * (1+fee/100)` with rate defined as `1 source = rate target`. Actual wallet, card, and payment networks may charge differently. Negative, non-finite and 100%+ fees are excluded. Pair/date-scoped entries are saved to the device only, not synced. Website usage requires access to Frankfurter API; a CORS/network outage results in an unavailable message rather than a fabricated quote.

See [`docs/data-sources.md`](docs/data-sources.md) for next-phase work.
