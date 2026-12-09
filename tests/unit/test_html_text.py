"""H-01 to H-13: W3C HTML to plain text without changing words (research R5)."""

from typing import Any

import pytest

from a11y_audit.domain.html_text import ConvertedText, convert
from helpers import raw_criteria, raw_criterion, source_words, words

RAW = raw_criteria()


def _convert(number: str) -> ConvertedText:
    return convert(raw_criterion(number)["content"])


@pytest.mark.parametrize("raw", RAW, ids=lambda sc: sc["num"])
def test_h01_word_for_word(raw: dict[str, Any]) -> None:
    converted = convert(raw["content"])
    produced = words(converted.text) + [w for note in converted.notes for w in words(note)]
    assert produced == source_words(raw["content"])


@pytest.mark.parametrize("raw", RAW, ids=lambda sc: sc["num"])
def test_h02_no_markup_left(raw: dict[str, Any]) -> None:
    converted = convert(raw["content"])
    for text in (converted.text, *converted.notes, *(t.term for t in converted.defined_terms)):
        for marker in ("<", ">", "](", "http"):
            assert marker not in text


def test_h03_paragraph_whitespace_collapsed() -> None:
    text = _convert("1.4.1").text
    assert text == (
        "Color is not used as the only visual means of conveying information, indicating an action, "
        "prompting a response, or distinguishing a visual element."
    )


def test_h04_definition_list_items() -> None:
    lines = _convert("1.4.3").text.split("\n")
    items = [line for line in lines if line.startswith("- ")]
    assert [item.split(":", 1)[0] for item in items] == ["- Large Text", "- Incidental", "- Logotypes"]
    assert items[2] == "- Logotypes: Text that is part of a logo or brand name has no contrast requirement."


def test_h05_bulleted_lists() -> None:
    with_ul = next(sc for sc in RAW if "<ul" in sc["content"] and '<div class="note"' not in sc["content"])
    text = convert(with_ul["content"]).text
    expected_items = with_ul["content"].count("<li")
    assert sum(1 for line in text.split("\n") if line.startswith("- ")) == expected_items


def test_h06_single_note_kept_out_of_main_text() -> None:
    converted = _convert("1.4.1")
    assert len(converted.notes) == 1
    assert converted.notes[0].startswith("This success criterion addresses color perception specifically.")
    assert "color perception" not in converted.text


def test_h07_numbered_notes_in_order_without_headings() -> None:
    numbered = next(sc for sc in RAW if "<span>Note 2</span>" in sc["content"])
    notes = convert(numbered["content"]).notes
    assert len(notes) >= 2
    assert not any(note.startswith("Note") for note in notes)


def test_h08_total_notes() -> None:
    counts = [len(convert(sc["content"]).notes) for sc in RAW]
    assert sum(counts) == 46
    assert sum(1 for c in counts if c) == 29


def test_h09_defined_terms_1_1_1() -> None:
    terms = _convert("1.1.1").defined_terms
    assert [t.term for t in terms[:2]] == ["non-text content", "text alternative"]
    assert terms[0].url == "https://www.w3.org/TR/WCAG22/#dfn-non-text-content"
    assert all("#dfn-" in t.url for t in terms)


def test_h10_term_linked_twice_listed_once() -> None:
    terms = _convert("1.4.10").defined_terms
    urls = [t.url for t in terms]
    assert len(urls) == len(set(urls))
    html = raw_criterion("1.4.10")["content"]
    first_positions = [html.index(url) for url in urls]
    assert first_positions == sorted(first_positions)


def test_h11_non_glossary_links_keep_words_add_no_term() -> None:
    converted = _convert("1.4.1")
    assert "Guideline 1.3" in converted.notes[0]
    assert converted.defined_terms == ()


@pytest.mark.parametrize("number", ["1.3.3", "1.4.1", "2.2.5", "4.1.1"])
def test_h12_no_terms(number: str) -> None:
    assert _convert(number).defined_terms == ()


def test_h13_inline_tags_keep_words() -> None:
    html = '<p>Use <abbr title="x">CSS</abbr>, <code>alt</code>, <cite>WCAG</cite> and <em>care</em>.</p>'
    assert convert(html).text == "Use CSS, alt, WCAG and care."
