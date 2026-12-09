"""L-01 to L-19: matching rules (research R6; plan.md Test Plan)."""

import time
from dataclasses import replace

import pytest

from a11y_audit.domain.lookup import CriterionIndex
from a11y_audit.domain.models import InputError, SuccessCriterion
from a11y_audit.domain.wcag_data import load_wcag

SOURCE, CRITERIA = load_wcag()
INDEX = CriterionIndex(SOURCE, CRITERIA)


def found_number(query: str) -> str:
    result = INDEX.lookup(query)
    assert result.outcome == "found", (query, result.message)
    assert result.criterion is not None
    assert result.matches == ()
    return result.criterion.number


# --- User Story 1: numbers ---------------------------------------------------------------------


@pytest.mark.parametrize("sc", CRITERIA, ids=lambda sc: sc.number)
def test_l01_every_number(sc: SuccessCriterion) -> None:
    result = INDEX.lookup(sc.number)
    assert result.criterion == sc
    assert result.message == f"Found success criterion {sc.number} {sc.name}."
    assert result.source == SOURCE


@pytest.mark.parametrize("query", [" SC 1.4.3 ", "sc1.4.3", "Sc 1.4.3", "\t1.4.3\n"])
def test_l05_sc_prefix_and_whitespace(query: str) -> None:
    assert found_number(query) == "1.4.3"
    assert INDEX.lookup(query).query == query


def test_l18_speed() -> None:
    queries = ["1.4.3", "focus visible", "contrast", "9.9.9", "non-text-content", "reflow"] * 167
    start = time.perf_counter()
    for query in queries[:1000]:
        INDEX.lookup(query)
    assert time.perf_counter() - start < 1.0


# --- User Story 2: names and identifiers ----------------------------------------------------------


@pytest.mark.parametrize("sc", CRITERIA, ids=lambda sc: sc.number)
def test_l02_every_full_name_any_case(sc: SuccessCriterion) -> None:
    assert found_number(sc.name) == sc.number
    assert found_number(sc.name.lower()) == sc.number
    assert found_number(sc.name.upper()) == sc.number


@pytest.mark.parametrize("sc", CRITERIA, ids=lambda sc: sc.number)
def test_l03_every_short_id(sc: SuccessCriterion) -> None:
    assert found_number(sc.short_id) == sc.number


@pytest.mark.parametrize(
    "alt_id, number", [(alt, sc.number) for sc in CRITERIA for alt in sc.alt_ids], ids=lambda v: str(v)
)
def test_l04_every_alt_id(alt_id: str, number: str) -> None:
    assert found_number(alt_id) == number


@pytest.mark.parametrize("query", ["focus visible", "FOCUS VISIBLE", "Focus Visible"])
def test_l06_focus_visible(query: str) -> None:
    assert INDEX.lookup(query) == replace(INDEX.lookup("2.4.7"), query=query)


@pytest.mark.parametrize("query", ["contrast minimum", "Contrast (Minimum)"])
def test_l07_name_without_brackets_punctuation(query: str) -> None:
    assert found_number(query) == "1.4.3"


def test_l08_single_partial_match() -> None:
    assert found_number("reflow") == "1.4.10"


def test_l09_contrast_lists_three_matches_sorted() -> None:
    result = INDEX.lookup("contrast")
    assert result.outcome == "multiple_matches"
    assert result.criterion is None
    assert [m.number for m in result.matches] == ["1.4.3", "1.4.6", "1.4.11"]
    assert [m.level for m in result.matches] == ["AA", "AAA", "AA"]
    assert result.message == '3 success criteria match "contrast". Look up one by number.'


def test_l11_exact_name_beats_bracketless_and_partial() -> None:
    assert found_number("keyboard") == "2.1.1"


def test_l17_punctuation_and_spaces_ignored() -> None:
    assert found_number("contrast,  (minimum)") == "1.4.3"


def test_l19_ambiguous_bracketless_name_falls_through_to_partial() -> None:
    assert [m.number for m in INDEX.lookup("Contrast").matches] == ["1.4.3", "1.4.6", "1.4.11"]


# --- User Story 3: obsolete, unknown and invalid input ---------------------------------------------

NOT_FOUND_HELP = (
    "Enter a success criterion number such as 1.4.3, a name such as Contrast (Minimum) or part of a name, "
    "or a W3C identifier such as contrast-minimum."
)


@pytest.mark.parametrize("query", ["4.1.1", "Parsing", "parsing"])
def test_l10_obsolete_criterion(query: str) -> None:
    result = INDEX.lookup(query)
    assert result.outcome == "found"
    assert result.criterion is not None
    assert result.criterion.number == "4.1.1"
    assert result.criterion.status == "obsolete"
    assert result.criterion.level is None


@pytest.mark.parametrize("query", ["9.9.9", "no such thing"])
def test_l12_not_found_repeats_query_and_gives_examples(query: str) -> None:
    result = INDEX.lookup(query)
    assert result.outcome == "not_found"
    assert result.message == f'No success criterion matches "{query}". {NOT_FOUND_HELP}'


@pytest.mark.parametrize("query", ["1.4", "1"])
def test_l13_principle_or_guideline_number(query: str) -> None:
    result = INDEX.lookup(query)
    assert result.outcome == "not_found"
    assert "Only success criteria can be looked up" in result.message
    assert "1.4.3" in result.message


@pytest.mark.parametrize("query", ["1.4.3.1", "1-4-3"])
def test_l14_malformed_numbers(query: str) -> None:
    assert INDEX.lookup(query).outcome == "not_found"


@pytest.mark.parametrize("query", ["", "   ", "\n\t"])
def test_l15_empty_input_is_an_input_error(query: str) -> None:
    with pytest.raises(InputError, match=r"^Enter a success criterion number such as 1\.4\.3"):
        INDEX.lookup(query)


def test_l16_length_limit() -> None:
    with pytest.raises(InputError, match="at most 200 characters"):
        INDEX.lookup("x" * 201)
    assert INDEX.lookup("x" * 200).outcome == "not_found"
    assert INDEX.lookup("  " + "x" * 200 + "  ").outcome == "not_found"  # limit applies after trimming
