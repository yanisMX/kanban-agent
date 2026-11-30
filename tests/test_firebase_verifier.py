"""Vérificateur Firebase (ticket 02) : jetons signés par des clés RSA générées, faux téléchargement."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import jwt
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import NameOID
from orchestrator_fakes import T0, FakeClock

from app.identity.firebase import FirebaseVerifier, KeysResponse
from app.identity.ports import IdentityError, IdentityUnavailable

PROJECT = "kanban-test"
ISSUER = f"https://securetoken.google.com/{PROJECT}"
KID = "kid-1"
NOW_TS = int(T0.timestamp())


def make_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def certificate_pem(key: Any) -> str:
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "test")])
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(datetime(2020, 1, 1, tzinfo=UTC))
        .not_valid_after(datetime(2060, 1, 1, tzinfo=UTC))
        .sign(key, hashes.SHA256())
    )
    return cert.public_bytes(serialization.Encoding.PEM).decode()


KEY = make_key()
OTHER_KEY = make_key()
ROTATED_KEY = make_key()
EC_KEY = ec.generate_private_key(ec.SECP256R1())


def keys_body(keys: dict[str, Any]) -> bytes:
    return json.dumps({kid: certificate_pem(key) for kid, key in keys.items()}).encode()


class FakeKeys:
    """Faux téléchargement : compte les appels, change de réponse, peut échouer."""

    def __init__(
        self, keys: dict[str, Any] | None = None, cache_control: str | None = "max-age=3600"
    ) -> None:
        self.response: KeysResponse | None = KeysResponse(
            keys_body(keys if keys is not None else {KID: KEY}), cache_control
        )
        self.calls = 0

    def serve(self, keys: dict[str, Any], cache_control: str | None = "max-age=3600") -> None:
        self.response = KeysResponse(keys_body(keys), cache_control)

    def fail(self) -> None:
        self.response = None

    async def __call__(self) -> KeysResponse:
        self.calls += 1
        if self.response is None:
            raise IdentityUnavailable("Vérification d'identité indisponible.")
        return self.response


def claims(**changes: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "iss": ISSUER,
        "aud": PROJECT,
        "sub": "uid-1",
        "iat": NOW_TS - 60,
        "auth_time": NOW_TS - 60,
        "exp": NOW_TS + 3600,
        "email": "Alice@Example.org",
        "email_verified": True,
    }
    base.update(changes)
    return {key: value for key, value in base.items() if value is not ABSENT}


ABSENT = object()


def sign(payload: dict[str, Any], key: Any = KEY, kid: str | None = KID) -> str:
    headers = {"kid": kid} if kid is not None else {}
    return jwt.encode(payload, key, algorithm="RS256", headers=headers)


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def handmade(header: dict[str, Any], payload: dict[str, Any], signature: bytes = b"") -> str:
    head = b64(json.dumps(header).encode())
    body = b64(json.dumps(payload).encode())
    return f"{head}.{body}.{b64(signature)}"


def hs256_token(payload: dict[str, Any]) -> str:
    """Jeton HS256 signé avec le certificat public comme secret (confusion d'algorithme)."""
    secret = certificate_pem(KEY).encode()
    header = {"alg": "HS256", "typ": "JWT", "kid": KID}
    signing_input = f"{b64(json.dumps(header).encode())}.{b64(json.dumps(payload).encode())}"
    signature = hmac.new(secret, signing_input.encode(), hashlib.sha256).digest()
    return f"{signing_input}.{b64(signature)}"


def make_verifier(keys: FakeKeys | None = None, clock: FakeClock | None = None) -> FirebaseVerifier:
    return FirebaseVerifier(
        PROJECT,
        fetch_keys=keys if keys is not None else FakeKeys(),
        clock=clock if clock is not None else FakeClock(),
    )


def verify(verifier: FirebaseVerifier, token: Any) -> Any:
    return asyncio.run(_verify(verifier, token))


async def _verify(verifier: FirebaseVerifier, token: Any) -> Any:
    return await verifier.verify(token)


def expect_refused(verifier: FirebaseVerifier, token: Any) -> None:
    try:
        verify(verifier, token)
    except IdentityError:
        return
    raise AssertionError("Le jeton aurait dû être refusé (IdentityError).")


def expect_unavailable(verifier: FirebaseVerifier, token: Any) -> None:
    try:
        verify(verifier, token)
    except IdentityUnavailable:
        return
    raise AssertionError("La vérification aurait dû être indisponible (IdentityUnavailable).")


# --- Jeton valide ---------------------------------------------------------------------------------


def test_a_valid_token_returns_the_verified_identity() -> None:
    identity = verify(make_verifier(), sign(claims()))

    assert identity.uid == "uid-1"
    assert identity.email == "Alice@Example.org"
    assert identity.email_verified is True


def test_an_unverified_address_is_reported_not_refused() -> None:
    identity = verify(make_verifier(), sign(claims(email_verified=False)))

    assert identity.email_verified is False
    assert identity.uid == "uid-1"


def test_a_token_issued_within_the_clock_skew_is_accepted() -> None:
    token = sign(claims(iat=NOW_TS + 30, auth_time=NOW_TS + 30))

    assert verify(make_verifier(), token).uid == "uid-1"


# --- Refus, un cas par vérification ---------------------------------------------------------------

REFUSED: list[tuple[str, Callable[[], Any]]] = [
    ("signature_by_another_key", lambda: sign(claims(), key=OTHER_KEY)),
    ("unknown_kid", lambda: sign(claims(), kid="kid-inconnu")),
    ("missing_kid", lambda: sign(claims(), kid=None)),
    ("wrong_audience", lambda: sign(claims(aud="autre-projet"))),
    ("wrong_issuer", lambda: sign(claims(iss="https://securetoken.google.com/autre-projet"))),
    ("expired", lambda: sign(claims(exp=NOW_TS - 1))),
    ("expires_exactly_now", lambda: sign(claims(exp=NOW_TS))),
    ("boolean_exp", lambda: sign(claims(exp=True))),
    ("issued_in_the_future", lambda: sign(claims(iat=NOW_TS + 3600))),
    ("auth_time_in_the_future", lambda: sign(claims(auth_time=NOW_TS + 3600))),
    ("missing_auth_time", lambda: sign(claims(auth_time=ABSENT))),
    ("missing_iat", lambda: sign(claims(iat=ABSENT))),
    ("empty_sub", lambda: sign(claims(sub=""))),
    ("missing_sub", lambda: sign(claims(sub=ABSENT))),
    ("numeric_sub", lambda: sign(claims(sub=12))),
    ("too_long_sub", lambda: sign(claims(sub="u" * 129))),
    ("missing_email", lambda: sign(claims(email=ABSENT))),
    ("empty_email", lambda: sign(claims(email=""))),
    ("email_verified_as_string", lambda: sign(claims(email_verified="true"))),
    ("email_verified_as_number", lambda: sign(claims(email_verified=1))),
    ("missing_email_verified", lambda: sign(claims(email_verified=ABSENT))),
    ("alg_none", lambda: handmade({"alg": "none", "typ": "JWT", "kid": KID}, claims())),
    ("alg_hs256_with_public_key", lambda: hs256_token(claims())),
    (
        "alg_rs384",
        lambda: handmade({"alg": "RS384", "typ": "JWT", "kid": KID}, claims(), b"x" * 256),
    ),
    ("garbage", lambda: "pas-un-jeton"),
    ("empty_token", lambda: ""),
    ("not_a_string", lambda: 42),
    ("too_long_token", lambda: "a" * 8_193),
]


@pytest.mark.parametrize("make_token", [case[1] for case in REFUSED], ids=[case[0] for case in REFUSED])
def test_an_invalid_token_is_refused(make_token: Callable[[], Any]) -> None:
    expect_refused(make_verifier(), make_token())


def test_a_refused_token_is_not_written_to_the_log(caplog: pytest.LogCaptureFixture) -> None:
    token = sign(claims(aud="autre-projet"))
    caplog.set_level(logging.DEBUG)

    expect_refused(make_verifier(), token)

    assert token not in caplog.text


def test_a_refusal_message_does_not_tell_the_cause() -> None:
    verifier = make_verifier()
    messages = set()
    for token in (sign(claims(aud="autre-projet")), sign(claims(), key=OTHER_KEY), "pas-un-jeton"):
        try:
            verify(verifier, token)
        except IdentityError as error:
            messages.add(str(error))
            continue
        raise AssertionError("Le jeton aurait dû être refusé (IdentityError).")

    assert messages == {"Jeton d'identité invalide."}


# --- Clés publiques -------------------------------------------------------------------------------


def test_unreachable_keys_without_cache_make_the_verification_unavailable() -> None:
    keys = FakeKeys()
    keys.fail()

    expect_unavailable(make_verifier(keys), sign(claims()))


def test_a_keys_response_that_is_not_json_makes_the_verification_unavailable() -> None:
    keys = FakeKeys()
    keys.response = KeysResponse(b"<html>erreur</html>", "max-age=3600")

    expect_unavailable(make_verifier(keys), sign(claims()))


def test_a_keys_response_without_any_rsa_certificate_makes_the_verification_unavailable() -> None:
    keys = FakeKeys()
    keys.response = KeysResponse(keys_body({KID: EC_KEY}), "max-age=3600")

    expect_unavailable(make_verifier(keys), sign(claims()))


def test_a_keys_response_with_unreadable_certificates_makes_the_verification_unavailable() -> None:
    keys = FakeKeys()
    keys.response = KeysResponse(json.dumps({KID: "pas un certificat"}).encode(), "max-age=3600")

    expect_unavailable(make_verifier(keys), sign(claims()))


def test_keys_are_kept_while_cache_control_allows_it() -> None:
    keys = FakeKeys(cache_control="public, max-age=3600, must-revalidate")
    clock = FakeClock()
    verifier = make_verifier(keys, clock)

    verify(verifier, sign(claims(exp=NOW_TS + 9_000)))
    clock.advance(3_000)
    verify(
        verifier,
        sign(claims(iat=NOW_TS + 3_000 - 60, auth_time=NOW_TS + 3_000 - 60, exp=NOW_TS + 9_000)),
    )

    assert keys.calls == 1


def test_keys_are_downloaded_again_once_the_cache_has_expired() -> None:
    keys = FakeKeys(cache_control="max-age=3600")
    clock = FakeClock()
    verifier = make_verifier(keys, clock)
    verify(verifier, sign(claims(exp=NOW_TS + 9_000)))

    clock.advance(3_601)
    verify(verifier, sign(claims(iat=NOW_TS + 3_000, auth_time=NOW_TS + 3_000, exp=NOW_TS + 9_000)))

    assert keys.calls == 2


def test_an_expired_cache_is_never_reused_when_the_download_fails() -> None:
    keys = FakeKeys(cache_control="max-age=3600")
    clock = FakeClock()
    verifier = make_verifier(keys, clock)
    verify(verifier, sign(claims(exp=NOW_TS + 9_000)))
    keys.fail()
    clock.advance(3_601)

    expect_unavailable(
        verifier, sign(claims(iat=NOW_TS + 3_000, auth_time=NOW_TS + 3_000, exp=NOW_TS + 9_000))
    )


def test_without_cache_control_keys_are_kept_one_hour() -> None:
    keys = FakeKeys(cache_control=None)
    clock = FakeClock()
    verifier = make_verifier(keys, clock)
    verify(verifier, sign(claims(exp=NOW_TS + 9_000)))

    clock.advance(3_500)
    verify(verifier, sign(claims(exp=NOW_TS + 9_000)))
    assert keys.calls == 1

    clock.advance(200)
    verify(verifier, sign(claims(exp=NOW_TS + 9_000)))
    assert keys.calls == 2


def test_a_very_short_max_age_is_raised_to_one_minute() -> None:
    keys = FakeKeys(cache_control="max-age=1")
    clock = FakeClock()
    verifier = make_verifier(keys, clock)
    verify(verifier, sign(claims()))

    clock.advance(30)
    verify(verifier, sign(claims()))
    assert keys.calls == 1

    clock.advance(40)
    verify(verifier, sign(claims()))
    assert keys.calls == 2


def test_a_very_long_max_age_is_capped_at_one_day() -> None:
    keys = FakeKeys(cache_control="max-age=9999999")
    clock = FakeClock()
    verifier = make_verifier(keys, clock)
    verify(verifier, sign(claims(exp=NOW_TS + 200_000)))

    clock.advance(86_400 + 60)
    verify(verifier, sign(claims(exp=NOW_TS + 200_000)))

    assert keys.calls == 2


def test_an_unknown_kid_triggers_a_new_download_that_picks_up_a_rotated_key() -> None:
    keys = FakeKeys({KID: KEY})
    clock = FakeClock()
    verifier = make_verifier(keys, clock)
    verify(verifier, sign(claims(exp=NOW_TS + 9_000)))
    keys.serve({KID: KEY, "kid-2": ROTATED_KEY})
    clock.advance(120)

    identity = verify(verifier, sign(claims(exp=NOW_TS + 9_000), key=ROTATED_KEY, kid="kid-2"))

    assert identity.uid == "uid-1"
    assert keys.calls == 2


def test_an_unknown_kid_cannot_force_a_download_more_than_once_a_minute() -> None:
    keys = FakeKeys({KID: KEY})
    clock = FakeClock()
    verifier = make_verifier(keys, clock)
    verify(verifier, sign(claims()))

    for _ in range(5):
        expect_refused(verifier, sign(claims(), kid="kid-inconnu"))
        clock.advance(5)

    assert keys.calls == 1


def test_an_unknown_kid_is_refused_even_after_a_new_download() -> None:
    keys = FakeKeys({KID: KEY})
    clock = FakeClock()
    verifier = make_verifier(keys, clock)
    verify(verifier, sign(claims()))
    clock.advance(120)

    expect_refused(verifier, sign(claims(), kid="kid-inconnu"))

    assert keys.calls == 2


# --- Corrections de la review 02-1 ----------------------------------------------------------------

_OTHER_RSA_ALGORITHMS = [
    pytest.param(
        algorithm,
        marks=pytest.mark.factory_green_ok(
            reason="le contrôle d'algorithme existe déjà dans l'adaptateur"
        ),
        id=algorithm,
    )
    for algorithm in ("RS384", "RS512", "PS256")
]


@pytest.mark.parametrize("algorithm", _OTHER_RSA_ALGORITHMS)
def test_a_token_really_signed_with_another_rsa_algorithm_is_refused(algorithm: str) -> None:
    token = jwt.encode(claims(), KEY, algorithm=algorithm, headers={"kid": KID})

    expect_refused(make_verifier(), token)


_SKEW_CASES = [
    pytest.param(
        NOW_TS + 61,
        True,
        marks=pytest.mark.factory_green_ok(reason="la borne de 60 s existe déjà dans l'adaptateur"),
        id="61s_ahead_is_refused",
    ),
    pytest.param(
        NOW_TS + 60,
        False,
        marks=pytest.mark.factory_green_ok(reason="la borne de 60 s existe déjà dans l'adaptateur"),
        id="60s_ahead_is_accepted",
    ),
]


@pytest.mark.parametrize("stamp, refused", _SKEW_CASES)
@pytest.mark.parametrize("field", ["iat", "auth_time"])
def test_the_clock_skew_is_sixty_seconds(field: str, stamp: int, refused: bool) -> None:
    token = sign(claims(**{field: stamp}))

    if refused:
        expect_refused(make_verifier(), token)
    else:
        assert verify(make_verifier(), token).uid == "uid-1"


@pytest.mark.factory_green_ok(reason="le chemin d'échec du nouveau téléchargement existe déjà")
def test_a_failed_new_download_refuses_the_unknown_kid_and_keeps_the_old_keys() -> None:
    keys = FakeKeys({KID: KEY})
    clock = FakeClock()
    verifier = make_verifier(keys, clock)
    verify(verifier, sign(claims(exp=NOW_TS + 9_000)))
    keys.fail()
    clock.advance(120)

    expect_refused(verifier, sign(claims(exp=NOW_TS + 9_000), kid="kid-inconnu"))
    identity = verify(verifier, sign(claims(exp=NOW_TS + 9_000)))

    assert identity.uid == "uid-1"
    assert keys.calls == 2


@pytest.mark.factory_green_ok(reason="exp est déjà exigé par l'adaptateur")
def test_a_token_without_exp_is_refused() -> None:
    expect_refused(make_verifier(), sign(claims(exp=ABSENT)))


# --- Téléchargement des clés (C28) : vrai client HTTP contre un serveur local ---


class LocalServer:
    """Petit serveur HTTP brut : `reply` donne les octets de la réponse ; `hits` compte les requêtes."""

    def __init__(self, reply: bytes | None, stall: bool = False) -> None:
        self.reply = reply
        self.stall = stall
        self.hits = 0
        self.port = 0

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            await reader.readuntil(b"\r\n\r\n")
            self.hits += 1
            if self.stall:
                await asyncio.sleep(8)
            if self.reply is not None:
                writer.write(self.reply)
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError, asyncio.CancelledError):
            pass
        finally:
            writer.close()


def http_reply(status: str, body: bytes, headers: str = "") -> bytes:
    head = f"HTTP/1.1 {status}\r\nContent-Length: {len(body)}\r\nConnection: close\r\n{headers}\r\n"
    return head.encode() + body


async def _serve(reply: bytes | None, stall: bool = False) -> tuple[LocalServer, asyncio.Server]:
    local = LocalServer(reply, stall)
    server = await asyncio.start_server(local._handle, "127.0.0.1", 0)
    local.port = server.sockets[0].getsockname()[1]
    return local, server


def download(monkeypatch: pytest.MonkeyPatch, reply: bytes | None, stall: bool = False) -> Any:
    """Télécharge via `fetch_google_keys` depuis un serveur local ; rend la réponse ou l'exception."""
    from app.identity import firebase

    async def run() -> Any:
        local, server = await _serve(reply, stall)
        monkeypatch.setattr(firebase, "KEYS_URL", f"http://127.0.0.1:{local.port}/keys")
        try:
            return await firebase.fetch_google_keys()
        except Exception as error:
            return error
        finally:
            server.close()

    return asyncio.run(run())


def expect_download_unavailable(result: Any) -> None:
    if not isinstance(result, IdentityUnavailable):
        raise AssertionError(f"IdentityUnavailable attendue, reçu {result!r}")


@pytest.mark.factory_green_ok(reason="le téléchargement existe déjà")
def test_a_download_returns_the_body_and_the_cache_control() -> None:
    mp = pytest.MonkeyPatch()
    try:
        result = download(mp, http_reply("200 OK", b'{"a": "b"}', "Cache-Control: max-age=300\r\n"))
    finally:
        mp.undo()

    assert isinstance(result, KeysResponse)
    assert result.body == b'{"a": "b"}'
    assert result.cache_control == "max-age=300"


@pytest.mark.factory_green_ok(reason="le téléchargement existe déjà")
def test_a_download_refuses_a_redirect() -> None:
    from app.identity import firebase

    mp = pytest.MonkeyPatch()
    seen: dict[str, Any] = {}

    async def run() -> Any:
        target, target_server = await _serve(http_reply("200 OK", b"{}"))
        seen["target"] = target
        redirect = http_reply("302 Found", b"", f"Location: http://127.0.0.1:{target.port}/ailleurs\r\n")
        origin, origin_server = await _serve(redirect)
        mp.setattr(firebase, "KEYS_URL", f"http://127.0.0.1:{origin.port}/keys")
        try:
            return await firebase.fetch_google_keys()
        except Exception as error:
            return error
        finally:
            target_server.close()
            origin_server.close()

    try:
        result = asyncio.run(run())
    finally:
        mp.undo()

    expect_download_unavailable(result)
    assert seen["target"].hits == 0


@pytest.mark.factory_green_ok(reason="le téléchargement existe déjà")
def test_a_download_refuses_a_status_other_than_200() -> None:
    mp = pytest.MonkeyPatch()
    try:
        result = download(mp, http_reply("500 Internal Server Error", b"{}"))
    finally:
        mp.undo()

    expect_download_unavailable(result)


@pytest.mark.factory_green_ok(reason="le téléchargement existe déjà")
def test_a_download_refuses_a_body_over_64_kib() -> None:
    mp = pytest.MonkeyPatch()
    try:
        result = download(mp, http_reply("200 OK", b"x" * (64 * 1024 + 1)))
    finally:
        mp.undo()

    expect_download_unavailable(result)


@pytest.mark.factory_green_ok(reason="le téléchargement existe déjà")
def test_a_download_accepts_a_body_of_exactly_64_kib() -> None:
    mp = pytest.MonkeyPatch()
    try:
        result = download(mp, http_reply("200 OK", b"x" * (64 * 1024)))
    finally:
        mp.undo()

    assert isinstance(result, KeysResponse)
    assert len(result.body) == 64 * 1024


@pytest.mark.factory_green_ok(reason="le téléchargement existe déjà")
def test_a_download_gives_up_on_a_server_that_never_answers() -> None:
    mp = pytest.MonkeyPatch()
    try:
        result = download(mp, http_reply("200 OK", b"{}"), stall=True)
    finally:
        mp.undo()

    expect_download_unavailable(result)


@pytest.mark.factory_green_ok(reason="le téléchargement existe déjà")
def test_a_download_ignores_the_proxy_of_the_environment() -> None:
    from app.identity import firebase

    mp = pytest.MonkeyPatch()
    seen: dict[str, Any] = {}

    async def run() -> Any:
        target, target_server = await _serve(http_reply("200 OK", b"{}"))
        proxy, proxy_server = await _serve(http_reply("200 OK", b'{"proxy": "1"}'))
        seen["target"], seen["proxy"] = target, proxy
        for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
            mp.setenv(name, f"http://127.0.0.1:{proxy.port}")
        for name in ("NO_PROXY", "no_proxy"):
            mp.delenv(name, raising=False)
        mp.setattr(firebase, "KEYS_URL", f"http://127.0.0.1:{target.port}/keys")
        try:
            return await firebase.fetch_google_keys()
        except Exception as error:
            return error
        finally:
            target_server.close()
            proxy_server.close()

    try:
        result = asyncio.run(run())
    finally:
        mp.undo()

    assert seen["proxy"].hits == 0
    assert seen["target"].hits == 1
    assert isinstance(result, KeysResponse)
    assert result.body == b"{}"
