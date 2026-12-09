"""Render a lookup result as Markdown text (contracts/get_criterion.md, Text content).

Every value is labeled in words, nothing relies on color, emoji or icons, and W3C text sits under its own
heading, separate from labels the server adds (constitution Principles I and II).
"""

from a11y_audit.domain.models import DataSource, LookupResult, SuccessCriterion

STANDARD = "Web Content Accessibility Guidelines (WCAG)"


def _bullet(text: str) -> str:
    """A list item whose continuation lines are indented, so multi-paragraph notes stay in one item."""
    return "- " + text.replace("\n", "\n  ")


def _source_line(source: DataSource) -> str:
    return (
        f"---\nSource: {STANDARD} {source.wcag_version}, {source.source_url}, "
        f"retrieved {source.retrieved.isoformat()}.\n"
    )


def render_found(criterion: SuccessCriterion, source: DataSource) -> str:
    if criterion.status == "obsolete":
        level = "none (obsolete)"
        status = f"obsolete. Removed in WCAG {source.wcag_version}"
    else:
        level = criterion.level or "none"
        status = "current"
    parts = [
        f"# Success Criterion {criterion.number} {criterion.name}",
        "\n".join(
            [
                f"- Level: {level}",
                f"- Status: {status}",
                f"- In WCAG versions: {', '.join(criterion.versions)}",
                f"- Understanding page: {criterion.understanding_url}",
            ]
        ),
        f"## W3C text (WCAG {source.wcag_version})",
        criterion.text,
    ]
    if criterion.notes:
        parts += ["## Notes (informative)", "\n".join(_bullet(note) for note in criterion.notes)]
    if criterion.defined_terms:
        parts += ["## Defined terms", "\n".join(f"- {t.term}: {t.url}" for t in criterion.defined_terms)]
    return "\n\n".join(parts) + "\n\n" + _source_line(source)


def render_multiple(result: LookupResult) -> str:
    lines = [f"- {m.number} {m.name}, Level {m.level or 'none (obsolete)'}" for m in result.matches]
    return "# Several success criteria match\n\n" + result.message + "\n\n" + "\n".join(lines) + "\n"


def render_not_found(result: LookupResult) -> str:
    return f"# No success criterion found\n\n{result.message}\n"


def render(result: LookupResult) -> str:
    """Render any lookup result."""
    if result.outcome == "found" and result.criterion is not None:
        return render_found(result.criterion, result.source)
    if result.outcome == "multiple_matches":
        return render_multiple(result)
    return render_not_found(result)
