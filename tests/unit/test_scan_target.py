"""T048: the criteria each of the six scan targets checks (data-model.md ScanTarget.wcag_version, ScanTarget.level).

The expected sets are computed straight from the bundled wcag.json, not through RuleMap, and the counts are the
W3C's published A and AA totals for each version, less 4.1.1 where it is obsolete.
"""

import json
from pathlib import Path

import pytest

from a11y_audit.domain.scan.address import ScanTarget
from a11y_audit.domain.scan.mapping import RuleMap, load_axe
from a11y_audit.domain.wcag_data import load_wcag

WCAG_JSON = Path(__file__).resolve().parents[2] / "src" / "a11y_audit" / "data" / "wcag" / "wcag.json"

# (version, level) -> current criteria checked. 2.0: 25 A + 13 AA; 2.1: 30 A + 20 AA; 2.2: 31 A + 24 AA.
# 4.1.1 is obsolete in 2.0 and 2.1 (reported apart, never checked) and gone from 2.2.
COUNTS = {
    ("2.0", "A"): 24,
    ("2.0", "AA"): 37,
    ("2.1", "A"): 29,
    ("2.1", "AA"): 49,
    ("2.2", "A"): 31,
    ("2.2", "AA"): 55,
}
TARGETS = [ScanTarget(version, level) for version, level in COUNTS]  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def rule_map() -> RuleMap:
    return load_axe(load_wcag()[1]).rule_map


def _raw_criteria() -> list[dict[str, object]]:
    data = json.loads(WCAG_JSON.read_text(encoding="utf-8"))
    return [sc for p in data["principles"] for g in p["guidelines"] for sc in g["successcriteria"]]


def _expected(target: ScanTarget) -> set[str]:
    # An empty level marks an obsolete criterion in the W3C data (4.1.1); it is never checked.
    levels = {"A"} if target.level == "A" else {"A", "AA"}
    versions = {str(sc["num"]): (sc["level"], sc["versions"]) for sc in _raw_criteria()}
    return {num for num, (level, vs) in versions.items() if level in levels and target.wcag_version in vs}  # type: ignore[operator]


@pytest.mark.parametrize("target", TARGETS, ids=lambda t: f"{t.wcag_version}-{t.level}")
def test_target_criteria_match_the_data(rule_map: RuleMap, target: ScanTarget) -> None:
    numbers = [sc.number for sc in rule_map.target_criteria(target)]
    assert set(numbers) == _expected(target)
    assert len(numbers) == COUNTS[(target.wcag_version, target.level)]


@pytest.mark.parametrize("version", ["2.0", "2.1", "2.2"])
def test_aa_includes_a(rule_map: RuleMap, version: str) -> None:
    a = {sc.number for sc in rule_map.target_criteria(ScanTarget(version, "A"))}  # type: ignore[arg-type]
    aa = rule_map.target_criteria(ScanTarget(version, "AA"))  # type: ignore[arg-type]
    assert a < {sc.number for sc in aa}
    assert {sc.level for sc in aa} == {"A", "AA"}


@pytest.mark.parametrize("target", TARGETS, ids=lambda t: f"{t.wcag_version}-{t.level}")
def test_no_aaa_and_only_the_version(rule_map: RuleMap, target: ScanTarget) -> None:
    for sc in rule_map.target_criteria(target):
        assert sc.level != "AAA"
        assert target.wcag_version in sc.versions


def test_newer_criteria_stay_out_of_older_versions(rule_map: RuleMap) -> None:
    in_21 = {sc.number for sc in rule_map.target_criteria(ScanTarget("2.1", "AA"))}
    in_20 = {sc.number for sc in rule_map.target_criteria(ScanTarget("2.0", "AA"))}
    assert "2.4.11" not in in_21  # Focus Not Obscured (Minimum), new in 2.2
    assert "2.5.8" not in in_21  # Target Size (Minimum), new in 2.2
    assert "1.3.5" in in_21
    assert "1.3.5" not in in_20  # Identify Input Purpose, new in 2.1
    assert in_20 < in_21


@pytest.mark.parametrize(("version", "obsolete"), [("2.0", ["4.1.1"]), ("2.1", ["4.1.1"]), ("2.2", [])])
def test_obsolete_criteria(rule_map: RuleMap, version: str, obsolete: list[str]) -> None:
    for level in ("A", "AA"):
        target = ScanTarget(version, level)  # type: ignore[arg-type]
        assert [sc.number for sc in rule_map.obsolete_criteria(target)] == obsolete
        assert "4.1.1" not in {sc.number for sc in rule_map.target_criteria(target)}
