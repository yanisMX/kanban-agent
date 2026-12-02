"""Ticket 01 : service de l'application (seam 1 : `create_app(env)` avec un faux dossier construit).

Le dossier `WEB_DIST` est un faux `dist` dans `tmp_path`. Les chemins hostiles passent par l'ASGI
brut, car le client HTTP normalise les `..` avant l'envoi. Les valeurs attendues (CSP, types,
en-têtes) sont des littéraux du plan, pas recalculées par le code.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from api_fakes import ADMIN_EMAIL, DOMAIN, MCP_TOKEN, ORIGIN, FakeVerifier, build_app, server_env
from httpx2 import Response
from starlette.testclient import TestClient

from app.server import ConfigError, create_app

NONCE_SLOT = "__CSP_NONCE__"
INDEX = (
    '<!doctype html><html><head><meta name="csp-nonce" content="__CSP_NONCE__">'
    '<title>Kanban</title></head><body><div id="root"></div></body></html>'
)
SECRET = "SECRET-HORS-DIST"
NOT_FOUND = {"detail": "Introuvable."}
NONCE_TAG = re.compile(r'<meta name="csp-nonce" content="([^"]*)">')
CSP_HEADERS = ("content-security-policy", "x-content-type-options", "referrer-policy")


# --- Aides ----------------------------------------------------------------------------------------


def make_dist(root: Path, index: str = INDEX) -> Path:
    """Faux dossier construit, plus un secret et des liens qui sortent du dossier."""
    dist = root / "dist"
    assets = dist / "assets"
    (assets / "sub").mkdir(parents=True)
    (dist / ".vite").mkdir()
    outside = root / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text(SECRET)
    (dist / "index.html").write_text(index)
    (dist / "favicon.svg").write_text("<svg></svg>")
    (dist / ".vite" / "manifest.json").write_text('{"manifeste": true}')
    (assets / "app-abc123.js").write_text('console.log("app");')
    (assets / "app.css").write_text("body{margin:0}")
    (assets / "logo.svg").write_text("<svg></svg>")
    (assets / "font.woff2").write_bytes(b"wOF2-faux")
    (assets / "pic.png").write_bytes(b"\x89PNG-faux")
    (assets / "sub" / "deep.js").write_text("export {};")
    (assets / ".hidden.js").write_text("caché")
    (dist / "leak.txt").symlink_to(outside / "secret.txt")
    (assets / "leak.js").symlink_to(outside / "secret.txt")
    (assets / "outside").symlink_to(outside, target_is_directory=True)
    return dist


@contextmanager
def open_site(tmp_path: Path, dist: Path | None, **changes: str) -> Iterator[TestClient]:
    extra = {} if dist is None else {"WEB_DIST": str(dist)}
    app = build_app(server_env(tmp_path, **extra, **changes), FakeVerifier())
    with TestClient(app, base_url=ORIGIN) as client:
        yield client


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    return make_dist(tmp_path)


@pytest.fixture
def site(tmp_path: Path, dist: Path) -> Iterator[TestClient]:
    with open_site(tmp_path, dist) as client:
        yield client


def raw_get(app: Any, path: str, method: str = "GET") -> tuple[int, dict[str, str], bytes]:
    """Appel ASGI direct : le chemin arrive tel quel, sans normalisation du client HTTP."""
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "https",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [(b"host", DOMAIN.encode())],
        "client": ("127.0.0.1", 50000),
        "server": (DOMAIN, 443),
    }

    async def call() -> tuple[int, dict[str, str], bytes]:
        status = 0
        headers: dict[str, str] = {}
        body = b""
        sent = False

        async def receive() -> dict[str, Any]:
            nonlocal sent
            if sent:
                return {"type": "http.disconnect"}
            sent = True
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message: dict[str, Any]) -> None:
            nonlocal status, body
            if message["type"] == "http.response.start":
                status = message["status"]
                headers.update({k.decode().lower(): v.decode() for k, v in message["headers"]})
            elif message["type"] == "http.response.body":
                body += message.get("body", b"")

        await app(scope, receive, send)
        return status, headers, body

    return asyncio.run(call())


def get_html(client: TestClient, path: str) -> Response:
    response = client.get(path)
    assert response.status_code == 200, f"{path} : {response.status_code}"
    assert response.headers.get("content-type", "").startswith("text/html")
    return response


def nonce_of(html: str) -> str:
    found = NONCE_TAG.search(html)
    assert found is not None, "la balise csp-nonce manque dans la réponse"
    return found.group(1)


def assert_front_is_served(client: TestClient) -> None:
    """Précondition : le front construit est servi, donc un 404 vient du refus et non de l'absence."""
    assert client.get("/assets/app-abc123.js").status_code == 200


def csp_directives(response: Response) -> dict[str, str]:
    header = response.headers.get("content-security-policy", "")
    assert header, "la réponse n'a pas de Content-Security-Policy"
    out: dict[str, str] = {}
    for part in header.split("; "):
        name, _, value = part.partition(" ")
        out[name] = value
    return out


def refusal(env: dict[str, str]) -> str:
    """Message du refus de démarrer ; une réussite est un échec du test (F-015)."""
    try:
        create_app(env)
    except Exception as exc:  # noqa: BLE001
        assert isinstance(exc, ConfigError), f"refus de mauvais type : {type(exc).__name__}"
        return str(exc)
    raise AssertionError("le serveur a démarré avec une configuration invalide")


# --- Critère 1 : retour sur index.html -----------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/connexion",
        "/connexion?oobCode=abc&mode=signIn",
        "/cartes/12",
        "/administration",
        "/une/page/profonde/inconnue",
        "/index.html",
        "/apiary",
        "/healthy",
        "/cardsx/1",
        "/mcpx",
    ],
)
def test_a_get_outside_the_reserved_paths_returns_the_index_page(site: TestClient, path: str) -> None:
    response = get_html(site, path)
    assert '<div id="root"></div>' in response.text
    assert NONCE_SLOT not in response.text
    assert response.headers.get("cache-control") == "no-cache"


@pytest.mark.factory_green_ok(reason="caractérisation : un autre verbe répond 404 comme avant")
@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
@pytest.mark.parametrize("path", ["/", "/connexion", "/cartes/12", "/assets/app-abc123.js"])
def test_another_verb_on_an_application_path_answers_404_as_before(
    site: TestClient, method: str, path: str
) -> None:
    response = site.request(method, path)
    assert response.status_code == 404
    assert response.json() == NOT_FOUND


@pytest.mark.factory_green_ok(reason="caractérisation : les préfixes réservés répondent déjà 404 JSON")
@pytest.mark.parametrize(
    "path",
    ["/api", "/mcp/x", "/health/x", "/cards/", "/cards/1", "/cards/1/other", "/cards/abc/deliverable"],
)
def test_a_reserved_prefix_never_falls_back_to_the_index_page(site: TestClient, path: str) -> None:
    response = site.get(path)
    assert response.status_code == 404
    assert response.json() == NOT_FOUND


@pytest.mark.factory_green_ok(reason="caractérisation : sans WEB_DIST, `GET /` répond déjà 404")
@pytest.mark.parametrize("path", ["/", "/connexion", "/cartes/12", "/assets/app.js"])
def test_without_web_dist_a_get_answers_404_as_before(tmp_path: Path, path: str) -> None:
    with open_site(tmp_path, None) as client:
        response = client.get(path)
    assert response.status_code == 404
    assert response.json() == NOT_FOUND


# --- Critère 2 : fichiers construits et chemins hostiles ------------------------------------------


@pytest.mark.parametrize(
    ("name", "mime"),
    [
        ("app-abc123.js", "text/javascript"),
        ("app.css", "text/css"),
        ("logo.svg", "image/svg+xml"),
        ("font.woff2", "font/woff2"),
        ("pic.png", "image/png"),
        ("sub/deep.js", "text/javascript"),
    ],
)
def test_a_built_asset_is_served_with_its_type_and_a_long_cache(
    site: TestClient, dist: Path, name: str, mime: str
) -> None:
    response = site.get(f"/assets/{name}")
    assert response.status_code == 200
    assert response.headers.get("content-type", "").split(";")[0] == mime
    assert response.headers.get("cache-control") == "public, max-age=31536000, immutable"
    assert response.content == (dist / "assets" / name).read_bytes()


def test_a_root_file_is_served_as_a_file_without_long_cache(site: TestClient) -> None:
    response = site.get("/favicon.svg")
    assert response.status_code == 200
    assert response.headers.get("content-type", "").split(";")[0] == "image/svg+xml"
    assert response.headers.get("cache-control") == "no-cache"
    assert response.text == "<svg></svg>"


@pytest.mark.parametrize("path", ["/dossier/favicon.svg", "/.vite/manifest.json", "/absent.svg"])
def test_a_path_that_is_not_a_root_file_returns_the_index_page(site: TestClient, path: str) -> None:
    response = get_html(site, path)
    assert "manifeste" not in response.text
    assert '<div id="root"></div>' in response.text


@pytest.mark.parametrize(
    "path", ["/assets/absent.js", "/assets/zzz/profond.js", "/assets/", "/assets/sub"]
)
def test_a_missing_asset_answers_404_json_never_the_index_page(site: TestClient, path: str) -> None:
    assert_front_is_served(site)
    response = site.get(path)
    assert response.status_code == 404
    assert response.json() == NOT_FOUND


@pytest.mark.parametrize(
    "path",
    [
        "/assets/../index.html",
        "/assets/../../outside/secret.txt",
        "/assets/./app-abc123.js",
        "/assets/sub/../app-abc123.js",
        "/assets/.hidden.js",
        "/assets/sub/.hidden",
        "/assets/..%2fsecret.txt",
        "/assets/a\\b.js",
        "/assets/app\x00.js",
        "/assets/leak.js",
        "/assets/outside/secret.txt",
    ],
)
def test_a_hostile_path_under_assets_answers_404_and_never_leaks(tmp_path: Path, path: str) -> None:
    dist = make_dist(tmp_path)
    app = build_app(server_env(tmp_path, WEB_DIST=str(dist)), FakeVerifier())
    assert raw_get(app, "/assets/app-abc123.js")[0] == 200
    status, _headers, body = raw_get(app, path)
    assert status == 404
    assert SECRET.encode() not in body
    assert b'<div id="root">' not in body


@pytest.mark.parametrize(
    "path",
    ["/../outside/secret.txt", "/a/../../outside/secret.txt", "/leak.txt", "/.vite", "/x\\y", "/x\x00y"],
)
def test_a_hostile_path_elsewhere_returns_the_index_page_and_never_leaks(
    tmp_path: Path, path: str
) -> None:
    dist = make_dist(tmp_path)
    app = build_app(server_env(tmp_path, WEB_DIST=str(dist)), FakeVerifier())
    status, headers, body = raw_get(app, path)
    assert status == 200
    assert headers.get("content-type", "").startswith("text/html")
    assert SECRET.encode() not in body
    assert b'<div id="root">' in body


def test_a_file_above_ten_megabytes_is_not_served(tmp_path: Path) -> None:
    dist = make_dist(tmp_path)
    with (dist / "assets" / "big.js").open("wb") as big:
        big.truncate(10 * 1024 * 1024 + 1)
    with open_site(tmp_path, dist) as client:
        assert_front_is_served(client)
        response = client.get("/assets/big.js")
    assert response.status_code == 404


# --- Critère 3 : CSP et en-têtes de sécurité -----------------------------------------------------

CSP = [
    ("default-src", "'self'"),
    ("script-src", "'self' https://apis.google.com"),
    ("style-src", "'self' 'nonce-{nonce}'"),
    ("img-src", "'self' data:"),
    ("font-src", "'self'"),
    ("connect-src", "'self' https://identitytoolkit.googleapis.com https://securetoken.googleapis.com"),
    ("frame-src", "https://kanban-test.firebaseapp.com"),
    ("object-src", "'none'"),
    ("base-uri", "'none'"),
    ("form-action", "'self'"),
    ("frame-ancestors", "'none'"),
]


@pytest.mark.parametrize(("directive", "expected"), CSP)
def test_the_csp_carries_each_planned_directive(site: TestClient, directive: str, expected: str) -> None:
    response = get_html(site, "/")
    nonce = nonce_of(response.text)
    assert csp_directives(response).get(directive) == expected.format(nonce=nonce)


def test_the_csp_has_no_directive_beyond_the_plan(site: TestClient) -> None:
    response = get_html(site, "/")
    assert sorted(csp_directives(response)) == sorted(name for name, _ in CSP)


def test_the_csp_never_allows_inline_or_eval_scripts(site: TestClient) -> None:
    header = get_html(site, "/").headers.get("content-security-policy", "")
    assert header
    assert "unsafe-inline" not in header
    assert "unsafe-eval" not in header
    assert "'unsafe-" not in csp_directives(get_html(site, "/")).get("script-src", "'unsafe-'")


def test_the_frame_source_follows_the_configured_auth_domain(tmp_path: Path, dist: Path) -> None:
    with open_site(tmp_path, dist, FIREBASE_AUTH_DOMAIN="auth.example.org") as client:
        response = get_html(client, "/")
    assert csp_directives(response).get("frame-src") == "https://auth.example.org"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/"),
        ("GET", "/connexion"),
        ("GET", "/assets/app-abc123.js"),
        ("GET", "/assets/absent.js"),
        ("GET", "/favicon.svg"),
        ("GET", "/app-config.json"),
        ("GET", "/cards/1"),
        ("POST", "/"),
    ],
)
def test_every_response_of_the_application_carries_the_security_headers(
    site: TestClient, method: str, path: str
) -> None:
    response = site.request(method, path)
    assert response.headers.get("x-content-type-options") == "nosniff"
    assert response.headers.get("referrer-policy") == "same-origin"
    assert "frame-ancestors 'none'" in response.headers.get("content-security-policy", "")


def test_each_html_response_gets_a_new_nonce_equal_to_its_own_policy(site: TestClient) -> None:
    first = get_html(site, "/")
    second = get_html(site, "/connexion")
    third = get_html(site, "/")
    nonces = [nonce_of(r.text) for r in (first, second, third)]
    assert len(set(nonces)) == 3
    for response, nonce in zip((first, second, third), nonces, strict=True):
        assert re.fullmatch(r"[A-Za-z0-9_-]{22,}", nonce)
        assert f"'nonce-{nonce}'" in csp_directives(response).get("style-src", "")


# --- Critère 4 : configuration publique et démarrage ---------------------------------------------


def test_app_config_returns_exactly_the_three_public_keys_without_a_session(
    tmp_path: Path, dist: Path
) -> None:
    with open_site(
        tmp_path, dist, FIREBASE_API_KEY="cle-firebase-autre", SENTINELLE="valeur-privee"
    ) as c:
        response = c.get("/app-config.json")
    assert response.status_code == 200
    assert response.headers.get("content-type", "").startswith("application/json")
    assert response.headers.get("cache-control") == "no-cache"
    assert response.json() == {
        "apiKey": "cle-firebase-autre",
        "authDomain": "kanban-test.firebaseapp.com",
        "projectId": "kanban-test",
    }
    for secret in (MCP_TOKEN, ADMIN_EMAIL, "valeur-privee"):
        assert secret not in response.text


def test_app_config_uses_the_configured_auth_domain(tmp_path: Path, dist: Path) -> None:
    with open_site(tmp_path, dist, FIREBASE_AUTH_DOMAIN="auth.example.org") as client:
        body = client.get("/app-config.json").json()
    assert body.get("authDomain") == "auth.example.org"


def test_app_config_is_served_even_without_a_built_front(tmp_path: Path) -> None:
    with open_site(tmp_path, None) as client:
        response = client.get("/app-config.json")
        other = client.get("/")
    assert response.status_code == 200
    assert response.json().get("projectId") == "kanban-test"
    assert other.status_code == 404


@pytest.mark.parametrize("blank", [False, True])
def test_the_server_refuses_to_start_without_the_firebase_api_key(tmp_path: Path, blank: bool) -> None:
    env = server_env(tmp_path)
    if blank:
        env["FIREBASE_API_KEY"] = ""
    else:
        del env["FIREBASE_API_KEY"]
    assert "FIREBASE_API_KEY" in refusal(env)


@pytest.mark.parametrize(
    "value",
    [
        "cle;sentinelle-valide",
        "cle sentinelle valide",
        "cle'sentinelle'valide",
        "cle\nsentinelle-valide",
        "cle\tsentinelle-valide",
        "cle-é-sentinelle-valide",
        "ab_cd",
        "k" * 101,
    ],
)
def test_the_server_refuses_an_invalid_firebase_api_key_without_echoing_it(
    tmp_path: Path, value: str
) -> None:
    message = refusal(server_env(tmp_path, FIREBASE_API_KEY=value))
    assert "FIREBASE_API_KEY" in message
    assert value not in message
    assert "sentinelle" not in message


@pytest.mark.parametrize(
    "value",
    [
        "evil.example.org;script-src-sentinelle",
        "evil sentinelle.example.org",
        "evil'sentinelle.example.org",
        "evil.example.org\nsentinelle",
        "Auth.Example.Org",
        "sansunpoint",
        "-sentinelle.example.org",
        "sentinelle.example.org.",
        "https://sentinelle.example.org",
    ],
)
def test_the_server_refuses_an_invalid_auth_domain_without_echoing_it(
    tmp_path: Path, value: str
) -> None:
    message = refusal(server_env(tmp_path, FIREBASE_AUTH_DOMAIN=value))
    assert "FIREBASE_AUTH_DOMAIN" in message
    assert value not in message
    assert "sentinelle" not in message


@pytest.mark.parametrize("problem", ["no-index", "no-slot", "two-slots", "missing-dir"])
def test_the_server_refuses_a_built_front_without_a_usable_index(tmp_path: Path, problem: str) -> None:
    dist = make_dist(tmp_path)
    if problem == "no-index":
        (dist / "index.html").unlink()
    elif problem == "no-slot":
        (dist / "index.html").write_text("<html><head></head><body></body></html>")
    elif problem == "two-slots":
        (dist / "index.html").write_text(INDEX + INDEX)
    else:
        dist = tmp_path / "absent"
    refusal(server_env(tmp_path, WEB_DIST=str(dist)))


# --- Critère 5 : routes existantes inchangées ----------------------------------------------------

BEARER = {"Authorization": f"Bearer {MCP_TOKEN}"}
EXISTING = [
    ("GET", "/health", {}),
    ("GET", "/api/me", {}),
    ("GET", "/api/cards", {}),
    ("DELETE", "/api/session", {}),
    ("GET", "/cards/1/deliverable", {}),
    ("GET", "/cards/1/deliverable", BEARER),
    ("POST", "/mcp", {}),
]


@pytest.mark.factory_green_ok(reason="caractérisation : les routes existantes ne changent pas")
@pytest.mark.parametrize(("method", "path", "headers"), EXISTING)
def test_existing_routes_answer_exactly_as_before_and_gain_no_header(
    tmp_path: Path, dist: Path, method: str, path: str, headers: dict[str, str]
) -> None:
    reference_root = tmp_path / "reference"
    reference_root.mkdir()
    with open_site(reference_root, None) as before, open_site(tmp_path, dist) as after:
        old = before.request(method, path, headers=headers)
        new = after.request(method, path, headers=headers)
    assert (new.status_code, new.content) == (old.status_code, old.content)
    assert {k: v for k, v in new.headers.items() if k != "date"} == {
        k: v for k, v in old.headers.items() if k != "date"
    }
    for name in CSP_HEADERS:
        assert new.headers.get(name) == old.headers.get(name)


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(
            v, marks=pytest.mark.factory_green_ok(reason="existing refusal; mutation proves the test")
        )
        for v in ("sentinelle;.example.org", "auth.exa;mple.org")
    ],
)
def test_the_server_refuses_a_semicolon_that_alone_makes_the_auth_domain_invalid(
    tmp_path: Path, value: str
) -> None:
    message = refusal(server_env(tmp_path, FIREBASE_AUTH_DOMAIN=value))
    assert "FIREBASE_AUTH_DOMAIN" in message
    assert value not in message
    assert "sentinelle" not in message


NOSNIFF: dict[tuple[str, str, bool], str | None] = {
    ("GET", "/health", False): None,
    ("GET", "/api/me", False): "nosniff",
    ("GET", "/api/cards", False): "nosniff",
    ("DELETE", "/api/session", False): "nosniff",
    ("GET", "/cards/1/deliverable", False): None,
    ("GET", "/cards/1/deliverable", True): None,
    ("POST", "/mcp", False): None,
}


@pytest.mark.factory_green_ok(reason="caractérisation : les routes existantes ne changent pas")
@pytest.mark.parametrize(("method", "path", "headers"), EXISTING)
def test_existing_routes_carry_no_new_security_header(
    tmp_path: Path, dist: Path, method: str, path: str, headers: dict[str, str]
) -> None:
    with open_site(tmp_path, dist) as after:
        new = after.request(method, path, headers=headers)
    assert "content-security-policy" not in new.headers
    assert "referrer-policy" not in new.headers
    assert new.headers.get("x-content-type-options") == NOSNIFF[(method, path, bool(headers))]


# --- Ticket 15 : balise du nonce du vrai build ----------------------------------------------------

SELF_CLOSED_TAG = '<meta name="csp-nonce" content="__CSP_NONCE__" />'
ANY_NONCE_TAG = re.compile(r'<meta name="csp-nonce" content="([^"]*)"\s*/?>')
REAL_INDEX = Path(__file__).resolve().parent.parent / "web" / "index.html"


def served_nonce(response: Response) -> str:
    found = ANY_NONCE_TAG.search(response.text)
    assert found is not None, "la balise csp-nonce manque dans la réponse"
    return found.group(1)


def fetch_twice(tmp_path: Path, index: str) -> tuple[Response, Response]:
    """Démarre sur cet index et rend deux pages ; un refus de démarrer est un échec d'assertion."""
    dist = make_dist(tmp_path, index)
    try:
        with open_site(tmp_path, dist) as client:
            return get_html(client, "/"), get_html(client, "/")
    except ConfigError as exc:
        raise AssertionError(f"le serveur refuse de démarrer : {exc}") from None


def test_a_self_closed_nonce_tag_starts_and_the_page_carries_the_request_nonce(tmp_path: Path) -> None:
    first, second = fetch_twice(
        tmp_path, INDEX.replace('<meta name="csp-nonce" content="__CSP_NONCE__">', SELF_CLOSED_TAG)
    )
    assert NONCE_SLOT not in first.text
    for response in (first, second):
        nonce = served_nonce(response)
        assert re.fullmatch(r"[A-Za-z0-9_-]{22,}", nonce)
        assert f"'nonce-{nonce}'" in csp_directives(response).get("style-src", "")
    assert served_nonce(first) != served_nonce(second)


def test_the_real_build_source_index_is_accepted_by_the_server(tmp_path: Path) -> None:
    response, _ = fetch_twice(tmp_path, REAL_INDEX.read_text(encoding="utf-8"))
    assert NONCE_SLOT not in response.text
    assert f"'nonce-{served_nonce(response)}'" in csp_directives(response).get("style-src", "")


@pytest.mark.factory_green_ok(reason="caractérisation : l'emplacement absent est déjà refusé")
def test_a_self_closed_index_without_the_slot_is_refused(tmp_path: Path) -> None:
    dist = make_dist(tmp_path, '<html><head><meta name="csp-nonce" content="" /></head></html>')
    refusal(server_env(tmp_path, WEB_DIST=str(dist)))


@pytest.mark.factory_green_ok(reason="caractérisation : l'emplacement présent deux fois est déjà refusé")
@pytest.mark.parametrize("second", [SELF_CLOSED_TAG, '<meta name="csp-nonce" content="__CSP_NONCE__">'])
def test_a_slot_present_twice_is_refused_with_a_self_closed_tag(tmp_path: Path, second: str) -> None:
    dist = make_dist(tmp_path, f"<html><head>{SELF_CLOSED_TAG}{second}</head></html>")
    refusal(server_env(tmp_path, WEB_DIST=str(dist)))


@pytest.mark.factory_green_ok(reason="caractérisation : l'emplacement hors de la balise est déjà refusé")
@pytest.mark.parametrize(
    "index",
    [
        '<html><head><meta name="other" content="__CSP_NONCE__" /></head></html>',
        "<html><head><title>__CSP_NONCE__</title></head></html>",
        f"<html><head>{SELF_CLOSED_TAG}<title>__CSP_NONCE__</title></head></html>",
    ],
)
def test_a_slot_outside_the_nonce_tag_is_refused_with_a_self_closed_tag(
    tmp_path: Path, index: str
) -> None:
    dist = make_dist(tmp_path, index)
    refusal(server_env(tmp_path, WEB_DIST=str(dist)))
