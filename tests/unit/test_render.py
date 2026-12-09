"""R-01 to R-09: Markdown text rendering (contracts/get_criterion.md, Text content)."""

import re

import pytest

from a11y_audit.domain.lookup import CriterionIndex
from a11y_audit.domain.wcag_data import load_wcag
from a11y_audit.server.render import render

SOURCE, CRITERIA = load_wcag()
INDEX = CriterionIndex(SOURCE, CRITERIA)


def rendered(query: str) -> str:
    return render(INDEX.lookup(query))


def section(text: str, heading: str) -> str:
    """The body of one `## ` section, up to the next heading or the source rule."""
    match = re.search(rf"^## {re.escape(heading)}\n\n(.*?)(?=\n\n## |\n\n---\n|\Z)", text, re.S | re.M)
    assert match, f"no section {heading!r}"
    return match.group(1)


# --- User Story 1: found ------------------------------------------------------------------------

EXPECTED_1_4_1 = """# Success Criterion 1.4.1 Use of Color

- Level: A
- Status: current
- In WCAG versions: 2.0, 2.1, 2.2
- Understanding page: https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html

## W3C text (WCAG 2.2)

Color is not used as the only visual means of conveying information, indicating an action, prompting a response, \
or distinguishing a visual element.

## Notes (informative)

- This success criterion addresses color perception specifically. Other forms of perception are covered in \
Guideline 1.3 including programmatic access to color and other visual presentation coding.

---
Source: Web Content Accessibility Guidelines (WCAG) 2.2, https://www.w3.org/WAI/WCAG22/wcag.json, retrieved 2026-12-09.
"""


def test_r01_found_matches_contract_example() -> None:
    assert rendered("1.4.1") == EXPECTED_1_4_1


def test_r02_labels_in_words() -> None:
    text = rendered("1.4.3")
    assert "- Level: AA\n" in text
    assert "- Status: current\n" in text
    assert "- In WCAG versions: 2.0, 2.1, 2.2\n" in text


def test_r04_empty_sections_left_out() -> None:
    text = rendered("2.2.5")  # 2.2.5 has no glossary links (H-12)
    criterion = INDEX.lookup("2.2.5").criterion
    assert criterion is not None
    assert "## Defined terms" not in text
    assert ("## Notes (informative)" in text) == bool(criterion.notes)
    assert "## Notes (informative)" not in rendered("1.1.1")


def test_r05_defined_terms_after_notes() -> None:
    text = rendered("1.1.1")
    terms = section(text, "Defined terms").split("\n")
    assert terms[0] == "- non-text content: https://www.w3.org/TR/WCAG22/#dfn-non-text-content"
    assert terms[1].startswith("- text alternative: https://www.w3.org/TR/WCAG22/#dfn-text-alternative")
    with_notes = rendered("1.4.10")
    assert with_notes.index("## Notes (informative)") < with_notes.index("## Defined terms")


@pytest.mark.parametrize("query", ["1.4.1", "1.1.1", "1.4.3", "contrast", "4.1.1", "9.9.9"])
def test_r08_plain_text_only(query: str) -> None:
    text = rendered(query)
    emoji_or_symbols = [ch for ch in text if 0x2190 <= ord(ch) <= 0x2BFF or ord(ch) >= 0x1F000]
    assert emoji_or_symbols == []  # no arrows, dingbats, shapes or emoji used as icons
    assert not re.search(r"<[a-zA-Z/]|\]\(", text)  # no HTML and no inline link markup


@pytest.mark.parametrize("query", ["1.4.1", "1.4.3", "1.4.10"])
def test_r09_w3c_text_separate_from_server_labels(query: str) -> None:
    text = rendered(query)
    w3c = section(text, "W3C text (WCAG 2.2)")
    for label in ("Level:", "Status:", "In WCAG versions:", "Understanding page:", "Source:"):
        assert label not in w3c
    criterion = INDEX.lookup(query).criterion
    assert criterion is not None
    assert w3c == criterion.text


# --- User Story 2: multiple matches -------------------------------------------------------------


def test_r06_multiple_matches() -> None:
    assert rendered("contrast") == (
        "# Several success criteria match\n\n"
        '3 success criteria match "contrast". Look up one by number.\n\n'
        "- 1.4.3 Contrast (Minimum), Level AA\n"
        "- 1.4.6 Contrast (Enhanced), Level AAA\n"
        "- 1.4.11 Non-text Contrast, Level AA\n"
    )


# --- User Story 3: obsolete and not found ---------------------------------------------------------


def test_r03_obsolete_wording() -> None:
    text = rendered("4.1.1")
    assert "- Level: none (obsolete)\n" in text
    assert "- Status: obsolete. Removed in WCAG 2.2\n" in text
    assert "- In WCAG versions: 2.0, 2.1\n" in text


def test_r07_not_found_heading_and_message_only() -> None:
    result = INDEX.lookup("9.9.9")
    assert render(result) == f"# No success criterion found\n\n{result.message}\n"
