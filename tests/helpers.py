"""Shared test helpers: raw WCAG data access and tampered copies of the bundled data."""

import json
import re
import shutil
from importlib import resources
from pathlib import Path
from typing import Any

DATA_DIR = Path(str(resources.files("a11y_audit") / "data" / "wcag"))


def raw_wcag() -> dict[str, Any]:
    return json.loads((DATA_DIR / "wcag.json").read_text(encoding="utf-8"))


def raw_criteria() -> list[dict[str, Any]]:
    data = raw_wcag()
    return [sc for p in data["principles"] for g in p["guidelines"] for sc in g["successcriteria"]]


def raw_criterion(number: str) -> dict[str, Any]:
    return next(sc for sc in raw_criteria() if sc["num"] == number)


def copy_data(tmp_path: Path) -> Path:
    target = tmp_path / "wcag"
    shutil.copytree(DATA_DIR, target)
    return target


def tamper(data_dir: Path) -> None:
    """Change one byte of wcag.json without making it invalid JSON."""
    path = data_dir / "wcag.json"
    raw = path.read_bytes()
    index = raw.index(b"Contrast (Minimum)")
    path.write_bytes(raw[:index] + b"c" + raw[index + 1 :])


NOTE_TITLE = re.compile(r'<div class="note-title[^"]*"[^>]*>.*?</div>', re.S)
TAG = re.compile(r"<[^>]+>")
WORD = re.compile(r"\w+")


def source_words(html: str) -> list[str]:
    """Words of the W3C HTML with tags and note headings removed (research R5 verification rule)."""
    import html as html_lib

    text = TAG.sub(" ", NOTE_TITLE.sub(" ", html))
    return WORD.findall(html_lib.unescape(text))


def words(text: str) -> list[str]:
    return WORD.findall(text)
