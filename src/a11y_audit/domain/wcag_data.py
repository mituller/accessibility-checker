"""Load and verify the bundled WCAG data (research R3, R4; data-model.md)."""

import hashlib
import json
from datetime import date
from importlib import resources
from pathlib import Path
from typing import Any, cast

from a11y_audit.domain.html_text import convert
from a11y_audit.domain.models import DataIntegrityError, DataSource, Level, SuccessCriterion

_LEVELS: tuple[Level, ...] = ("A", "AA", "AAA")
_VERSIONS = ("2.0", "2.1", "2.2")
_UNDERSTANDING_URL = "https://www.w3.org/WAI/WCAG{version}/Understanding/{short_id}.html"


def _default_data_dir() -> Path:
    return Path(str(resources.files("a11y_audit") / "data" / "wcag"))


def _read_manifest(data_dir: Path) -> DataSource:
    path = data_dir / "manifest.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return DataSource(
            source_url=str(raw["source_url"]),
            retrieved=date.fromisoformat(raw["retrieved"]),
            sha256=str(raw["sha256"]),
            wcag_version=str(raw["wcag_version"]),
            license_url=str(raw["license_url"]),
        )
    except FileNotFoundError as exc:
        raise DataIntegrityError(f"WCAG data manifest not found: {path}") from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise DataIntegrityError(f"WCAG data manifest is invalid: {path} ({exc!r})") from exc


def _build(raw: dict[str, Any], source: DataSource) -> SuccessCriterion:
    name = str(raw["handle"])
    raw_level = str(raw.get("level") or "")
    obsolete = raw_level == "" or "Obsolete and removed" in name
    if not obsolete and raw_level not in _LEVELS:
        raise DataIntegrityError(f"Success criterion {raw['num']} has unknown level {raw_level!r}")
    versions = tuple(v for v in _VERSIONS if v in raw["versions"])
    if not versions or len(versions) != len(raw["versions"]):
        raise DataIntegrityError(f"Success criterion {raw['num']} has unexpected versions {raw['versions']!r}")
    converted = convert(str(raw["content"]))
    short_id = str(raw["id"])
    return SuccessCriterion(
        number=str(raw["num"]),
        name=name,
        short_id=short_id,
        alt_ids=tuple(str(a) for a in raw.get("alt_id") or ()),
        level=None if obsolete else cast(Level, raw_level),
        status="obsolete" if obsolete else "current",
        versions=versions,
        text=converted.text,
        notes=converted.notes,
        defined_terms=converted.defined_terms,
        understanding_url=_UNDERSTANDING_URL.format(version=source.wcag_version.replace(".", ""), short_id=short_id),
    )


def _check(criteria: tuple[SuccessCriterion, ...]) -> None:
    for field in ("number", "name", "short_id"):
        values = [getattr(sc, field) for sc in criteria]
        if len(values) != len(set(values)):
            raise DataIntegrityError(f"Success criterion {field} values are not unique")
    identifiers = [sc.short_id for sc in criteria] + [alt for sc in criteria for alt in sc.alt_ids]
    if len(identifiers) != len(set(identifiers)):
        raise DataIntegrityError("Success criterion identifiers are not unique")


def load_wcag(data_path: Path | None = None) -> tuple[DataSource, tuple[SuccessCriterion, ...]]:
    """Read the manifest and WCAG JSON from `data_path` (default: the bundled package data).

    Raises DataIntegrityError if the manifest is missing or invalid, if the data's SHA-256 does not
    match the manifest, or if the data breaks the rules in data-model.md.
    """
    data_dir = data_path or _default_data_dir()
    source = _read_manifest(data_dir)
    raw_bytes = (data_dir / "wcag.json").read_bytes()
    actual = hashlib.sha256(raw_bytes).hexdigest()
    if actual != source.sha256:
        raise DataIntegrityError(
            f"WCAG data does not match its manifest: expected SHA-256 {source.sha256}, actual {actual}"
        )
    data = json.loads(raw_bytes)
    criteria: list[SuccessCriterion] = []
    for principle in data["principles"]:
        for guideline in principle["guidelines"]:
            for raw in guideline["successcriteria"]:
                if str(raw["num"]).rsplit(".", 1)[0] != guideline["num"]:
                    raise DataIntegrityError(f"Success criterion {raw['num']} is under guideline {guideline['num']}")
                criteria.append(_build(raw, source))
    result = tuple(criteria)
    _check(result)
    return source, result
