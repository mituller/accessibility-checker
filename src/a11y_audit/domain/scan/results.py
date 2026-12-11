"""From axe's raw results to criteria, best practices and a summary (research R5; data-model.md ScanResult).

Every criterion in the target appears exactly once, with one outcome, in number order (FR-005):

    failed                  a rule mapped to it found a violation
    needs_review            no violation, but a rule mapped to it couldn't decide ("incomplete")
    no_automated_failures   rules mapped to it ran and found nothing
    not_tested              no rule tests it
    obsolete                4.1.1 Parsing, in 2.0 and 2.1 targets; never a failure

Best-practice rules (no WCAG criterion) are reported apart and never counted as failures (FR-018).
"""

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Literal

from a11y_audit.domain.models import Level, SuccessCriterion
from a11y_audit.domain.scan.address import ScanTarget
from a11y_audit.domain.scan.browser import PageFacts
from a11y_audit.domain.scan.limits import LIMITS, ScanLimits
from a11y_audit.domain.scan.mapping import AxeManifest, AxeRule, RuleMap
from a11y_audit.domain.scan.messages import NO_FAILURES_CAVEAT, ScanErrorReason, ScanOutcome

Determination = Literal["automated", "partially automated, needs human review"]
CriterionOutcome = Literal["failed", "needs_review", "no_automated_failures", "not_tested", "obsolete"]
AUTOMATED: Determination = "automated"
NEEDS_REVIEW: Determination = "partially automated, needs human review"
ELLIPSIS = "…"
FRAME_JOIN = " >> "


@dataclass(frozen=True, slots=True)
class Finding:
    rule_id: str
    determination: Determination
    impact: str | None
    locator: str
    html_excerpt: str
    what_was_wrong: str
    help: str
    help_url: str


@dataclass(frozen=True, slots=True)
class CriterionResult:
    number: str
    name: str
    level: Level | None
    understanding_url: str
    outcome: CriterionOutcome
    rules: tuple[str, ...]
    findings: tuple[Finding, ...]
    findings_total: int


@dataclass(frozen=True, slots=True)
class BestPracticeResult:
    rule_id: str
    help: str
    description: str
    help_url: str
    findings: tuple[Finding, ...]
    findings_total: int


@dataclass(frozen=True, slots=True)
class Summary:
    failures: int
    failed_criteria: int
    needs_review_items: int
    needs_review_criteria: int
    best_practice_failures: int
    no_automated_failures_criteria: int
    not_tested_criteria: int
    obsolete_criteria: int
    text: str


@dataclass(frozen=True, slots=True)
class EngineInfo:
    name: str
    version: str
    license: str
    url: str

    @classmethod
    def of(cls, manifest: AxeManifest) -> "EngineInfo":
        return cls(name=manifest.name, version=manifest.version, license=manifest.license, url=manifest.homepage)


@dataclass(frozen=True, slots=True)
class ScanResult:
    """data-model.md ScanResult."""

    outcome: ScanOutcome
    reason: ScanErrorReason | None
    message: str
    requested_url: str
    final_url: str | None
    target: ScanTarget
    scanned_at: datetime
    page: PageFacts | None
    summary: Summary | None
    criteria: tuple[CriterionResult, ...]
    best_practices: tuple[BestPracticeResult, ...]
    engine: EngineInfo


def excerpt(html: str, limit: int = LIMITS.max_excerpt_chars) -> str:
    """The element's markup, cut to `limit` characters including the "…" (FR-004)."""
    html = html.strip()
    return html if len(html) <= limit else html[: limit - 1] + ELLIPSIS


def locator(target: Any) -> str:
    """axe's target: one selector per frame, joined by " >> ". A shadow-DOM part is a list of selectors."""
    if not isinstance(target, list):
        return str(target)
    parts: list[str] = []
    for part in target:  # pyright: ignore[reportUnknownVariableType]
        if isinstance(part, list):
            parts.append(" ".join(str(p) for p in part))  # pyright: ignore[reportUnknownArgumentType, reportUnknownVariableType]
        else:
            parts.append(str(part))  # pyright: ignore[reportUnknownArgumentType]
    return FRAME_JOIN.join(parts)


def _findings(item: dict[str, Any], rule: AxeRule, determination: Determination, limits: ScanLimits) -> list[Finding]:
    return [
        Finding(
            rule_id=rule.id,
            determination=determination,
            impact=item.get("impact") or node.get("impact"),
            locator=locator(node.get("target", [])),
            html_excerpt=excerpt(str(node.get("html") or ""), limits.max_excerpt_chars),
            what_was_wrong=str(node.get("failureSummary") or "").strip(),
            help=rule.help,
            help_url=rule.help_url,
        )
        for node in item.get("nodes", [])
    ]


def _by_rule(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(item["id"]): item for item in items}


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def target_label(target: ScanTarget) -> str:
    return (
        f"WCAG {target.wcag_version}, level A"
        if target.level == "A"
        else f"WCAG {target.wcag_version}, levels A and AA"
    )


def summary_text(summary: Summary, target: ScanTarget) -> str:
    """The summary in words. Never says the page passes or conforms (FR-016)."""
    sentences: list[str] = []
    if summary.failures:
        sentences.append(
            f"{_plural(summary.failures, 'failure', 'failures')} across "
            f"{_plural(summary.failed_criteria, 'success criterion', 'success criteria')}."
        )
    else:
        sentences.append("No automated failures found.")
    if summary.needs_review_items:
        verb = "needs" if summary.needs_review_items == 1 else "need"
        sentences.append(
            f"{_plural(summary.needs_review_items, 'item', 'items')} across "
            f"{_plural(summary.needs_review_criteria, 'criterion', 'criteria')} {verb} human review."
        )
    if summary.best_practice_failures:
        sentences.append(
            f"{_plural(summary.best_practice_failures, 'best-practice failure', 'best-practice failures')} "
            "(not WCAG requirements)."
        )
    if summary.not_tested_criteria:
        verb = "wasn't" if summary.not_tested_criteria == 1 else "weren't"
        sentences.append(
            f"{_plural(summary.not_tested_criteria, 'criterion', 'criteria')} {verb} tested automatically."
        )
    if not summary.failures:
        sentences.append(NO_FAILURES_CAVEAT)
    return f"{target_label(target)}: " + " ".join(sentences)


def _criterion(
    sc: SuccessCriterion,
    rule_map: RuleMap,
    ran: set[str],
    violations: dict[str, dict[str, Any]],
    incomplete: dict[str, dict[str, Any]],
    limits: ScanLimits,
) -> tuple[CriterionResult, int, int]:
    """The criterion's result, with its violation and review counts before the cap."""
    rules = tuple(r for r in rule_map.rules_for_criterion(sc.number) if r.id in ran)
    failed: list[Finding] = []
    review: list[Finding] = []
    for rule in rules:
        if rule.id in violations:
            failed.extend(_findings(violations[rule.id], rule, AUTOMATED, limits))
        if rule.id in incomplete:
            review.extend(_findings(incomplete[rule.id], rule, NEEDS_REVIEW, limits))
    if not rules:
        outcome: CriterionOutcome = "not_tested"
    elif failed:
        outcome = "failed"
    elif review:
        outcome = "needs_review"
    else:
        outcome = "no_automated_failures"
    findings = failed + review  # violations first
    result = CriterionResult(
        number=sc.number,
        name=sc.name,
        level=sc.level,
        understanding_url=sc.understanding_url,
        outcome=outcome,
        rules=tuple(r.id for r in rules),
        findings=tuple(findings[: limits.max_findings]),
        findings_total=len(findings),
    )
    return result, len(failed), len(review)


def _obsolete(sc: SuccessCriterion) -> CriterionResult:
    """Obsolete criteria never fail: any results mapped to them are dropped (FR-009)."""
    return CriterionResult(
        number=sc.number,
        name=sc.name,
        level=sc.level,
        understanding_url=sc.understanding_url,
        outcome="obsolete",
        rules=(),
        findings=(),
        findings_total=0,
    )


def build_results(
    raw: dict[str, Any], rule_map: RuleMap, target: ScanTarget, limits: ScanLimits = LIMITS
) -> tuple[tuple[CriterionResult, ...], tuple[BestPracticeResult, ...], Summary]:
    """Criteria (every one in the target, by number), failed best-practice checks (by rule id), and the summary."""
    violations = _by_rule(raw.get("violations", []))
    incomplete = _by_rule(raw.get("incomplete", []))
    ran = set(violations) | set(incomplete) | set(raw.get("passes", [])) | set(raw.get("inapplicable", []))

    counted = [_criterion(sc, rule_map, ran, violations, incomplete, limits) for sc in rule_map.target_criteria(target)]
    obsolete = [_obsolete(sc) for sc in rule_map.obsolete_criteria(target)]
    current = [c for c, _, _ in counted]
    criteria = tuple(sorted(current + obsolete, key=lambda c: tuple(int(p) for p in c.number.split("."))))

    best: list[BestPracticeResult] = []
    for rule_id in sorted(violations):
        rule = rule_map.rules.get(rule_id)
        if rule is None or not rule.best_practice:
            continue
        findings = _findings(violations[rule_id], rule, AUTOMATED, limits)
        best.append(
            BestPracticeResult(
                rule_id=rule.id,
                help=rule.help,
                description=rule.description,
                help_url=rule.help_url,
                findings=tuple(findings[: limits.max_findings]),
                findings_total=len(findings),
            )
        )

    def count(outcome: CriterionOutcome) -> int:
        return sum(1 for c in criteria if c.outcome == outcome)

    summary = Summary(
        failures=sum(n for _, n, _ in counted),
        failed_criteria=count("failed"),
        # Review items under a criterion that failed are shown there too, but counted only where review decides.
        needs_review_items=sum(n for c, _, n in counted if c.outcome == "needs_review"),
        needs_review_criteria=count("needs_review"),
        best_practice_failures=sum(b.findings_total for b in best),
        no_automated_failures_criteria=count("no_automated_failures"),
        not_tested_criteria=count("not_tested"),
        obsolete_criteria=count("obsolete"),
        text="",
    )
    return criteria, tuple(best), replace(summary, text=summary_text(summary, target))
