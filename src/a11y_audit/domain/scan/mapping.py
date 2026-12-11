"""The vendored axe-core files and the map from axe rules to WCAG success criteria (research R5; data-model.md RuleMap).

axe tags each rule with the criteria it tests as `wcagPGC`: principle digit, guideline digit, criterion digits
(`wcag111` is 1.1.1, `wcag1411` is 1.4.11). Level tags such as `wcag2a` or `wcag21aa` are ignored: version and level
come from the bundled WCAG data.
"""

import hashlib
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

from a11y_audit.domain.models import DataIntegrityError, SuccessCriterion
from a11y_audit.domain.scan.address import ScanTarget

_CRITERION_TAG = re.compile(r"wcag([1-4])([1-9])(\d+)")
# Rules axe itself leaves out by default (its `tagExclude`); they never run here.
_EXCLUDED_TAGS = frozenset({"experimental", "deprecated"})
BEST_PRACTICE_TAG = "best-practice"


def criterion_from_tag(tag: str) -> str | None:
    """`wcag1411` → "1.4.11"; any other tag → None."""
    match = _CRITERION_TAG.fullmatch(tag)
    return ".".join(match.groups()) if match else None


@dataclass(frozen=True, slots=True)
class AxeRule:
    id: str
    enabled: bool
    tags: tuple[str, ...]
    help: str
    description: str
    help_url: str
    criteria: tuple[str, ...]

    @property
    def excluded(self) -> bool:
        """Experimental and deprecated rules never run."""
        return bool(_EXCLUDED_TAGS & set(self.tags))

    @property
    def best_practice(self) -> bool:
        """A best-practice rule with no WCAG criterion (FR-018)."""
        return BEST_PRACTICE_TAG in self.tags and not self.criteria


@dataclass(frozen=True, slots=True)
class AxeManifest:
    name: str
    version: str
    source_url: str
    homepage: str
    license: str
    axe_sha256: str
    rules_sha256: str


@dataclass(frozen=True, slots=True)
class RuleMap:
    """data-model.md RuleMap: rule id → criterion numbers, and the best-practice rules."""

    rules: dict[str, AxeRule]
    criteria: dict[str, SuccessCriterion]

    def target_criteria(self, target: ScanTarget) -> tuple[SuccessCriterion, ...]:
        """Current criteria in the target's version at its levels, in number order."""
        levels = target.levels()
        found = [
            sc
            for sc in self.criteria.values()
            if sc.status == "current" and sc.level in levels and target.wcag_version in sc.versions
        ]
        return tuple(sorted(found, key=number_key))

    def obsolete_criteria(self, target: ScanTarget) -> tuple[SuccessCriterion, ...]:
        found = [sc for sc in self.criteria.values() if sc.status == "obsolete" and target.wcag_version in sc.versions]
        return tuple(sorted(found, key=number_key))

    def rules_for_criterion(self, number: str) -> tuple[AxeRule, ...]:
        """The runnable rules that test one criterion."""
        return tuple(r for r in self.rules.values() if not r.excluded and number in r.criteria)

    def best_practice_rules(self) -> tuple[AxeRule, ...]:
        return tuple(r for r in self.rules.values() if not r.excluded and r.enabled and r.best_practice)

    def rules_to_run(self, target: ScanTarget) -> tuple[str, ...]:
        """Rule ids for axe's `runOnly`: every runnable rule for a target criterion, plus the best-practice rules.

        A rule axe turns off by default but that tests a target criterion (target-size, 2.5.8 AA) is included;
        rules that test only AAA criteria are not.
        """
        wanted = {sc.number for sc in self.target_criteria(target)}
        ids = {r.id for r in self.rules.values() if not r.excluded and wanted & set(r.criteria)}
        ids.update(r.id for r in self.best_practice_rules())
        return tuple(sorted(ids))

    def untested(self, target: ScanTarget) -> tuple[SuccessCriterion, ...]:
        """Target criteria no rule tests: "not tested automatically"."""
        return tuple(sc for sc in self.target_criteria(target) if not self.rules_for_criterion(sc.number))


@dataclass(frozen=True, slots=True)
class AxeData:
    manifest: AxeManifest
    script: str
    rule_map: RuleMap


def number_key(sc: SuccessCriterion) -> tuple[int, ...]:
    return tuple(int(part) for part in sc.number.split("."))


def _default_dir() -> Path:
    return Path(str(resources.files("a11y_audit") / "data" / "axe"))


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_manifest(data_dir: Path) -> AxeManifest:
    path = data_dir / "manifest.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return AxeManifest(
            name=str(raw["name"]),
            version=str(raw["version"]),
            source_url=str(raw["source_url"]),
            homepage=str(raw["homepage"]),
            license=str(raw["license"]),
            axe_sha256=str(raw["axe_sha256"]),
            rules_sha256=str(raw["rules_sha256"]),
        )
    except FileNotFoundError as exc:
        raise DataIntegrityError(f"axe manifest not found: {path}") from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise DataIntegrityError(f"axe manifest is invalid: {path} ({exc!r})") from exc


def _build_rule(raw: dict[str, Any]) -> AxeRule:
    tags = tuple(str(t) for t in raw["tags"])
    criteria = tuple(dict.fromkeys(c for c in (criterion_from_tag(t) for t in tags) if c))
    return AxeRule(
        id=str(raw["id"]),
        enabled=bool(raw["enabled"]),
        tags=tags,
        help=str(raw["help"]),
        description=str(raw["description"]),
        help_url=str(raw["help_url"]),
        criteria=criteria,
    )


def build_rule_map(raw_rules: Iterable[dict[str, Any]], criteria: Iterable[SuccessCriterion]) -> RuleMap:
    by_number = {sc.number: sc for sc in criteria}
    rules: dict[str, AxeRule] = {}
    try:
        for raw in raw_rules:
            rule = _build_rule(raw)
            if rule.id in rules:
                raise DataIntegrityError(f"axe rule {rule.id} is listed twice")
            unknown = [c for c in rule.criteria if c not in by_number]
            if unknown:
                raise DataIntegrityError(f"axe rule {rule.id} names criteria not in the WCAG data: {unknown}")
            rules[rule.id] = rule
    except (KeyError, TypeError) as exc:
        raise DataIntegrityError(f"axe rules are invalid ({exc!r})") from exc
    return RuleMap(rules=rules, criteria=by_number)


def load_axe(criteria: Iterable[SuccessCriterion], data_path: Path | None = None) -> AxeData:
    """Read the vendored axe files from `data_path` (default: the bundled package data).

    Raises DataIntegrityError if the manifest is missing or invalid, if a file's SHA-256 doesn't match it, or if a
    rule names a criterion that isn't in the WCAG data.
    """
    data_dir = data_path or _default_dir()
    manifest = _read_manifest(data_dir)
    script_bytes = (data_dir / "axe.min.js").read_bytes()
    rules_bytes = (data_dir / "rules.json").read_bytes()
    for label, expected, actual in (
        ("axe.min.js", manifest.axe_sha256, _sha256(script_bytes)),
        ("rules.json", manifest.rules_sha256, _sha256(rules_bytes)),
    ):
        if expected != actual:
            raise DataIntegrityError(
                f"{label} does not match its manifest: expected SHA-256 {expected}, actual {actual}"
            )
    try:
        raw_rules = json.loads(rules_bytes)
    except ValueError as exc:
        raise DataIntegrityError(f"rules.json is not valid JSON ({exc!r})") from exc
    return AxeData(manifest=manifest, script=script_bytes.decode("utf-8"), rule_map=build_rule_map(raw_rules, criteria))
