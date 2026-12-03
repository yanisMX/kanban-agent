"""Adaptateur Firebase : seul module qui importe `jwt`, `cryptography` et `httpx` (ticket 02)."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import jwt
from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import ValidationError

from app.identity.ports import IdentityError, IdentityUnavailable
from app.kanban.model import VerifiedIdentity

logger = logging.getLogger(__name__)

KEYS_URL = "https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com"
INVALID_MESSAGE = "Jeton d'identité invalide."
UNAVAILABLE_MESSAGE = "Vérification d'identité indisponible."
MAX_TOKEN_LENGTH = 8_192
MAX_KEYS_BYTES = 64 * 1024
DEFAULT_CACHE = timedelta(hours=1)
MIN_CACHE = timedelta(seconds=60)
MAX_CACHE = timedelta(hours=24)
REFETCH_STEP = timedelta(seconds=60)
CLOCK_SKEW = 60
_MAX_AGE = re.compile(r"(?:^|[\s,])max-age=(\d{1,12})(?:$|[\s,])", re.IGNORECASE)


@dataclass(frozen=True)
class KeysResponse:
    body: bytes
    cache_control: str | None = None


KeysFetcher = Callable[[], Awaitable[KeysResponse]]


async def fetch_google_keys(proxy: str | None = None) -> KeysResponse:
    """Télécharge les certificats : 5 s, sans redirection, proxy passé en argument seul, 64 Kio."""
    try:
        async with httpx.AsyncClient(
            timeout=5.0, follow_redirects=False, trust_env=False, proxy=proxy
        ) as client:
            async with client.stream("GET", KEYS_URL) as response:
                if response.status_code != 200:
                    raise IdentityUnavailable(UNAVAILABLE_MESSAGE)
                body = b""
                async for chunk in response.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_KEYS_BYTES:
                        raise IdentityUnavailable(UNAVAILABLE_MESSAGE)
                return KeysResponse(body, response.headers.get("cache-control"))
    except httpx.HTTPError as error:
        raise IdentityUnavailable(UNAVAILABLE_MESSAGE) from error


def _cache_duration(cache_control: str | None) -> timedelta:
    match = _MAX_AGE.search(cache_control) if cache_control else None
    if match is None:
        return DEFAULT_CACHE
    return min(max(timedelta(seconds=int(match.group(1))), MIN_CACHE), MAX_CACHE)


def _parse_keys(body: bytes) -> dict[str, rsa.RSAPublicKey]:
    try:
        raw = json.loads(body)
    except ValueError:
        return {}
    if not isinstance(raw, dict):
        return {}
    keys: dict[str, rsa.RSAPublicKey] = {}
    for kid, pem in raw.items():
        if not isinstance(kid, str) or not isinstance(pem, str):
            continue
        try:
            public = x509.load_pem_x509_certificate(pem.encode()).public_key()
        except Exception:  # noqa: BLE001 - un certificat illisible est ignoré
            continue
        if isinstance(public, rsa.RSAPublicKey):
            keys[kid] = public
    return keys


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


_PROJECT_ID = re.compile(r"[a-z0-9-]{4,30}")


def load_firebase_project_id(env: Mapping[str, str]) -> str:
    """Identifiant du projet Firebase ; `ValueError` (sans la valeur) s'il est absent ou invalide."""
    value = (env.get("FIREBASE_PROJECT_ID") or "").strip()
    if not _PROJECT_ID.fullmatch(value):
        raise ValueError("FIREBASE_PROJECT_ID invalide.")
    return value


class FirebaseVerifier:
    def __init__(
        self,
        project_id: str,
        *,
        fetch_keys: KeysFetcher | None = None,
        clock: Callable[[], datetime] | None = None,
        proxy: str | None = None,
    ) -> None:
        self._project_id = project_id
        self._issuer = f"https://securetoken.google.com/{project_id}"
        self._fetch_keys: KeysFetcher = (
            fetch_keys if fetch_keys is not None else (lambda: fetch_google_keys(proxy=proxy))
        )
        self._clock: Callable[[], datetime] = clock if clock is not None else (lambda: datetime.now(UTC))
        self._keys: dict[str, rsa.RSAPublicKey] = {}
        self._expires: datetime | None = None
        self._last_fetch: datetime | None = None
        self._lock = asyncio.Lock()

    async def verify(self, id_token: str) -> VerifiedIdentity:
        try:
            return await self._verify(id_token)
        except IdentityError:
            raise
        except IdentityUnavailable:
            raise
        except Exception as error:
            logger.info("Jeton d'identité refusé : %s", type(error).__name__)
            raise IdentityError(INVALID_MESSAGE) from None

    def _refuse(self, cause: str) -> IdentityError:
        logger.info("Jeton d'identité refusé : %s", cause)
        return IdentityError(INVALID_MESSAGE)

    async def _verify(self, id_token: str) -> VerifiedIdentity:
        if not isinstance(id_token, str) or not 1 <= len(id_token) <= MAX_TOKEN_LENGTH:
            raise self._refuse("forme")
        header = jwt.get_unverified_header(id_token)
        kid = header.get("kid")
        if header.get("alg") != "RS256" or not isinstance(kid, str) or not kid:
            raise self._refuse("en-tête")
        key = await self._key_for(kid)
        claims: dict[str, Any] = jwt.decode(
            id_token,
            key,
            algorithms=["RS256"],
            audience=self._project_id,
            issuer=self._issuer,
            options={
                "verify_exp": False,
                "verify_iat": False,
                "verify_nbf": False,
                "require": ["exp", "iat", "aud", "iss", "sub", "auth_time"],
            },
        )
        now = int(self._clock().timestamp())
        exp, iat, auth_time = claims["exp"], claims["iat"], claims["auth_time"]
        if not (_is_int(exp) and _is_int(iat) and _is_int(auth_time)):
            raise self._refuse("dates")
        if exp <= now or iat > now + CLOCK_SKEW or auth_time > now + CLOCK_SKEW:
            raise self._refuse("dates")
        uid, email, verified = claims["sub"], claims.get("email"), claims.get("email_verified")
        if not isinstance(uid, str) or not isinstance(email, str) or not isinstance(verified, bool):
            raise self._refuse("revendications")
        try:
            return VerifiedIdentity(uid=uid, email=email, email_verified=verified)
        except ValidationError:
            raise self._refuse("revendications") from None

    async def _key_for(self, kid: str) -> rsa.RSAPublicKey:
        async with self._lock:
            now = self._clock()
            if self._expires is not None and now < self._expires:
                if kid in self._keys:
                    return self._keys[kid]
                if self._last_fetch is not None and now - self._last_fetch < REFETCH_STEP:
                    raise self._refuse("kid inconnu")
                try:
                    await self._download(now)
                except IdentityUnavailable:
                    raise self._refuse("kid inconnu") from None
            else:
                self._keys, self._expires = {}, None
                await self._download(now)
            if kid not in self._keys:
                raise self._refuse("kid inconnu")
            return self._keys[kid]

    async def _download(self, now: datetime) -> None:
        self._last_fetch = now
        response = await self._fetch_keys()
        keys = _parse_keys(response.body)
        if not keys:
            raise IdentityUnavailable(UNAVAILABLE_MESSAGE)
        self._keys = keys
        self._expires = now + _cache_duration(response.cache_control)
