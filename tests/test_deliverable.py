"""Ticket 08 : la route du livrable par l'application composée (seam 7), entrée exposée (F-014)."""

import asyncio
import os
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from orchestrator_fakes import FakeClock, FakeRunner
from starlette.testclient import TestClient

from app.kanban.sqlite_store import open_board
from app.orchestrator.card_files import LocalCardFiles
from app.server import create_app

PUBLIC_HOST = "2-29-182-174.sslip.io"
TOKENS = {
    "KANBAN_TOKEN_USER": "u" * 16 + "-user-token-" + "1" * 16,
    "KANBAN_TOKEN_TRIAGE": "t" * 16 + "-triage-token-" + "2" * 16,
    "KANBAN_TOKEN_WORKER": "w" * 16 + "-worker-token-" + "3" * 16,
    "KANBAN_TOKEN_REVIEWER": "r" * 16 + "-reviewer-token-" + "4" * 16,
}
PARAMS = {
    "task_type": "benchmark",
    "subject": "Hébergeurs VPS européens",
    "goal": "Choisir un hébergeur",
    "audience": "Équipe technique",
    "depth": "summary",
    "output_format": "pdf",
}
CONTENT_TYPES = {
    "md": "text/markdown; charset=utf-8",
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
USER = {"Authorization": f"Bearer {TOKENS['KANBAN_TOKEN_USER']}", "Host": PUBLIC_HOST}


def server_env(tmp_path: Path) -> dict[str, str]:
    return {
        **TOKENS,
        "KANBAN_DB": str(tmp_path / "kanban.db"),
        "DOMAIN": PUBLIC_HOST,
        "WORK_ROOT": str(tmp_path / "work"),
        "ADMIN_EMAIL": "admin@example.org",
        "FIREBASE_PROJECT_ID": "kanban-test",
        "FIREBASE_API_KEY": "cle-firebase-de-test",
    }


def build_app(tmp_path: Path) -> Any:
    """Application composée avec faux lanceur et horloge ; un refus d'argument = test rouge."""
    options: dict[str, Any] = {"runner": FakeRunner(), "clock": FakeClock()}
    try:
        return create_app(server_env(tmp_path), **options)
    except TypeError as exc:
        raise AssertionError(f"create_app n'accepte pas encore runner et clock : {exc}") from None


def seed_card(tmp_path: Path, output_format: str = "pdf") -> int:
    board = open_board(tmp_path / "kanban.db")
    card = board.create_card(
        "user",
        {
            "role": "report",
            "title": "Carte",
            "description": "D",
            "params": {**PARAMS, "output_format": output_format},
        },
        owner=board.accounts.admin().id,
    )
    board.close()
    return card.id


def write_deliverable(tmp_path: Path, card_id: int, name: str, content: bytes) -> Path:
    folder = tmp_path / "work" / "cards" / str(card_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_bytes(content)
    return path


def served_name(fmt: str) -> str:
    """Nom du fichier servi : `livrable.md` (dérivé) pour md, `rapport.<fmt>` sinon (story 38)."""
    return "livrable.md" if fmt == "md" else f"rapport.{fmt}"


@pytest.mark.parametrize("path", ["/cards/1/deliverable", "/cards/999/deliverable"])
def test_deliverable_without_token_is_401_even_for_an_unknown_card(tmp_path: Path, path: str) -> None:
    seed_card(tmp_path)
    with TestClient(build_app(tmp_path)) as client:
        response = client.get(path, headers={"Host": PUBLIC_HOST})
    assert response.status_code == 401


def test_deliverable_with_a_retired_actor_token_is_401(tmp_path: Path) -> None:
    card_id = seed_card(tmp_path)
    write_deliverable(tmp_path, card_id, "rapport.pdf", b"%PDF-1.7 contenu")
    with TestClient(build_app(tmp_path)) as client:
        statuses = [
            client.get(
                f"/cards/{card_id}/deliverable",
                headers={"Authorization": f"Bearer {TOKENS[name]}", "Host": PUBLIC_HOST},
            ).status_code
            for name in ("KANBAN_TOKEN_TRIAGE", "KANBAN_TOKEN_WORKER", "KANBAN_TOKEN_REVIEWER")
        ]
    assert statuses == [401, 401, 401]


def test_post_without_token_is_401_before_405(tmp_path: Path) -> None:
    card_id = seed_card(tmp_path)
    with TestClient(build_app(tmp_path)) as client:
        response = client.post(f"/cards/{card_id}/deliverable", headers={"Host": PUBLIC_HOST})
    assert response.status_code == 401


@pytest.mark.parametrize("method", ["post", "put", "delete", "patch"])
def test_other_methods_with_token_are_405_with_allow_get(tmp_path: Path, method: str) -> None:
    card_id = seed_card(tmp_path)
    write_deliverable(tmp_path, card_id, "rapport.pdf", b"%PDF-1.7 contenu")
    with TestClient(build_app(tmp_path)) as client:
        response = client.request(method, f"/cards/{card_id}/deliverable", headers=USER)
    assert response.status_code == 405
    assert response.headers.get("allow") == "GET"


@pytest.mark.factory_green_ok(
    reason="pdf et docx : comportement existant inchangé ; seul le cas md (livrable.md) est rouge"
)
@pytest.mark.parametrize("fmt", ["md", "pdf", "docx"])
def test_deliverable_is_served_as_an_attachment_with_its_type(tmp_path: Path, fmt: str) -> None:
    card_id = seed_card(tmp_path, fmt)
    content = b"contenu du livrable \x00\x01 binaire"
    write_deliverable(tmp_path, card_id, served_name(fmt), content)
    with TestClient(build_app(tmp_path)) as client:
        response = client.get(f"/cards/{card_id}/deliverable", headers=USER)
    assert response.status_code == 200
    assert response.content == content
    assert response.headers["content-type"] == CONTENT_TYPES[fmt]
    assert response.headers["content-disposition"] == f'attachment; filename="carte-{card_id}.{fmt}"'
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"


def test_unknown_card_is_404(tmp_path: Path) -> None:
    seed_card(tmp_path)
    with TestClient(build_app(tmp_path)) as client:
        response = client.get("/cards/999/deliverable", headers=USER)
    assert response.status_code == 404
    assert response.json() == {"detail": "Livrable introuvable."}


@pytest.mark.parametrize("card_id", [2**63, 99999999999999999999999])
def test_a_card_id_out_of_range_is_404_not_500(tmp_path: Path, card_id: int) -> None:
    seed_card(tmp_path)
    with TestClient(build_app(tmp_path), raise_server_exceptions=False) as client:
        response = client.get(f"/cards/{card_id}/deliverable", headers=USER)
    assert response.status_code == 404
    assert response.json() == {"detail": "Livrable introuvable."}


def test_card_without_deliverable_is_404(tmp_path: Path) -> None:
    card_id = seed_card(tmp_path)
    with TestClient(build_app(tmp_path)) as client:
        response = client.get(f"/cards/{card_id}/deliverable", headers=USER)
    assert response.status_code == 404
    assert response.json() == {"detail": "Livrable introuvable."}


def test_a_deliverable_of_another_format_is_not_served(tmp_path: Path) -> None:
    card_id = seed_card(tmp_path, "pdf")
    write_deliverable(tmp_path, card_id, "rapport.md", b"# autre format")
    with TestClient(build_app(tmp_path)) as client:
        response = client.get(f"/cards/{card_id}/deliverable", headers=USER)
    assert response.status_code == 404


def test_no_query_parameter_changes_what_is_served(tmp_path: Path) -> None:
    card_id = seed_card(tmp_path, "md")
    write_deliverable(tmp_path, card_id, "livrable.md", b"# le livrable")
    secret = tmp_path / "secret.txt"
    secret.write_text("marqueur-secret", encoding="utf-8")
    with TestClient(build_app(tmp_path)) as client:
        response = client.get(
            f"/cards/{card_id}/deliverable",
            params={"path": str(secret), "file": "../../secret.txt", "fmt": "pdf"},
            headers=USER,
        )
    assert response.status_code == 200
    assert response.content == b"# le livrable"


@pytest.mark.factory_green_ok(
    reason="caractérisation : la route refuse déjà un lien ; cible livrable.md (story 38)"
)
def test_a_symlinked_deliverable_pointing_outside_is_404(tmp_path: Path) -> None:
    card_id = seed_card(tmp_path, "md")
    secret = tmp_path / "secret.txt"
    secret.write_text("marqueur-secret", encoding="utf-8")
    folder = tmp_path / "work" / "cards" / str(card_id)
    folder.mkdir(parents=True)
    (folder / "livrable.md").symlink_to(secret)
    with TestClient(build_app(tmp_path)) as client:
        response = client.get(f"/cards/{card_id}/deliverable", headers=USER)
    assert response.status_code == 404
    assert "marqueur-secret" not in response.text


def swap_after_check(monkeypatch: pytest.MonkeyPatch, swap: Callable[[Path], None]) -> None:
    """Le contrôle de `deliverable` passe sur le fichier régulier, puis `swap` le remplace."""
    original = LocalCardFiles.deliverable

    def checked_then_swapped(self: LocalCardFiles, card_id: int, fmt: Any) -> Path | None:
        path = original(self, card_id, fmt)
        if path is not None:
            swap(path)
        return path

    monkeypatch.setattr(LocalCardFiles, "deliverable", checked_then_swapped)


@pytest.mark.factory_green_ok(
    reason="la route refuse déjà un lien posé après le contrôle ; md cible livrable.md"
)
@pytest.mark.parametrize("fmt", ["md", "pdf", "docx"])
def test_a_deliverable_replaced_by_a_link_after_the_check_is_404(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fmt: str
) -> None:
    card_id = seed_card(tmp_path, fmt)
    write_deliverable(tmp_path, card_id, served_name(fmt), b"contenu regulier")
    secret = tmp_path / "secret.txt"
    secret.write_text("marqueur-course", encoding="utf-8")

    def swap(path: Path) -> None:
        path.unlink()
        path.symlink_to(secret)

    swap_after_check(monkeypatch, swap)
    with TestClient(build_app(tmp_path), raise_server_exceptions=False) as client:
        response = client.get(f"/cards/{card_id}/deliverable", headers=USER)
    assert response.status_code == 404
    assert "marqueur-course" not in response.text
    assert response.json() == {"detail": "Livrable introuvable."}


@pytest.mark.factory_green_ok(
    reason="caractérisation : la route refuse déjà un dossier ; cible livrable.md (story 38)"
)
def test_a_deliverable_replaced_by_a_directory_after_the_check_is_404(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    card_id = seed_card(tmp_path, "md")
    write_deliverable(tmp_path, card_id, "livrable.md", b"contenu regulier")

    def swap(path: Path) -> None:
        path.unlink()
        path.mkdir()

    swap_after_check(monkeypatch, swap)
    with TestClient(build_app(tmp_path), raise_server_exceptions=False) as client:
        response = client.get(f"/cards/{card_id}/deliverable", headers=USER)
    assert response.status_code == 404
    assert response.json() == {"detail": "Livrable introuvable."}


@pytest.mark.factory_green_ok(
    reason="le code livré ouvre déjà avec O_NONBLOCK ; le test garde ce drapeau contre un blocage"
)
def test_a_deliverable_replaced_by_a_fifo_after_the_check_is_404_without_blocking(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    card_id = seed_card(tmp_path, "md")
    write_deliverable(tmp_path, card_id, "livrable.md", b"contenu regulier")
    fifo_paths: list[Path] = []

    def swap(path: Path) -> None:
        path.unlink()
        os.mkfifo(path)
        fifo_paths.append(path)

    swap_after_check(monkeypatch, swap)
    outcome: list[Any] = []

    def request() -> None:
        with TestClient(build_app(tmp_path), raise_server_exceptions=False) as client:
            outcome.append(client.get(f"/cards/{card_id}/deliverable", headers=USER))

    worker = threading.Thread(target=request, daemon=True)
    worker.start()
    worker.join(timeout=5)
    if worker.is_alive():
        # Libère l'ouverture bloquée pour que le fil se termine, puis échoue.
        release = os.open(fifo_paths[0], os.O_RDWR | os.O_NONBLOCK)
        os.close(release)
        worker.join(timeout=5)
        raise AssertionError("la route reste bloquée sur un FIFO")
    response = outcome[0]
    assert response.status_code == 404
    assert response.json() == {"detail": "Livrable introuvable."}


@pytest.mark.factory_green_ok(
    reason="FileResponse sert déjà un gros fichier entier ; garde le flux par morceaux"
)
def test_a_large_deliverable_is_served_whole_with_its_length(tmp_path: Path) -> None:
    card_id = seed_card(tmp_path, "pdf")
    content = bytes(range(256)) * 1200  # plus de 64 Kio : plusieurs morceaux
    write_deliverable(tmp_path, card_id, "rapport.pdf", content)
    with TestClient(build_app(tmp_path)) as client:
        response = client.get(f"/cards/{card_id}/deliverable", headers=USER)
    assert response.status_code == 200
    assert response.content == content
    assert response.headers["content-length"] == str(len(content))


@pytest.mark.factory_green_ok(reason="un livrable vide est déjà servi tel quel ; garde la longueur 0")
def test_an_empty_deliverable_is_served_empty(tmp_path: Path) -> None:
    card_id = seed_card(tmp_path, "md")
    write_deliverable(tmp_path, card_id, "livrable.md", b"")
    with TestClient(build_app(tmp_path)) as client:
        response = client.get(f"/cards/{card_id}/deliverable", headers=USER)
    assert response.status_code == 200
    assert response.content == b""


# --- étape 4, ticket 05 : le livrable md est `livrable.md`, dérivé de `rapport.md` (story 38) ---

CHART_REPORT = """# Rapport

```chart
{"type": "bar", "title": "Prix", "labels": ["A", "B"], "series": [{"name": "2026", "values": [5, 7]}]}
```
"""


def test_a_md_card_with_only_rapport_md_has_no_deliverable(tmp_path: Path) -> None:
    card_id = seed_card(tmp_path, "md")
    write_deliverable(tmp_path, card_id, "rapport.md", b"# source de l'agent, jamais servie")
    with TestClient(build_app(tmp_path)) as client:
        response = client.get(f"/cards/{card_id}/deliverable", headers=USER)
    assert response.status_code == 404
    assert response.json() == {"detail": "Livrable introuvable."}


def test_the_md_route_serves_the_derived_livrable_with_the_chart_as_a_table(tmp_path: Path) -> None:
    card_id = seed_card(tmp_path, "md")
    source = write_deliverable(tmp_path, card_id, "rapport.md", CHART_REPORT.encode())
    files = LocalCardFiles(tmp_path / "work" / "cards")
    asyncio.run(files.deliver(card_id, "md"))
    with TestClient(build_app(tmp_path)) as client:
        response = client.get(f"/cards/{card_id}/deliverable", headers=USER)
    assert response.status_code == 200
    assert "```chart" not in response.text
    assert "**Prix**" in response.text
    assert "| 2026 |" in response.text
    assert source.read_bytes() == CHART_REPORT.encode()
