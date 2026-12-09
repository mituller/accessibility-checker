"""Find success criteria by number, name or W3C identifier (research R6; data-model.md CriterionIndex)."""

import re
from collections import defaultdict

from a11y_audit.domain.models import CriterionSummary, DataSource, InputError, LookupResult, SuccessCriterion

MAX_QUERY_LENGTH = 200
EMPTY_QUERY_MESSAGE = "Enter a success criterion number such as 1.4.3, or a name such as Contrast (Minimum)."
TOO_LONG_MESSAGE = (
    f"The query is too long. Enter at most {MAX_QUERY_LENGTH} characters, such as a number like 1.4.3 or a name "
    "like Contrast (Minimum)."
)
NOT_FOUND_HELP = (
    "Enter a success criterion number such as 1.4.3, a name such as Contrast (Minimum) or part of a name, "
    "or a W3C identifier such as contrast-minimum."
)
NOT_A_CRITERION_HELP = (
    "Only success criteria can be looked up, not principles or guidelines. "
    "Success criterion numbers have three parts, such as 1.4.3."
)

_SC_PREFIX = re.compile(r"^sc\s*")
_NUMBER = re.compile(r"^\d+(\.\d+)*$")
_NOT_LETTER_OR_DIGIT = re.compile(r"[^0-9a-z]+")
_BRACKETED = re.compile(r"\([^)]*\)")


def normalize(text: str) -> str:
    """Casefold, replace everything that is not a letter or digit with a space, collapse spaces, trim."""
    return " ".join(_NOT_LETTER_OR_DIGIT.sub(" ", text.casefold()).split())


def _number_key(number: str) -> tuple[int, ...]:
    return tuple(int(part) for part in number.split("."))


class CriterionIndex:
    """Read-only index over all success criteria, built once at startup."""

    def __init__(self, source: DataSource, criteria: tuple[SuccessCriterion, ...]) -> None:
        self.source = source
        self.criteria = criteria
        self._by_number = {sc.number: sc for sc in criteria}
        self._by_identifier = {ident.casefold(): sc for sc in criteria for ident in (sc.short_id, *sc.alt_ids)}
        self._by_name = {normalize(sc.name): sc for sc in criteria}
        by_bracketless: defaultdict[str, list[SuccessCriterion]] = defaultdict(list)
        for sc in criteria:
            by_bracketless[normalize(_BRACKETED.sub(" ", sc.name))].append(sc)
        self._by_bracketless = dict(by_bracketless)
        self._names = [(normalize(sc.name), sc) for sc in criteria]

    def lookup(self, query: str) -> LookupResult:
        """Look up one query: found, multiple matches, or not found (research R6, steps run in order).

        Raises InputError if the query is empty or longer than 200 characters after trimming (FR-009).
        """
        stripped = query.strip()
        if not stripped:
            raise InputError(EMPTY_QUERY_MESSAGE)
        if len(stripped) > MAX_QUERY_LENGTH:
            raise InputError(TOO_LONG_MESSAGE)
        key = _SC_PREFIX.sub("", stripped.casefold())
        # Step 1: numbers. One- and two-part numbers are principles and guidelines.
        if _NUMBER.match(key):
            criterion = self._by_number.get(key)
            if criterion:
                return self._found(query, criterion)
            return self._not_found(query, NOT_A_CRITERION_HELP if key.count(".") < 2 else NOT_FOUND_HELP)
        # Step 2: W3C short identifier or older identifier.
        if key in self._by_identifier:
            return self._found(query, self._by_identifier[key])
        name = normalize(key)
        if not name:
            return self._not_found(query)
        # Step 3: exact full name.
        if name in self._by_name:
            return self._found(query, self._by_name[name])
        # Step 4: name without its bracketed part, only when it identifies exactly one criterion.
        bracketless = self._by_bracketless.get(name, [])
        if len(bracketless) == 1:
            return self._found(query, bracketless[0])
        # Step 5: the query appears inside one or more names.
        matches = [sc for normalized, sc in self._names if name in normalized]
        if len(matches) == 1:
            return self._found(query, matches[0])
        if matches:
            return self._multiple(query, matches)
        return self._not_found(query)

    def _found(self, query: str, criterion: SuccessCriterion) -> LookupResult:
        return LookupResult(
            outcome="found",
            message=f"Found success criterion {criterion.number} {criterion.name}.",
            query=query,
            source=self.source,
            criterion=criterion,
        )

    def _multiple(self, query: str, matches: list[SuccessCriterion]) -> LookupResult:
        ordered = sorted(matches, key=lambda sc: _number_key(sc.number))
        return LookupResult(
            outcome="multiple_matches",
            message=f'{len(ordered)} success criteria match "{query.strip()}". Look up one by number.',
            query=query,
            source=self.source,
            matches=tuple(CriterionSummary.of(sc) for sc in ordered),
        )

    def _not_found(self, query: str, help_text: str = NOT_FOUND_HELP) -> LookupResult:
        return LookupResult(
            outcome="not_found",
            message=f'No success criterion matches "{query.strip()}". {help_text}',
            query=query,
            source=self.source,
        )
