"""Fixture du contrat de l'API pour le front (ticket 02, seam 7)."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from api_fakes import ADMIN_EMAIL, ADMIN_TOKEN, ADMIN_UID, Api, FakeVerifier, running
from orchestrator_fakes import PARAMS

from app.kanban.board import meta

FIXTURE = Path(__file__).resolve().parent.parent / "web" / "tests" / "fakes" / "contract" / "meta.json"


@pytest.mark.factory_green_ok(reason="la fixture est générée d'avance depuis meta(), qui existe déjà")
def test_meta_fixture_equals_core_meta() -> None:
    assert FIXTURE.is_file(), "web/tests/fakes/contract/meta.json est absent"
    assert json.loads(FIXTURE.read_text()) == json.loads(json.dumps(meta()))


# --- Ticket 13 : forme des listes (seam 7, F-018) ---------------------------------------------------

CONTRACT = FIXTURE.parent
LISTS = {
    "cards": "/api/cards",
    "users": "/api/admin/users",
    "invitations": "/api/admin/invitations",
}


@pytest.fixture
def served(tmp_path: Path) -> Iterator[dict[str, Any]]:
    """Réponses réelles de `create_app` pour chaque liste, avec un élément dans chacune."""
    verifier = FakeVerifier()
    verifier.accept(ADMIN_TOKEN, uid=ADMIN_UID, email=ADMIN_EMAIL)
    with running(tmp_path, verifier) as api:
        secret = api.login()
        body = {"role": "report", "title": "T", "description": "D", "params": PARAMS}
        assert api.call("POST", "/api/cards", secret=secret, json=body).status_code == 201
        invited = {"email": "ami@example.org"}
        assert api.call("POST", "/api/admin/invitations", secret=secret, json=invited).status_code == 201
        yield {name: _get(api, secret, path) for name, path in LISTS.items()}


def _get(api: Api, secret: str, path: str) -> Any:
    response = api.call("GET", path, secret=secret)
    assert response.status_code == 200, f"{path} : {response.status_code} {response.text}"
    return response.json()


def shape(value: Any) -> Any:
    """Clés d'un objet, récursivement ; un tableau se décrit par la forme de son premier élément."""
    if isinstance(value, dict):
        return {key: shape(item) for key, item in value.items()}
    if isinstance(value, list):
        return [shape(value[0])] if value else []
    return None


def fixture_of(name: str) -> Any:
    path = CONTRACT / f"{name}.json"
    assert path.is_file(), f"web/tests/fakes/contract/{name}.json est absent"
    return json.loads(path.read_text())


@pytest.mark.factory_green_ok(reason="les fixtures sont générées d'avance depuis les vraies réponses")
@pytest.mark.parametrize("name", list(LISTS))
def test_list_fixture_has_the_shape_of_the_real_response(name: str, served: dict[str, Any]) -> None:
    fixture = fixture_of(name)
    assert isinstance(fixture, dict), (
        f"{name}.json doit être une enveloppe, pas {type(fixture).__name__}"
    )
    assert shape(fixture) == shape(served[name])


@pytest.mark.factory_green_ok(reason="fixture générée d'avance")
@pytest.mark.parametrize("name", list(LISTS))
def test_list_fixture_holds_an_element_to_compare(name: str) -> None:
    fixture = fixture_of(name)
    assert isinstance(fixture, dict) and isinstance(fixture.get(name), list)
    assert len(fixture[name]) >= 1, "une fixture vide ne compare aucune clé d'élément"


@pytest.mark.factory_green_ok(reason="caractérise la fonction de comparaison, qui existe dans le test")
def test_shape_rejects_a_bare_array_fixture() -> None:
    envelope = {"cards": [{"id": 1}]}
    bare = [{"id": 1}]
    assert shape(bare) != shape(envelope)


@pytest.mark.factory_green_ok(reason="fixture générée d'avance depuis la vraie réponse")
def test_invitation_fixture_carries_consumed_at() -> None:
    element = fixture_of("invitations")["invitations"][0]
    assert "consumed_at" in element
