"""The `get_criterion` MCP tool (contracts/get_criterion.md). A thin wrapper over the domain lookup."""

import logging
from typing import Annotated, Literal

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.tools import ToolResult
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from a11y_audit.domain.lookup import CriterionIndex
from a11y_audit.domain.models import CriterionSummary, DataSource, InputError, LookupResult, SuccessCriterion
from a11y_audit.server.render import STANDARD, render

logger = logging.getLogger(__name__)

TOOL_NAME = "get_criterion"
DESCRIPTION = (
    "Look up one WCAG 2.2 success criterion by number (for example 1.4.3), name (for example Contrast (Minimum) "
    "or part of a name) or W3C identifier (for example contrast-minimum). Returns the exact W3C wording, level, "
    "the WCAG versions that include it, informative notes, linked glossary terms and the Understanding page link. "
    "If several criteria match, returns a list to choose from."
)
SERVER_ERROR_MESSAGE = "The lookup failed because of a server error. Try again."
QUERY_DESCRIPTION = "Success criterion number, name or W3C identifier. 1 to 200 characters after trimming spaces."


class InvalidQueryError(ToolError):
    """The query was rejected (empty or too long). The caller's mistake, so it is not counted as a server error."""


LevelOut = Literal["A", "AA", "AAA"] | None
StatusOut = Literal["current", "obsolete"]


class DefinedTermOut(BaseModel):
    term: str
    url: str


class CriterionOut(BaseModel):
    number: str
    name: str
    short_id: str
    level: LevelOut
    status: StatusOut
    versions: list[Literal["2.0", "2.1", "2.2"]]
    text: str
    notes: list[str]
    defined_terms: list[DefinedTermOut]
    understanding_url: str

    @classmethod
    def of(cls, sc: SuccessCriterion) -> "CriterionOut":
        return cls(
            number=sc.number,
            name=sc.name,
            short_id=sc.short_id,
            level=sc.level,
            status=sc.status,
            versions=list(sc.versions),  # pyright: ignore[reportArgumentType]
            text=sc.text,
            notes=list(sc.notes),
            defined_terms=[DefinedTermOut(term=t.term, url=t.url) for t in sc.defined_terms],
            understanding_url=sc.understanding_url,
        )


class MatchOut(BaseModel):
    number: str
    name: str
    level: LevelOut
    status: StatusOut

    @classmethod
    def of(cls, summary: CriterionSummary) -> "MatchOut":
        return cls(number=summary.number, name=summary.name, level=summary.level, status=summary.status)


class SourceOut(BaseModel):
    standard: Literal["Web Content Accessibility Guidelines (WCAG)"] = STANDARD
    wcag_version: str
    source_url: str
    retrieved: str
    license_url: str

    @classmethod
    def of(cls, source: DataSource) -> "SourceOut":
        return cls(
            wcag_version=source.wcag_version,
            source_url=source.source_url,
            retrieved=source.retrieved.isoformat(),
            license_url=source.license_url,
        )


class LookupOut(BaseModel):
    outcome: Literal["found", "multiple_matches", "not_found"]
    message: str
    query: str
    criterion: CriterionOut | None
    matches: list[MatchOut]
    source: SourceOut

    @classmethod
    def of(cls, result: LookupResult) -> "LookupOut":
        return cls(
            outcome=result.outcome,
            message=result.message,
            query=result.query,
            criterion=CriterionOut.of(result.criterion) if result.criterion else None,
            matches=[MatchOut.of(m) for m in result.matches],
            source=SourceOut.of(result.source),
        )


def register_criterion_tool(app: FastMCP, index: CriterionIndex) -> None:
    @app.tool(
        name=TOOL_NAME,
        description=DESCRIPTION,
        output_schema=LookupOut.model_json_schema(),
        annotations=ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False),
    )
    def get_criterion(  # pyright: ignore[reportUnusedFunction]
        query: Annotated[str, Field(description=QUERY_DESCRIPTION)],
    ) -> ToolResult:
        try:
            result = index.lookup(query)
        except InputError as exc:
            raise InvalidQueryError(str(exc)) from exc
        except Exception as exc:
            logger.exception("get_criterion failed", extra={"fields": {"event": "tool_failure", "tool": TOOL_NAME}})
            raise ToolError(SERVER_ERROR_MESSAGE) from exc
        return ToolResult(content=render(result), structured_content=LookupOut.of(result).model_dump(mode="json"))
