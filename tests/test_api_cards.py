"""Ticket 06 des comptes : routes de cartes de `/api`, par `create_app` (seam 1, F-014).

Les comptes, les cartes, les exécutions et les livrables sont préparés par le cœur sur le fichier de la
base avant le démarrage de l'application ; les tests passent ensuite par les routes HTTP seulement. Les
lectures SQL ne prouvent que des propriétés de stockage (propriétaire, rien d'écrit après un refus).

Le proche agit sur la carte de l'administrateur : une route qui oublierait `owner=` (défaut provisoire :
l'administrateur) laisserait passer le proche et rendrait ces tests rouges (F-016).
"""

from __future__ import annotations

import json
import logging
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, get_args

import pytest
from api_fakes import ADMIN_EMAIL, ADMIN_TOKEN, ADMIN_UID, MCP_TOKEN, UNSET, Api, FakeVerifier, running
from orchestrator_fakes import PARAMS, T0, FakeClock
from pydantic import BaseModel

from app.kanban.board import _ACKNOWLEDGE, _MAX_COMMENT, _TRANSITIONS, Board
from app.kanban.model import (
    Depth,
    NewCard,
    OutputFormat,
    ReportParams,
    Role,
    Status,
    TaskType,
    VerifiedIdentity,
)
from app.kanban.sqlite_store import open_board
from app.orchestrator.card_files import LocalCardFiles

PROCHE_EMAIL = "proche@example.org"
AUTRE_EMAIL = "autre@example.org"
SECRETS = {"proche": "secret-du-proche", "autre": "secret-de-l-autre"}
UNKNOWN_ID = 99999
CARD_BODY: dict[str, Any] = {
    "role": "report",
    "title": "Nouvelle carte",
    "description": "Description de la carte",
    "params": PARAMS,
}
IDENTITY_FIELDS = ("author", "owner_id", "actor", "user_id")
MCP_HEADERS = {
    "Authorization": f"Bearer {MCP_TOKEN}",
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
}
DELIVERABLES = {
    "admin": b"# Livrable de l'administrateur\n",
    "proche": b"# Livrable du proche\n",
    "autre": b"# Livrable de l'autre proche\n",
}


@dataclass
class World:
    db: Path
    work: Path
    ids: dict[str, int]  # comptes : admin, proche, autre
    cards: dict[str, int]  # cartes : admin, proche, autre, review (du proche, « En revue »), locked


def sql(db: Path, query: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    connection = sqlite3.connect(db)
    try:
        rows = connection.execute(query, params).fetchall()
        connection.commit()
        return rows
    finally:
        connection.close()


def new_card(board: Board, owner: int, title: str) -> int:
    data = {"role": "report", "title": title, "description": "D", "params": PARAMS}
    return board.create_card("user", data, owner=owner).id


def prepare(tmp_path: Path, clock: FakeClock) -> World:
    """Administrateur, deux proches, une carte chacun, deux cartes de plus au premier proche."""
    db = tmp_path / "kanban.db"
    board = open_board(db, clock=clock, admin_email=ADMIN_EMAIL)
    admin = board.accounts.admin()
    ids = {"admin": admin.id}
    for name, email in (("proche", PROCHE_EMAIL), ("autre", AUTRE_EMAIL)):
        board.accounts.invite(admin.id, email)
        identity = VerifiedIdentity(uid=f"uid-{name}", email=email, email_verified=True)
        ids[name] = board.accounts.sign_in(identity, SECRETS[name]).id
    cards = {
        "admin": new_card(board, ids["admin"], "Carte de l'administrateur"),
        "proche": new_card(board, ids["proche"], "Carte du proche"),
        "autre": new_card(board, ids["autre"], "Carte de l'autre proche"),
        "review": new_card(board, ids["proche"], "Carte du proche en revue"),
        "locked": new_card(board, ids["proche"], "Carte du proche verrouillée"),
    }
    board.add_comment_for("user", cards["proche"], "Note du proche", owner=ids["proche"])
    board.close()
    sql(db, "UPDATE cards SET status = 'in_review', stage = NULL WHERE id = ?", (cards["review"],))
    started = T0.isoformat()
    for kind, status, cost, estimated in (
        ("triage", "success", 0.10, 0),
        ("work", "failed", 0.25, 0),
        ("work", "cancelled", 0.50, 1),
    ):
        sql(
            db,
            "INSERT INTO runs (card_id, kind, status, cost_usd, duration_ms, started_at, ended_at, "
            "cost_estimated) VALUES (?, ?, ?, ?, 1200, ?, ?, ?)",
            (cards["proche"], kind, status, cost, started, started, estimated),
        )
    for name, content in DELIVERABLES.items():
        folder = tmp_path / "work" / "cards" / str(cards[name])
        folder.mkdir(parents=True)
        (folder / "livrable.md").write_bytes(content)
    return World(db, tmp_path / "work", ids, cards)


@pytest.fixture
def verifier() -> FakeVerifier:
    fake = FakeVerifier()
    fake.accept(ADMIN_TOKEN, uid=ADMIN_UID, email=ADMIN_EMAIL)
    return fake


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def world(tmp_path: Path, clock: FakeClock) -> World:
    return prepare(tmp_path, clock)


@pytest.fixture
def api(tmp_path: Path, world: World, verifier: FakeVerifier, clock: FakeClock) -> Iterator[Api]:
    with running(tmp_path, verifier, clock=clock) as api:
        yield api


@pytest.fixture
def sessions(api: Api) -> dict[str, str]:
    return {"admin": api.login(), **SECRETS}


def send(api: Api, secret: str, method: str, path: str, body: Any = UNSET, **kwargs: Any) -> Any:
    return api.call(method, path, secret=secret, json=body, **kwargs)


def assert_error(response: Any, status: int, error: str) -> None:
    assert response.status_code == status, f"{response.status_code} {response.text}"
    assert response.json()["error"] == error, response.text
    assert isinstance(response.json()["detail"], str)


def card_ids(response: Any) -> list[int]:
    assert response.status_code == 200, f"{response.status_code} {response.text}"
    return [int(card["id"]) for card in response.json()["cards"]]


def snapshot(api: Api) -> list[Any]:
    return [
        api.rows("SELECT id, title, status, owner_id FROM cards ORDER BY id"),
        api.rows("SELECT id, card_id, author, body FROM comments ORDER BY id"),
    ]


# --- isolation : une action sur la carte d'un autre compte est une carte inconnue (critère 14) ---

ACTIONS: dict[str, tuple[str, str, Any]] = {
    "read": ("GET", "", UNSET),
    "update": ("PATCH", "", {"title": "Piraté"}),
    "move": ("POST", "/move", {"status": "in_progress"}),
    "comment": ("POST", "/comments", {"body": "Intrus"}),
    "deliverable": ("GET", "/deliverable", UNSET),
}


@pytest.mark.parametrize("action", list(ACTIONS))
@pytest.mark.parametrize(
    ("viewer", "owner"),
    [("proche", "admin"), ("admin", "proche"), ("proche", "autre")],
)
def test_an_action_on_the_card_of_another_account_is_refused_as_an_unknown_card(
    api: Api, world: World, sessions: dict[str, str], viewer: str, owner: str, action: str
) -> None:
    method, suffix, body = ACTIONS[action]
    card_id = world.cards[owner]
    refused = send(api, sessions[viewer], method, f"/api/cards/{card_id}{suffix}", body)
    unknown = send(api, sessions[viewer], method, f"/api/cards/{UNKNOWN_ID}{suffix}", body)
    assert_error(refused, 404, "not_found")
    assert_error(unknown, 404, "not_found")
    expected = {f"Carte inconnue : {card_id}.", "Livrable introuvable."}
    assert refused.json()["detail"] in expected, refused.text
    assert refused.json()["detail"].replace(str(card_id), "N") == unknown.json()["detail"].replace(
        str(UNKNOWN_ID), "N"
    )


def test_refused_writes_on_the_card_of_another_account_write_nothing(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    before = snapshot(api)
    admin_card = world.cards["admin"]
    for method, suffix, body in (ACTIONS["update"], ACTIONS["move"], ACTIONS["comment"]):
        response = send(api, sessions["proche"], method, f"/api/cards/{admin_card}{suffix}", body)
        assert_error(response, 404, "not_found")
        assert response.json()["detail"] == f"Carte inconnue : {admin_card}."
    assert snapshot(api) == before


def test_the_administrator_cannot_finish_the_card_of_a_member(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    review = world.cards["review"]
    response = send(api, sessions["admin"], "POST", f"/api/cards/{review}/move", {"status": "done"})
    assert_error(response, 404, "not_found")
    assert response.json()["detail"] == f"Carte inconnue : {review}."
    assert api.rows("SELECT status FROM cards WHERE id = ?", (review,)) == [("in_review",)]


# --- lister (critères 14, 26) ---


@pytest.mark.parametrize("who", ["admin", "proche", "autre"])
def test_each_account_lists_only_its_own_cards(
    api: Api, world: World, sessions: dict[str, str], who: str
) -> None:
    response = send(api, sessions[who], "GET", "/api/cards")
    expected = {
        "admin": [world.cards["admin"]],
        "proche": [world.cards["proche"], world.cards["review"], world.cards["locked"]],
        "autre": [world.cards["autre"]],
    }
    assert card_ids(response) == expected[who]


def test_listing_filters_by_status_and_role(api: Api, world: World, sessions: dict[str, str]) -> None:
    todo = send(api, sessions["proche"], "GET", "/api/cards?status=todo&role=report")
    assert card_ids(todo) == [world.cards["proche"], world.cards["locked"]]
    review = send(api, sessions["proche"], "GET", "/api/cards?status=in_review")
    assert card_ids(review) == [world.cards["review"]]


@pytest.mark.parametrize("query", ["status=nope", "role=nope"])
def test_a_filter_outside_the_lists_is_refused(api: Api, sessions: dict[str, str], query: str) -> None:
    response = send(api, sessions["proche"], "GET", f"/api/cards?{query}")
    assert_error(response, 422, "invalid_input")


def test_json_responses_carry_no_store_and_nosniff(api: Api, sessions: dict[str, str]) -> None:
    response = send(api, sessions["proche"], "GET", "/api/cards")
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"


# --- lire (story 49) ---


def test_reading_a_card_gives_its_comments_runs_and_total_cost(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    response = send(api, sessions["proche"], "GET", f"/api/cards/{world.cards['proche']}")
    assert response.status_code == 200, response.text
    card = response.json()
    assert card["id"] == world.cards["proche"]
    assert card["title"] == "Carte du proche"
    assert card["status"] == "todo"
    assert card["params"]["subject"] == PARAMS["subject"]
    assert [(c["author"], c["body"]) for c in card["comments"]] == [("user", "Note du proche")]
    runs = card["runs"]
    assert [(r["kind"], r["status"], r["cost_usd"], r["cost_estimated"]) for r in runs] == [
        ("triage", "success", 0.10, False),
        ("work", "failed", 0.25, False),
        ("work", "cancelled", 0.50, True),
    ]
    for run in runs:
        assert {"id", "duration_ms", "started_at", "ended_at"} <= set(run)
        assert run["duration_ms"] == 1200
    assert card["total_cost_usd"] == pytest.approx(0.85)


@pytest.mark.factory_green_ok(
    reason="comportement existant : le total exclut déjà les exécutions en cours"
)
def test_total_cost_ignores_a_run_still_running(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    card = world.cards["proche"]
    sql(
        world.db,
        "INSERT INTO runs (card_id, kind, status, started_at, budget_usd, cost_usd) "
        "VALUES (?, 'work', 'running', ?, 0.5, 0.7)",
        (card, T0.isoformat()),
    )
    response = send(api, sessions["proche"], "GET", f"/api/cards/{card}")
    assert response.status_code == 200, response.text
    assert response.json()["total_cost_usd"] == pytest.approx(0.85)


def test_a_card_without_run_costs_nothing(api: Api, world: World, sessions: dict[str, str]) -> None:
    response = send(api, sessions["admin"], "GET", f"/api/cards/{world.cards['admin']}")
    assert response.status_code == 200, response.text
    assert response.json()["runs"] == []
    assert response.json()["total_cost_usd"] == 0


def test_an_id_beyond_the_integers_of_the_store_is_an_unknown_card(
    api: Api, sessions: dict[str, str]
) -> None:
    huge = "99999999999999999999"
    response = send(api, sessions["proche"], "GET", f"/api/cards/{huge}")
    assert_error(response, 404, "not_found")
    assert response.json()["detail"] == f"Carte inconnue : {huge}."


# --- créer ---


@pytest.mark.parametrize("who", ["admin", "proche"])
def test_a_card_is_created_for_the_account_of_the_session(
    api: Api, world: World, sessions: dict[str, str], who: str
) -> None:
    response = send(api, sessions[who], "POST", "/api/cards", CARD_BODY)
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["title"] == "Nouvelle carte"
    assert created["status"] == "todo"
    owners = api.rows("SELECT owner_id FROM cards WHERE id = ?", (created["id"],))
    assert owners == [(world.ids[who],)]
    assert created["id"] in card_ids(send(api, sessions[who], "GET", "/api/cards"))


def test_a_card_created_on_the_web_is_listed_by_the_mcp_tool(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    created = send(api, sessions["admin"], "POST", "/api/cards", CARD_BODY)
    assert created.status_code == 201, created.text
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "list_cards", "arguments": {}},
    }
    response = api.client.post("/mcp", content=json.dumps(body), headers=MCP_HEADERS)
    text = response.json()["result"]["content"][0]["text"]
    ids = [card["id"] for card in json.loads(text)["cards"]]
    assert ids == [world.cards["admin"], created.json()["id"]]


def test_a_card_without_title_is_refused_and_nothing_is_created(
    api: Api, sessions: dict[str, str]
) -> None:
    before = snapshot(api)
    body = {key: value for key, value in CARD_BODY.items() if key != "title"}
    response = send(api, sessions["proche"], "POST", "/api/cards", body)
    assert_error(response, 422, "invalid_input")
    assert snapshot(api) == before


def test_a_card_with_an_unknown_field_is_refused(api: Api, sessions: dict[str, str]) -> None:
    response = send(api, sessions["proche"], "POST", "/api/cards", {**CARD_BODY, "color": "red"})
    assert_error(response, 422, "invalid_input")


# --- modifier ---


def test_params_are_merged_field_by_field(api: Api, world: World, sessions: dict[str, str]) -> None:
    path = f"/api/cards/{world.cards['proche']}"
    response = send(api, sessions["proche"], "PATCH", path, {"params": {"goal": "Autre objectif"}})
    assert response.status_code == 200, response.text
    params = response.json()["params"]
    assert params["goal"] == "Autre objectif"
    assert params["subject"] == PARAMS["subject"]
    reread = send(api, sessions["proche"], "GET", path).json()
    assert reread["params"]["goal"] == "Autre objectif"
    assert reread["params"]["audience"] == PARAMS["audience"]


def test_a_title_is_changed_by_its_owner(api: Api, world: World, sessions: dict[str, str]) -> None:
    path = f"/api/cards/{world.cards['proche']}"
    response = send(api, sessions["proche"], "PATCH", path, {"title": "Titre neuf"})
    assert response.status_code == 200, response.text
    assert response.json()["title"] == "Titre neuf"


def test_an_unknown_or_forbidden_field_in_an_update_is_refused(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    path = f"/api/cards/{world.cards['proche']}"
    response = send(api, sessions["proche"], "PATCH", path, {"status": "done"})
    assert_error(response, 422, "invalid_input")
    assert api.rows("SELECT status FROM cards WHERE id = ?", (world.cards["proche"],)) == [("todo",)]


def test_an_update_of_a_card_in_review_is_refused(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    path = f"/api/cards/{world.cards['review']}"
    response = send(api, sessions["proche"], "PATCH", path, {"title": "Trop tard"})
    assert_error(response, 422, "edit_refused")


# --- déplacer ---


def test_the_owner_moves_a_card_to_in_progress(api: Api, world: World, sessions: dict[str, str]) -> None:
    path = f"/api/cards/{world.cards['proche']}/move"
    response = send(api, sessions["proche"], "POST", path, {"status": "in_progress"})
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "in_progress"


def test_the_owner_finishes_his_card_in_review(api: Api, world: World, sessions: dict[str, str]) -> None:
    path = f"/api/cards/{world.cards['review']}/move"
    response = send(api, sessions["proche"], "POST", path, {"status": "done"})
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "done"
    assert api.rows("SELECT status FROM cards WHERE id = ?", (world.cards["review"],)) == [("done",)]


def test_a_move_outside_the_transition_table_is_a_conflict(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    path = f"/api/cards/{world.cards['proche']}/move"
    response = send(api, sessions["proche"], "POST", path, {"status": "done"})
    assert_error(response, 409, "transition_refused")
    assert api.rows("SELECT status FROM cards WHERE id = ?", (world.cards["proche"],)) == [("todo",)]


@pytest.mark.parametrize("body", [{"status": "nope"}, {"status": "in_progress", "extra": 1}, {}])
def test_a_malformed_move_is_refused(
    api: Api, world: World, sessions: dict[str, str], body: dict[str, Any]
) -> None:
    path = f"/api/cards/{world.cards['proche']}/move"
    response = send(api, sessions["proche"], "POST", path, body)
    assert_error(response, 422, "invalid_input")


# --- commenter ---


def test_a_comment_is_signed_by_the_session_as_user(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    card = world.cards["proche"]
    response = send(api, sessions["proche"], "POST", f"/api/cards/{card}/comments", {"body": "Merci"})
    assert response.status_code == 201, response.text
    assert response.json()["author"] == "user"
    assert response.json()["body"] == "Merci"
    assert api.rows("SELECT author, body FROM comments WHERE card_id = ? ORDER BY id", (card,)) == [
        ("user", "Note du proche"),
        ("user", "Merci"),
    ]


@pytest.mark.parametrize("body", [{"body": ""}, {"body": "   "}, {"body": 12}, {}])
def test_an_invalid_comment_is_refused(
    api: Api, world: World, sessions: dict[str, str], body: dict[str, Any]
) -> None:
    path = f"/api/cards/{world.cards['proche']}/comments"
    response = send(api, sessions["proche"], "POST", path, body)
    assert_error(response, 422, "invalid_input")


def test_a_comment_is_allowed_on_a_card_locked_by_a_run(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    locked = world.cards["locked"]
    sql(
        world.db,
        "INSERT INTO runs (card_id, kind, status, started_at, budget_usd) "
        "VALUES (?, 'work', 'running', ?, 0.5)",
        (locked, T0.isoformat()),
    )
    response = send(api, sessions["proche"], "POST", f"/api/cards/{locked}/comments", {"body": "Note"})
    assert response.status_code == 201, response.text


@pytest.mark.parametrize(
    ("method", "suffix", "body"),
    [("PATCH", "", {"title": "Neuf"}), ("POST", "/move", {"status": "in_progress"})],
)
def test_a_card_locked_by_a_run_refuses_an_update_and_a_move(
    api: Api,
    world: World,
    sessions: dict[str, str],
    method: str,
    suffix: str,
    body: dict[str, Any],
) -> None:
    locked = world.cards["locked"]
    sql(
        world.db,
        "INSERT INTO runs (card_id, kind, status, started_at, budget_usd) "
        "VALUES (?, 'work', 'running', ?, 0.5)",
        (locked, T0.isoformat()),
    )
    response = send(api, sessions["proche"], method, f"/api/cards/{locked}{suffix}", body)
    assert_error(response, 409, "card_locked")


# --- l'identité vient de la session, jamais du corps (critère 29) ---

WRITES: dict[str, tuple[str, str, dict[str, Any]]] = {
    "create": ("POST", "/api/cards", CARD_BODY),
    "update": ("PATCH", "/api/cards/{id}", {"title": "Piraté"}),
    "move": ("POST", "/api/cards/{id}/move", {"status": "in_progress"}),
    "comment": ("POST", "/api/cards/{id}/comments", {"body": "Intrus"}),
}


@pytest.mark.parametrize("field", IDENTITY_FIELDS)
@pytest.mark.parametrize("write", list(WRITES))
def test_an_identity_field_in_the_body_is_refused_and_nothing_is_written(
    api: Api, world: World, sessions: dict[str, str], write: str, field: str
) -> None:
    method, template, body = WRITES[write]
    path = template.format(id=world.cards["proche"])
    value: Any = world.ids["admin"] if field in ("owner_id", "user_id") else "reviewer"
    before = snapshot(api)
    response = send(api, sessions["proche"], method, path, {**body, field: value})
    assert_error(response, 422, "invalid_input")
    assert field in response.json()["detail"]
    assert snapshot(api) == before


# --- forme des requêtes ---


@pytest.mark.parametrize("content", [b"{not json", b"[1, 2]", b'"texte"', b""])
def test_a_body_that_is_not_a_json_object_is_refused(
    api: Api, world: World, sessions: dict[str, str], content: bytes
) -> None:
    path = f"/api/cards/{world.cards['proche']}/comments"
    response = send(api, sessions["proche"], "POST", path, content=content)
    assert_error(response, 422, "invalid_input")


@pytest.mark.factory_green_ok(
    reason="existant : `_read_object` attrape `RecursionError` ; mutation : ne garder que `ValueError`"
)
def test_a_deeply_nested_json_body_is_refused_with_422_and_no_error_trace(
    api: Api, sessions: dict[str, str], caplog: pytest.LogCaptureFixture
) -> None:
    nested = b"[" * 100_000
    assert len(nested) < 256 * 1024
    with caplog.at_level(logging.ERROR):
        response = send(api, sessions["proche"], "POST", "/api/cards", content=nested)
    assert_error(response, 422, "invalid_input")
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]


def test_a_body_over_256_kib_is_refused_with_413(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    card = world.cards["proche"]
    huge = {"body": "x" * (256 * 1024 + 1)}
    response = send(api, sessions["proche"], "POST", f"/api/cards/{card}/comments", huge)
    assert_error(response, 413, "payload_too_large")
    assert api.rows("SELECT COUNT(*) FROM comments WHERE card_id = ?", (card,)) == [(1,)]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("PUT", "/api/cards"),
        ("PUT", "/api/cards/{id}"),
        ("POST", "/api/meta"),
        ("GET", "/api/cards/{id}/move"),
    ],
)
def test_a_method_the_route_does_not_offer_gives_405(
    api: Api, world: World, sessions: dict[str, str], method: str, path: str
) -> None:
    response = send(api, sessions["proche"], method, path.format(id=world.cards["proche"]))
    assert_error(response, 405, "method_not_allowed")


# --- le livrable par le cookie (story 50) ---


@pytest.mark.parametrize("who", ["admin", "proche"])
def test_the_owner_downloads_the_deliverable_with_his_cookie(
    api: Api, world: World, sessions: dict[str, str], who: str
) -> None:
    response = send(api, sessions[who], "GET", f"/api/cards/{world.cards[who]}/deliverable")
    assert response.status_code == 200, f"{response.status_code} {response.text}"
    assert response.content == DELIVERABLES[who]
    assert response.headers["content-type"] == "text/markdown; charset=utf-8"
    assert (
        response.headers["content-disposition"] == f'attachment; filename="carte-{world.cards[who]}.md"'
    )
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"


def test_a_missing_deliverable_is_a_json_not_found(
    api: Api, world: World, sessions: dict[str, str]
) -> None:
    folder = world.work / "cards" / str(world.cards["proche"])
    (folder / "livrable.md").unlink()
    response = send(api, sessions["proche"], "GET", f"/api/cards/{world.cards['proche']}/deliverable")
    assert_error(response, 404, "not_found")
    assert response.json()["detail"] != "Route inconnue."


# --- `GET /api/meta` : les listes du modèle, lues dans le code (critère 27, F-018) ---


def max_length(model: type[BaseModel], name: str) -> int:
    for item in model.model_fields[name].metadata:
        limit = getattr(item, "max_length", None)
        if limit is not None:
            return int(limit)
    raise AssertionError(f"pas de max_length sur {name}")


def exclusive_minimum(model: type[BaseModel], name: str) -> float:
    for item in model.model_fields[name].metadata:
        limit = getattr(item, "gt", None)
        if limit is not None:
            return float(limit)
    raise AssertionError(f"pas de gt sur {name}")


def test_meta_gives_the_closed_lists_transitions_and_bounds_of_the_model(
    api: Api, sessions: dict[str, str]
) -> None:
    response = send(api, sessions["proche"], "GET", "/api/meta")
    assert response.status_code == 200, f"{response.status_code} {response.text}"
    meta = response.json()
    assert meta["roles"] == list(get_args(Role))
    assert meta["statuses"] == list(get_args(Status))
    assert meta["task_types"] == list(get_args(TaskType))
    assert meta["depths"] == list(get_args(Depth))
    assert meta["output_formats"] == list(get_args(OutputFormat))
    assert meta["transitions"] == {status: list(targets) for status, targets in _TRANSITIONS.items()}
    assert meta["acknowledge"] == list(_ACKNOWLEDGE)
    assert meta["limits"] == {
        "title_max_length": max_length(NewCard, "title"),
        "description_max_length": max_length(NewCard, "description"),
        "comment_max_length": _MAX_COMMENT,
        "workflow_override_max_length": max_length(NewCard, "workflow_override"),
        "subject_max_length": max_length(ReportParams, "subject"),
        "goal_max_length": max_length(ReportParams, "goal"),
        "audience_max_length": max_length(ReportParams, "audience"),
        "max_budget_usd_exclusive_minimum": exclusive_minimum(NewCard, "max_budget_usd"),
    }


# --- erreur imprévue : 500 générique et trace `ERROR` (critère 28) ---


def boom(*_args: Any, **_kwargs: Any) -> Any:
    raise RuntimeError("detail-interne-secret")


def assert_generic_500(response: Any, caplog: pytest.LogCaptureFixture) -> None:
    assert response.status_code == 500, f"{response.status_code} {response.text}"
    assert response.json()["error"] == "internal_error"
    assert "detail-interne-secret" not in response.text
    assert "RuntimeError" not in response.text
    errors = [r for r in caplog.records if r.levelno == logging.ERROR and r.exc_info]
    assert errors, "aucune trace ERROR avec la pile"


def test_an_unexpected_error_of_the_files_gives_a_generic_500_and_an_error_trace(
    api: Api,
    world: World,
    sessions: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(LocalCardFiles, "deliverable", boom)
    with caplog.at_level(logging.ERROR):
        response = send(
            api, sessions["proche"], "GET", f"/api/cards/{world.cards['proche']}/deliverable"
        )
    assert_generic_500(response, caplog)


def test_an_unexpected_error_of_the_board_gives_a_generic_500_and_an_error_trace(
    api: Api,
    sessions: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(Board, "list_cards", boom)
    with caplog.at_level(logging.ERROR):
        response = send(api, sessions["proche"], "GET", "/api/cards")
    assert_generic_500(response, caplog)
