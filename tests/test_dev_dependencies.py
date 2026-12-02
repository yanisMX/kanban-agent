"""Pare-feu de sortie, ticket 00 : `pyyaml` et `types-pyyaml` sont des dépendances de développement.

Les tests du contrat Compose lisent du YAML. Le test lit `pyproject.toml` et `uv.lock` tels quels.
"""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _dev_group() -> list[str]:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return [
        re.split(r"[<>=!~\[; ]", item, maxsplit=1)[0].lower()
        for item in data["dependency-groups"]["dev"]
    ]


def _dev_locked(name: str) -> bool:
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    for package in lock["package"]:
        if package["name"] == "kanban-agent" or package.get("source", {}).get("virtual") == ".":
            names = [d["name"] for d in package.get("dev-dependencies", {}).get("dev", [])]
            return name in names
    return False


def test_pyyaml_is_a_dev_dependency() -> None:
    assert "pyyaml" in _dev_group()


def test_types_pyyaml_is_a_dev_dependency() -> None:
    assert "types-pyyaml" in _dev_group()


def test_pyyaml_is_locked_as_dev_dependency() -> None:
    assert _dev_locked("pyyaml")


def test_types_pyyaml_is_locked_as_dev_dependency() -> None:
    assert _dev_locked("types-pyyaml")
