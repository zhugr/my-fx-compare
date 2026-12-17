# Wise authorization inquiry

Recommended contact: [Wise Partnerships, partnerwise@wise.com](mailto:partnerwise@wise.com). Wise directs comparison sites to this team in its [official partnership guidelines](https://wise.com/partner/guidelines/). Draft for owner review.

**Subject:** Permission to display Wise Malaysia transfer previews on MY FX Compare

Hello Wise Partnerships team,

I maintain [MY FX Compare](https://zhugr.github.io/my-fx-compare/), an independent public site for Malaysia-focused currency conversion and price comparison. The site currently shows an independent reference rate, a reference history chart, and manually entered quotes. We are considering a small, read-only pilot showing indicative Wise Malaysia personal transfer previews alongside other permitted transfer quotes. The site would not initiate transfers, collect Wise credentials, or present a transfer preview as a Wise Card conversion quote.

Could you confirm the appropriate programme, permitted use and access requirements for this pilot?

1. **Eligibility and access.** Is an independent informational comparison site eligible for the Affiliate, Comparison or another Wise partner programme? Would we need an affiliate agreement, a Wise Business account, an approved production application, or a formal review of the proposed site and screens?
2. **Endpoint and authentication.** Which version and production endpoint should we use for a non-transactional estimate? Is the unauthenticated quote endpoint approved for server-side use in this scenario? Please distinguish requests with no customer profile from requests that require an application or personal token, OAuth client credentials, mTLS or another production control.
3. **Malaysia personal transfers.** Which of the MYR corridors with JPY, SGD, USD, THB and EUR are available to this integration, in each direction? Can a quote show local bank funding and FPX separately, fixed send and fixed receive amounts, and local bank payouts? How do we identify disabled options, taxes, corridor restrictions, discounts and any divergence from a Malaysian personal customer's app quote?
4. **Fees and limits.** Are there setup, subscription, per-call, overage or minimum-volume charges for the approved use? Please provide quote-specific production limits, burst limits, reset windows, retry and backoff guidance, and any separate sandbox allowance.
5. **Display and comparison.** May we display the quoted exchange rate, total fee and currency, amount sent, net received amount, effective rate, time of observation and expiry to anonymous site visitors? May we show the result beside comparable providers and order comparable transfers by price? Please share any attribution, wording, linking, branding or methodology review requirements.
6. **Caching and retention.** Is server-side caching or simultaneous request coalescing permitted? If so, what TTL and conditions apply, and may the cache be shared between visitors? May we retain anonymised sample results for validating app parity or publish historical price observations? Please distinguish quote data from any separate historical exchange-rate product and specify permitted fields, retention limits and deletion obligations.
7. **Redistribution.** Would delivering a minimal quote response from our backend to our own website be permitted? What restrictions apply to direct API access, onward distribution, downloadable data, syndication, derived values or republication?
8. **Wise Card.** If Wise offers a separate approved data source for Malaysia card conversions, please identify its scope and access requirements. Our transfer pilot would treat card spending, wallet conversions and actual settlements as separate products.

We would begin with an agreed set of corridors and a capped number of test-only preview calls after obtaining written permission. Please let us know what information you need from us to review the proposed use.

Thank you,

MY FX Compare project maintainer
