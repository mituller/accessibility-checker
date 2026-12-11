# Contract: `scan_page` MCP tool

**Feature**: [spec.md](../spec.md) (FR-015) | Data shapes: [data-model.md](../data-model.md)

## Description (as sent to clients)

"Scan one public web page against WCAG with automated checks (axe-core in a browser). Returns failures grouped by
success criterion with the failing elements, items that need human review, criteria the checks don't cover, and
failed best-practice checks that aren't WCAG requirements. Automated checks find only some problems: results never
mean the page meets WCAG. Private and internal addresses are refused. Limited to 10 scans a minute and 100 a day for
everyone."

Annotations: `readOnlyHint: true`, `openWorldHint: true`, `idempotentHint: false`.

## Input

| Field | Type | Required | Rules |
|---|---|---|---|
| `url` | string | yes | 1–2,000 characters after trimming. Scheme optional (https added) |
| `wcag_version` | `"2.0" \| "2.1" \| "2.2"` | no | Default `"2.2"` |
| `level` | `"A" \| "AA"` | no | Default `"AA"` |

## Output (`structuredContent`)

```text
outcome            "completed" | "refused" | "failed" | "busy"
reason             null | "invalid_address" | "address_not_allowed" | "unreachable" | "error_status" | "not_html"
                   | "too_large" | "too_many_redirects" | "timed_out" | "engine_error" | "limit_unavailable"
message            string, words
requested_url      string
final_url          string | null
target             { wcag_version, level }
scanned_at         ISO 8601 UTC, seconds
page               null | { http_status, title, loaded_fully, unscanned_frames, bytes_loaded }
summary            null | { failures, failed_criteria, needs_review_items, needs_review_criteria,
                            best_practice_failures, no_automated_failures_criteria, not_tested_criteria,
                            obsolete_criteria, text }
criteria           [ { number, name, level, understanding_url, outcome, rules[], findings_total, findings[] } ]
best_practices     [ { rule_id, help, description, help_url, findings_total, findings[] } ]
finding            { rule_id, determination, impact, locator, html_excerpt, what_was_wrong, help, help_url }
engine             { name: "axe-core", version: "4.14.1", license: "MPL-2.0", url }
source             { standard, wcag_version, source_url, retrieved, license_url }   (as in get_criterion)
```

`criteria` lists every criterion in the target exactly once, by number, when the outcome is `completed`; otherwise
it is empty. `best_practices` lists only failed checks.

The text content (for clients that read text) renders the same result with headings: the summary, then
"Failures", "Needs human review", "No automated failures found", "Not tested automatically", "Obsolete" and
"Best practices (not WCAG requirements)", each finding with its labels in words (CR-001).

## Outcomes and errors

| Case | Result |
|---|---|
| `url` empty or over 2,000 characters | Tool error (`isError: true`) with the reason, like `get_criterion`; not counted as a server error |
| Not http/https, no host, unparseable | `refused` / `invalid_address`; nothing fetched; not counted against the limit |
| Resolves to a private, loopback, link-local or metadata address, directly or after a redirect | `refused` / `address_not_allowed`; nothing fetched from it |
| 10 scans already started in the last 60 seconds | `busy`, message "The scanner is busy: it allows 10 scans a minute for everyone. Try again in a few seconds." |
| 100 scans already started today (UTC), FR-014a | `busy`, message "The scanner has used today's 100 scans: it's a demo, with a daily limit for everyone. Try again tomorrow; the count resets at midnight UTC." Checked before the minute's limit |
| Can't resolve or connect | `failed` / `unreachable` |
| HTTP status ≥ 400 | `failed` / `error_status`, with `page.http_status` |
| Not HTML | `failed` / `not_html` |
| Over 10 MB loaded | `failed` / `too_large` |
| More than 5 redirects | `failed` / `too_many_redirects` |
| Nothing parsed within 15 s | `failed` / `timed_out` |
| Parsed but `load` not reached | `completed`, `page.loaded_fully: false`, message says so |
| Browser or axe crash, or 25-second budget passed | `failed` / `engine_error`; counted as a server error |
| Limit store unreachable | `failed` / `limit_unavailable`; counted as a server error |

## Test IDs

- **S-01** schema: input and output schemas match this contract; defaults apply.
- **S-02** each outcome and reason above, with fakes for the browser, resolver and limiter.
- **S-03** every criterion in the target appears once; targets 2.0 A, 2.1 AA, 2.2 AA have the right criteria;
  4.1.1 obsolete in 2.0 and 2.1, absent in 2.2.
- **S-04** findings capped at 20 with the total; excerpts at 300 characters.
- **S-05** best practices never counted in `summary.failures` and never under a criterion.
- **S-06** real scans of the fixture pages (accuracy, SC-001), through the in-memory client.
- **S-07** text content contains every finding's determination in words and no conformance claim.
