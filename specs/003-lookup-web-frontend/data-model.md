# Data Model: Criterion Lookup Web Page (003)

The page stores nothing. These are the shapes it reads and the states it moves through. The canonical data is
the `get_criterion` output from feature 001 ([its data model](../001-wcag-criterion-lookup/data-model.md)). The
page reads it as-is.

## LookupResponse (read from the tool)

`result.structuredContent` of a `tools/call get_criterion` response. Field names and types are the tool's output
schema. A committed snapshot of it lives in `web/src/lookup/get_criterion.schema.json`, and a test keeps the
snapshot equal to the live schema.

| Field | Type | Used for |
|---|---|---|
| `outcome` | `"found"` \| `"multiple_matches"` \| `"not_found"` | Choosing the page state |
| `message` | string | The status line for `multiple_matches` and `not_found` (shown as written) |
| `query` | string | Repeated in the not-found message and the title |
| `criterion` | Criterion \| null | Set when `outcome = "found"` |
| `matches` | Match[] | Set when `outcome = "multiple_matches"`, sorted by number |
| `source` | Source | The WCAG version and attribution line |

**Criterion**: `number`, `name`, `short_id`, `level` (`"A"` \| `"AA"` \| `"AAA"` \| null), `status`
(`"current"` \| `"obsolete"`), `versions` (string[]), `text` (W3C wording; may be empty for obsolete criteria, as 4.1.1 is in the bundled data, and then the page leaves out the "W3C text" section),
`notes` (string[]), `defined_terms` ({`term`, `url`}[]), `understanding_url`.

**Match**: `number`, `name`, `level`, `status`.

**Source**: `standard`, `wcag_version`, `source_url`, `retrieved`, `license_url`.

**Input error**: For an empty or over-200-character query, the tool returns `isError: true` with a text message
and no structured content. The page catches these limits before sending (research R6), so it uses the same
wording, from `web/src/lookup/messages.json`. A test checks it against the tool's message.

## PageState

| State | Entered when | Shows |
|---|---|---|
| `idle` | No `q` in the address | Heading, search field, short intro, links (FR-011) |
| `working` | A lookup has been running for 1 s | "Working…" status (polite), field still usable |
| `found` | `outcome = "found"`, `status = "current"` | The criterion view (FR-003) |
| `obsolete` | `outcome = "found"`, `status = "obsolete"` | The criterion view with "Status: obsolete. Removed in WCAG 2.2", and no level (FR-005) |
| `multiple` | `outcome = "multiple_matches"` | The count in words, and the list of matches, each a link to `/?q=<number>` (FR-004) |
| `not_found` | `outcome = "not_found"` | Warning: the tool's message, which repeats the input and gives accepted forms (FR-006) |
| `input_error` | Empty or over 200 characters, checked before sending | Error under the field, with `aria-invalid` and `aria-describedby` (FR-006) |
| `busy` | 429, then 429 again on the single retry | Warning: "The service is busy. Try again in a few seconds." and a Try again button (FR-012) |
| `error` | Network failure, timeout (15 s), non-429 HTTP error, or a JSON-RPC error | Error: "The lookup service isn't responding." and a Try again button (FR-012) |

**Transitions**:

- A submit or address change starts a lookup. It goes to `working` after 1 s if no answer has arrived, then
  to one of the result states. A newer lookup cancels an older one, so the last search always wins.
- A 429 waits 2 s and retries once, then goes to `busy`.
- Try again re-runs the same `q`.
- `input_error` comes straight from submit, with no request.

## PageAddress

| Address | Meaning |
|---|---|
| `/` | `idle` |
| `/?q=<text>` | A lookup of `<text>`, as typed (URL-encoded). Shared links and back/forward re-run it |

The title follows research R7.

## StatusMessage (FR-007)

| Kind | Word label | Icon (decorative, `aria-hidden`) | Colors (light, dark) |
|---|---|---|---|
| error | "Error:" | `CircleAlert` | Red. Text and border meet 4.5:1 and 3:1 |
| warning | "Warning:" | `TriangleAlert` | Dark amber text on a light amber background. Never yellow text on white |
| success | "Success:" | `CircleCheck` | Green |

These colors only reinforce the word label, which carries the meaning. The live-region rules are in
[ui-states.md](contracts/ui-states.md).
