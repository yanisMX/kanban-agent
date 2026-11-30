"""Ticket 05 : isolation dans le cœur, vue par `/mcp`, le stdio, la route Bearer et l'orchestrateur.

Le proche et ses cartes sont préparés par le cœur sur le fichier de la base, puis `create_app` ou
`create_server` démarre dessus (seam 4). Aucun test n'appelle une méthode humaine de `Board` sans
passer par `_owned`/`_card_call` : la méthode accepte `owner=` après le ticket 05, pas avant.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from api_fakes import ADMIN_EMAIL, MCP_TOKEN, Api, FakeVerifier, running
from mcp.server.mcpserver.exceptions import ToolError
from orchestrator_fakes import PARAMS, make_env, settle

from app.kanban.board import Board
from app.kanban.errors import CardNotFound
from app.kanban.mcp_server import create_server
from app.kanban.model import VerifiedIdentity
from app.kanban.sqlite_store import open_board
from app.orchestrator.profiles import ServerLimits

PROCHE_EMAIL = "proche@example.org"
SIX_TOOLS = {"list_cards", "get_card", "create_card", "update_card", "move_card", "add_comment"}
MCP_HEADERS = {
    "Authorization": f"Bearer {MCP_TOKEN}",
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
}
CARD = {"role": "report", "title": "Carte", "description": "D"}


def owned(method: Callable[..., Any], owner_id: int) -> dict[str, int]:
    """`owner=` si la méthode l'accepte (après le ticket 05) ; rien avant."""
    return {"owner": owner_id} if "owner" in inspect.signature(method).parameters else {}


def new_card(board: Board, owner_id: int, title: str = "Carte", **params: Any) -> int:
    """Crée une carte du compte `owner_id`, puis fixe le propriétaire en SQL (valable avant le 05)."""
    data = {**CARD, "title": title, "params": {**PARAMS, "output_format": "pdf", **params}}
    card = board.create_card("user", data, **owned(board.create_card, owner_id))
    return card.id


def sql(db: Path, query: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    connection = sqlite3.connect(db)
    try:
        rows = connection.execute(query, params).fetchall()
        connection.commit()
        return rows
    finally:
        connection.close()


@dataclass
class World:
    db: Path
    admin_id: int
    proche_id: int
    admin_card: int
    proche_card: int


def prepare(tmp_path: Path, *, status: str = "todo") -> World:
    """Base v4 avec l'administrateur, un proche, une carte de chacun (statut `status`)."""
    db = tmp_path / "kanban.db"
    board = open_board(db, admin_email=ADMIN_EMAIL)
    admin = board.accounts.admin()
    board.accounts.invite(admin.id, PROCHE_EMAIL)
    proche = board.accounts.sign_in(
        VerifiedIdentity(uid="uid-proche", email=PROCHE_EMAIL, email_verified=True), "secret-proche"
    )
    admin_card = new_card(board, admin.id, "Carte de l'administrateur")
    proche_card = new_card(board, proche.id, "Carte du proche")
    board.close()
    sql(db, "UPDATE cards SET owner_id = ? WHERE id = ?", (admin.id, admin_card))
    sql(db, "UPDATE cards SET owner_id = ? WHERE id = ?", (proche.id, proche_card))
    if status != "todo":
        sql(db, "UPDATE cards SET status = ?", (status,))
    return World(db, admin.id, proche.id, admin_card, proche_card)


@contextmanager
def served(tmp_path: Path) -> Iterator[Api]:
    with running(tmp_path, FakeVerifier()) as api:
        yield api


def mcp(api: Api, name: str, arguments: dict[str, Any]) -> tuple[bool, str]:
    """Appel d'outil par `/mcp` avec le jeton MCP : (erreur ?, texte de la réponse)."""
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    }
    response = api.client.post("/mcp", content=json.dumps(body), headers=MCP_HEADERS)
    assert response.status_code == 200, f"/mcp a répondu {response.status_code} : {response.text}"
    result = response.json()["result"]
    return bool(result.get("isError")), str(result["content"][0]["text"])


def card_ids(text: str) -> list[int]:
    return [int(card["id"]) for card in json.loads(text)["cards"]]


def not_found(card_id: int) -> str:
    return f"Carte inconnue : {card_id}."


def refused_as_unknown(api: Api, name: str, card_id: int, arguments: dict[str, Any]) -> None:
    is_error, text = mcp(api, name, {"id": card_id, **arguments})
    assert is_error, f"{name} a accepté la carte {card_id} d'un autre compte : {text[:200]}"
    assert text.endswith(not_found(card_id)), text


# --- /mcp : lecture --------------------------------------------------------------------------


def test_list_cards_by_mcp_returns_no_card_of_a_member(tmp_path: Path) -> None:
    world = prepare(tmp_path)
    with served(tmp_path) as api:
        is_error, text = mcp(api, "list_cards", {})
    assert not is_error
    assert card_ids(text) == [world.admin_card]


def test_list_cards_by_mcp_with_filters_returns_no_card_of_a_member(tmp_path: Path) -> None:
    world = prepare(tmp_path)
    with served(tmp_path) as api:
        is_error, text = mcp(api, "list_cards", {"status": "todo", "role": "report"})
    assert not is_error
    assert card_ids(text) == [world.admin_card]


def test_get_card_of_a_member_is_refused_as_an_unknown_card(tmp_path: Path) -> None:
    world = prepare(tmp_path)
    with served(tmp_path) as api:
        refused_as_unknown(api, "get_card", world.proche_card, {})
        _, unknown = mcp(api, "get_card", {"id": 999})
        _, refused = mcp(api, "get_card", {"id": world.proche_card})
    assert refused.replace(str(world.proche_card), "N") == unknown.replace("999", "N")


@pytest.mark.factory_green_ok(reason="contrôle : l'administrateur lit toujours sa propre carte")
def test_get_card_of_the_administrator_still_works_by_mcp(tmp_path: Path) -> None:
    world = prepare(tmp_path)
    with served(tmp_path) as api:
        is_error, text = mcp(api, "get_card", {"id": world.admin_card})
    assert not is_error
    assert json.loads(text)["id"] == world.admin_card


# --- /mcp : écriture, une action par outil (F-016) ---------------------------------------------


def test_update_card_of_a_member_is_refused_and_changes_nothing(tmp_path: Path) -> None:
    world = prepare(tmp_path)
    with served(tmp_path) as api:
        refused_as_unknown(api, "update_card", world.proche_card, {"changes": {"title": "Piraté"}})
    assert sql(world.db, "SELECT title FROM cards WHERE id = ?", (world.proche_card,)) == [
        ("Carte du proche",)
    ]


def test_move_card_of_a_member_is_refused_and_changes_nothing(tmp_path: Path) -> None:
    world = prepare(tmp_path)
    with served(tmp_path) as api:
        refused_as_unknown(api, "move_card", world.proche_card, {"status": "in_progress"})
    assert sql(world.db, "SELECT status FROM cards WHERE id = ?", (world.proche_card,)) == [("todo",)]


def test_add_comment_on_a_card_of_a_member_is_refused_and_writes_nothing(tmp_path: Path) -> None:
    world = prepare(tmp_path)
    with served(tmp_path) as api:
        refused_as_unknown(api, "add_comment", world.proche_card, {"body": "Intrus"})
    assert sql(world.db, "SELECT COUNT(*) FROM comments WHERE card_id = ?", (world.proche_card,)) == [
        (0,)
    ]


@pytest.mark.factory_green_ok(reason="contrôle : l'administrateur agit toujours sur ses propres cartes")
def test_the_administrator_still_updates_moves_and_comments_his_own_card(tmp_path: Path) -> None:
    world = prepare(tmp_path)
    card = world.admin_card
    with served(tmp_path) as api:
        results = [
            mcp(api, "update_card", {"id": card, "changes": {"title": "Nouveau"}}),
            mcp(api, "add_comment", {"id": card, "body": "Note"}),
            mcp(api, "move_card", {"id": card, "status": "in_progress"}),
        ]
    assert [is_error for is_error, _ in results] == [False, False, False]


@pytest.mark.factory_green_ok(
    reason="la création rattache déjà la carte à l'administrateur (provisoire)"
)
def test_create_card_by_mcp_creates_a_card_of_the_administrator(tmp_path: Path) -> None:
    world = prepare(tmp_path)
    arguments = {**CARD, "params": {**PARAMS, "output_format": "pdf"}}
    with served(tmp_path) as api:
        is_error, text = mcp(api, "create_card", arguments)
    assert not is_error
    created = json.loads(text)["id"]
    assert sql(world.db, "SELECT owner_id FROM cards WHERE id = ?", (created,)) == [(world.admin_id,)]


# --- /mcp : carte supprimée ---------------------------------------------------------------------


def test_a_deleted_card_is_unknown_to_list_cards_and_get_card(tmp_path: Path) -> None:
    world = prepare(tmp_path)
    sql(
        world.db,
        "UPDATE cards SET deleted_at = '2031-03-04T10:00:00+00:00' WHERE id = ?",
        (world.admin_card,),
    )
    with served(tmp_path) as api:
        _, listed = mcp(api, "list_cards", {})
        refused_as_unknown(api, "get_card", world.admin_card, {})
    assert card_ids(listed) == []


def test_a_deleted_card_cannot_be_updated_moved_or_commented(tmp_path: Path) -> None:
    world = prepare(tmp_path)
    sql(
        world.db,
        "UPDATE cards SET deleted_at = '2031-03-04T10:00:00+00:00' WHERE id = ?",
        (world.admin_card,),
    )
    card = world.admin_card
    with served(tmp_path) as api:
        refused_as_unknown(api, "update_card", card, {"changes": {"title": "Zombie"}})
        refused_as_unknown(api, "move_card", card, {"status": "in_progress"})
        refused_as_unknown(api, "add_comment", card, {"body": "Zombie"})


# --- « Terminé » : seul le propriétaire sous `user` ----------------------------------------------


def test_the_administrator_cannot_finish_the_card_of_a_member(tmp_path: Path) -> None:
    world = prepare(tmp_path, status="in_review")
    with served(tmp_path) as api:
        refused_as_unknown(api, "move_card", world.proche_card, {"status": "done"})
    assert sql(world.db, "SELECT status FROM cards WHERE id = ?", (world.proche_card,)) == [
        ("in_review",)
    ]


@pytest.mark.factory_green_ok(reason="contrôle : le propriétaire sous `user` passe sa carte « Terminé »")
def test_the_owner_finishes_his_own_card_by_mcp(tmp_path: Path) -> None:
    world = prepare(tmp_path, status="in_review")
    with served(tmp_path) as api:
        is_error, text = mcp(api, "move_card", {"id": world.admin_card, "status": "done"})
    assert not is_error, text
    assert sql(world.db, "SELECT status FROM cards WHERE id = ?", (world.admin_card,)) == [("done",)]


# --- les six outils restent les six ---------------------------------------------------------------


@pytest.mark.factory_green_ok(
    reason="les six outils de l'étape 4 existent déjà ; le ticket n'en ajoute aucun"
)
def test_the_mcp_tools_are_still_exactly_the_six_and_none_deletes(tmp_path: Path) -> None:
    prepare(tmp_path)
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    with served(tmp_path) as api:
        response = api.client.post("/mcp", content=json.dumps(body), headers=MCP_HEADERS)
    names = {tool["name"] for tool in response.json()["result"]["tools"]}
    assert names == SIX_TOOLS


# --- stdio : même règle, acteur `user` = administrateur ---------------------------------------------


def stdio_server(world: World) -> Any:
    return create_server({"KANBAN_ACTOR": "user", "KANBAN_DB": str(world.db)})


def stdio_call(server: Any, name: str, arguments: dict[str, Any]) -> tuple[str | None, Any]:
    """(message d'erreur ou None, résultat) ; sans `pytest.raises` (F-015)."""
    try:
        result = asyncio.run(server.call_tool(name, arguments))
    except ToolError as error:
        return str(error), None
    return None, result


def stdio_text(result: Any) -> str:
    content = getattr(result, "content", None)
    if content is None:
        content = result[0] if isinstance(result, tuple) else result
    return str(content[0].text)


def test_stdio_list_cards_returns_no_card_of_a_member(tmp_path: Path) -> None:
    world = prepare(tmp_path)
    error, result = stdio_call(stdio_server(world), "list_cards", {})
    assert error is None
    assert card_ids(stdio_text(result)) == [world.admin_card]


def test_stdio_get_card_of_a_member_is_refused_as_an_unknown_card(tmp_path: Path) -> None:
    world = prepare(tmp_path)
    error, _ = stdio_call(stdio_server(world), "get_card", {"id": world.proche_card})
    assert error is not None, "get_card a rendu la carte d'un proche en stdio"
    assert error.endswith(not_found(world.proche_card)), error


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("update_card", {"changes": {"title": "Piraté"}}),
        ("move_card", {"status": "in_progress"}),
        ("add_comment", {"body": "Intrus"}),
    ],
)
def test_stdio_writes_on_a_card_of_a_member_are_refused(
    tmp_path: Path, tool: str, arguments: dict[str, Any]
) -> None:
    world = prepare(tmp_path)
    error, _ = stdio_call(stdio_server(world), tool, {"id": world.proche_card, **arguments})
    assert error is not None, f"{tool} a accepté la carte d'un proche en stdio"
    assert error.endswith(not_found(world.proche_card)), error


@pytest.mark.factory_green_ok(
    reason="la création rattache déjà la carte à l'administrateur (provisoire)"
)
def test_stdio_create_card_creates_a_card_of_the_administrator(tmp_path: Path) -> None:
    world = prepare(tmp_path)
    arguments = {**CARD, "params": {**PARAMS, "output_format": "pdf"}}
    error, result = stdio_call(stdio_server(world), "create_card", arguments)
    assert error is None
    created = json.loads(stdio_text(result))["id"]
    assert sql(world.db, "SELECT owner_id FROM cards WHERE id = ?", (created,)) == [(world.admin_id,)]


# --- route Bearer du livrable -------------------------------------------------------------------


def write_deliverable(tmp_path: Path, card_id: int) -> None:
    folder = tmp_path / "work" / "cards" / str(card_id)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "rapport.pdf").write_bytes(b"%PDF-1.7 contenu")


def test_bearer_deliverable_of_a_member_card_is_404_like_an_unknown_card(tmp_path: Path) -> None:
    world = prepare(tmp_path)
    write_deliverable(tmp_path, world.proche_card)
    headers = {"Authorization": f"Bearer {MCP_TOKEN}"}
    with served(tmp_path) as api:
        refused = api.client.get(f"/cards/{world.proche_card}/deliverable", headers=headers)
        unknown = api.client.get("/cards/999/deliverable", headers=headers)
    assert refused.status_code == 404
    assert refused.json() == unknown.json()


@pytest.mark.factory_green_ok(reason="contrôle : le livrable de l'administrateur reste servi")
def test_bearer_deliverable_of_the_administrator_card_is_served(tmp_path: Path) -> None:
    world = prepare(tmp_path)
    write_deliverable(tmp_path, world.admin_card)
    with served(tmp_path) as api:
        response = api.client.get(
            f"/cards/{world.admin_card}/deliverable", headers={"Authorization": f"Bearer {MCP_TOKEN}"}
        )
    assert response.status_code == 200
    assert response.content == b"%PDF-1.7 contenu"


# --- orchestrateur : il passe le propriétaire de la carte ------------------------------------------


@pytest.mark.factory_green_ok(
    reason="l'orchestrateur traite déjà toutes les cartes ; garde contre un faux `owner`"
)
def test_the_orchestrator_still_runs_the_card_of_a_member_to_review(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    admin = env.board.accounts.admin()
    env.board.accounts.invite(admin.id, PROCHE_EMAIL)
    proche = env.board.accounts.sign_in(
        VerifiedIdentity(uid="uid-proche", email=PROCHE_EMAIL, email_verified=True), "secret-proche"
    )
    card_id = new_card(env.board, proche.id, output_format="md")
    sql(tmp_path / "kanban.db", "UPDATE cards SET owner_id = ? WHERE id = ?", (proche.id, card_id))
    env.board.move_card("user", card_id, "in_progress", **owned(env.board.move_card, proche.id))
    asyncio.run(settle(env))
    card = env.board.get_card("user", card_id, **owned(env.board.get_card, proche.id))
    assert card.status == "in_review"
    assert [comment.author for comment in card.comments][-1] == "reviewer"


# --- création et commentaires automatiques : le propriétaire vient de l'appelant (F-016) ---------


@pytest.mark.factory_green_ok(
    reason="`create_card` accepte déjà `owner=` ; garde contre un rattachement à l'administrateur"
)
def test_a_card_created_for_a_member_belongs_to_the_member_without_any_correction(
    tmp_path: Path,
) -> None:
    db = tmp_path / "kanban.db"
    board = open_board(db, admin_email=ADMIN_EMAIL)
    admin = board.accounts.admin()
    board.accounts.invite(admin.id, PROCHE_EMAIL)
    proche = board.accounts.sign_in(
        VerifiedIdentity(uid="uid-proche", email=PROCHE_EMAIL, email_verified=True), "secret-proche"
    )
    data = {**CARD, "params": {**PARAMS, "output_format": "pdf"}}
    card = board.create_card("user", data, owner=proche.id)
    board.close()
    assert card.owner_id == proche.id
    assert sql(db, "SELECT owner_id FROM cards WHERE id = ?", (card.id,)) == [(proche.id,)]


@pytest.mark.factory_green_ok(
    reason="le plafond commente déjà la carte du proche ; garde contre `owner=None` dans `_comment`"
)
def test_the_orchestrator_writes_its_cap_comment_on_the_card_of_a_member(tmp_path: Path) -> None:
    limits = ServerLimits(max_turns=20, max_budget_usd=0.5, daily_budget_usd=0.07, max_concurrent_runs=1)
    env = make_env(tmp_path, limits=limits)
    admin = env.board.accounts.admin()
    env.board.accounts.invite(admin.id, PROCHE_EMAIL)
    proche = env.board.accounts.sign_in(
        VerifiedIdentity(uid="uid-proche", email=PROCHE_EMAIL, email_verified=True), "secret-proche"
    )
    opened = env.submit()
    member_card = new_card(env.board, proche.id, output_format="md")
    sql(tmp_path / "kanban.db", "UPDATE cards SET owner_id = ? WHERE id = ?", (proche.id, member_card))
    env.board.move_card("user", member_card, "in_progress", owner=proche.id)
    env.board.start_run("triage", opened, "triage", budget_usd=0.05)  # ouverte à la main, jamais close

    asyncio.run(settle(env, 3))

    thread = env.board.get_card("user", member_card, owner=proche.id).comments
    assert [comment.author for comment in thread] == ["triage"]
    assert "Budget du jour atteint" in thread[0].body


# --- Board.list_runs : la carte d'un autre compte est une carte inconnue (critère 14) ---------


@pytest.mark.factory_green_ok(
    reason="comportement existant : `list_runs` passe déjà par `_owned` ; mutation : retirer cet appel"
)
@pytest.mark.parametrize(
    ("asker", "holder"),
    [("proche", "admin"), ("admin", "proche"), ("proche", "autre")],
)
def test_list_runs_on_a_card_of_another_account_is_refused_as_an_unknown_card(
    tmp_path: Path, asker: str, holder: str
) -> None:
    board = open_board(tmp_path / "kanban.db", admin_email=ADMIN_EMAIL)
    try:
        admin = board.accounts.admin()
        ids = {"admin": admin.id}
        for name, email in (("proche", PROCHE_EMAIL), ("autre", "autre@example.org")):
            board.accounts.invite(admin.id, email)
            account = board.accounts.sign_in(
                VerifiedIdentity(uid=f"uid-{name}", email=email, email_verified=True), f"secret-{name}"
            )
            ids[name] = account.id
        card = new_card(board, ids[holder], f"Carte de {holder}")
        board.start_run("triage", card, "triage")
        seen = board.list_runs("user", card, owner=ids[holder])  # le propriétaire la voit
        assert len(seen.runs) == 1
        try:
            board.list_runs("user", card, owner=ids[asker])
        except CardNotFound as error:
            assert str(error) == not_found(card)
            return
        raise AssertionError(f"list_runs a servi les exécutions de la carte {card} d'un autre compte")
    finally:
        board.close()
