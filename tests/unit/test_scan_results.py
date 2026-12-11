"""T024 (US1) and T042 (US2): axe results to criteria, best practices and summary (research R5; data-model.md)."""

from typing import Any

import pytest

from a11y_audit.domain.scan.address import ScanTarget
from a11y_audit.domain.scan.limits import LIMITS
from a11y_audit.domain.scan.mapping import RuleMap, load_axe
from a11y_audit.domain.scan.results import (
    AUTOMATED,
    NEEDS_REVIEW,
    CriterionResult,
    build_results,
    excerpt,
    locator,
)
from a11y_audit.domain.wcag_data import load_wcag

AA22 = ScanTarget("2.2", "AA")
FORBIDDEN_WORDS = ("pass", "conform", "complian", "accessible")


@pytest.fixture(scope="module")
def rule_map() -> RuleMap:
    return load_axe(load_wcag()[1]).rule_map


def node(html: str = "<img src=a.png>", target: Any = None, summary: str = "Fix this") -> dict[str, Any]:
    return {"html": html, "target": target or ["img"], "failureSummary": summary}


def item(rule_id: str, *nodes: dict[str, Any], impact: str | None = "serious") -> dict[str, Any]:
    return {"id": rule_id, "impact": impact, "nodes": list(nodes) or [node()]}


def raw(
    rule_map: RuleMap,
    violations: list[dict[str, Any]] = (),  # type: ignore[assignment]
    incomplete: list[dict[str, Any]] = (),  # type: ignore[assignment]
    target: ScanTarget = AA22,
) -> dict[str, Any]:
    """axe output where every rule for the target ran; those without results passed."""
    flagged = {i["id"] for i in [*violations, *incomplete]}
    return {
        "violations": list(violations),
        "incomplete": list(incomplete),
        "passes": [r for r in rule_map.rules_to_run(target) if r not in flagged],
        "inapplicable": [],
    }


def by_number(criteria: tuple[CriterionResult, ...]) -> dict[str, CriterionResult]:
    return {c.number: c for c in criteria}


# --- T024 (US1) --------------------------------------------------------------------------------------------------


def test_violations_grouped_by_criterion_in_number_order(rule_map: RuleMap) -> None:
    criteria, _, summary = build_results(
        raw(rule_map, [item("color-contrast"), item("image-alt", node(), node()), item("link-name")]), rule_map, AA22
    )
    numbers = [c.number for c in criteria]
    assert numbers == sorted(numbers, key=lambda n: tuple(map(int, n.split("."))))
    found = by_number(criteria)
    assert found["1.1.1"].outcome == "failed"
    assert [f.rule_id for f in found["1.1.1"].findings] == ["image-alt", "image-alt"]
    assert found["1.4.3"].outcome == "failed"
    # link-name maps to 2.4.4 and 4.1.2: its element is listed under both.
    assert found["2.4.4"].outcome == found["4.1.2"].outcome == "failed"
    assert summary.failures == 5
    assert summary.failed_criteria == 4


def test_criterion_details_come_from_the_wcag_data(rule_map: RuleMap) -> None:
    criteria, _, _ = build_results(raw(rule_map, [item("image-alt")]), rule_map, AA22)
    sc = rule_map.criteria["1.1.1"]
    result = by_number(criteria)["1.1.1"]
    assert (result.name, result.level, result.understanding_url) == (sc.name, sc.level, sc.understanding_url)
    assert result.rules == tuple(r.id for r in rule_map.rules_for_criterion("1.1.1"))


def test_findings_capped_with_total(rule_map: RuleMap) -> None:
    nodes = [node(f"<img id=i{n}>", [f"#i{n}"]) for n in range(LIMITS.max_findings + 7)]
    criteria, _, summary = build_results(raw(rule_map, [item("image-alt", *nodes)]), rule_map, AA22)
    result = by_number(criteria)["1.1.1"]
    assert len(result.findings) == LIMITS.max_findings == 20
    assert result.findings_total == 27
    assert summary.failures == 27


def test_excerpt_cut_with_ellipsis() -> None:
    long = "<div>" + "x" * 400 + "</div>"
    cut = excerpt(long)
    assert len(cut) == LIMITS.max_excerpt_chars == 300
    assert cut.endswith("…")
    assert excerpt("<b>short</b>") == "<b>short</b>"


def test_finding_fields(rule_map: RuleMap) -> None:
    criteria, _, _ = build_results(
        raw(rule_map, [item("image-alt", node("<img src=x>", ["#hero"], "Fix any of the following: no alt"))]),
        rule_map,
        AA22,
    )
    finding = by_number(criteria)["1.1.1"].findings[0]
    assert finding.determination == AUTOMATED == "automated"
    assert finding.impact == "serious"
    assert finding.locator == "#hero"
    assert finding.html_excerpt == "<img src=x>"
    assert finding.what_was_wrong == "Fix any of the following: no alt"
    assert finding.help == rule_map.rules["image-alt"].help
    assert finding.help_url.startswith("https://dequeuniversity.com/rules/axe/4.14/image-alt")


def test_frame_locator() -> None:
    assert locator(["iframe#a", "img"]) == "iframe#a >> img"
    assert locator([["my-widget", "button"]]) == "my-widget button"
    assert locator("img") == "img"


def test_summary_in_words(rule_map: RuleMap) -> None:
    _, _, summary = build_results(raw(rule_map, [item("image-alt"), item("color-contrast")]), rule_map, AA22)
    assert summary.text.startswith("WCAG 2.2, levels A and AA: 2 failures across 2 success criteria.")
    assert f"{summary.not_tested_criteria} criteria weren't tested automatically." in summary.text
    assert "doesn't mean the page meets WCAG" not in summary.text
    lowered = summary.text.lower()
    assert not any(word in lowered for word in FORBIDDEN_WORDS)


def test_summary_without_failures_has_the_caveat(rule_map: RuleMap) -> None:
    _, _, summary = build_results(raw(rule_map), rule_map, AA22)
    assert summary.failures == 0
    assert "No automated failures found." in summary.text
    assert summary.text.endswith("No automated failures doesn't mean the page meets WCAG.")
    assert not any(word in summary.text.lower() for word in FORBIDDEN_WORDS)


def test_singular_wording(rule_map: RuleMap) -> None:
    _, _, summary = build_results(raw(rule_map, [item("image-alt")]), rule_map, AA22)
    assert "1 failure across 1 success criterion." in summary.text


# --- T042 (US2) --------------------------------------------------------------------------------------------------


def test_outcome_precedence(rule_map: RuleMap) -> None:
    criteria, _, summary = build_results(
        raw(
            rule_map,
            violations=[item("image-alt")],
            incomplete=[item("image-alt", node("<img src=b>")), item("color-contrast", impact=None)],
        ),
        rule_map,
        AA22,
    )
    found = by_number(criteria)
    # 1.1.1 has both: failed wins, violations listed first.
    assert found["1.1.1"].outcome == "failed"
    assert [f.determination for f in found["1.1.1"].findings] == [AUTOMATED, NEEDS_REVIEW]
    # 1.4.3 has only a review item.
    assert found["1.4.3"].outcome == "needs_review"
    assert found["1.4.3"].findings[0].determination == NEEDS_REVIEW == "partially automated, needs human review"
    assert found["1.4.3"].findings[0].impact is None
    # 3.1.1 ran and found nothing; 1.2.3 has no rule.
    assert found["3.1.1"].outcome == "no_automated_failures"
    assert found["1.2.3"].outcome == "not_tested"
    assert found["1.2.3"].rules == ()
    assert summary.failures == 1
    assert (summary.needs_review_items, summary.needs_review_criteria) == (1, 1)
    assert "1 item across 1 criterion needs human review." in summary.text


def test_rule_that_did_not_run_is_not_counted(rule_map: RuleMap) -> None:
    result = raw(rule_map)
    result["passes"] = [r for r in result["passes"] if r != "html-has-lang" and r != "html-lang-valid"]
    criteria, _, _ = build_results(result, rule_map, AA22)
    assert "html-has-lang" not in by_number(criteria)["3.1.1"].rules


@pytest.mark.parametrize(("version", "level"), [("2.0", "A"), ("2.0", "AA"), ("2.1", "A"), ("2.1", "AA"),
                                                ("2.2", "A"), ("2.2", "AA")])  # fmt: skip
def test_every_target_criterion_exactly_once(rule_map: RuleMap, version: str, level: str) -> None:
    target = ScanTarget(version, level)  # type: ignore[arg-type]
    criteria, _, summary = build_results(raw(rule_map, target=target), rule_map, target)
    numbers = [c.number for c in criteria]
    assert len(numbers) == len(set(numbers))
    expected = {sc.number for sc in rule_map.target_criteria(target)} | {
        sc.number for sc in rule_map.obsolete_criteria(target)
    }
    assert set(numbers) == expected
    assert (
        summary.failed_criteria
        + summary.needs_review_criteria
        + summary.no_automated_failures_criteria
        + summary.not_tested_criteria
        + summary.obsolete_criteria
    ) == len(criteria)


@pytest.mark.parametrize("version", ["2.0", "2.1"])
def test_parsing_obsolete_and_never_failed(rule_map: RuleMap, version: str) -> None:
    target = ScanTarget(version, "AA")  # type: ignore[arg-type]
    # Even if a deprecated 4.1.1 rule reported something, 4.1.1 stays obsolete.
    result = raw(rule_map, [item("duplicate-id")], target=target)
    criteria, _, summary = build_results(result, rule_map, target)
    parsing = by_number(criteria)["4.1.1"]
    assert parsing.outcome == "obsolete"
    assert parsing.findings == ()
    assert summary.failures == 0
    assert summary.obsolete_criteria == 1


def test_parsing_absent_in_22(rule_map: RuleMap) -> None:
    criteria, _, _ = build_results(raw(rule_map), rule_map, AA22)
    assert "4.1.1" not in by_number(criteria)


def test_best_practices_kept_apart(rule_map: RuleMap) -> None:
    criteria, best, summary = build_results(
        raw(rule_map, [item("region", node(), node(), node()), item("landmark-one-main")]), rule_map, AA22
    )
    assert [b.rule_id for b in best] == ["landmark-one-main", "region"]
    assert best[1].findings_total == 3
    assert best[1].help == rule_map.rules["region"].help
    assert all(f.rule_id not in {"region", "landmark-one-main"} for c in criteria for f in c.findings)
    assert summary.failures == 0
    assert summary.best_practice_failures == 4
    assert "4 best-practice failures (not WCAG requirements)." in summary.text
    assert summary.text.endswith("No automated failures doesn't mean the page meets WCAG.")


def test_best_practice_review_items_are_not_listed(rule_map: RuleMap) -> None:
    _, best, _ = build_results(raw(rule_map, incomplete=[item("frame-tested")]), rule_map, AA22)
    assert best == ()


def test_level_a_summary_label(rule_map: RuleMap) -> None:
    target = ScanTarget("2.1", "A")
    _, _, summary = build_results(raw(rule_map, target=target), rule_map, target)
    assert summary.text.startswith("WCAG 2.1, level A: ")
