"""Fixture du contrat de l'API pour le front (ticket 02, seam 7)."""

import json
from pathlib import Path

import pytest

from app.kanban.board import meta

FIXTURE = Path(__file__).resolve().parent.parent / "web" / "tests" / "fakes" / "contract" / "meta.json"


@pytest.mark.factory_green_ok(reason="la fixture est générée d'avance depuis meta(), qui existe déjà")
def test_meta_fixture_equals_core_meta() -> None:
    assert FIXTURE.is_file(), "web/tests/fakes/contract/meta.json est absent"
    assert json.loads(FIXTURE.read_text()) == json.loads(json.dumps(meta()))
