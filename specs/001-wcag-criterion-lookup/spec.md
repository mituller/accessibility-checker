# Feature Specification: WCAG Success Criterion Lookup

**Feature Branch**: `001-wcag-criterion-lookup`

**Created**: 2026-12-09

**Status**: Draft

**Input**: User description: "Add a tool that looks up a WCAG success criterion by number or name and returns its exact W3C wording, level, versions and source link."

## Scope Check *(mandatory)*

**What ships**: A single read-only lookup tool. Given a success criterion number (for example "1.4.3") or name (for example "Contrast (Minimum)"), it returns that criterion's exact W3C wording, conformance level, the WCAG versions it belongs to, and a link to its W3C Understanding page.

**Demo**: An AI agent connected to the server asks for "1.4.3" and then for "focus visible", and each time receives the criterion's exact W3C text, level, versions and source link. Asking for "4.1.1" returns the criterion clearly marked as obsolete and removed. Asking for "contrast" returns the list of matching criteria to choose from.

**Out of scope**:

- Techniques, failures and Understanding-page prose (beyond the link)
- Glossary term lookup
- Listing or filtering criteria by level or version
- Project-written explanations or fix suggestions
- Auditing pages
- Wording from older WCAG versions where it differs from WCAG 2.2

## Clarifications

### Session 2026-12-09

- Q: When a criterion has W3C notes, should the lookup return them along with the criterion's main text? → A: Yes. Return notes unchanged, in a separate field labeled "Notes (informative)" after the main text.
- Q: When a criterion's text links to W3C definitions of terms, what should the lookup do with those links? → A: Keep the linked words as plain text, then add a separate "Defined terms" list giving each term and its W3C link.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Look up a criterion by number (Priority: P1)

An AI agent (or a person using one) helping someone fix an accessibility issue needs the authoritative text of a specific success criterion. It asks for the criterion by number and gets back the exact W3C wording with its level, versions and source link, so it can quote the standard accurately and cite it.

**Why this priority**: Numbers are how WCAG criteria are most often cited (in audit reports, tickets and tool output). This is the smallest useful version of the feature and the one every later feature (audits, explanations) depends on.

**Independent Test**: Request "1.1.1" and confirm the response contains the W3C wording identical to the bundled standard, level "A", versions 2.0, 2.1 and 2.2, and a working link to the W3C Understanding page for Non-text Content.

**Acceptance Scenarios**:

1. **Given** the bundled WCAG 2.2 data, **When** the agent requests "1.4.3", **Then** the response contains number "1.4.3", name "Contrast (Minimum)", level "AA", versions "2.0, 2.1, 2.2", the exact W3C wording, the WCAG version the text comes from, and the source link.
2. **Given** a criterion whose text includes a list of exceptions or conditions (for example 1.1.1), **When** it is requested, **Then** the whole normative text is returned, including every list item, in its original order and wording.
3. **Given** a criterion with W3C notes (for example 1.4.1 Use of Color), **When** it is requested, **Then** the notes are returned word for word in a separate field labeled "Notes (informative)" after the main text, and the main text does not contain them.
4. **Given** a criterion whose text links to glossary definitions (for example 1.1.1, which links "non-text content" and "text alternative"), **When** it is requested, **Then** the linked words appear in the text as plain words with no link markup, and a separate "Defined terms" list gives each linked term once, in order of first appearance, with its W3C definition link.
5. **Given** a criterion added in a later version (for example 2.4.11 Focus Not Obscured (Minimum)), **When** it is requested, **Then** the versions field lists only "2.2".
6. **Given** a number with surrounding whitespace or a leading "SC" (for example " SC 1.4.3 "), **When** it is requested, **Then** the result is the same as for "1.4.3".

---

### User Story 2 - Look up a criterion by name (Priority: P2)

A user who remembers a criterion's name but not its number (for example "Focus Visible") asks for it by name and gets the same result as a number lookup. If the name they give matches more than one criterion (for example "contrast"), they get a short list of the matching criteria with numbers and names, so they can pick one.

**Why this priority**: People and agents often refer to criteria by name. It builds on the P1 response format and adds only matching logic.

**Independent Test**: Request "focus visible" (any letter case) and confirm the result is identical to requesting "2.4.7". Request "contrast" and confirm a list of the three contrast criteria is returned instead of a single criterion.

**Acceptance Scenarios**:

1. **Given** the name "Focus Visible" in any letter case, **When** it is requested, **Then** the response is identical to a lookup of "2.4.7".
2. **Given** a partial name that matches exactly one criterion (for example "reflow"), **When** it is requested, **Then** that criterion is returned.
3. **Given** a partial name that matches several criteria (for example "contrast"), **When** it is requested, **Then** the response lists every match by number, name and level, says in words that more than one criterion matched, and returns no criterion text.
4. **Given** the criterion's W3C short identifier (for example "non-text-content"), **When** it is requested, **Then** that criterion is returned.

---

### User Story 3 - Clear answers for obsolete and unknown criteria (Priority: P3)

A user asks for a criterion that has been removed (4.1.1 Parsing) or that does not exist (for example "9.9.9" or a misspelled name). They get a clear, plain-language answer instead of an error they cannot act on.

**Why this priority**: The constitution requires obsolete criteria to be reported as obsolete, and agents need actionable errors. This builds on P1 and P2.

**Independent Test**: Request "4.1.1" and confirm the response states it is obsolete and removed in WCAG 2.2, and still gives its W3C text, versions and link. Request "9.9.9" and confirm a "not found" response that says how to search.

**Acceptance Scenarios**:

1. **Given** "4.1.1" or "Parsing", **When** it is requested, **Then** the response says in words that the criterion is obsolete and removed in WCAG 2.2, lists versions "2.0, 2.1", gives no conformance level, and includes the W3C text and source link.
2. **Given** a number or name that matches nothing, **When** it is requested, **Then** the response says no criterion matched, repeats what was searched for, and explains the accepted inputs (number such as "1.4.3" or a name).
3. **Given** an empty or whitespace-only request, **When** it is submitted, **Then** the response is an input error explaining that a number or name is required.

---

### Edge Cases

- Obsolete criterion (4.1.1 Parsing): reported as obsolete, never as an error or a normal criterion (User Story 3).
- Criterion that exists only in later versions (for example 2.5.8, 3.3.8): the versions field shows that.
- A guideline or principle number instead of a criterion (for example "1.4" or "1"): treated as not found, with a message saying that only success criteria can be looked up and an example of a criterion number.
- Number written with extra parts or characters (for example "1.4.3.1", "1-4-3"): treated as not found, unless removing the leading "SC" and surrounding whitespace leaves a valid number.
- Name with different case, extra spaces or without the parenthesized part (for example "contrast minimum"): matched where it identifies one criterion.
- Very long input (over 200 characters): rejected as an input error without searching.
- Criterion text containing links: links to glossary definitions become plain words plus an entry in the "Defined terms" list. Links to other criteria or guidelines (for example "Success Criterion 4.1.2") become plain words with no list entry, since the words already name the target. No words are added, removed or changed.
- Criterion with no glossary links: the "Defined terms" list is omitted, not shown empty.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST provide a lookup that accepts one text input: a success criterion number, name, or W3C short identifier.
- **FR-002**: The system MUST match numbers exactly (after trimming whitespace and an optional leading "SC", case-insensitive).
- **FR-003**: The system MUST match names case-insensitively, ignoring extra whitespace and punctuation. An exact name match wins over partial matches.
- **FR-004**: When a partial name matches more than one criterion, the system MUST return the list of matches (number, name, level), sorted by number, and no criterion text.
- **FR-005**: For a single match, the system MUST return: number, name, conformance level, WCAG versions that include it, the full normative W3C wording (main text and any list items), any W3C notes in a separate field labeled "Notes (informative)", a "Defined terms" list of the glossary terms the text links to (each with its W3C definition link), the WCAG version the wording comes from, and a link to the criterion's W3C Understanding page.
- **FR-006**: For an obsolete criterion, the system MUST return a status of "obsolete" stated in words, together with its W3C text, versions and link, and MUST NOT give it a conformance level.
- **FR-007**: When nothing matches, the system MUST return a "not found" result that repeats the input and describes the accepted input forms.
- **FR-008**: The system MUST answer from the WCAG data bundled with the server, without contacting any outside service at request time.
- **FR-009**: The system MUST reject input that is empty or longer than 200 characters with an input error that explains the limit.

### Constitution-Derived Requirements *(mandatory: keep the ones that apply, mark others N/A with a reason)*

- **CR-001 (I)**: Every response is usable as plain text: level, status (current or obsolete) and match outcome are spelled out in words, nothing relies on color, emoji, icon or layout alone, and content is organized with headings or labeled fields.
- **CR-002 (I)**: Error messages and any documentation or demo material for this feature conform to WCAG 2.2 Level AA.
- **CR-003 (II)**: The criterion's W3C wording is returned unchanged; converting markup to plain text or Markdown changes only formatting. Every response with W3C text names the WCAG version and links to the Understanding page.
- **CR-004 (II)**: N/A. This feature returns no project-written guidance or model output. Any fixed labels or messages the server adds (for example "Status: obsolete") are kept in fields separate from the W3C text.
- **CR-005 (III)**: N/A. The lookup produces no audit findings.
- **CR-006 (III)**: Obsolete criteria are reported as obsolete (see FR-006). Listing untested criteria is N/A because nothing is tested.
- **CR-007 (VI)**: The lookup is read-only and fetches no URLs.
- **CR-008 (VI)**: N/A. No audited page content is involved.
- **CR-009 (VII)**: The lookup emits latency and error metrics. Its logs include a request ID and the tool name.
- **CR-010 (V)**: N/A. The feature produces no LLM or model output.

### WCAG Target *(include if the feature handles WCAG criteria)*

- **Versions**: All criteria in the bundled WCAG 2.2 data, including those in 2.0 and 2.1 and the obsolete 4.1.1
- **Levels**: A, AA, AAA (all)

### Key Entities *(include if feature involves data)*

- **Success Criterion**: A single WCAG requirement. Attributes: number (such as 1.4.3), name (such as "Contrast (Minimum)"), W3C short identifier, conformance level (A, AA, AAA or none if obsolete), versions it appears in, normative text, informative notes (zero or more), defined terms linked from the text (zero or more, each a term and its W3C definition link), status (current or obsolete), Understanding page link.
- **Lookup Result**: One of three outcomes: a single criterion, a list of several matches, or not found. Each outcome states which one it is in words. Invalid input (empty or too long) is not a result; it is reported as an input error.
- **Data Source Record**: Information about the bundled standard (WCAG version, where it came from, when it was retrieved), used to name the version in responses.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: All 87 success criteria in the bundled data can be found by number, and each one's returned wording, including any notes, matches the W3C source word for word (100% of criteria).
- **SC-002**: All 87 can be found by their full name in any letter case (100%).
- **SC-003**: Every response with W3C text includes the WCAG version and a source link that opens the correct W3C Understanding page (100% of responses checked).
- **SC-004**: An agent with no prior knowledge of the tool resolves "contrast" to a specific criterion in no more than two lookups.
- **SC-005**: Lookups return results in under one second for typical use.
- **SC-006**: The feature's demo works end to end and its documentation meets WCAG 2.2 AA.

## Assumptions

- Callers are mainly AI agents connected to the server, acting for people who may use screen readers.
- The bundled WCAG 2.2 data is the only source. Wording is returned as it appears in WCAG 2.2, even for criteria that also exist in 2.0 and 2.1; where earlier wording differed, that is out of scope for this feature.
- The source link points to the WCAG 2.2 Understanding document for the criterion.
- Partial-name matching is simple text containment. Fuzzy or misspelling-tolerant search is out of scope.
- Recording where the bundled standard came from, when it was retrieved and a fingerprint to detect changes (required by the constitution) is part of this feature, because this is the first feature that serves the bundled data.
- Whether the server is open to the public or requires sign-in is decided separately and doesn't change this feature's behavior.
