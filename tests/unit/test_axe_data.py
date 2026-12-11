"""T010: the vendored axe-core data and its map to WCAG criteria (research R5; Principle V)."""

import json
import shutil
from pathlib import Path

import pytest

from a11y_audit.domain.models import DataIntegrityError
from a11y_audit.domain.scan.address import ScanTarget
from a11y_audit.domain.scan.mapping import AxeData, criterion_from_tag, load_axe
from a11y_audit.domain.wcag_data import load_wcag

AXE_DIR = Path(__file__).resolve().parents[2] / "src" / "a11y_audit" / "data" / "axe"


@pytest.fixture(scope="module")
def criteria():
    return load_wcag()[1]


@pytest.fixture(scope="module")
def axe(criteria) -> AxeData:
    return load_axe(criteria)


def test_manifest_matches_files(axe: AxeData) -> None:
    assert axe.manifest.version == "4.14.1"
    assert axe.manifest.license == "MPL-2.0"
    assert axe.script.startswith("/*! axe")
    assert (AXE_DIR / "LICENSE-axe-core.txt").exists()


@pytest.mark.parametrize("name", ["axe.min.js", "rules.json"])
def test_changed_file_is_refused(tmp_path: Path, criteria, name: str) -> None:
    copy = tmp_path / "axe"
    shutil.copytree(AXE_DIR, copy)
    with (copy / name).open("a", encoding="utf-8") as f:
        f.write(" ")
    with pytest.raises(DataIntegrityError, match=name):
        load_axe(criteria, copy)


def test_missing_manifest_is_refused(tmp_path: Path, criteria) -> None:
    with pytest.raises(DataIntegrityError, match="manifest"):
        load_axe(criteria, tmp_path)


@pytest.mark.parametrize(
    ("tag", "number"),
    [
        ("wcag111", "1.1.1"),
        ("wcag1411", "1.4.11"),
        ("wcag258", "2.5.8"),
        ("wcag2a", None),
        ("wcag21aa", None),
        ("wcag2a-obsolete", None),
        ("best-practice", None),
    ],
)
def test_criterion_tags(tag: str, number: str | None) -> None:
    assert criterion_from_tag(tag) == number


def test_every_criterion_tag_names_a_bundled_criterion(axe: AxeData) -> None:
    raw = json.loads((AXE_DIR / "rules.json").read_text(encoding="utf-8"))
    tags = {t for r in raw for t in r["tags"] if criterion_from_tag(t)}
    assert tags
    assert all(criterion_from_tag(t) in axe.rule_map.criteria for t in tags)


def test_unknown_criterion_is_refused(criteria) -> None:
    from a11y_audit.domain.scan.mapping import build_rule_map

    bad = [{"id": "x", "enabled": True, "tags": ["wcag199"], "help": "", "description": "", "help_url": ""}]
    with pytest.raises(DataIntegrityError, match=r"1\.9\.9"):
        build_rule_map(bad, criteria)


def test_best_practice_rules_have_no_criterion(axe: AxeData) -> None:
    rules = axe.rule_map.best_practice_rules()
    assert len(rules) >= 20
    assert all(not r.criteria and "best-practice" in r.tags for r in rules)
    assert "region" in {r.id for r in rules}


def test_experimental_and_deprecated_rules_never_run(axe: AxeData) -> None:
    run = set(axe.rule_map.rules_to_run(ScanTarget("2.2", "AA")))
    for rule in axe.rule_map.rules.values():
        if {"experimental", "deprecated"} & set(rule.tags):
            assert rule.id not in run
    assert {"p-as-heading", "duplicate-id", "hidden-content"}.isdisjoint(run)


def test_target_size_runs_only_for_22_aa(axe: AxeData) -> None:
    assert "target-size" in axe.rule_map.rules_to_run(ScanTarget("2.2", "AA"))
    assert "target-size" not in axe.rule_map.rules_to_run(ScanTarget("2.2", "A"))
    assert "target-size" not in axe.rule_map.rules_to_run(ScanTarget("2.1", "AA"))


def test_aaa_only_rules_never_run(axe: AxeData) -> None:
    run = set(axe.rule_map.rules_to_run(ScanTarget("2.2", "AA")))
    assert {"color-contrast-enhanced", "identical-links-same-purpose", "meta-refresh-no-exceptions"}.isdisjoint(run)
    assert {"color-contrast", "image-alt", "label", "html-has-lang"} <= run


def test_level_a_leaves_out_aa_rules(axe: AxeData) -> None:
    assert "color-contrast" not in axe.rule_map.rules_to_run(ScanTarget("2.2", "A"))


def test_target_criteria_follow_version_and_level(axe: AxeData) -> None:
    numbers = lambda t: [sc.number for sc in axe.rule_map.target_criteria(t)]  # noqa: E731
    aa22 = numbers(ScanTarget("2.2", "AA"))
    assert "2.5.8" in aa22 and "1.4.11" in aa22
    assert "1.4.11" not in numbers(ScanTarget("2.0", "AA"))
    assert "1.4.3" not in numbers(ScanTarget("2.2", "A"))
    assert "4.1.1" not in aa22
    assert aa22 == sorted(aa22, key=lambda n: tuple(map(int, n.split("."))))


def test_parsing_is_obsolete(axe: AxeData) -> None:
    """data-model.md: 4.1.1 Parsing is in 2.0 and 2.1 targets only, as obsolete (FR-009)."""
    assert [sc.number for sc in axe.rule_map.obsolete_criteria(ScanTarget("2.1", "AA"))] == ["4.1.1"]
    assert [sc.number for sc in axe.rule_map.obsolete_criteria(ScanTarget("2.0", "A"))] == ["4.1.1"]
    assert axe.rule_map.obsolete_criteria(ScanTarget("2.2", "AA")) == ()


def test_untested_criteria(axe: AxeData) -> None:
    target = ScanTarget("2.2", "AA")
    untested = {sc.number for sc in axe.rule_map.untested(target)}
    tested = {sc.number for sc in axe.rule_map.target_criteria(target)} - untested
    assert {"1.2.3", "2.4.7", "3.3.1"} <= untested
    assert {"1.1.1", "1.2.2", "1.4.3", "2.5.8", "3.1.1", "4.1.2"} <= tested
    # 1.3.4 Orientation is tested only by an experimental rule, so it counts as untested.
    assert "1.3.4" in untested
