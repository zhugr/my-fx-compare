"""Dated issuer disclosures for Auto Quotes. These contain no executable rates."""
from datetime import date
from decimal import Decimal

from local_dashboard.fee_engine import CARD, WALLET, FeePolicy


REVIEWED = date(2026, 12, 17)
FIRST_REVIEW = date(2026, 12, 9)
WALLETS = frozenset('MYR SGD USD EUR GBP JPY CNY HKD AUD THB CHF CAD NZD SEK NOK DKK AED ZAR'.split())
GX_OCTOBER = 'https://www.gxbank.my/docs/terms/GX%20Card%20PDS%20-%20ENG%20and%20BM%20-%20Oct%202026.pdf'
GX_DECEMBER = 'https://gxbank.my/docs/terms/GX%20Card%20PDS%20-%20ENG%20and%20BM%20-%20Dec%202026.pdf'
TNG = 'https://www.tngdigital.com.my/assets/images/PDS_EN.pdf'
YOUTRIP = 'https://www.you.co/my/wp-content/uploads/sites/16/2026/12/PDS-EN-updated-30-Nov-2026.pdf'
TNG_PRODUCTS = ('TNG Visa Everyday Card', 'TNG Visa Travel Card')
GX_PRODUCT = 'GX Debit Card'
YOUTRIP_PRODUCT = 'YouTrip Malaysia'
ZERO = Decimal('0')
GX_UPDATE = date(2026, 12, 10)

GX_POLICIES = (
    FeePolicy(GX_PRODUCT, CARD, date(2026, 10, 13), FIRST_REVIEW, GX_OCTOBER, ZERO, date(2026, 12, 31)),
    FeePolicy(GX_PRODUCT, CARD, GX_UPDATE, REVIEWED, GX_DECEMBER, ZERO, date(2027, 3, 31)),
)
TNG_POLICIES = tuple(
    FeePolicy(product, CARD, date(2026, 9, 15), REVIEWED, TNG, ZERO) for product in TNG_PRODUCTS
)
YOUTRIP_POLICIES = tuple(
    FeePolicy(YOUTRIP_PRODUCT, WALLET, day, day, YOUTRIP, ZERO) for day in (FIRST_REVIEW, REVIEWED)
)


def issuer_policy(provider, source, target, day, mode):
    selected = date.fromisoformat(day)
    is_cross_border_card = mode == 'spending' and target == 'MYR' and source != 'MYR'
    if provider == 'gxbank':
        policy = GX_POLICIES[0 if selected < GX_UPDATE else 1]
        candidates = (policy,)
        method, eligible = CARD, is_cross_border_card
        network = 'Mastercard'
        standard = '1.2'
    elif provider == 'tng':
        candidates = TNG_POLICIES
        method, eligible = CARD, is_cross_border_card
        network = 'Visa'
        standard = None
    elif provider == 'youtrip':
        candidates = (YOUTRIP_POLICIES[0 if selected < REVIEWED else 1],)
        method = WALLET
        eligible = mode == 'exchange' and source != target and source in WALLETS and target in WALLETS
        network = None
        standard = None
    else:
        raise ValueError('Unknown issuer')

    products = []
    for rule in candidates:
        percent = str(rule.percent) if eligible and rule.applies(method, selected) else None
        products.append(dict(product=rule.product, fee_percent=percent))
    version = candidates[0]
    return dict(
        product='TNG Visa Everyday / Travel' if provider == 'tng' else version.product,
        products=products, method=method, network=network, standard_fee_percent=standard,
        fee_percent=products[0]['fee_percent'], source_url=version.source_url,
        policy_date=version.effective_on.isoformat() if provider != 'youtrip' else None,
        reviewed_on=version.verified_through.isoformat(),
        waiver_until=version.expires_on.isoformat() if version.expires_on else None,
        waiver_until_notice=provider == 'tng',
        wallet_currencies=sorted(WALLETS) if provider == 'youtrip' else [],
        quote_available=False, publishable=False, rankable=False,
    )
