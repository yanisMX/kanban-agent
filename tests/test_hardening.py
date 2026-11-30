"""Ticket 13 des comptes : durcissement (signatures, adresses ASCII, rôle avant corps, facturation).

Seams : le cœur sur un fichier (`open_board`) pour les signatures, `create_app(..., verifier=)` pour les
refus de l'entrée exposée (F-014), `Orchestrator.reconcile_once` pour la clé absente.
"""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, cast

import pytest
from api_fakes import ADMIN_EMAIL, ADMIN_TOKEN, ADMIN_UID, Api, FakeVerifier, running
from orchestrator_fakes import FakeClock, make_env, settle

from app.kanban.accounts import normalize_email
from app.kanban.board import Board
from app.kanban.errors import InvalidInput
from app.kanban.sqlite_store import open_board
from app.orchestrator.deliverable_http import deliverable_app, serve_deliverable
from app.orchestrator.profiles import BillingCredentials
from app.orchestrator.sdk_runner import SdkRunner

KELVIN_EMAIL = "Kevin@example.org"  # le signe Kelvin se met en minuscule en « k » ASCII
KELVIN_ASCII = "kevin@example.org"
PROCHE_EMAIL = "proche@example.org"
PROCHE_TOKEN = "firebase-token-proche"
KELVIN_TOKEN = "firebase-token-kelvin"
CARD = {
    "role": "report",
    "title": "Carte",
    "description": "D",
    "params": {
        "task_type": "benchmark",
        "subject": "Sujet",
        "goal": "But",
        "audience": "Équipe",
        "depth": "summary",
        "output_format": "pdf",
    },
}


def refuses_with(call: Callable[[], object], *errors: type[Exception]) -> None:
    """Réussit si `call` lève l'une des erreurs ; sinon assertion (F-015)."""
    try:
        call()
    except errors:
        return
    except Exception as error:
        raise AssertionError(f"erreur inattendue : {type(error).__name__} {error}") from error
    raise AssertionError("aucun refus")


# --- `owner=` obligatoire dans le cœur (critères 1, 2, 3) --------------------

HUMAN_CALLS: list[tuple[str, tuple[Any, ...]]] = [
    ("create_card", ("user", CARD)),
    ("list_cards", ("user",)),
    ("get_card", ("user", 1)),
    ("update_card", ("user", 1, {"title": "Nouveau"})),
    ("move_card", ("user", 1, "in_progress")),
    ("add_comment", ("user", 1, "Bonjour")),
    ("list_runs", ("user", 1)),
    ("delete_card", ("user", 1)),
]


@pytest.mark.parametrize(("method", "args"), HUMAN_CALLS, ids=[name for name, _ in HUMAN_CALLS])
def test_a_human_method_without_owner_raises_type_error(method: str, args: tuple[Any, ...]) -> None:
    board = open_board(":memory:")
    board.create_card("user", CARD, owner=board.accounts.admin().id)
    refuses_with(lambda: getattr(board, method)(*args), TypeError)


@pytest.mark.parametrize(("method", "args"), HUMAN_CALLS, ids=[name for name, _ in HUMAN_CALLS])
def test_a_human_method_without_owner_leaves_the_board_unchanged(
    method: str, args: tuple[Any, ...]
) -> None:
    board = open_board(":memory:")
    admin = board.accounts.admin().id
    board.create_card("user", CARD, owner=admin)
    before = board.get_card("user", 1, owner=admin).model_dump()
    count = len(board.list_cards("user", owner=admin))
    refuses_with(lambda: getattr(board, method)(*args), TypeError)
    assert board.get_card("user", 1, owner=admin).model_dump() == before
    assert len(board.list_cards("user", owner=admin)) == count


def test_add_comment_for_no_longer_exists() -> None:
    assert not hasattr(Board, "add_comment_for")


def test_add_comment_takes_the_owner_by_keyword_for_every_adapter() -> None:
    parameters = inspect.signature(Board.add_comment).parameters
    assert "owner" in parameters
    assert parameters["owner"].kind is inspect.Parameter.KEYWORD_ONLY
    assert parameters["owner"].default is inspect.Parameter.empty


def test_add_comment_writes_on_the_card_of_the_given_owner() -> None:
    board = open_board(":memory:")
    admin = board.accounts.admin().id
    card = board.create_card("user", CARD, owner=admin)
    try:
        comment = board.add_comment("user", card.id, "Bonjour", owner=admin)  # type: ignore[call-arg]
    except TypeError as error:
        raise AssertionError(f"add_comment n'accepte pas owner : {error}") from error
    assert comment.body == "Bonjour"
    assert [c.body for c in board.get_card("user", card.id, owner=admin).comments] == ["Bonjour"]


@pytest.mark.parametrize("owner", ["1", True, 1.0, 1.5, None, [1]], ids=repr)
def test_list_cards_refuses_an_owner_that_is_not_an_int(owner: Any) -> None:
    board = open_board(":memory:")
    board.create_card("user", CARD, owner=board.accounts.admin().id)
    refuses_with(lambda: board.list_cards("user", owner=owner), InvalidInput, TypeError)


@pytest.mark.factory_green_ok(reason="un int valide est déjà accepté ; garde contre un refus trop large")
def test_list_cards_accepts_an_int_owner() -> None:
    board = open_board(":memory:")
    admin = board.accounts.admin().id
    board.create_card("user", CARD, owner=admin)
    assert [card.title for card in board.list_cards("user", owner=admin)] == ["Carte"]


def test_deliverable_app_without_owner_raises_type_error() -> None:
    board = open_board(":memory:")
    build = cast(Any, deliverable_app)
    refuses_with(lambda: build(board, cast(Any, None)), TypeError)


@pytest.mark.factory_green_ok(
    reason="`owner` est déjà un argument nommé sans défaut de serve_deliverable"
)
def test_serve_deliverable_without_owner_raises_type_error() -> None:
    board = open_board(":memory:")
    serve = cast(Any, serve_deliverable)
    refuses_with(lambda: serve(board, cast(Any, None), 1), TypeError)


# --- Adresse ASCII seulement (critère 5) --------------------

NON_ASCII = [KELVIN_EMAIL, "andré@example.org", "user@exämple.org", "İ@example.org", "ａ@example.org"]


@pytest.mark.parametrize(
    "address", NON_ASCII, ids=["kelvin", "accent", "domaine", "i-point", "pleine-chasse"]
)
def test_normalize_email_refuses_a_non_ascii_address(address: str) -> None:
    refuses_with(lambda: normalize_email(address), InvalidInput)


@pytest.mark.factory_green_ok(
    reason="la normalisation ASCII existe déjà ; garde contre un refus trop large"
)
def test_normalize_email_still_lowercases_and_trims_an_ascii_address() -> None:
    assert normalize_email("  Proche@Example.ORG ") == PROCHE_EMAIL


@pytest.fixture
def verifier() -> FakeVerifier:
    fake = FakeVerifier()
    fake.accept(ADMIN_TOKEN, uid=ADMIN_UID, email=ADMIN_EMAIL)
    fake.accept(PROCHE_TOKEN, uid="uid-proche", email=PROCHE_EMAIL)
    fake.accept(KELVIN_TOKEN, uid="uid-kelvin", email=KELVIN_EMAIL)
    return fake


@pytest.fixture
def api(tmp_path: Path, verifier: FakeVerifier) -> Iterator[Api]:
    with running(tmp_path, verifier, clock=FakeClock()) as api:
        yield api


def invite(api: Api, admin: str, email: str) -> Any:
    return api.call("POST", "/api/admin/invitations", secret=admin, json={"email": email})


def test_the_session_route_refuses_a_kelvin_address_that_matches_an_ascii_invitation(api: Api) -> None:
    admin = api.login()
    assert invite(api, admin, KELVIN_ASCII).status_code == 201
    response = api.call("POST", "/api/session", json={"id_token": KELVIN_TOKEN})
    assert 400 <= response.status_code < 500, f"{response.status_code} {response.text}"
    assert response.headers.get_list("set-cookie") == []
    assert api.rows("SELECT COUNT(*) FROM users") == [(1,)]
    assert api.rows("SELECT COUNT(*) FROM sessions") == [(1,)]
    assert api.rows("SELECT consumed_at FROM invitations") == [(None,)]


@pytest.mark.factory_green_ok(
    reason="une adresse ASCII invitée se connecte déjà ; contrôle du test Kelvin"
)
def test_the_session_route_still_accepts_the_ascii_address_of_an_invitation(
    api: Api, verifier: FakeVerifier
) -> None:
    verifier.accept("firebase-token-kevin", uid="uid-kevin", email=KELVIN_ASCII)
    admin = api.login()
    assert invite(api, admin, KELVIN_ASCII).status_code == 201
    response = api.call("POST", "/api/session", json={"id_token": "firebase-token-kevin"})
    assert response.status_code == 200, f"{response.status_code} {response.text}"
    assert api.rows("SELECT COUNT(*) FROM users") == [(2,)]


@pytest.mark.parametrize("address", [KELVIN_EMAIL, "andré@example.org"], ids=["kelvin", "accent"])
def test_the_invitation_route_refuses_a_non_ascii_address_with_422(api: Api, address: str) -> None:
    admin = api.login()
    response = invite(api, admin, address)
    assert response.status_code == 422, f"{response.status_code} {response.text}"
    assert response.json()["error"] == "invalid_input"
    assert api.rows("SELECT COUNT(*) FROM invitations") == [(0,)]


# --- Rôle vérifié avant la lecture du corps (critère 7) --------------------

BIG = b'{"email": "' + b"a" * 300_000 + b'"}'
INVALID_REQUESTS: list[Any] = [
    ("POST", "/api/admin/invitations", {"json": {"email": 12}}, "email-entier"),
    ("POST", "/api/admin/invitations", {"json": {}}, "invitation-vide"),
    (
        "POST",
        "/api/admin/invitations",
        {"json": {"email": "a@b.co", "x": 1}},
        "invitation-champ-inconnu",
    ),
    ("POST", "/api/admin/invitations", {"json": {"email": KELVIN_EMAIL}}, "invitation-non-ascii"),
    ("POST", "/api/admin/invitations", {"content": b"{"}, "invitation-json-cassé"),
    ("POST", "/api/admin/invitations", {"content": b"[]"}, "invitation-liste"),
    ("POST", "/api/admin/invitations", {"content": BIG}, "invitation-trop-grosse"),
    ("PATCH", "/api/admin/users/1", {"json": {"role": "admin"}}, "compte-role"),
    ("PATCH", "/api/admin/users/1", {"json": {}}, "compte-vide"),
    ("PATCH", "/api/admin/users/1", {"json": {"daily_budget_usd": True}}, "compte-booléen"),
    ("PATCH", "/api/admin/users/1", {"content": b"pas du json"}, "compte-json-cassé"),
    ("PATCH", "/api/admin/users/1", {"content": BIG}, "compte-trop-gros"),
    ("PATCH", "/api/admin/settings", {"json": {"x": 1}}, "plafond-champ-inconnu"),
    ("PATCH", "/api/admin/settings", {"json": {"api_key_daily_budget_usd": "1"}}, "plafond-texte"),
    ("PATCH", "/api/admin/settings", {"content": b"pas du json"}, "plafond-json-cassé"),
    ("PATCH", "/api/admin/settings", {"content": BIG}, "plafond-trop-gros"),
]


ALREADY_403 = {"invitation-non-ascii", "compte-vide", "compte-booléen", "plafond-texte"}
GREEN = pytest.mark.factory_green_ok(
    reason="le cœur vérifie déjà le rôle avant ce corps ; garde de l'ordre"
)


@pytest.mark.parametrize(
    ("method", "path", "options"),
    [
        pytest.param(m, p, o, id=i, marks=[GREEN] if i in ALREADY_403 else [])
        for m, p, o, i in INVALID_REQUESTS
    ],
)
def test_a_member_gets_403_admin_only_even_with_an_invalid_body(
    api: Api, method: str, path: str, options: dict[str, Any]
) -> None:
    admin = api.login()
    assert invite(api, admin, PROCHE_EMAIL).status_code == 201
    member = api.login(PROCHE_TOKEN)
    response = api.call(method, path, secret=member, **options)
    assert response.status_code == 403, f"{response.status_code} {response.text[:200]}"
    assert response.json()["error"] == "admin_only"


# --- Facturation : source vide, clé absente (critère 9) --------------------


@pytest.mark.factory_green_ok(
    reason="l'administrateur sans jeton finit déjà en Échec error ; garde de la chaîne"
)
def test_an_admin_card_without_subscription_token_ends_in_failure_error(tmp_path: Path) -> None:
    calls: list[Any] = []

    async def query(**kwargs: Any) -> Any:
        calls.append(kwargs)
        return
        yield

    runner = SdkRunner(credentials=BillingCredentials(subscription_token="", api_key="cle"), query=query)
    env = make_env(tmp_path, cast(Any, runner))
    card_id = env.submit()
    asyncio.run(settle(env, passes=2))
    card = env.board.get_card("user", card_id, owner=env.board.accounts.admin().id)
    assert card.failed is True
    assert card.failure_reason == "error"
    assert calls == []
