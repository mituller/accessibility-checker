# Feature Specification: Criterion Lookup Web Page

**Feature Branch**: `003-lookup-web-frontend`

**Created**: 2026-12-11

**Status**: Draft

**Input**: User description: "A web frontend in React, Tailwind and shadcn/ui for looking up WCAG success criteria."

## Scope Check *(mandatory)*

**What ships**: A public web page, at the same address as the hosted server, where a person types a success
criterion number or name and reads its exact W3C wording, level, versions, notes and source link. It gives the
same answers as the server's `get_criterion` tool, so people without an MCP client can use the lookup.

**Demo**: In a browser, open the page, type "1.4.3" and read Contrast (Minimum). Type "contrast", pick 1.4.6 from
the list of three matches, then copy the address bar and open it in a new tab to land on 1.4.6 directly. Type
"4.1.1" and see it reported as obsolete. Repeat the whole sequence with only the keyboard and with VoiceOver.

**Out of scope**:

- Browsing or filtering the full list of criteria by principle, guideline or level (a later feature).
- Auditing pages or showing axe-core results (the auditing features).
- Accounts, saved searches, history, or any stored user data.
- Project-written explanations or suggested fixes, and any model output.
- Languages other than English.

## Clarifications

### Session 2026-12-11

- Q: When a deploy ships a version whose web page is broken but whose MCP tool still works, what should happen? → A: The deploy check also loads the page and looks up 1.4.3 through it; if either the page or the tool fails, the whole release rolls back to the previous version.
- Q: Which screen reader and browser combinations must pass the manual review before the page counts as meeting WCAG 2.2 AA? → A: VoiceOver with Safari on macOS and on iOS; keyboard checks and the automated scan in the latest Chrome, Firefox, Safari and Edge.
- Q: When the shared limit refuses a lookup from the page, should the page try again by itself or let the visitor decide? → A: Retry once automatically after about 2 seconds; if refused again, show "Warning: The service is busy" with a Try again button.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Look up a criterion by number or name (Priority: P1)

A designer, developer or tester who is not using an AI agent opens the page, types "1.4.3" or "Contrast
(Minimum)", and reads the criterion as W3C wrote it, with its level, the WCAG versions that include it, any
notes, and a link to the W3C Understanding page.

**Why this priority**: This is the whole point of the page. Without it nothing else is useful, and on its own it
already opens the lookup to people with no MCP client.

**Independent Test**: Open the page, look up "1.4.3" and "contrast minimum", and compare what is shown with the
`get_criterion` tool's answer for the same input: the wording, level, versions, notes and link are identical.

**Acceptance Scenarios**:

1. **Given** the page is open, **When** the user enters "1.4.3", **Then** the page shows the number and name as
   a heading, the level and versions as labeled fields, the full W3C text (including its list of exceptions)
   unchanged, the notes under their own label, the WCAG version the text comes from, and a link to the W3C
   Understanding page for 1.4.3.
2. **Given** the page is open, **When** the user enters "sc 1.4.3" or " 1.4.3 ", **Then** the same criterion is
   shown, following the same matching rules as the server's tool.
3. **Given** the page is open, **When** the user enters "focus visible" in any letter case, **Then** 2.4.7 Focus
   Visible is shown.
4. **Given** a result is shown, **When** a screen-reader user arrives at it, **Then** the result is announced
   once, without moving focus, and its heading lets them jump straight to it.
5. **Given** the page is open, **When** the user does everything above with only the keyboard, **Then** every
   step works, and focus is always visible and never hidden behind other content.

---

### User Story 2 - Choose among several matches, and understand obsolete and unknown criteria (Priority: P2)

A user types a broad word such as "contrast" and gets a short list of matching criteria to choose from. A user
who types "4.1.1" learns it is obsolete. A user who types something that matches nothing is told why and what to
type instead.

**Why this priority**: Broad words are how people search, and the constitution requires obsolete criteria to be
reported as obsolete. It builds on P1's display of a single criterion.

**Independent Test**: Enter "contrast", choose each of the three matches in turn, and confirm each opens that
criterion. Enter "4.1.1" and "9.9.9" and check the obsolete and not-found messages against the tool's answers.

**Acceptance Scenarios**:

1. **Given** the page is open, **When** the user enters "contrast", **Then** the page says in words that 3
   criteria match, and lists 1.4.3, 1.4.6 and 1.4.11 with their names and levels, sorted by number. Each item is
   a link or button that shows that criterion.
2. **Given** the page is open, **When** the user enters "4.1.1" or "Parsing", **Then** the page states in words
   that the criterion is obsolete and was removed in WCAG 2.2, shows its W3C text, versions 2.0 and 2.1 and its
   link, and gives no conformance level.
3. **Given** the page is open, **When** the user enters "9.9.9", **Then** the page says that nothing matches
   "9.9.9" and describes the accepted forms (a number such as 1.4.3, or a name such as Contrast (Minimum)).
4. **Given** the page is open, **When** the user submits an empty search or one longer than 200 characters,
   **Then** the page explains the limit next to the search field, and the field is announced as having an error.

---

### User Story 3 - Share a link to a criterion (Priority: P3)

A user who has found a criterion copies the page address and sends it to a colleague, who opens it and lands on
the same criterion. Browser back and forward move between the criteria the user looked at.

**Why this priority**: Sharing is common in accessibility reviews, but the page is useful without it.

**Independent Test**: Look up 1.4.6, copy the address, open it in a new private window, and confirm 1.4.6 is
shown. Look up three criteria, then press back twice, and confirm each earlier criterion comes back.

**Acceptance Scenarios**:

1. **Given** a criterion is shown, **When** the user copies the address and opens it elsewhere, **Then** that
   criterion is shown without typing anything.
2. **Given** the user has looked up several criteria, **When** they use the browser's back and forward buttons,
   **Then** each earlier lookup is shown again, and the page title names the criterion shown.
3. **Given** an address that names an unknown criterion, **When** it is opened, **Then** the page shows the same
   not-found message as for a typed search.

---

### Edge Cases

- **Obsolete criterion (4.1.1 Parsing)**: reported as obsolete, never as an error or a normal criterion (User
  Story 2).
- **Several matches**: the list, not the first match, is shown, and no criterion text is shown until one is
  chosen.
- **The hosted service refuses the request because the shared limit is reached, or is offline**: the page says
  in words that the service is busy or unavailable and to try again shortly. It never shows a blank result or a
  raw error. Lookups from the page go through the hosted service and share its public limit (about 1 request a
  second, bursts of 10). A refused lookup is retried once after about 2 seconds, and only a second refusal shows
  the busy message (FR-012, FR-014).
- **The service takes several seconds after a quiet period**: the page shows, in words, that it is working, and
  the user can still type.
- **Very long W3C text or many notes**: the page reflows at 320 CSS pixels wide and at 400% zoom without
  horizontal scrolling, and long words or links wrap.
- **The user prefers reduced motion, or uses dark mode or high contrast**: the page respects the setting and
  keeps the required contrast in each mode.
- **JavaScript is turned off or fails to load**: the page says, in words, that it needs JavaScript and links to
  the MCP address and the README.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The page MUST offer one labeled search field and a submit button that accept the same input as the
  server's `get_criterion` tool: a success criterion number, name or W3C short identifier.
- **FR-002**: For any input, the page MUST show the same outcome as the tool (a single criterion, several
  matches, not found, or an input error), using the same matching rules (feature 001, FR-002 to FR-004).
- **FR-003**: For a single criterion, the page MUST show its number and name as a heading, its level and WCAG
  versions as labeled fields, the full W3C wording unchanged (main text and list items), any W3C notes under a
  separate label, the WCAG version the text comes from, and a link to its W3C Understanding page.
- **FR-004**: For several matches, the page MUST state the number of matches in words and list each one's
  number, name and level, sorted by number, each leading to that criterion. It MUST NOT show criterion text
  until one is chosen.
- **FR-005**: For an obsolete criterion, the page MUST state "obsolete" in words, say it was removed in WCAG 2.2,
  show its W3C text, versions and link, and show no conformance level.
- **FR-006**: For no match, the page MUST repeat the input and describe the accepted input forms. For an empty or
  over-200-character input, it MUST explain the limit next to the field and mark the field as having an error.
- **FR-007**: Every status message (errors, warnings and success) MUST combine three cues: a color, a word label
  ("Error:", "Warning:" or "Success:") and an icon. The icon is decorative because the word label carries the
  meaning. Status text MUST meet 4.5:1 contrast and icons 3:1 against their background.
- **FR-008**: Results and status messages MUST be announced to screen readers when they appear, without moving
  keyboard focus away from where the user is.
- **FR-009**: Each shown criterion, and each search, MUST have its own address, so it can be bookmarked, shared,
  and reached with the browser's back and forward buttons. The page title MUST name what is shown.
- **FR-010**: The page MUST be reachable at the root of the hosted address (`https://a11y.<domain>/`), while the
  MCP endpoint stays at `/mcp`, unchanged, for MCP clients.
- **FR-011**: The page MUST link to the project's README, to the W3C's WCAG 2.2 pages, and to instructions for
  adding the MCP address to an AI tool.
- **FR-012**: When the service is busy, offline or slow, the page MUST say so in words and keep the search field
  usable. When the shared limit refuses a lookup, the page MUST retry it once, automatically, after about 2
  seconds. If the retry is refused too, it MUST show a warning ("Warning: The service is busy") with a Try again
  button, and MUST NOT retry again by itself. When the service is offline or answers with an error, the page MUST
  show an error message with a Try again button, without retrying automatically.
- **FR-013**: The page MUST NOT use cookies, analytics, tracking or third-party scripts, and MUST NOT store what
  users search for.
- **FR-014**: The page MUST get every answer from the hosted service, the same service MCP clients use, and its
  lookups MUST share that service's existing public limit. The page MUST NOT keep its own copy of the WCAG data or
  the matching rules, so its answers can never differ from the tool's.
- **FR-015**: The page and the server MUST be released together, as one version. The deploy check MUST load the
  page and look up 1.4.3 through it, as well as through the MCP tool. If either check fails, the deploy MUST roll
  the whole release back to the previous version, page included.

### Constitution-Derived Requirements *(mandatory: keep the ones that apply, mark others N/A with a reason)*

- **CR-001 (I)**: Every result is usable as plain text: level, status (current or obsolete), match outcome and
  message type are spelled out in words. Nothing relies on color, icon or layout alone, and results are organized
  with headings and labeled fields (FR-003, FR-007).
- **CR-002 (I)**: The page, its error messages and this feature's documentation conform to WCAG 2.2 Level AA.
  This is the feature's main quality bar (SC-002).
- **CR-003 (II)**: W3C content is shown unchanged in wording, names the WCAG version, and links to its
  Understanding page (FR-003).
- **CR-004 (II)**: N/A for model output and project-written guidance, which this feature has none of. The page's
  own fixed labels and messages (such as "Status: obsolete" or "3 criteria match") are kept visibly separate from
  the W3C text.
- **CR-005 (III)**: N/A. The page reports no findings and makes no conformance claims.
- **CR-006 (III)**: Obsolete criteria are reported as obsolete (FR-005). Listing untested criteria is N/A,
  because nothing is tested.
- **CR-007 (VI)**: The page is read-only and fetches no user-supplied URLs. URL safety rules are N/A.
- **CR-008 (VI)**: N/A for audited page content, which this feature has none of. Search text is not stored
  (FR-013).
- **CR-009 (VII)**: The existing tool metrics and logs (without query text) keep covering lookups. If the page
  adds anything that runs on the server, it emits its own latency and error metrics.
- **CR-010 (V)**: N/A. The feature produces no LLM or model output.

### WCAG Target

- **Criteria shown**: All criteria in the bundled WCAG 2.2 data, including those only in 2.0 and 2.1 and the
  obsolete 4.1.1, as in feature 001.
- **The page itself**: WCAG 2.2, Levels A and AA.

### Key Entities

- **Success Criterion**: As defined in feature 001: number, name, W3C short identifier, level (or none when
  obsolete), versions, W3C text, notes, source link, and status (current or obsolete).
- **Lookup Result**: As defined in feature 001: a single criterion, several matches, or not found, each stated in
  words. An input error is reported separately, next to the field.
- **Page address**: Identifies one search or one criterion, so a lookup can be shared and revisited.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: All 87 criteria in the bundled data can be reached on the page by number, and for each one, the
  wording, notes, level, versions and link shown match the `get_criterion` tool's answer word for word (100%).
- **SC-002**: The page meets WCAG 2.2 AA:
  - an automated accessibility scan of each page state (empty, single criterion, several matches, obsolete, not
    found, input error, service busy) reports no violations;
  - a manual review of the demo finds no failures with VoiceOver and Safari on macOS and on iOS;
  - keyboard-only use and the automated scan pass in the latest versions of Chrome, Firefox, Safari and Edge.
- **SC-003**: A first-time user who starts from "contrast" reaches the text of 1.4.3 in no more than two
  searches or choices, and in under 30 seconds.
- **SC-004**: When the service is warm, 95% of lookups show their result within 2 seconds of submitting, on a
  typical home connection. After a quiet period, the first lookup takes under 10 seconds and shows that it is
  working meanwhile.
- **SC-005**: Every page state works at 320 CSS pixels wide and at 400% zoom, without horizontal scrolling or
  lost content.
- **SC-006**: At the expected traffic (a few visits a day), the page adds under $1 a month to the project's cost,
  and the existing $5 budget alert still covers it.
- **SC-007**: The feature's demo works end to end, and its documentation meets WCAG 2.2 AA.

## Assumptions

- Visitors are people (designers, developers, testers, accessibility specialists) using a desktop or mobile
  browser, including screen-reader, keyboard-only and magnification users. AI agents keep using the MCP endpoint.
- The page is public and needs no sign-in, like the MCP endpoint (ADR-0002).
- The page asks the hosted service for every answer (FR-014), so it uses the bundled WCAG 2.2 data and matching
  rules from feature 001 without copying them. At the expected traffic, the shared limit is rarely reached. If
  the "busy" message turns out to be common, answering in the browser can be a later feature.
- The page is hosted with the existing deployment, at the root of the same address, and set up by the same
  infrastructure code and deploy pipeline (feature 002, ADR-0001). It is released and rolled back with the server
  (FR-015).
- The owner's chosen interface stack (named in the input) is carried into the plan and recorded in an ADR,
  because the constitution's technology constraints name only Python for the server.
- Light and dark color schemes follow the visitor's system setting. Each meets the contrast requirements.
- English only.
