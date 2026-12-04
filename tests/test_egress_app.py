"""Ticket 03 du pare-feu : `create_app` et le proxy de sortie (seam 2, F-014).

Un faux proxy local note les `CONNECT` reçus ; un port fermé simule un proxy arrêté.
"""

from __future__ import annotations

import socket
import socketserver
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any

import jwt
import pytest
from api_fakes import ADMIN_EMAIL, ADMIN_TOKEN, ADMIN_UID, ORIGIN, Api, FakeVerifier, running, server_env
from cryptography.hazmat.primitives.asymmetric import rsa
from orchestrator_fakes import PARAMS, FakeRunner
from starlette.testclient import TestClient

from app.server import ConfigError, create_app

UNAVAILABLE = "Vérification d'identité indisponible."
SECRET = "s3cr3t-de-test"


class FakeProxy:
    def __init__(self, status_line: bytes) -> None:
        self.connects: list[str] = []
        proxy = self

        class Handler(socketserver.BaseRequestHandler):
            def handle(self) -> None:
                data = b""
                while b"\r\n\r\n" not in data:
                    chunk = self.request.recv(4096)
                    if not chunk:
                        return
                    data += chunk
                proxy.connects.append(data.split(b"\r\n", 1)[0].decode("latin-1"))
                self.request.sendall(status_line + b"\r\nContent-Length: 0\r\n\r\n")

        self._server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


@contextmanager
def fake_proxy(status_line: bytes = b"HTTP/1.1 502 Bad Gateway") -> Iterator[FakeProxy]:
    proxy = FakeProxy(status_line)
    try:
        yield proxy
    finally:
        proxy.close()


def closed_proxy_url() -> str:
    with closing(socket.socket()) as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    return f"http://127.0.0.1:{port}"


def refusal(env: dict[str, str]) -> str:
    try:
        create_app(env, runner=FakeRunner(), verifier=FakeVerifier())
    except ConfigError as error:
        return str(error)
    raise AssertionError("create_app a démarré malgré une configuration de proxy refusée")


def foreign_token() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return jwt.encode({"sub": "x"}, key, algorithm="RS256", headers={"kid": "kid-quelconque"})


def login_without_verifier(tmp_path: Path, proxy_url: str) -> Any:
    app = create_app(server_env(tmp_path, EGRESS_PROXY_URL=proxy_url), runner=FakeRunner())
    with TestClient(app, base_url=ORIGIN, raise_server_exceptions=False) as client:
        return Api(client, tmp_path / "kanban.db").call(
            "POST", "/api/session", json={"id_token": foreign_token()}
        )


# --- Démarrage (critère : refus sans citer la valeur) ---------------------------------------------


def test_required_marker_without_proxy_refuses_to_start(tmp_path: Path) -> None:
    message = refusal(server_env(tmp_path, EGRESS_PROXY_REQUIRED="1"))
    assert message == "EGRESS_PROXY_URL est obligatoire."


@pytest.mark.parametrize(
    "value",
    [
        f"ftp://{SECRET}:3128",
        f"http://{SECRET}",
        f"http://{SECRET}:3128/chemin",
        f"http://utilisateur:{SECRET}@proxy:3128",
        f"{SECRET}:3128",
        f"https://{SECRET}:3128",
    ],
)
def test_invalid_proxy_value_refuses_to_start_without_quoting_it(tmp_path: Path, value: str) -> None:
    message = refusal(server_env(tmp_path, EGRESS_PROXY_REQUIRED="1", EGRESS_PROXY_URL=value))
    assert message == "EGRESS_PROXY_URL est invalide."
    assert SECRET not in message


def test_invalid_proxy_value_refuses_to_start_without_the_marker(tmp_path: Path) -> None:
    message = refusal(server_env(tmp_path, EGRESS_PROXY_URL=f"http://{SECRET}/x"))
    assert message == "EGRESS_PROXY_URL est invalide."


@pytest.mark.parametrize("value", ["http://proxy:0", "http://proxy:99999", "http://proxy:65536"])
def test_proxy_port_out_of_range_refuses_to_start(tmp_path: Path, value: str) -> None:
    message = refusal(server_env(tmp_path, EGRESS_PROXY_URL=value))
    assert message == "EGRESS_PROXY_URL est invalide."


@pytest.mark.factory_green_ok(reason="contrôle : un proxy valide avec le marqueur démarre déjà")
def test_valid_proxy_with_the_marker_starts(tmp_path: Path) -> None:
    env = server_env(tmp_path, EGRESS_PROXY_REQUIRED="1", EGRESS_PROXY_URL="http://proxy:3128")
    assert create_app(env, runner=FakeRunner(), verifier=FakeVerifier()) is not None


@pytest.mark.factory_green_ok(reason="contrôle : sans marqueur ni proxy, le démarrage reste libre")
def test_without_marker_and_proxy_the_app_starts_as_before(tmp_path: Path) -> None:
    assert create_app(server_env(tmp_path), runner=FakeRunner(), verifier=FakeVerifier()) is not None


# --- Vérificateur Firebase (critères 12 et 14) ------------------------------------------------------


def test_firebase_keys_go_through_the_configured_proxy_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with fake_proxy() as configured, fake_proxy() as ambient:
        for name in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "HTTP_PROXY"):
            monkeypatch.setenv(name, ambient.url)
        response = login_without_verifier(tmp_path, configured.url)
    assert configured.connects == ["CONNECT www.googleapis.com:443 HTTP/1.1"]
    assert ambient.connects == []
    assert response.status_code == 503


def test_refusing_proxy_makes_login_unavailable(tmp_path: Path) -> None:
    with fake_proxy(b"HTTP/1.1 403 Forbidden") as proxy:
        response = login_without_verifier(tmp_path, proxy.url)
        assert proxy.connects, "le vérificateur n'est pas passé par le proxy"
    assert response.status_code == 503
    assert response.json()["error"] == "identity_unavailable"
    assert response.json()["detail"] == UNAVAILABLE


@pytest.mark.factory_green_ok(reason="caractérisation : le cookie de session ne dépend pas de la sortie")
def test_stopped_proxy_keeps_a_valid_session(tmp_path: Path) -> None:
    verifier = FakeVerifier()
    verifier.accept(ADMIN_TOKEN, uid=ADMIN_UID, email=ADMIN_EMAIL)
    with running(tmp_path, verifier, EGRESS_PROXY_URL=closed_proxy_url()) as api:
        secret = api.login()
        assert api.call("GET", "/api/me", secret=secret).status_code == 200


@pytest.mark.factory_green_ok(
    reason="caractérisation : un port fermé donne déjà 503, comme un refus du proxy"
)
def test_closed_proxy_port_makes_login_unavailable(tmp_path: Path) -> None:
    response = login_without_verifier(tmp_path, closed_proxy_url())
    assert response.status_code == 503
    assert response.json()["detail"] == UNAVAILABLE


def wait_for_failure(read: Callable[[], dict[str, Any]], timeout: float = 10.0) -> dict[str, Any]:
    """Relit la carte jusqu'à son échec ; rend la dernière lecture après `timeout` secondes au plus."""
    deadline = time.monotonic() + timeout
    body = read()
    while not body.get("failed") and time.monotonic() < deadline:
        time.sleep(0.02)
        body = read()
    return body


# --- Câblage de production du runner (critères 13 et 15, F-016) --------------------------------------


@pytest.mark.factory_green_ok(
    reason="le câblage existe déjà ; le test le protège (mutation : retirer proxy= du SdkRunner)"
)
def test_composed_app_fails_a_started_card_when_the_proxy_is_down(tmp_path: Path) -> None:
    verifier = FakeVerifier()
    verifier.accept(ADMIN_TOKEN, uid=ADMIN_UID, email=ADMIN_EMAIL)
    env = server_env(tmp_path, EGRESS_PROXY_URL=closed_proxy_url(), CLAUDE_CODE_OAUTH_TOKEN="jeton-test")
    # runner=None : l'application compose elle-même le `SdkRunner` de production.
    app = create_app(env, runner=None, verifier=verifier)
    card = {"role": "report", "title": "Carte", "description": "Description", "params": PARAMS}
    with TestClient(app, base_url=ORIGIN, raise_server_exceptions=False) as client:
        api = Api(client, tmp_path / "kanban.db")
        secret = api.login()
        created = api.call("POST", "/api/cards", secret=secret, json=card)
        assert created.status_code == 201, created.text
        path = f"/api/cards/{created.json()['id']}"
        moved = api.call("POST", f"{path}/move", secret=secret, json={"status": "in_progress"})
        assert moved.status_code == 200, moved.text
        body = wait_for_failure(lambda: api.call("GET", path, secret=secret).json())
    assert body.get("failed") is True, body
    assert body["failure_reason"] == "error"
    assert "sortie réseau indisponible" in str(body["comments"])


# --- Ticket 07 : le .env écrit par le job `pare-feu` de la CI -------------------------------------


def _ci_env_lines() -> dict[str, str]:
    import re

    import yaml

    root = Path(__file__).resolve().parent.parent
    workflow = yaml.safe_load((root / ".github" / "workflows" / "ci.yml").read_text())
    script = next(
        str(s["run"]) for s in workflow["jobs"]["pare-feu"]["steps"] if ".env" in str(s.get("run"))
    )
    lines = re.findall(r'echo "([A-Z_]+)=(.*)"', script)
    assert lines, "aucune ligne du .env trouvée dans ci.yml"
    return {name: value.replace("$(openssl rand -hex 32)", "ab" * 32) for name, value in lines}


@pytest.mark.factory_green_ok(reason="caractérisation : le .env de la CI démarre déjà l'application")
def test_create_app_starts_with_the_env_lines_written_by_the_firewall_job(tmp_path: Path) -> None:
    import yaml

    root = Path(__file__).resolve().parent.parent
    compose = yaml.safe_load((root / "docker-compose.yml").read_text())
    from_compose = {k: str(v) for k, v in compose["services"]["agent"]["environment"].items()}
    env = {
        **_ci_env_lines(),
        **from_compose,
        "EGRESS_PROXY_REQUIRED": "1",
        "KANBAN_DB": str(tmp_path / "kanban.db"),
        "WORK_ROOT": str(tmp_path / "work"),
    }
    assert create_app(env, runner=FakeRunner(), verifier=FakeVerifier()) is not None
