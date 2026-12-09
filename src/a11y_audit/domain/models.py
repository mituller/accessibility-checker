"""Domain entities (specs/001-wcag-criterion-lookup/data-model.md). Plain Python, no MCP imports."""

from dataclasses import dataclass
from datetime import date
from typing import Literal

Level = Literal["A", "AA", "AAA"]
Status = Literal["current", "obsolete"]
Outcome = Literal["found", "multiple_matches", "not_found"]


class DataIntegrityError(Exception):
    """The bundled WCAG data or its manifest is missing, invalid, or does not match its recorded hash."""


class InputError(ValueError):
    """The caller's query cannot be searched (empty, or too long). The message explains what to enter."""


@dataclass(frozen=True, slots=True)
class DataSource:
    """The bundled standard and where it came from (data-model.md DataSource)."""

    source_url: str
    retrieved: date
    sha256: str
    wcag_version: str
    license_url: str


@dataclass(frozen=True, slots=True)
class DefinedTerm:
    """A glossary term the criterion's text links to (data-model.md DefinedTerm)."""

    term: str
    url: str


@dataclass(frozen=True, slots=True)
class SuccessCriterion:
    """One WCAG success criterion, converted once at startup (data-model.md SuccessCriterion)."""

    number: str
    name: str
    short_id: str
    alt_ids: tuple[str, ...]
    level: Level | None
    status: Status
    versions: tuple[str, ...]
    text: str
    notes: tuple[str, ...]
    defined_terms: tuple[DefinedTerm, ...]
    understanding_url: str


@dataclass(frozen=True, slots=True)
class CriterionSummary:
    """A short reference to a criterion, used when several match (data-model.md CriterionSummary)."""

    number: str
    name: str
    level: Level | None
    status: Status

    @classmethod
    def of(cls, criterion: SuccessCriterion) -> "CriterionSummary":
        return cls(criterion.number, criterion.name, criterion.level, criterion.status)


@dataclass(frozen=True, slots=True)
class LookupResult:
    """What one lookup returns (data-model.md LookupResult).

    found → `criterion` set, `matches` empty. multiple_matches → `criterion` None, two or more `matches`
    sorted by number. not_found → `criterion` None, `matches` empty.
    """

    outcome: Outcome
    message: str
    query: str
    source: DataSource
    criterion: SuccessCriterion | None = None
    matches: tuple[CriterionSummary, ...] = ()
