"""Public quote endpoint. Production connectors are registered in code."""
import asyncio
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import logging
import os
import re
from threading import Lock
from time import monotonic
from typing import Awaitable, Callable
from urllib.parse import urlsplit

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import ClientDisconnect
from starlette.responses import JSONResponse
from starlette.routing import Route

from .models import QuoteRequest, TransferPreview
from .state import BudgetExceeded, FirestoreState


MAX_BODY = 4096
LOG = logging.getLogger('uvicorn.error')
HEADERS = {'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'}


def valid_origin(origin):
    try:
        url = urlsplit(origin)
        return (url.scheme == 'https' and url.hostname is not None
                and re.fullmatch(r'[a-z0-9.-]+', url.hostname) is not None
                and origin == f'https://{url.hostname}' + (f':{url.port}' if url.port else ''))
    except ValueError:
        return False


@dataclass(frozen=True)
class Settings:
    environment: str = 'production'
    enabled: bool = False
    origins: tuple[str, ...] = ()
    public_per_minute: int = 60

    def __post_init__(self):
        if (self.environment not in ('production', 'test')
                or type(self.enabled) is not bool or (self.enabled and self.environment != 'production')
                or any(not valid_origin(origin) for origin in self.origins)
                or type(self.public_per_minute) is not int or not 1 <= self.public_per_minute <= 120):
            raise ValueError('Invalid public API configuration.')

    @classmethod
    def from_env(cls, env):
        enabled = env.get('FX_ENABLE_PRODUCTION', 'false')
        if enabled not in ('true', 'false'):
            raise ValueError('Invalid production switch.')
        origins = tuple(origin.strip() for origin in env.get('FX_ALLOWED_ORIGINS', '').split(',') if origin.strip())
        return cls(env.get('FX_ENV', 'production'), enabled == 'true', origins,
                   int(env.get('FX_PUBLIC_PER_MINUTE', '60')))


@dataclass(frozen=True)
class Connector:
    environment: str
    secret_names: tuple[str, ...]
    fetch: Callable[[QuoteRequest, dict[str, str]], Awaitable[TransferPreview]]


class IngressBudget:
    def __init__(self, limit, clock):
        self.limit, self.clock = limit, clock
        self.attempts = deque()
        self.lock = Lock()

    def allow(self):
        with self.lock:
            now = self.clock()
            while self.attempts and now - self.attempts[0] >= 60:
                self.attempts.popleft()
            if len(self.attempts) >= self.limit:
                return False
            self.attempts.append(now)
            return True


def unique_fields(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError('Duplicate JSON field.')
    return data


async def read_quote(request):
    headers = request.headers
    types = headers.getlist('content-type')
    lengths = headers.getlist('content-length')
    if (request.scope['query_string'] or len(types) != 1 or types[0].split(';', 1)[0].strip().lower() != 'application/json'
            or len(lengths) > 1 or (lengths and not re.fullmatch(r'[0-9]{1,10}', lengths[0]))):
        raise ValueError('Invalid request framing.')
    if lengths and int(lengths[0]) > MAX_BODY:
        raise OverflowError
    body = bytearray()
    async with asyncio.timeout(3):
        async for part in request.stream():
            if len(body) + len(part) > MAX_BODY:
                raise OverflowError
            body.extend(part)
    if lengths and int(lengths[0]) != len(body):
        raise ValueError('Incomplete JSON body.')
    return QuoteRequest.parse(json.loads(body, object_pairs_hook=unique_fields))


def create_app(settings, *, state=None, connectors=None, env=None,
               wall=lambda: datetime.now(timezone.utc), clock=monotonic):
    connectors = dict(connectors or {})
    env = os.environ if env is None else env
    ingress = IngressBudget(settings.public_per_minute, clock)

    def response(status, code, *, quote=None, retry=None):
        if status not in (403, 429):
            LOG.info(json.dumps({'event': 'quote_api', 'status': status, 'outcome': code}))
        headers = HEADERS if retry is None else HEADERS | {'Retry-After': str(retry)}
        data = {'status': code} if quote is None else {'status': code, 'quote': quote}
        return JSONResponse(data, status_code=status, headers=headers)

    async def health(_):
        return JSONResponse({'status': 'ok'}, headers=HEADERS)

    async def quote(request):
        origins = request.headers.getlist('origin')
        if len(origins) != 1 or origins[0] not in settings.origins:
            return response(403, 'origin_not_approved')
        if not ingress.allow():
            return response(429, 'rate_limited', retry=60)
        try:
            selected = await read_quote(request)
        except OverflowError:
            return response(413, 'request_too_large')
        except (ValueError, RecursionError, ClientDisconnect, TimeoutError):
            return response(400, 'invalid_request')
        connector = connectors.get(selected.key)
        if (settings.environment != 'production' or not settings.enabled or state is None
                or connector is None or connector.environment != 'production'):
            return response(503, 'unavailable')
        try:
            grant = await run_in_threadpool(state.reserve, selected, wall())
            if grant is None or grant.valid_until <= wall():
                return response(503, 'unavailable')
            secrets = {}
            for name in connector.secret_names:
                if not re.fullmatch(f'FX_SECRET_{selected.provider.upper()}_[A-Z0-9_]+', name) or not env.get(name):
                    return response(503, 'unavailable')
                secrets[name] = env[name]
            async with asyncio.timeout(5):
                upstream = await connector.fetch(selected, secrets)
            if not isinstance(upstream, TransferPreview):
                raise ValueError('Invalid response.')
            if not await run_in_threadpool(state.authorized, selected, grant, wall()):
                return response(503, 'unavailable')
            now = wall()
            if grant.valid_until <= now:
                return response(503, 'unavailable')
            public = upstream.as_public(selected, now, grant.max_quote_age, grant.valid_until)
        except BudgetExceeded as exc:
            return response(429, 'rate_limited', retry=exc.seconds)
        except Exception:
            # Provider payloads, database exceptions and credentials never reach the client or log.
            return response(503, 'unavailable')
        return response(200, 'ok', quote=public)

    app = Starlette(routes=[Route('/healthz', health), Route('/v1/quotes', quote, methods=['POST'])])
    app.router.redirect_slashes = False
    return CORSMiddleware(app, allow_origins=list(settings.origins), allow_methods=['POST'],
                          allow_headers=['Content-Type'], max_age=0)


def from_env():
    settings = Settings.from_env(os.environ)
    # The shipped image contains no provider adapter. Environment variables alone cannot enable one.
    connectors = {}
    project = os.getenv('FX_FIRESTORE_PROJECT')
    if settings.enabled and connectors and project and os.getenv('FIRESTORE_EMULATOR_HOST'):
        raise ValueError('The emulator is unavailable in production.')
    state = FirestoreState.connect(project) if settings.enabled and connectors and project else None
    return create_app(settings, state=state, connectors=connectors)
