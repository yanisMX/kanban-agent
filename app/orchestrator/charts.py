"""Graphiques du rapport : lecture, validation et réécriture des blocs `chart` (module pur).

Tout le texte du rapport vient de l'agent : il n'est jamais fiable. Le Markdown produit pour une
image ne contient aucun texte de l'agent ; le tableau échappe chaque texte ; un message d'erreur ne
recopie aucune valeur de l'agent.
"""

import re
import unicodedata
from dataclasses import dataclass
from typing import Annotated, Final, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictFloat,
    StrictInt,
    ValidationError,
    field_validator,
    model_validator,
)

MAX_CHARTS: Final = 10
MAX_CHART_SOURCE: Final = 20_000  # caractères du contenu d'un bloc
MAX_VALUE: Final = 1e12


def _no_control_characters(text: str) -> str:
    if any(unicodedata.category(char) in ("Cc", "Zl", "Zp") for char in text):
        raise ValueError("control character")
    return text


class Series(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=40)
    values: list[StrictInt | StrictFloat] = Field(min_length=1, max_length=50)

    @field_validator("name")
    @classmethod
    def _name(cls, name: str) -> str:
        return _no_control_characters(name)

    @field_validator("values")
    @classmethod
    def _values(cls, values: list[float]) -> list[float]:
        for value in values:  # sans isfinite : refuse NaN, infini et entier géant
            if not (-MAX_VALUE <= value <= MAX_VALUE):
                raise ValueError("value out of bounds")
        return values


class ChartSpec(BaseModel):
    """Description validée d'un graphique."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    type: Literal["bar", "line", "pie"]
    title: str = Field(min_length=1, max_length=80)
    labels: list[Annotated[str, Field(min_length=1, max_length=40)]] = Field(min_length=1, max_length=50)
    series: list[Series] = Field(min_length=1, max_length=5)
    x_label: str | None = Field(default=None, max_length=40)
    y_label: str | None = Field(default=None, max_length=40)

    @field_validator("title", "x_label", "y_label")
    @classmethod
    def _text(cls, text: str | None) -> str | None:
        return None if text is None else _no_control_characters(text)

    @field_validator("labels")
    @classmethod
    def _labels(cls, labels: list[str]) -> list[str]:
        for label in labels:
            _no_control_characters(label)
        return labels

    @model_validator(mode="after")
    def _consistent(self) -> "ChartSpec":
        if any(len(series.values) != len(self.labels) for series in self.series):
            raise ValueError("each series needs one value per label")
        if self.type == "pie":
            if len(self.series) != 1:
                raise ValueError("a pie has exactly one series")
            values = self.series[0].values
            if any(value < 0 for value in values) or sum(values) <= 0:
                raise ValueError("a pie needs non-negative values with a positive sum")
        return self


@dataclass(frozen=True)
class ChartImage:
    """Un graphique à dessiner : chemin relatif à la carte et description validée."""

    name: str
    spec: ChartSpec


@dataclass(frozen=True)
class ChartExpansion:
    """Résultat de `expand_charts`."""

    markdown: str
    images: tuple[ChartImage, ...]
    notes: tuple[str, ...]


_NONCE = re.compile(r"[0-9a-f]{32}")
_OPEN = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_TYPE_WORDS = {"bar": "barres", "line": "courbe", "pie": "camembert"}
_REASONS = {
    "json_invalid": "le contenu n'est pas du JSON valide",
    "model_type": "le contenu n'est pas un objet JSON",
    "extra_forbidden": "champ inconnu",
    "missing": "champ manquant",
    "literal_error": "valeur non permise",
    "value_error": "valeurs incohérentes ou hors bornes",
    "string_too_short": "texte trop court",
    "string_too_long": "texte trop long",
    "too_short": "liste trop courte",
    "too_long": "liste trop longue",
}


def _fence_closes(line: str, char: str, length: int) -> bool:
    stripped = line.lstrip(" ")
    if len(line) - len(stripped) > 3:
        return False
    run = len(stripped) - len(stripped.lstrip(char))
    return run >= length and stripped[run:].strip(" \t\r") == ""


def _path(location: tuple[int | str, ...]) -> str:
    return re.sub(r"[^A-Za-z0-9_.]", "", ".".join(str(part) for part in location))[:40]


def _reason(error: ValidationError) -> str:
    errors = error.errors(include_input=False, include_url=False, include_context=False)
    phrase = _REASONS.get(errors[0]["type"], "valeur invalide")
    paths = []
    for item in errors:
        path = _path(item["loc"])
        if path and path not in paths:
            paths.append(path)
    return f"{phrase} ({', '.join(paths[:3])})" if paths else phrase


def _escape(text: str) -> str:
    return re.sub(r"[!-/:-@\[-`{-~]", r"\\\g<0>", text)


def _number(value: float) -> str:
    return format(value, ".15g")


def _table(spec: ChartSpec) -> str:
    header = [_escape(spec.x_label or ""), *(_escape(series.name) for series in spec.series)]
    lines = [
        f"**{_escape(spec.title)}**",
        "",
        "| " + " | ".join(header) + " |",
        "|" + "|".join(" --- " for _ in header) + "|",
    ]
    for index, label in enumerate(spec.labels):
        cells = [_escape(label), *(_number(series.values[index]) for series in spec.series)]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _parse(content: str, number: int) -> tuple[ChartSpec | None, str]:
    if number > MAX_CHARTS:
        return None, f"trop de graphiques, {MAX_CHARTS} au plus"
    if len(content) > MAX_CHART_SOURCE:
        return None, f"bloc trop long, {MAX_CHART_SOURCE} caractères au plus"
    try:
        return ChartSpec.model_validate_json(content), ""
    except ValidationError as error:
        return None, _reason(error)


def expand_charts(markdown: str, *, target: Literal["image", "table"], nonce: str) -> ChartExpansion:
    """Remplace chaque bloc `chart` par une image, un tableau ou un message d'erreur."""
    if not _NONCE.fullmatch(nonce):
        raise ValueError("nonce invalide")
    lines = markdown.split("\n")
    out: list[str] = []
    images: list[ChartImage] = []
    notes: list[str] = []
    number = 0
    index = 0
    while index < len(lines):
        match = _OPEN.match(lines[index])
        if match is None or (match.group(1)[0] == "`" and "`" in match.group(2)):
            out.append(lines[index])
            index += 1
            continue
        fence, info = match.group(1), match.group(2).strip(" \t\r")
        end = index + 1
        while end < len(lines) and not _fence_closes(lines[end], fence[0], len(fence)):
            end += 1
        block_end = min(end + 1, len(lines))
        if info != "chart":
            out.extend(lines[index:block_end])
            index = block_end
            continue
        number += 1
        spec, reason = _parse("\n".join(lines[index + 1 : end]), number)
        if end >= len(lines) and spec is not None:  # bloc non fermé : invalide
            spec, reason = None, "bloc non fermé"
        where = f"Graphique {number} (ligne {index + 1})"
        replacement: str
        if spec is None:
            replacement = f"> **Graphique {number} non dessiné** : {reason}."
            if number <= MAX_CHARTS:
                notes.append(f"{where} : {reason}")
        else:
            series_count = len(spec.series)
            plural = "s" if series_count > 1 else ""
            if number <= MAX_CHARTS:
                notes.append(f"{where} : {_TYPE_WORDS[spec.type]}, {series_count} série{plural}")
            if target == "image":
                name = f".graphiques-{nonce}/{number}.png"
                images.append(ChartImage(name=name, spec=spec))
                replacement = f"![Graphique {number}]({name})"
            else:
                replacement = _table(spec)
        out.extend(["", replacement, ""])
        index = block_end
    if number == 0:
        return ChartExpansion(markdown=markdown, images=(), notes=())
    if number > MAX_CHARTS:
        omitted = number - MAX_CHARTS
        notes.append(
            "… 1 autre bloc de graphique omis"
            if omitted == 1
            else f"… {omitted} autres blocs de graphique omis"
        )
    return ChartExpansion(markdown="\n".join(out), images=tuple(images), notes=tuple(notes))
