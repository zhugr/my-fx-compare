"""Local registry and deny-by-default dashboard request policy.

This is a Sandbox-only gateway, not a Production connector or licensing grant.
No credentials, configuration values, or quote data are written to disk.
"""
from dataclasses import dataclass, asdict
import time

@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    connected: bool
    product: str
    source: str
    date_support: str
    fee_context: str
    quote_type: str

PROVIDERS = (
    Provider('youtrip','YouTrip Malaysia',False,'Policy information only','Official issuer PDS; no live rate','No verified quote history','See dated policy on Auto Quotes','unavailable'),
    Provider('wise','Wise Malaysia',True,'Wise transfer preview','Wise Sandbox API','Current preview only','Option-specific transfer fees','transfer_preview'),
    Provider('mastercard','Mastercard',True,'Enhanced summary-rates','Mastercard Sandbox API','Explicit date; availability varies','Excludes all fees; issuer fees unverified','network_test'),
    Provider('visa','Visa',True,'FX V2 PUSH','Visa Sandbox API','No verified historical support or effective date','Fees unverified','push_test'),
    Provider('tng','TNG Visa Card',False,'Everyday Card / Travel Card','Official issuer PDS; no live rate','No verified quote history','See dated policy on Auto Quotes','unavailable'),
    Provider('gxbank','GXBank Debit Card',False,'Policy information only','Official issuer PDS; no live rate','No verified quote history','See dated policy on Auto Quotes','unavailable'),
)
BY_ID = {p.id:p for p in PROVIDERS}
CONNECTED = frozenset(p.id for p in PROVIDERS if p.connected)
MAX_CALLS = 12
WINDOW = 60

class PolicyDenied(Exception): pass
class BudgetDenied(PolicyDenied): pass
class RegistryInput(ValueError): pass

class Gateway:
    """One process/session, called under the existing server operation lock.

    Counts reserved attempts, not provider billing. No refund on failed requests.
    Restarts reset both switches and budget. CLI diagnostics are outside this gateway.
    """
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self._enabled = dict.fromkeys(CONNECTED, True)
        self._calls = []
        self.revision = 0

    def enabled(self, provider):
        return self._enabled.get(provider, False) is True

    def configure(self, data):
        if not isinstance(data, dict) or set(data) != CONNECTED or any(type(v) is not bool for v in data.values()):
            raise RegistryInput('Supply exactly the three connected provider switches as booleans.')
        if self._enabled != data:
            self._enabled = dict(data)
            self.revision += 1
        return self.snapshot()

    def _prune(self):
        now = self.clock()
        self._calls = [t for t in self._calls if now-t < WINDOW]
        return now

    def reserve(self, counts, *, environment='sandbox'):
        if environment != 'sandbox':
            raise PolicyDenied('Production requests are disabled.')
        if not isinstance(counts,dict) or not counts or any(k not in CONNECTED or type(v) is not int or not 1 <= v <= MAX_CALLS for k,v in counts.items()):
            raise PolicyDenied('Unknown provider or invalid request allocation.')
        if any(not self.enabled(p) for p in counts):
            raise PolicyDenied('A requested provider is disabled in API Management.')
        now = self._prune()
        total = sum(counts.values())
        if total > MAX_CALLS-len(self._calls):
            raise BudgetDenied('Dashboard request budget reached; retry after the rolling window.')
        self._calls.extend([now]*total)

    def snapshot(self):
        self._prune()
        return dict(environment='sandbox',production_enabled=False,publishable=False,rankable=False,
                    scope='dashboard_process_session',data_classes={'sandbox':'test only; never publish or rank','reference':'independent reference; not a provider quote','manual':'existing manual comparison rules only','local_history':'user-recorded observations; local comparison only','estimated':'not implemented','production':'locked; authorization and separate implementation required'},budget=dict(limit=MAX_CALLS,window_seconds=WINDOW,reserved=len(self._calls),remaining=MAX_CALLS-len(self._calls)),
                    providers=[dict(asdict(p),enabled=self.enabled(p.id),publishable=False,rankable=False) for p in PROVIDERS])
