# Data Model: Scan a Web Page for WCAG Failures

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Plain Python dataclasses in `src/a11y_audit/domain/scan/` (Principle VIII); the server maps them to the output
schema in [contracts/scan_page.md](contracts/scan_page.md).

## ScanRequest

| Field | Type | Rules |
|---|---|---|
| `url` | str | Trimmed. 1–2,000 characters (code points). No scheme → `https://` is added. Only `http` and `https`. Must parse with a host |
| `target` | ScanTarget | Default 2.2 AA |

## ScanTarget

| Field | Type | Rules |
|---|---|---|
| `wcag_version` | `"2.0" \| "2.1" \| "2.2"` | Default `"2.2"` |
| `level` | `"A" \| "AA"` | Default `"AA"`. `"AA"` includes A criteria |

A criterion is **in the target** when its `versions` include `wcag_version` and its level is in the level set.
4.1.1 Parsing is in 2.0 and 2.1 targets only, as obsolete.

## ScanLimits

Fixed values, in one place (`domain/scan/limits.py`):

| Field | Value | Source |
|---|---|---|
| `total_seconds` | 25, counted from when the request arrived, including start-up | FR-012, research R1 |
| `navigation_seconds` | 15 | research R4 |
| `settle_seconds` | 2 | R4 |
| `max_bytes` | 10,000,000 | FR-012 |
| `max_redirects` | 5 | spec edge cases |
| `max_findings` | 20 per criterion or best-practice check | spec edge cases |
| `max_excerpt_chars` | 300 | FR-004 |
| `scans_per_minute` | 10, shared | FR-014 |
| `scans_per_day` | 100, shared, per UTC calendar day | FR-014a |
| `viewport` | 1280 × 800 | R4 |

## AddressCheck

The outcome of checking one host name or address (R3): `allowed`, or `refused` with a reason
(`private_address`, `not_http`, `bad_port`, `does_not_resolve`). A host is refused if **any** of its addresses is
not globally routable.

## ScanResult

| Field | Type | Notes |
|---|---|---|
| `outcome` | `completed \| refused \| failed \| busy` | |
| `reason` | ScanErrorReason or null | Null when completed |
| `message` | str | Words for a person: the summary, or what went wrong and what to do |
| `requested_url` | str | As entered, after adding a scheme |
| `final_url` | str or null | After redirects; null if nothing loaded |
| `target` | ScanTarget | |
| `scanned_at` | UTC timestamp | |
| `page` | PageFacts or null | Null unless the page loaded |
| `summary` | Summary or null | Null unless completed |
| `criteria` | list[CriterionResult] | Every criterion in the target, by number. Empty unless completed |
| `best_practices` | list[BestPracticeResult] | Failed best-practice checks only, by rule id |
| `engine` | EngineInfo | axe-core name, version, licence and URL |

## ScanErrorReason

`invalid_address`, `address_not_allowed`, `unreachable`, `error_status`, `not_html`, `too_large`,
`too_many_redirects`, `timed_out`, `engine_error`, `limit_unavailable`. `busy` is an outcome, not a reason. Each has fixed wording in
`domain/scan/messages.py`.

| Reason | Outcome | Message says |
|---|---|---|
| `invalid_address` | refused | Enter a web address that starts with http:// or https://, such as https://example.com |
| `address_not_allowed` | refused | Private, internal and local addresses can't be scanned. Enter a public web address |
| `unreachable` | failed | The site couldn't be reached (name not found, or connection refused). Check the address |
| `error_status` | failed | The site answered with an error (status N), so the page wasn't scanned |
| `not_html` | failed | The address isn't a web page (it's a PDF, image or download). Only HTML pages can be scanned |
| `too_large` | failed | The page loaded more than 10 MB, so the scan stopped |
| `too_many_redirects` | failed | The address redirected more than 5 times, so the scan stopped |
| `timed_out` | failed | The page didn't load within 15 seconds |
| `engine_error`, `limit_unavailable` | failed | The scan failed because of a problem on our side. Try again |

## PageFacts

`http_status` (int), `title` (str, at most 200 characters, shown only in the response), `loaded_fully` (bool),
`unscanned_frames` (int: frames from other sites), `bytes_loaded` (int).

## Summary

| Field | Meaning |
|---|---|
| `failures` | Failing elements across all criteria (automated only) |
| `failed_criteria` | Criteria with outcome failed |
| `needs_review_items`, `needs_review_criteria` | Review findings, and criteria whose outcome is needs review |
| `best_practice_failures` | Failing elements across best-practice checks (never in `failures`) |
| `not_tested_criteria`, `obsolete_criteria`, `no_automated_failures_criteria` | Counts |
| `text` | The summary in words, for example "12 failures across 4 success criteria. 3 items across 2 criteria need human review. 31 criteria weren't tested automatically." When there are no failures it adds: "No automated failures doesn't mean the page meets WCAG." |

## CriterionResult

| Field | Notes |
|---|---|
| `number`, `name`, `level`, `understanding_url` | From the bundled W3C data, unchanged (CR-003) |
| `outcome` | `failed \| needs_review \| no_automated_failures \| not_tested \| obsolete` (research R5) |
| `rules` | axe rule ids mapped to it that ran |
| `findings` | list[Finding], at most 20, violations first |
| `findings_total` | All findings before the cut |

## BestPracticeResult

`rule_id`, `help` (axe's rule title), `description`, `help_url`, `findings` (at most 20), `findings_total`.

## Finding

| Field | Notes |
|---|---|
| `rule_id` | axe rule, for example `image-alt` |
| `determination` | `automated` (axe violation) or `partially automated, needs human review` (axe incomplete) (FR-006) |
| `impact` | axe impact in words: `minor`, `moderate`, `serious`, `critical`, or null |
| `locator` | axe's target selector; for a same-site frame, the frame's selector then the element's, joined by ` >> ` |
| `html_excerpt` | The element's markup, cut to 300 characters with `…` (FR-004) |
| `what_was_wrong` | axe's failure summary text, as the engine wrote it (CR-004) |
| `help`, `help_url` | axe's rule title and Deque link |

Findings exist only in the response (CR-008).

## RuleMap

Built from `data/axe/rules.json` and the WCAG data at start-up: rule id → criterion numbers, plus the set of
best-practice rules. A criterion with no rule is "not tested automatically".

## ScanLimiter

Interface `try_start(now) -> "started" | "busy" | "daily_limit"`. `DynamoLimiter` (hosted; research R6) and
`MemoryLimiter` (local, tests). The record holds the recent start times plus `day` (UTC, YYYY-MM-DD) and
`day_count`; a new day resets the count. The day's limit is checked first. The hosted item expires 10 minutes after
the end of its day, never sooner, so expiry can't reset the count early.

## PageAddress (web)

`/` is empty. `/?url=<address>&version=<2.0|2.1|2.2>&level=<A|AA>` is a scan; missing `version` or `level` means the
default. Invalid values show the input error and scan nothing.

## PageState (web)

`idle`, `scanning`, `results`, `no_failures` (results with zero failures), `input_error` (empty, too long, or
refused before sending), `refused` (server refused the address), `failed` (page couldn't be scanned), `busy`
(outcome busy, or HTTP 429), `error` (server error, network failure or 30-second timeout). See
[contracts/ui-states.md](contracts/ui-states.md).
