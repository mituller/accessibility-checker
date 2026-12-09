"""Convert W3C success-criterion HTML to plain text without changing its words (research R5).

Only formatting changes: paragraphs become blocks, list items become `- ` lines (`- <term>: <text>` for
definition lists), notes are taken out of the main text, and links keep their words. Links to glossary
definitions (`#dfn-`) are also collected as defined terms.
"""

from dataclasses import dataclass
from html.parser import HTMLParser

from a11y_audit.domain.models import DefinedTerm

_ITEM = "item"
_PARAGRAPH = "paragraph"


@dataclass(frozen=True, slots=True)
class ConvertedText:
    text: str
    notes: tuple[str, ...]
    defined_terms: tuple[DefinedTerm, ...]


def _collapse(text: str) -> str:
    return " ".join(text.split())


def _join(blocks: list[tuple[str, str]]) -> str:
    """Paragraphs are separated by a blank line; consecutive list items by a single newline."""
    parts: list[str] = []
    previous_kind = ""
    for kind, text in blocks:
        if parts:
            parts.append("\n" if kind == _ITEM and previous_kind == _ITEM else "\n\n")
        parts.append(text)
        previous_kind = kind
    return "".join(parts)


class _Converter(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.main: list[tuple[str, str]] = []
        self.notes: list[list[tuple[str, str]]] = []
        self.terms: list[DefinedTerm] = []
        self._term_urls: set[str] = set()
        self._buffer: list[str] = []
        self._div_stack: list[str] = []  # "note", "note-title" or "other"
        self._item_depth = 0  # inside dt/dd/li: inner <p> must not end the item
        self._saved: list[tuple[list[str], int]] = []  # list item in progress when a note starts inside it
        self._link_url: str | None = None
        self._link_text: list[str] = []

    # -- helpers -------------------------------------------------------------------------------

    @property
    def _in_note(self) -> bool:
        return "note" in self._div_stack

    @property
    def _in_note_title(self) -> bool:
        return "note-title" in self._div_stack

    def _blocks(self) -> list[tuple[str, str]]:
        return self.notes[-1] if self._in_note else self.main

    def _flush(self, kind: str) -> None:
        text = _collapse("".join(self._buffer))
        self._buffer = []
        if text:
            self._blocks().append((kind, text))

    # -- parser callbacks ----------------------------------------------------------------------

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "div":
            classes = (attributes.get("class") or "").split()
            if "note-title" in classes:
                self._div_stack.append("note-title")
            elif "note" in classes:
                if self._item_depth:
                    # A note inside a list item (1.4.7): keep the item open and resume it after the note.
                    self._saved.append((self._buffer, self._item_depth))
                    self._buffer, self._item_depth = [], 0
                else:
                    self._saved.append(([], 0))
                    self._flush(_PARAGRAPH)
                self._div_stack.append("note")
                self.notes.append([])
            else:
                self._div_stack.append("other")
        elif tag in ("dt", "li"):
            self._flush(_PARAGRAPH)
            self._item_depth += 1
            self._buffer.append("- ")
        elif tag == "dd":
            self._item_depth += 1
        elif tag == "p" and not self._item_depth:
            self._flush(_PARAGRAPH)
        elif tag == "a":
            href = attributes.get("href") or ""
            self._link_url = href if "#dfn-" in href else None
            self._link_text = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "div" and self._div_stack:
            if self._div_stack[-1] == "note":
                self._flush(_PARAGRAPH)
                self._buffer, self._item_depth = self._saved.pop()
            self._div_stack.pop()
        elif tag == "dt":
            self._item_depth -= 1
            self._buffer.append(": ")
        elif tag in ("dd", "li"):
            self._item_depth -= 1
            self._flush(_ITEM)
        elif tag == "p" and not self._item_depth:
            self._flush(_PARAGRAPH)
        elif tag == "a":
            if self._link_url and self._link_url not in self._term_urls:
                self._term_urls.add(self._link_url)
                self.terms.append(DefinedTerm(term=_collapse("".join(self._link_text)), url=self._link_url))
            self._link_url = None

    def handle_data(self, data: str) -> None:
        if self._in_note_title:
            return
        self._buffer.append(data)
        if self._link_url is not None:
            self._link_text.append(data)

    def result(self) -> ConvertedText:
        self._flush(_PARAGRAPH)
        return ConvertedText(
            text=_join(self.main),
            notes=tuple(_join(note) for note in self.notes if note),
            defined_terms=tuple(self.terms),
        )


def convert(html: str) -> ConvertedText:
    """Convert one criterion's `content` HTML into main text, informative notes and defined terms."""
    parser = _Converter()
    parser.feed(html)
    parser.close()
    return parser.result()
