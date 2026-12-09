"""D-01 to D-12: bundled WCAG data and loading (plan.md Test Plan)."""

import hashlib
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from a11y_audit.domain.models import DataIntegrityError, SuccessCriterion
from a11y_audit.domain.wcag_data import load_wcag
from helpers import DATA_DIR, copy_data, raw_wcag, tamper

SOURCE, CRITERIA = load_wcag()
BY_NUMBER = {sc.number: sc for sc in CRITERIA}


def test_d01_loads_87_criteria() -> None:
    assert len(CRITERIA) == 87


def test_d02_counts_by_level_and_status() -> None:
    levels = Counter(sc.level for sc in CRITERIA)
    assert levels == {"A": 31, "AA": 24, "AAA": 31, None: 1}
    obsolete = [sc.number for sc in CRITERIA if sc.status == "obsolete"]
    assert obsolete == ["4.1.1"]


def test_d03_hierarchy() -> None:
    data = raw_wcag()
    for principle in data["principles"]:
        for guideline in principle["guidelines"]:
            assert guideline["num"].startswith(principle["num"] + ".")
            for sc in guideline["successcriteria"]:
                assert sc["num"].rsplit(".", 1)[0] == guideline["num"]
    assert [sc.number for sc in CRITERIA] == [
        sc["num"] for p in data["principles"] for g in p["guidelines"] for sc in g["successcriteria"]
    ]


def test_d04_uniqueness() -> None:
    for field in ("number", "name", "short_id"):
        values = [getattr(sc, field) for sc in CRITERIA]
        assert len(values) == len(set(values)), field
    alt_ids = [alt for sc in CRITERIA for alt in sc.alt_ids]
    assert len(alt_ids) == 61
    assert len(set(alt_ids)) == len(alt_ids)
    assert not set(alt_ids) & {sc.short_id for sc in CRITERIA}


def test_d05_number_format() -> None:
    assert all(re.fullmatch(r"\d+\.\d+\.\d+", sc.number) for sc in CRITERIA)


@pytest.mark.parametrize("sc", CRITERIA, ids=lambda sc: sc.number)
def test_d06_level_is_none_exactly_when_obsolete(sc: SuccessCriterion) -> None:
    assert (sc.level is None) == (sc.status == "obsolete")


@pytest.mark.parametrize("sc", CRITERIA, ids=lambda sc: sc.number)
def test_d07_versions(sc: SuccessCriterion) -> None:
    assert sc.versions
    assert set(sc.versions) <= {"2.0", "2.1", "2.2"}
    assert list(sc.versions) == sorted(sc.versions)


def test_d07_version_examples() -> None:
    assert BY_NUMBER["2.4.11"].versions == ("2.2",)
    assert BY_NUMBER["4.1.1"].versions == ("2.0", "2.1")
    assert BY_NUMBER["1.4.3"].versions == ("2.0", "2.1", "2.2")


@pytest.mark.parametrize("sc", CRITERIA, ids=lambda sc: sc.number)
def test_d08_understanding_links(sc: SuccessCriterion) -> None:
    assert sc.understanding_url == f"https://www.w3.org/WAI/WCAG22/Understanding/{sc.short_id}.html"


def test_d09_manifest() -> None:
    assert SOURCE.source_url == "https://www.w3.org/WAI/WCAG22/wcag.json"
    assert isinstance(SOURCE.retrieved, date)
    assert re.fullmatch(r"[0-9a-f]{64}", SOURCE.sha256)
    assert SOURCE.wcag_version == "2.2"
    assert SOURCE.license_url.startswith("https://www.w3.org/")


def test_d10_hash_matches_bundled_file() -> None:
    assert SOURCE.sha256 == hashlib.sha256((DATA_DIR / "wcag.json").read_bytes()).hexdigest()


def test_d11_hash_mismatch_names_both_hashes(tmp_path: Path) -> None:
    data_dir = copy_data(tmp_path)
    tamper(data_dir)
    actual = hashlib.sha256((data_dir / "wcag.json").read_bytes()).hexdigest()
    with pytest.raises(DataIntegrityError) as excinfo:
        load_wcag(data_dir)
    assert SOURCE.sha256 in str(excinfo.value)
    assert actual in str(excinfo.value)


@pytest.mark.parametrize(
    "manifest_text",
    [None, "not json", json.dumps({"source_url": "https://example.org"})],
    ids=["missing", "invalid-json", "missing-fields"],
)
def test_d12_missing_or_invalid_manifest(tmp_path: Path, manifest_text: str | None) -> None:
    data_dir = copy_data(tmp_path)
    manifest = data_dir / "manifest.json"
    if manifest_text is None:
        manifest.unlink()
    else:
        manifest.write_text(manifest_text, encoding="utf-8")
    with pytest.raises(DataIntegrityError, match="manifest"):
        load_wcag(data_dir)
