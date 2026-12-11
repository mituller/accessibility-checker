# Feature Specification: Scan a Web Page for WCAG Failures

**Feature Branch**: `004-wcag-url-scan`

**Created**: 2026-12-11

**Status**: Draft

**Input**: User description: "a page that scans a URL against WCAG and lists failures"

## Scope Check *(mandatory)*

**What ships**: A web page where anyone can enter the address of one public web page, scan it against WCAG, and
get a list of the automated checks that failed, grouped by success criterion, with the elements that failed. The
same scan is available to AI agents as a tool on the existing MCP server.

**Demo**: Open the scanner page, enter the address of a public page with known problems (for example a W3C
"before" demo page), and within about 20 seconds see its failures by criterion, each with the failing elements,
followed by the items that need a person to review and the criteria that weren't tested automatically. Then ask
an AI agent connected to the MCP server to scan the same address and get the same findings.

**Out of scope**:

- Scanning more than one page per scan: no crawling, sitemaps or following links.
- Pages behind a sign-in, and pages on private networks.
- Saving scans, scan history, accounts, scheduled scans and comparing scans over time.
- Explanations or fixes written by a language model.
- Level AAA.
- Downloading or exporting results (a later feature).
- The criterion lookup page from the reverted feature 003. The `get_criterion` MCP tool stays as it is.

## Clarifications

### Session 2026-12-11

- Q: Should the scan also report best-practice checks that no WCAG success criterion requires, or only checks tied
  to WCAG criteria? → A: Also best practices, in a separate, clearly labeled section after the WCAG results.
- Q: How should the scan limit work, given anyone can use the hosted scanner? → A: One limit of 10 scans a minute
  shared by everyone; no per-person limit for now.
- Q: Should there also be a daily cap, given the service is a demo reached mostly from a résumé link? → A: Yes:
  100 scans a day, shared by everyone, reset at midnight UTC (FR-014a). Crawlers are asked to stay out (FR-014b).
- Q: Should each scan get its own shareable address that runs the scan again when opened, or should results exist
  only on the screen? → A: A shareable address. Opening it re-runs the scan; nothing is stored.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Scan a page and see what fails (Priority: P1)

A person who builds or checks websites enters the address of a public page and starts a scan. When the scan
finishes, they see how many automated failures were found, then each failed success criterion (number, name and
level) with the elements on the page that failed it and a short description of what was wrong.

**Why this priority**: This is the feature. Without it there is nothing to demo.

**Independent Test**: Scan a known test page whose failures are documented, and check that each documented
automated failure appears under the right criterion with the right elements.

**Acceptance Scenarios**:

1. **Given** the scanner page, **When** the person enters the address of a public page with images missing text
   alternatives and starts a scan, **Then** the results list 1.1.1 Non-text Content (Level A) as failed, with each
   image that failed and a description of the problem.
2. **Given** a scan is running, **When** time passes, **Then** the page says the scan is in progress, and screen
   reader users hear that it started and when it finished.
3. **Given** a finished scan, **When** the person reads the results, **Then** they see the scanned address, the
   WCAG version and level checked, the time of the scan, and a count of failures in words (for example "12
   failures across 4 success criteria").
4. **Given** a page where the automated checks find nothing, **When** the scan finishes, **Then** the page says
   that no automated failures were found and that this does not mean the page meets WCAG, and still lists what
   needs review and what wasn't tested.
5. **Given** the scanner page, **When** the person uses only a keyboard or a screen reader, **Then** they can enter
   an address, start the scan and move through every result.
6. **Given** a finished scan, **When** the person copies the page's address and opens it later or sends it to
   someone, **Then** opening it runs the same scan again, with the same address and WCAG target, and shows fresh
   results.

---

### User Story 2 - Know what the scan could not decide (Priority: P1)

After a scan, the person sees two more lists below the failures: items the automated checks flagged but a person
must review (for example color contrast over a background image), and the success criteria in the chosen WCAG
target that automated checks do not cover at all.

**Why this priority**: Automated checks catch only part of WCAG. Without these lists, an empty or short failure
list reads as a pass, which the constitution forbids (Principle III). It ships with User Story 1.

**Independent Test**: Scan any page and check that every criterion in the chosen target appears exactly once
across failures, needs review, no automated failures found, and not tested automatically, and that obsolete
criteria are marked obsolete.

**Acceptance Scenarios**:

1. **Given** a finished scan of WCAG 2.2 Level AA, **When** the person reads the results, **Then** they see a
   "Needs human review" list and a "Not tested automatically" list of criteria, each labeled in words.
2. **Given** a finished scan of WCAG 2.1 or 2.0, **When** the person reads the results, **Then** 4.1.1 Parsing is
   shown as obsolete, not as a failure.
3. **Given** a finished scan, **When** the person reads any result, **Then** each finding says how it was
   determined: "automated" for failures, "partially automated, needs human review" for review items.

---

### User Story 3 - Choose the WCAG version and level (Priority: P2)

Before scanning, the person can choose the WCAG version (2.0, 2.1 or 2.2) and level (A, or A and AA). The default
is WCAG 2.2 Level AA.

**Why this priority**: Many organizations must meet WCAG 2.1 AA by law or contract, not 2.2. The default covers
most people, so this can follow the first two stories.

**Independent Test**: Scan the same page at 2.2 AA and at 2.0 A, and check that the second shows only criteria in
WCAG 2.0 at Level A, in every list.

**Acceptance Scenarios**:

1. **Given** the person chooses WCAG 2.1 Level A, **When** the scan finishes, **Then** every criterion shown
   belongs to WCAG 2.1 at Level A, and the results name that target.
2. **Given** the person doesn't change anything, **When** they scan, **Then** the target is WCAG 2.2 Level AA.

---

### User Story 4 - AI agents can run the same scan (Priority: P2)

An AI agent connected to the hosted MCP server asks for a scan of an address, with an optional WCAG target, and
gets the same findings the page shows, as structured data with labeled fields.

**Why this priority**: The project is an MCP server for people and agents. The page and the agent tool must agree,
so one scan serves both, but a person can use the page without it.

**Independent Test**: Scan the same address through the page and through an MCP client, and compare the findings.

**Acceptance Scenarios**:

1. **Given** an MCP client connected to the server, **When** it asks for a scan of a public address, **Then** it
   gets the failures, review items and untested criteria, each with its determination label, in labeled fields.
2. **Given** an MCP client, **When** it asks for a scan of a private address, **Then** it gets an error that says
   the address isn't allowed, and nothing is fetched.

---

### Edge Cases

- **Not a web address**: empty, too long (over 2,000 characters), a scheme other than http or https, or not an
  address at all. The page explains what to enter, and nothing is fetched.
- **Address without a scheme** (for example `example.com`): treated as `https://example.com`.
- **Private or internal addresses**: loopback, private ranges, link-local and cloud metadata addresses, and names
  that resolve to them, are refused before anything is fetched, with a message saying such addresses can't be
  scanned. The same check applies after every redirect.
- **Redirects**: followed (up to 5), and the results show the final address scanned.
- **Unreachable, refusing or erroring sites**: the name doesn't resolve, the connection fails, or the site returns
  an error status (for example 403 or 404). The results say the page couldn't be scanned and why, in words. A
  page that returns an error status is not scanned.
- **Slow pages**: a page that hasn't loaded within the time limit is scanned as far as it loaded, and the results
  say the page didn't finish loading. If nothing loaded, the scan fails with a message.
- **Not a web page**: a PDF, image or download. The results say only HTML pages can be scanned.
- **Very large pages**: a page over the size limit is refused with a message.
- **Frames**: content in frames from other sites is not scanned, and the results say so when the page has such
  frames.
- **Cookie banners and pop-ups**: scanned as they appear on first load. Nothing is clicked or dismissed.
- **A shared scan address names a private or invalid address**: refused exactly as if it had been typed, and
  nothing is fetched.
- **Too many scans at once**: over the shared limit, the page says the service is busy and to try again in a few
  seconds.
- **Many failures**: a page with hundreds of failing elements. Each criterion shows a count and the first 20
  elements, and says how many more there are.
- **The scanned page changes between scans**: results describe the page at the time of the scan only.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The scanner page MUST let a person enter one web address and start a scan of that single page.
- **FR-002**: The system MUST load the page as a visitor's browser would, including content added by the page's
  scripts, and then run automated WCAG checks on it.
- **FR-003**: The system MUST show failures grouped by success criterion, in criterion number order. Each group
  MUST give the criterion number, name, level, a link to the W3C Understanding page, and the number of failing
  elements.
- **FR-004**: For each failing element, the results MUST show where it is on the page (a short locator), a short
  excerpt of its markup (at most 300 characters), and what was wrong.
- **FR-005**: The results MUST show, in separate labeled sections, the items that need human review and the
  criteria in the target that weren't tested automatically. Every criterion in the target MUST appear in exactly
  one of: failed, needs human review, no automated failures found, not tested automatically, or obsolete.
- **FR-006**: Every finding MUST be labeled in words with how it was determined: automated, or partially
  automated and needing human review.
- **FR-007**: The results MUST NOT say or suggest that the page passes or conforms to WCAG. When no automated
  failures are found, the page MUST say that this does not mean the page meets WCAG.
- **FR-008**: A person MUST be able to choose the WCAG version (2.0, 2.1 or 2.2) and level (A, or A and AA). The
  default MUST be WCAG 2.2 Level AA. Only criteria in the chosen target MUST be reported.
- **FR-009**: Obsolete criteria (4.1.1 Parsing) MUST be reported as obsolete in targets that include them, never
  as failures.
- **FR-010**: The results MUST show the address scanned (after redirects), the WCAG target, the date and time of
  the scan, and a summary count in words.
- **FR-011**: The system MUST refuse private, loopback, link-local and cloud metadata addresses, including names
  that resolve to them, before fetching and after every redirect, and MUST refuse schemes other than http and
  https.
- **FR-012**: A scan MUST finish, or stop with a message, within 25 seconds of the request reaching the service,
  including any start-up time. A scan MUST NOT load
  more than 10 MB in total.
- **FR-013**: Each failure, review item or refusal reason MUST be shown in words. Errors MUST say what went wrong
  and what the person can do.
- **FR-014**: Scans MUST be limited across all users so the service stays affordable: no more than 10 scans a
  minute in total, shared by everyone, with no per-person limit. Over the limit, the page MUST say the service is
  busy and to try again shortly.
- **FR-014a**: Scans MUST also be capped at 100 a day in total, shared by everyone, counted per UTC calendar day.
  Over the cap, the page MUST say the day's scans are used up and when the count resets. This bounds the
  worst-case monthly cost of the demo.
- **FR-014b**: The site MUST serve a `robots.txt` that asks all crawlers to stay out, so search engines don't index
  the demo and crawled scan addresses don't use up the limits.
- **FR-015**: The same scan MUST be available as a tool on the existing MCP server, taking an address and an
  optional WCAG target, and returning the same findings in labeled fields.
- **FR-016**: The page MUST state where the checks come from and that automated checks cover only part of WCAG,
  with a link to more information.
- **FR-017**: The `get_criterion` tool and the MCP address MUST keep
  working as they do now.
- **FR-018**: After the WCAG results, the results MUST show failed best-practice checks (checks that no WCAG
  success criterion requires) in a separate section headed "Best practices (not WCAG requirements)", with the same
  element details as failures. They MUST NOT be counted as WCAG failures, appear under a success criterion, or be
  included in the WCAG summary count.
- **FR-019**: Each scan MUST have its own page address that names the scanned address and the WCAG target.
  Starting a scan MUST update the page's address, and opening such an address MUST run that scan again. Back and
  forward MUST move between scans. Nothing about a scan is stored on the server; the address is all there is.

### Constitution-Derived Requirements *(mandatory: keep the ones that apply, mark others N/A with a reason)*

- **CR-001 (I)**: Every response is usable as plain text: severity and status are spelled out in words, nothing
  relies on color, emoji, icon or layout alone, and content is organized with headings or labeled fields.
- **CR-002 (I)**: The scanner page, its documentation and its error messages conform to WCAG 2.2 Level AA.
- **CR-003 (II)**: Criterion names and numbers come from the bundled W3C data unchanged, name the WCAG version,
  and link to the Understanding page. The page does not reword W3C text.
- **CR-004 (II)**: Descriptions of what was wrong come from the automated checking rules, not from W3C. They are
  shown in their own labeled field, separate from W3C content, and the page names their source.
- **CR-005 (III)**: Each finding is labeled automated, or partially automated and needing human review. Results
  never state or imply conformance.
- **CR-006 (III)**: Results list the criteria in the requested target that were not tested automatically, and
  report obsolete criteria as obsolete.
- **CR-007 (VI)**: The feature is read-only: it loads the page and does not submit forms, click or change
  anything. It blocks private, loopback and link-local addresses (including cloud metadata), re-checks after
  redirects, and enforces timeouts and size limits (FR-011, FR-012).
- **CR-008 (VI)**: The scanned page's content, including the markup excerpts, is not stored or logged. It exists
  only in the response to the scan that fetched it.
- **CR-009 (VII)**: The scan tool emits latency and error metrics. Logs include the request ID, tool name,
  outcome and timing, and exclude page content and the scanned address's path and query.
- **CR-010 (V)**: N/A. The feature produces no language-model output. The automated checks are a rules engine,
  covered by contract tests and by scans of test pages with known failures.

### WCAG Target

- **Versions**: 2.0, 2.1, 2.2 (default 2.2)
- **Levels**: A, AA (default AA, which includes A)

### Key Entities

- **Scan request**: the address to scan, and the WCAG target (version and level).
- **Scan result**: the requested and final address, the target, when it ran, whether the page loaded fully, a
  summary count, and the lists below.
- **Criterion result**: one success criterion in the target, with its number, name, level, Understanding link,
  and its outcome: failed, needs human review, no automated failures found, not tested automatically, or
  obsolete.
- **Best-practice result**: one failed best-practice check, with its name, what it checks, and its findings. It
  belongs to no success criterion.
- **Finding**: one failing or flagged element under a criterion or a best-practice check: its locator, a markup
  excerpt, what was wrong, the rule that found it, and how it was determined.
- **Scan error**: why a scan couldn't run (address not allowed, invalid address, unreachable, error status, not
  HTML, too large, timed out, busy), in words, with what to do next.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On a set of at least 5 test pages with documented automated failures, every documented failure
  appears under the right criterion with the right elements, and no failure is reported that the documentation
  doesn't list.
- **SC-002**: 90% of scans of typical public pages finish in under 20 seconds, and every scan finishes or stops
  with a message within 25 seconds of the request, including start-up after a quiet period.
- **SC-003**: 100% of findings carry a determination label in words, and every criterion in the target appears in
  exactly one results list.
- **SC-004**: 100% of attempts to scan private, loopback, link-local or metadata addresses, directly or through a
  redirect, are refused without fetching them.
- **SC-005**: The scanner page passes an automated accessibility check with no WCAG 2.2 A or AA violations in each
  of its states (empty, scanning, results, no failures found, each error), and a person using only a keyboard, or
  VoiceOver, can scan a page and read every result.
- **SC-006**: For the same address and target, the page and the MCP tool report the same findings.
- **SC-007**: The service's monthly cost stays under $10 at demo-level use (up to 500 scans a month).
- **SC-008**: The feature's demo works end to end and its documentation meets WCAG 2.2 AA.

## Assumptions

- Users are people who build, test or manage websites, and AI agents using an MCP client. Neither needs an account.
- Only publicly reachable pages are scanned, as an anonymous visitor sees them on first load, at a desktop window
  size.
- The automated checks use a widely used, open-source accessibility rules engine whose rules are tagged with WCAG
  success criteria. Its rule descriptions are shown as the engine's words, attributed to it.
- The bundled WCAG 2.2 data from feature 001 supplies criterion numbers, names, levels, versions and Understanding
  links. A mapping from the engine's rules to criteria is added and tested against that data.
- The scanner runs on the existing hosting (ADR-0001) behind the existing public access and throttling (ADR-0002),
  with a lower, scan-specific limit. Any new hosting component needs an ADR.
- The scanner page is served at the root address of the hosted server, which the revert of feature 003 left free.
- A scan's results exist only in the response. Reloading or reopening a scan's address runs the scan again, and
  counts toward the shared limit.
