"""Étape 4, ticket 04 : graphiques, cœur pur (`ChartSpec`, `expand_charts`).

Seam : les fonctions pures du module `charts`, avec un nonce fixe. Les tests de refus
vérifient aussi la valeur limite acceptée, pour que le refus vienne bien de la borne (F-016).
"""

import copy
import json
import re
from typing import Any

import pytest

from app.orchestrator.charts import ChartSpec, expand_charts

NONCE = "ab" * 16
IMAGE_DIR = f".graphiques-{NONCE}"


def _spec(**changes: Any) -> dict[str, Any]:
    spec: dict[str, Any] = {
        "type": "bar",
        "title": "Ventes",
        "labels": ["T1", "T2"],
        "series": [{"name": "A", "values": [10, 20]}],
    }
    spec.update(changes)
    return spec


def _block(spec: dict[str, Any] | str, fence: str = "```") -> str:
    body = spec if isinstance(spec, str) else json.dumps(spec)
    return f"{fence}chart\n{body}\n{fence[0] * len(fence)}\n"


def _image(markdown: str, *, nonce: str = NONCE) -> Any:  # skeleton has no fields yet
    return expand_charts(markdown, target="image", nonce=nonce)


def _table(markdown: str) -> Any:
    return expand_charts(markdown, target="table", nonce=NONCE)


def _accepted(spec: dict[str, Any] | str) -> bool:
    expansion = _image(_block(spec))
    return len(expansion.images) == 1 and "non dessiné" not in expansion.markdown


def _refused(spec: dict[str, Any] | str) -> bool:
    expansion = _image(_block(spec))
    return (
        expansion.images == ()
        and "> **Graphique 1 non dessiné**" in expansion.markdown
        and len(expansion.notes) == 1
    )


def _spec_rejects(payload: str) -> bool:
    try:
        ChartSpec.model_validate_json(payload)
    except ValueError:
        return True
    return False


def _spec_dumps_as(payload: str) -> dict[str, Any]:
    return ChartSpec.model_validate_json(payload).model_dump()


# ---------------------------------------------------------------- bloc valide


def test_a_valid_block_becomes_an_image_reference_at_its_place() -> None:
    markdown = f"Avant\n\n{_block(_spec())}\nAprès\n"

    expansion = _image(markdown)

    lines = expansion.markdown.splitlines()
    index = lines.index(f"![Graphique 1]({IMAGE_DIR}/1.png)")
    assert lines[index - 1] == "" and lines[index + 1] == ""
    assert "Avant" in lines[:index] and "Après" in lines[index + 1 :]
    assert "```" not in expansion.markdown
    assert [image.name for image in expansion.images] == [f"{IMAGE_DIR}/1.png"]


def test_the_image_to_draw_carries_the_validated_spec() -> None:
    expansion = _image(_block(_spec(title="Ventes")))

    dumped = expansion.images[0].spec.model_dump()
    assert dumped["title"] == "Ventes"
    assert dumped["type"] == "bar"
    assert dumped["labels"] == ["T1", "T2"]
    assert dumped["series"][0]["values"] == [10, 20]


def test_the_image_markdown_contains_no_text_written_by_the_agent() -> None:
    expansion = _image(_block(_spec(title="<EVIL> titre", labels=["<LBL>", "b"])))

    assert "EVIL" not in expansion.markdown
    assert "LBL" not in expansion.markdown
    assert "![Graphique 1](" in expansion.markdown


def test_a_valid_block_becomes_a_markdown_table_of_the_same_data() -> None:
    spec = _spec(
        x_label="Année",
        labels=["T1", "T2"],
        series=[{"name": "A", "values": [10, 20]}, {"name": "B", "values": [3.5, 0.25]}],
    )

    expansion = _table(_block(spec))

    rows = [
        [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip())[1:-1]]
        for line in expansion.markdown.splitlines()
        if line.startswith("|")
    ]
    rows = [row for row in rows if not all(re.fullmatch(r":?-+:?", cell) for cell in row)]
    assert rows == [["Année", "A", "B"], ["T1", "10", "3.5"], ["T2", "20", "0.25"]]
    assert "**Ventes**" in expansion.markdown
    assert expansion.images == ()
    assert "```" not in expansion.markdown
    assert ".png" not in expansion.markdown


def test_a_table_without_x_label_has_an_empty_first_header_cell() -> None:
    expansion = _table(_block(_spec()))

    header = next(line for line in expansion.markdown.splitlines() if line.startswith("|"))
    cells = [cell.strip() for cell in header.strip().strip("|").split("|")]
    assert cells == ["", "A"]


def test_agent_text_is_escaped_in_a_table() -> None:
    spec = _spec(title="Ventes *2024*", labels=["a|b <script>", "ok"])

    expansion = _table(_block(spec))

    assert r"a\|b \<script\>" in expansion.markdown
    assert "<script>" not in expansion.markdown
    assert r"**Ventes \*2024\***" in expansion.markdown


@pytest.mark.factory_green_ok(reason="characterises existing escaping of series names and x_label")
def test_series_name_and_x_label_are_escaped_in_a_table() -> None:
    spec = _spec(x_label="x|<i>", series=[{"name": "s*<b>", "values": [1, 2]}])

    expansion = _table(_block(spec))

    header = next(line for line in expansion.markdown.splitlines() if line.startswith("|"))
    assert header == r"| x\|\<i\> | s\*\<b\> |"


def test_blocks_are_numbered_in_document_order_and_each_has_a_note() -> None:
    markdown = (
        "Intro\n\n" + _block(_spec()) + "\n" + _block("pas du json") + "\n" + _block(_spec(type="line"))
    )

    expansion = _image(markdown)

    assert [image.name for image in expansion.images] == [
        f"{IMAGE_DIR}/1.png",
        f"{IMAGE_DIR}/3.png",
    ]
    assert len(expansion.notes) == 3
    assert "> **Graphique 2 non dessiné**" in expansion.markdown
    assert f"![Graphique 3]({IMAGE_DIR}/3.png)" in expansion.markdown


def test_a_note_says_the_type_the_series_count_and_the_line() -> None:
    spec = _spec(series=[{"name": "A", "values": [1, 2]}, {"name": "B", "values": [3, 4]}])

    expansion = _image("Intro\n\n" + _block(spec))

    assert expansion.notes == ("Graphique 1 (ligne 3) : barres, 2 séries",)


@pytest.mark.parametrize(("kind", "word"), [("line", "courbe"), ("pie", "camembert")])
def test_a_note_names_each_chart_type(kind: str, word: str) -> None:
    expansion = _image(_block(_spec(type=kind)))

    assert expansion.notes == (f"Graphique 1 (ligne 1) : {word}, 1 série",)


def test_a_refused_block_has_a_note_with_its_reason_and_no_agent_value() -> None:
    expansion = _image("a\n\n" + _block(_spec(type="SECRET_VALUE_XYZ")))

    assert len(expansion.notes) == 1
    assert expansion.notes[0].startswith("Graphique 1 (ligne 3) : ")
    assert "barres" not in expansion.notes[0]
    assert "SECRET_VALUE_XYZ" not in expansion.notes[0]
    assert "SECRET_VALUE_XYZ" not in expansion.markdown


def test_tilde_fences_and_longer_fences_are_read() -> None:
    tilde = _image(_block(_spec(), fence="~~~"))
    long_fence = _image(_block(_spec(), fence="````"))

    assert len(tilde.images) == 1
    assert len(long_fence.images) == 1


def test_a_closing_fence_must_be_at_least_as_long_as_the_opening_one() -> None:
    markdown = "````chart\n" + json.dumps(_spec()) + "\n```\n\n````\nsuite\n"

    expansion = _image(markdown)

    assert expansion.images == ()
    assert "> **Graphique 1 non dessiné**" in expansion.markdown


# ----------------------------------------------------- repérage des blocs


def test_a_document_without_chart_block_is_returned_unchanged() -> None:
    markdown = "# Titre\n\n```python\nprint(1)\n```\n\nTexte.\n"

    expansion = _image(markdown)

    assert expansion.markdown == markdown
    assert expansion.images == ()
    assert expansion.notes == ()


@pytest.mark.parametrize(
    "markdown",
    [
        pytest.param("    ```chart\n    {}\n    ```\n", id="indented-4-spaces"),
        pytest.param("```chart extra\n{}\n```\n", id="other-info-string"),
        pytest.param("```Chart\n{}\n```\n", id="other-case"),
        pytest.param("````\n```chart\n" + json.dumps(_spec()) + "\n```\n````\n", id="inside-a-block"),
    ],
)
def test_what_is_not_a_chart_block_stays_code(markdown: str) -> None:
    expansion = _image(markdown)

    assert expansion.markdown == markdown
    assert expansion.images == ()
    assert expansion.notes == ()


def test_a_block_indented_three_spaces_is_still_a_chart() -> None:
    expansion = _image("   ```chart\n" + json.dumps(_spec()) + "\n   ```\n")

    assert len(expansion.images) == 1


def test_an_unclosed_chart_block_runs_to_the_end_and_is_refused() -> None:
    expansion = _image("Début\n\n```chart\n" + json.dumps(_spec()) + "\nsuite du texte\n")

    assert expansion.images == ()
    assert "> **Graphique 1 non dessiné**" in expansion.markdown
    assert "suite du texte" not in expansion.markdown
    assert len(expansion.notes) == 1


@pytest.mark.factory_green_ok(reason="characterises existing refusal of an unclosed block")
def test_an_unclosed_chart_block_with_valid_content_is_refused() -> None:
    expansion = _image("Début\n\n```chart\n" + json.dumps(_spec()) + "\n")

    assert expansion.images == ()
    assert "> **Graphique 1 non dessiné**" in expansion.markdown
    assert "bloc non fermé" in expansion.notes[0]


def test_the_agent_source_is_not_modified_by_the_expansion() -> None:
    markdown = "x\n\n" + _block(_spec())
    before = copy.copy(markdown)

    _image(markdown)

    assert markdown == before


# ------------------------------------------------------------- bornes


def _with_labels(count: int) -> dict[str, Any]:
    return _spec(labels=[f"l{i}" for i in range(count)], series=[{"name": "A", "values": [1] * count}])


def _with_series(count: int) -> dict[str, Any]:
    return _spec(series=[{"name": f"s{i}", "values": [1, 2]} for i in range(count)])


def _pie(values: list[float]) -> dict[str, Any]:
    return _spec(
        type="pie",
        labels=[f"l{i}" for i in range(len(values))],
        series=[{"name": "A", "values": values}],
    )


BOUNDS = [
    pytest.param(_spec(title="t" * 80), _spec(title="t" * 81), id="title-80"),
    pytest.param(_with_labels(50), _with_labels(51), id="points-50"),
    pytest.param(_with_series(5), _with_series(6), id="series-5"),
    pytest.param(_spec(labels=["l" * 40, "b"]), _spec(labels=["l" * 41, "b"]), id="label-40"),
    pytest.param(
        _spec(series=[{"name": "n" * 40, "values": [1, 2]}]),
        _spec(series=[{"name": "n" * 41, "values": [1, 2]}]),
        id="series-name-40",
    ),
    pytest.param(_spec(x_label="x" * 40), _spec(x_label="x" * 41), id="x-label-40"),
    pytest.param(_spec(y_label="y" * 40), _spec(y_label="y" * 41), id="y-label-40"),
    pytest.param(
        _spec(series=[{"name": "A", "values": [1e12, -1e12]}]),
        _spec(series=[{"name": "A", "values": [1e13, 1]}]),
        id="value-1e12",
    ),
    pytest.param(
        _spec(series=[{"name": "A", "values": [1e12, -1e12]}]),
        _spec(series=[{"name": "A", "values": [1, -1e13]}]),
        id="value-minus-1e12",
    ),
]


@pytest.mark.parametrize(("at_limit", "beyond"), BOUNDS)
def test_each_bound_accepts_its_limit_and_refuses_one_more(
    at_limit: dict[str, Any], beyond: dict[str, Any]
) -> None:
    assert _accepted(at_limit)
    assert _refused(beyond)


@pytest.mark.parametrize(("at_limit", "beyond"), BOUNDS)
def test_chart_spec_enforces_the_same_bounds(at_limit: dict[str, Any], beyond: dict[str, Any]) -> None:
    assert _spec_dumps_as(json.dumps(at_limit)).get("title") == at_limit["title"]
    assert _spec_rejects(json.dumps(beyond))


def test_the_chart_count_is_bounded_to_ten_and_the_eleventh_is_an_error() -> None:
    markdown = "\n".join(_block(_spec()) for _ in range(11))

    expansion = _image(markdown)

    assert len(expansion.images) == 10
    assert len(expansion.notes) == 11
    assert "> **Graphique 11 non dessiné**" in expansion.markdown
    assert "> **Graphique 10 non dessiné**" not in expansion.markdown
    assert "trop de graphiques" in expansion.markdown


def test_the_block_source_size_is_bounded() -> None:
    def padded(size: int) -> str:
        text = json.dumps(_spec())
        return text + " " * (size - len(text))

    assert _accepted(padded(19_990))
    assert _refused(padded(20_001))
    assert _refused(padded(200_000))


# ---------------------------------------------------- blocs invalides


def _case(spec: dict[str, Any] | str, name: str) -> tuple[str, dict[str, Any] | str]:
    return name, spec


INVALID_CASES: list[Any] = [
    _case("pas du json", "not-json"),
    _case("[1, 2]", "not-an-object"),
    _case(_spec(type="scatter"), "unknown-type"),
    _case({**_spec(), "extra": 1}, "extra-key"),
    _case({k: v for k, v in _spec().items() if k != "title"}, "missing-title"),
    _case(_spec(title=""), "empty-title"),
    _case(_spec(title="   "), "blank-title"),
    _case(_spec(title="a\nb"), "newline-in-title"),
    _case(_spec(title="a\x07b"), "control-char-in-title"),
    _case(_spec(labels=[], series=[{"name": "A", "values": []}]), "no-label"),
    _case(_spec(labels=["", "b"]), "empty-label"),
    _case(_spec(labels=["a\nb", "b"]), "newline-in-label"),
    _case(_spec(series=[]), "no-series"),
    _case(_spec(series=[{"name": "", "values": [1, 2]}]), "empty-series-name"),
    _case(_spec(series=[{"name": "a\nb", "values": [1, 2]}]), "newline-in-series-name"),
    _case(_spec(series=[{"name": "A", "values": [1]}]), "fewer-values-than-labels"),
    _case(_spec(series=[{"name": "A", "values": [1, 2, 3]}]), "more-values-than-labels"),
    _case(
        _spec(series=[{"name": "A", "values": [1, 2]}, {"name": "B", "values": [1]}]),
        "one-series-too-short",
    ),
    _case(_spec(series=[{"name": "A", "values": [True, 2]}]), "boolean-value"),
    _case(_spec(series=[{"name": "A", "values": ["3", 2]}]), "string-value"),
    _case(_spec(series=[{"name": "A", "values": [None, 2]}]), "null-value"),
    _case(
        '{"type":"bar","title":"T","labels":["a","b"],"series":[{"name":"A","values":[NaN,1]}]}',
        "nan-value",
    ),
    _case(
        '{"type":"bar","title":"T","labels":["a","b"],"series":[{"name":"A","values":[Infinity,1]}]}',
        "infinite-value",
    ),
    _case(_pie([1, 2]) | {"series": [{"name": "A", "values": [1, 2]}] * 2}, "pie-two-series"),
    _case(_pie([5, -1]), "pie-negative-value"),
    _case(_pie([0, 0]), "pie-zero-sum"),
]

INVALID_CASES += [
    _case(_spec(x_label="a\nb"), "newline-in-x-label"),
    _case(_spec(y_label="a\nb"), "newline-in-y-label"),
]
_ALREADY_REFUSED = {"newline-in-x-label", "newline-in-y-label"}
_GREEN = pytest.mark.factory_green_ok(reason="characterises existing refusal of control characters")


def _param(name: str, spec: Any) -> Any:
    return pytest.param(spec, id=name, marks=_GREEN if name in _ALREADY_REFUSED else ())


INVALID = [_param(name, spec) for name, spec in INVALID_CASES]
DICT_INVALID = [_param(name, spec) for name, spec in INVALID_CASES if isinstance(spec, dict)]


@pytest.mark.parametrize("spec", INVALID)
def test_an_invalid_block_gives_an_error_message_at_its_place_without_exception(
    spec: dict[str, Any] | str,
) -> None:
    markdown = "Avant\n\n" + _block(spec) + "\nAprès\n"

    expansion = _image(markdown)

    assert expansion.images == ()
    lines = expansion.markdown.splitlines()
    error = next(i for i, line in enumerate(lines) if line.startswith("> **Graphique 1 non dessiné**"))
    assert "Avant" in lines[:error] and "Après" in lines[error + 1 :]
    assert len(expansion.notes) == 1
    assert expansion.notes[0].startswith("Graphique 1 (ligne 3) : ")
    assert "```" not in expansion.markdown


@pytest.mark.parametrize("spec", INVALID)
def test_an_invalid_block_gives_an_error_message_in_a_table_too(spec: dict[str, Any] | str) -> None:
    expansion = _table(_block(spec))

    assert expansion.images == ()
    assert "> **Graphique 1 non dessiné**" in expansion.markdown
    assert not any(line.startswith("|") for line in expansion.markdown.splitlines())


@pytest.mark.parametrize("spec", DICT_INVALID)
def test_chart_spec_refuses_what_the_block_refuses(spec: dict[str, Any]) -> None:
    assert _spec_rejects(json.dumps(spec))


def test_pie_accepts_one_series_with_a_zero_among_positive_values() -> None:
    assert _accepted(_pie([0, 5]))


def test_bar_and_line_accept_negative_values() -> None:
    assert _accepted(_spec(series=[{"name": "A", "values": [-5, 2]}]))
    assert _accepted(_spec(type="line", series=[{"name": "A", "values": [-5, 2]}]))


def test_axis_labels_are_optional() -> None:
    assert _accepted(_spec(x_label=None, y_label=None))


def test_a_reason_never_copies_agent_values_and_cuts_long_field_paths() -> None:
    hostile_key = "k" * 500
    spec = {**_spec(), hostile_key: "SECRET_VALUE_XYZ", "x<b>|y": 1}

    expansion = _image(_block(spec))

    assert expansion.images == ()
    assert "SECRET_VALUE_XYZ" not in expansion.markdown
    assert "k" * 41 not in expansion.markdown
    assert "k" * 41 not in expansion.notes[0]
    assert "<b>" not in expansion.markdown
    assert "|" not in expansion.markdown
    assert len(expansion.markdown) < 600


def test_the_nonce_is_used_as_given() -> None:
    expansion = _image(_block(_spec()), nonce="0123456789abcdef0123456789abcdef")

    assert expansion.images[0].name == ".graphiques-0123456789abcdef0123456789abcdef/1.png"
    assert "0123456789abcdef0123456789abcdef/1.png" in expansion.markdown


# ------------------------------------------------- entier géant (pas d'exception)

HUGE_INT_PAYLOAD = (
    '{"type":"bar","title":"T","labels":["a","b"],"series":[{"name":"A","values":[1'
    + "0" * 400
    + ",2]}]}"
)


def test_a_huge_integer_is_refused_without_exception_by_the_block() -> None:
    raised: Exception | None = None
    expansion = None
    try:
        expansion = _image(_block(HUGE_INT_PAYLOAD))
    except Exception as error:  # noqa: BLE001
        raised = error

    assert raised is None, f"expand_charts raised {type(raised).__name__}"
    assert expansion is not None
    assert expansion.images == ()
    assert "> **Graphique 1 non dessiné**" in expansion.markdown


def test_a_huge_integer_is_refused_by_chart_spec_as_a_value_error() -> None:
    raised: Exception | None = None
    try:
        ChartSpec.model_validate_json(HUGE_INT_PAYLOAD)
    except ValueError:
        return
    except Exception as error:  # noqa: BLE001
        raised = error

    assert raised is None, f"ChartSpec raised {type(raised).__name__} instead of a ValueError"
    raise AssertionError("ChartSpec accepted a huge integer")


# --- Durcissement 5, ticket 03 : nonce vérifié, notes bornées, ligne d'omission accordée ---

VALID_NONCE = "0123456789abcdef" * 2
BAD_NONCES = [
    "",
    "ab" * 15 + "a",
    "ab" * 16 + "a",
    "g" * 32,
    "AB" * 16,
    "../" + "a" * 29,
    "a" * 15 + "/" + "a" * 16,
    "ab" * 16 + "\n",
]
ONE_CHART = (
    '```chart\n{"type": "bar", "title": "T", "labels": ["A"], '
    '"series": [{"name": "S", "values": [1]}]}\n```\n\n'
)


def _notes(count: int, body: str = ONE_CHART) -> tuple[str, ...]:
    return expand_charts(body * count, target="table", nonce=VALID_NONCE).notes


def _is_refused(nonce: str, target: str) -> bool:
    try:
        expand_charts("# Rapport sans graphique", target=target, nonce=nonce)  # type: ignore[arg-type]
    except ValueError:
        return True
    return False


@pytest.mark.parametrize("target", ["image", "table"])
def test_a_malformed_nonce_is_refused_even_without_a_chart_block(target: str) -> None:
    accepted = [nonce for nonce in BAD_NONCES if not _is_refused(nonce, target)]
    if accepted:
        raise AssertionError(f"nonces accepted: {accepted!r}")


def test_a_malformed_nonce_error_does_not_echo_the_value() -> None:
    message = ""
    try:
        expand_charts("x", target="image", nonce="../secret-path")
    except ValueError as error:
        message = str(error)
    else:
        raise AssertionError("a malformed nonce was accepted")
    assert message and "secret-path" not in message


@pytest.mark.factory_green_ok(reason="contrôle : un nonce de secrets.token_hex(16) reste accepté")
def test_a_well_formed_nonce_is_accepted() -> None:
    assert expand_charts("# R", target="image", nonce=VALID_NONCE).markdown == "# R"


def test_more_blocks_than_the_cap_give_the_cap_plus_one_notes() -> None:
    from app.orchestrator.charts import MAX_CHARTS

    notes = _notes(MAX_CHARTS + 5)
    assert len(notes) == MAX_CHARTS + 1
    assert notes[-1] == "… 5 autres blocs de graphique omis"


def test_one_block_over_the_cap_gives_a_singular_omission_line() -> None:
    from app.orchestrator.charts import MAX_CHARTS

    notes = _notes(MAX_CHARTS + 1)
    assert len(notes) == MAX_CHARTS + 1
    assert notes[-1] == "… 1 autre bloc de graphique omis"


@pytest.mark.factory_green_ok(reason="contrôle : à la borne, aucune ligne d'omission")
def test_exactly_the_cap_gives_no_omission_line() -> None:
    from app.orchestrator.charts import MAX_CHARTS

    notes = _notes(MAX_CHARTS)
    assert len(notes) == MAX_CHARTS
    assert not any("omis" in note for note in notes)


@pytest.mark.factory_green_ok(reason="contrôle : le Markdown réécrit ne change pas au-delà de la borne")
def test_a_block_over_the_cap_is_still_rewritten_as_not_drawn() -> None:
    from app.orchestrator.charts import MAX_CHARTS

    expansion = expand_charts(ONE_CHART * (MAX_CHARTS + 1), target="table", nonce=VALID_NONCE)
    assert f"Graphique {MAX_CHARTS + 1} non dessiné** : trop de graphiques" in expansion.markdown


def test_a_two_megabyte_report_of_empty_blocks_builds_only_the_cap_of_notes() -> None:
    from app.orchestrator.charts import MAX_CHARTS

    block = "```chart\n```\n"
    count = 1_900_000 // len(block)
    notes = _notes(count, block)
    assert len(notes) == MAX_CHARTS + 1
    assert notes[-1] == f"… {count - MAX_CHARTS} autres blocs de graphique omis"
