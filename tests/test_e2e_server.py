"""Ticket 11 : bout en bout léger (seam 3 et `tests/test_e2e_server.py`).

`scripts/e2e_server.py` compose le vrai serveur avec un faux vérificateur et un runner inerte. Il ne
doit jamais atteindre la production (I21) : il écoute `127.0.0.1` seulement et reste hors de l'image.
`web/e2e/capture.mjs` a besoin de Playwright, hors du dépôt : ses tests lisent le texte du script
(chaque détecteur nommé par le ticket) et vérifient sa syntaxe par `node --check`.
"""

import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from api_fakes import COOKIE_NAME, session_secret
from starlette.testclient import TestClient

from scripts.e2e_server import build_app, main

ROOT = Path(__file__).resolve().parent.parent
DOMAIN = "127.0.0.1:8443"
ORIGIN = f"https://{DOMAIN}"
TEST_TOKEN = "e2e-token"
INDEX = (
    '<!doctype html><html><head><meta name="csp-nonce" content="__CSP_NONCE__">'
    '<title>Kanban</title></head><body><div id="root"></div></body></html>'
)
COLUMNS = {"todo", "needs_info", "in_progress", "in_review", "done"}


def _app(tmp_path: Path) -> Any:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text(INDEX)
    return build_app(tmp_path / "work", dist)


def _login(client: TestClient) -> str:
    response = client.post("/api/session", json={"id_token": TEST_TOKEN}, headers={"Origin": ORIGIN})
    assert response.status_code == 200, f"connexion refusée : {response.status_code} {response.text}"
    return session_secret(response)


def _cards(client: TestClient, secret: str) -> list[dict[str, Any]]:
    response = client.get("/api/cards", headers={"Origin": ORIGIN, "Cookie": f"{COOKIE_NAME}={secret}"})
    assert response.status_code == 200, f"liste refusée : {response.status_code} {response.text}"
    cards: list[dict[str, Any]] = response.json()["cards"]
    return cards


# --- build_app --------------------------------------------------------------------------------------


def test_the_test_token_opens_a_session_and_sets_the_cookie(tmp_path: Path) -> None:
    client = TestClient(_app(tmp_path), base_url=ORIGIN)
    assert _login(client)


def test_cards_listing_returns_the_thirty_seeded_cards(tmp_path: Path) -> None:
    client = TestClient(_app(tmp_path), base_url=ORIGIN)
    assert len(_cards(client, _login(client))) == 30


def test_seeded_cards_fill_every_column_with_needs_info_and_a_failure(tmp_path: Path) -> None:
    client = TestClient(_app(tmp_path), base_url=ORIGIN)
    cards = _cards(client, _login(client))
    assert {card["status"] for card in cards} == COLUMNS
    assert any(card["failed"] for card in cards), "aucune carte en Échec"


def test_the_server_serves_the_built_front_it_is_given(tmp_path: Path) -> None:
    client = TestClient(_app(tmp_path), base_url=ORIGIN)
    response = client.get("/")
    assert response.status_code == 200
    assert '<div id="root"></div>' in response.text
    assert "__CSP_NONCE__" not in response.text


# --- main : l'écoute reste locale (I21) -------------------------------------------------------------


class Launched(Exception):
    """Le serveur a démarré : `main` n'a pas refusé."""


def _refuses(argv: list[str], monkeypatch: pytest.MonkeyPatch) -> bool:
    def launch(*_args: Any, **_kwargs: Any) -> None:
        raise Launched

    monkeypatch.setattr(uvicorn, "run", launch)
    monkeypatch.setattr(uvicorn.Server, "run", launch)
    monkeypatch.setattr(uvicorn.Server, "serve", launch)
    try:
        code = main(argv)
    except SystemExit as exit_:
        return exit_.code not in (0, None)
    except Launched:
        return False
    return code != 0


@pytest.mark.parametrize(
    "argv",
    [
        ["--host", "0.0.0.0"],
        ["--host=0.0.0.0"],
        ["--host", "::"],
        ["--host", "192.168.1.20"],
        ["--host", "kanban.example.org"],
    ],
)
def test_main_refuses_a_host_that_is_not_loopback(
    argv: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _refuses(argv, monkeypatch), f"{argv} aurait dû être refusé"


# --- Image de production (I21) ----------------------------------------------------------------------


@pytest.mark.factory_green_ok(reason="le Dockerfile ne copie déjà ni scripts/ ni tests/ ; test de garde")
def test_the_dockerfile_copies_neither_scripts_nor_tests() -> None:
    sources: list[str] = []
    for line in (ROOT / "Dockerfile").read_text().splitlines():
        words = line.split()
        if words and words[0].upper() in ("COPY", "ADD"):
            sources.extend(w for w in words[1:-1] if not w.startswith("--"))
    assert sources, "aucune instruction COPY trouvée"
    for source in sources:
        bare = source.strip("./") if source not in (".", "./") else "."
        assert bare not in (".", "scripts", "tests"), f"COPY de {source} dans le Dockerfile"
        assert not bare.startswith(("scripts/", "tests/")), f"COPY de {source} dans le Dockerfile"


# --- web/e2e/capture.mjs ----------------------------------------------------------------------------

CAPTURE = ROOT / "web" / "e2e" / "capture.mjs"


def _capture() -> str:
    assert CAPTURE.is_file(), "web/e2e/capture.mjs est absent"
    return CAPTURE.read_text()


def test_capture_script_is_valid_javascript() -> None:
    _capture()
    node = shutil.which("node")
    assert node, "node est absent"
    result = subprocess.run([node, "--check", str(CAPTURE)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_capture_script_runs_the_desktop_and_the_iphone_13_profiles() -> None:
    text = _capture()
    assert re.search(r"width:\s*1440", text) and re.search(r"height:\s*900", text)
    assert "iPhone 13" in text


def test_capture_script_targets_the_local_https_server_with_its_self_signed_certificate() -> None:
    text = _capture()
    assert "127.0.0.1:8443" in text
    assert "ignoreHTTPSErrors" in text


def test_capture_script_fails_on_a_javascript_error() -> None:
    assert "pageerror" in _capture()


def test_capture_script_fails_on_a_csp_violation() -> None:
    assert "securitypolicyviolation" in _capture()


def test_capture_script_fails_on_overflow_at_390_px() -> None:
    text = _capture()
    assert "scrollWidth" in text
    assert "390" in text


def test_capture_script_fails_on_a_layout_shift_of_0_1_or_more() -> None:
    text = _capture()
    assert "layout-shift" in text
    assert re.search(r">=\s*0\.1\b", text), "seuil de CLS : >= 0.1"


def test_capture_script_fails_on_an_animation_under_reduced_motion_after_a_move() -> None:
    text = _capture()
    assert re.search(r"reducedMotion:\s*[\"']reduce[\"']", text)
    assert "getAnimations" in text


def test_capture_script_exits_with_a_failure_code() -> None:
    assert re.search(r"process\.(exit\(\s*1\s*\)|exitCode\s*=\s*1)", _capture())
