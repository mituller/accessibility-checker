# Data Model: WCAG Success Criterion Lookup

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

All entities live in `src/a11y_audit/domain/` as frozen dataclasses (plain Python, no MCP imports, Principle VIII).
The server layer maps them to the tool's output schema ([contracts/get_criterion.md](contracts/get_criterion.md)).

## DataSource

The bundled standard and where it came from. Loaded from `manifest.json`.

| Field | Type | Rules |
|---|---|---|
| `source_url` | str | `https://` URL |
| `retrieved` | date | ISO date |
| `sha256` | str | 64 lowercase hex characters; MUST equal the hash of the bundled `wcag.json`, or loading fails |
| `wcag_version` | str | `"2.2"` for this data |
| `license_url` | str | W3C document license URL |

## DefinedTerm

A glossary term the criterion's text links to.

| Field | Type | Rules |
|---|---|---|
| `term` | str | The linked words exactly as they appear in the text (for example "non-text content") |
| `url` | str | The W3C definition URL from the source (`https://www.w3.org/TR/WCAG22/#dfn-…`) |

Within one criterion: unique by `url`, ordered by first appearance.

## SuccessCriterion

One WCAG success criterion, converted once at startup.

| Field | Type | Rules |
|---|---|---|
| `number` | str | `^\d+\.\d+\.\d+$`, unique (for example "1.4.3") |
| `name` | str | W3C `handle`, unique (for example "Contrast (Minimum)") |
| `short_id` | str | W3C `id`, unique (for example "contrast-minimum") |
| `alt_ids` | tuple[str, ...] | W3C `alt_id` (older identifiers); may be empty |
| `level` | `"A"` \| `"AA"` \| `"AAA"` \| None | None only when `status` is obsolete |
| `status` | `"current"` \| `"obsolete"` | Obsolete when the source level is empty or the name contains "Obsolete and removed" (4.1.1 only) |
| `versions` | tuple[str, ...] | Subset of ("2.0", "2.1", "2.2"), ascending; never empty |
| `text` | str | Main normative text as plain text with list items as `- ` lines (research R5); no link markup |
| `notes` | tuple[str, ...] | Informative notes, word for word, in source order; may be empty |
| `defined_terms` | tuple[DefinedTerm, ...] | May be empty |
| `understanding_url` | str | `https://www.w3.org/WAI/WCAG22/Understanding/{short_id}.html` |

Checks run at load (data-layer tests repeat them): 87 criteria; 31 A, 24 AA, 31 AAA, 1 obsolete; numbers, names and
short identifiers unique; criteria nested under the right guideline (number prefix matches guideline number).

## CriterionIndex

Built once from all `SuccessCriterion` records; read-only afterwards.

| Lookup | Key |
|---|---|
| by number | `number` |
| by identifier | `short_id` and each `alt_id` |
| by name | normalized `name` |
| by name without brackets | normalized `name` without its parenthesized part → list of criteria (used only when the list has one entry, research R6) |
| partial name | list of (normalized `name`, criterion) for containment search |

Normalization: casefold, replace every character that is not a letter or digit with a space, collapse spaces, trim.

## LookupResult

What one lookup returns: exactly one of three outcomes. The last row shows what happens to invalid input, which is not a result:

| `outcome` | `criterion` | `matches` | `message` (always present, in words) |
|---|---|---|---|
| `found` | the criterion | empty | e.g. "Found success criterion 1.4.3 Contrast (Minimum)." |
| `multiple_matches` | None | 2 or more `CriterionSummary`, sorted by number | e.g. "3 success criteria match "contrast". Look up one by number." |
| `not_found` | None | empty | Repeats the query and lists accepted forms; for "1.4" or "1" says only success criteria can be looked up |
| (input error) | — | — | Not a result: raised as a validation error by the domain, reported as a tool error by the server |

Fields present on every result, in addition to the four above:

| Field | Type | Rules |
|---|---|---|
| `query` | str | The input exactly as received, before trimming |
| `source` | DataSource | The bundled standard, for the WCAG version and attribution |

## CriterionSummary

Used in `multiple_matches`.

| Field | Type |
|---|---|
| `number` | str |
| `name` | str |
| `level` | `"A"` \| `"AA"` \| `"AAA"` \| None |
| `status` | `"current"` \| `"obsolete"` |

## State

None. All data is read-only after startup; nothing is stored per request.
