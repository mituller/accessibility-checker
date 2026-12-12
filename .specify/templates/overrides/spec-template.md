# Feature Specification: [FEATURE NAME]

**Feature Branch**: `[###-feature-name]`

**Created**: [DATE]

**Status**: Draft

**Input**: User description: "$ARGUMENTS"

## Scope Check *(mandatory)*

<!--
  Constitution Principle IV: build what the owner asked for, keep it small enough to ship and demo on its own, and
  keep the spec to about one page. Requirements come only from the owner's description and answers; anything else
  goes in "Added by the author" at the end. If this section is hard to fill in, split the feature.
-->

**What ships**: [One or two sentences on the smallest useful thing this feature delivers]

**Demo**: [How someone will see it working end to end, e.g., "An agent calls the tool on a sample page and gets findings"]

**Out of scope**: [What this feature deliberately leaves for later specs]

## What the Person Sees *(mandatory; owner approves before planning)*

<!--
  Constitution Principle IV. In plain words: the screens or responses, and how errors, warnings and success look
  (color, word label and icon). For a feature with a page, the owner approves a mock-up or screenshot with sample
  data. Leave [NEEDS OWNER APPROVAL] until they do.
-->

- [What appears, e.g., "Failures listed by criterion, each marked 'Fails' in red with an icon"]
- **Approved by the owner**: [date, or NEEDS OWNER APPROVAL]

## Where Results Come From *(mandatory; owner approves before planning)*

<!--
  Constitution Principle IV. In plain words: the data, engine or outside service that produces what the person
  sees. Any new engine, library, service or cloud permission is a question for the owner, not a default.
-->

- [Source, e.g., "The bundled WCAG JSON gives criterion names; an outside checking engine tests the page: NEEDS OWNER APPROVAL"]
- **Approved by the owner**: [date, or NEEDS OWNER APPROVAL]

## User Scenarios & Testing *(mandatory)*

<!--
  IMPORTANT: User stories should be PRIORITIZED as user journeys ordered by importance.
  Each user story/journey must be INDEPENDENTLY TESTABLE - meaning if you implement just ONE of them,
  you should still have a viable MVP (Minimum Viable Product) that delivers value.

  Assign priorities (P1, P2, P3, etc.) to each story, where P1 is the most critical.
  Think of each story as a standalone slice of functionality that can be:
  - Developed independently
  - Tested independently
  - Deployed independently
  - Demonstrated to users independently

  Users include both people (including screen-reader users) and AI agents calling MCP tools.
-->

### User Story 1 - [Brief Title] (Priority: P1)

[Describe this user journey in plain language]

**Why this priority**: [Explain the value and why it has this priority level]

**Independent Test**: [Describe how this can be tested independently - e.g., "Can be fully tested by [specific action] and delivers [specific value]"]

**Acceptance Scenarios**:

1. **Given** [initial state], **When** [action], **Then** [expected outcome]
2. **Given** [initial state], **When** [action], **Then** [expected outcome]

---

### User Story 2 - [Brief Title] (Priority: P2)

[Describe this user journey in plain language]

**Why this priority**: [Explain the value and why it has this priority level]

**Independent Test**: [Describe how this can be tested independently]

**Acceptance Scenarios**:

1. **Given** [initial state], **When** [action], **Then** [expected outcome]

---

### User Story 3 - [Brief Title] (Priority: P3)

[Describe this user journey in plain language]

**Why this priority**: [Explain the value and why it has this priority level]

**Independent Test**: [Describe how this can be tested independently]

**Acceptance Scenarios**:

1. **Given** [initial state], **When** [action], **Then** [expected outcome]

---

[Add more user stories as needed, each with an assigned priority]

### Edge Cases

<!--
  ACTION REQUIRED: The content in this section represents placeholders.
  Fill them out with the right edge cases. Consider, where relevant:
  - A criterion that does not apply to the requested WCAG version, or is obsolete (e.g., 4.1.1 Parsing)
  - Criteria that cannot be tested automatically
  - Unreachable, slow, oversized or redirecting URLs; private or metadata addresses
  - Invalid tool input
-->

- What happens when [boundary condition]?
- How does system handle [error scenario]?

## Requirements *(mandatory)*

<!--
  ACTION REQUIRED: The content in this section represents placeholders.
  Fill them out with the right functional requirements.
-->

### Functional Requirements

- **FR-001**: System MUST [specific capability, e.g., "return the success criteria for a requested WCAG version and level"]
- **FR-002**: System MUST [specific capability]
- **FR-003**: Users MUST be able to [key interaction]

*Example of marking unclear requirements:*

- **FR-004**: System MUST accept URLs from [NEEDS CLARIFICATION: public only, or also authenticated pages?]

### Constitution-Derived Requirements *(keep only the ones this feature touches; delete the rest)*

<!--
  These restate constitution rules as testable requirements for this feature so the plan's Constitution Check can
  trace them. Don't list or discuss rules the feature doesn't touch; one line naming them as not applicable is enough.
-->

- **CR-001 (I)**: Every response is usable as plain text: severity and status are spelled out in words, nothing relies on color, emoji, icon or layout alone, and content is organized with headings or labeled fields.
- **CR-002 (I)**: Any documentation, demo page or error message this feature ships conforms to WCAG 2.2 Level AA.
- **CR-003 (II)**: W3C content is returned unchanged in wording, names the WCAG version, and links to its Understanding or Techniques page.
- **CR-004 (II)**: Project-authored guidance or model output is returned in separate, clearly labeled fields, never mixed into W3C text.
- **CR-005 (III)**: Each finding is labeled automated, partially automated, or requires human review; results never state or imply conformance.
- **CR-006 (III)**: Results list the criteria in the requested target that were not tested automatically, and report obsolete criteria as obsolete.
- **CR-007 (VI)**: The feature is read-only. If it fetches URLs, it blocks private, loopback and link-local addresses (including cloud metadata), re-checks after redirects, and enforces timeouts and size limits.
- **CR-008 (VI)**: Audited page content is not stored beyond the request that fetched it.
- **CR-009 (VII)**: Each tool emits latency and error metrics; logs include request ID and tool name and exclude secrets and page content.
- **CR-010 (V)**: If the feature produces LLM or model output, that output is scored against a versioned evaluation set with a stated pass threshold: [threshold or NEEDS CLARIFICATION].

### WCAG Target *(include if the feature handles WCAG criteria)*

- **Versions**: [e.g., 2.0, 2.1, 2.2]
- **Levels**: [e.g., A, AA]

### Key Entities *(include if feature involves data)*

- **[Entity 1]**: [What it represents, key attributes without implementation]
- **[Entity 2]**: [What it represents, relationships to other entities]

## Success Criteria *(mandatory)*

<!--
  ACTION REQUIRED: Define measurable success criteria.
  These must be technology-agnostic and measurable.
-->

### Measurable Outcomes

- **SC-001**: [Measurable metric, e.g., "An agent can look up any WCAG 2.2 criterion and receive its exact W3C wording and source link"]
- **SC-002**: [Measurable metric, e.g., "100% of findings carry a determination label"]
- **SC-003**: [Quality metric, e.g., "Model-written explanations score at or above the eval threshold"]
- **SC-004**: The feature's demo works end to end and its documentation meets WCAG 2.2 AA.

## Assumptions

<!--
  ACTION REQUIRED: The content in this section represents placeholders.
  Fill them out with the right assumptions based on reasonable defaults
  chosen when the feature description did not specify certain details.
-->

- [Assumption about target users, e.g., "Callers are AI agents using an MCP client"]
- [Assumption about scope boundaries, e.g., "Only publicly reachable pages are audited"]
- [Assumption about data/environment, e.g., "The bundled WCAG 2.2 data is current"]
- [Dependency on existing system/service or pending ADR, e.g., "Hosting per ADR-0001"]

## Added by the Author *(mandatory; may be empty)*

<!--
  Constitution Principle IV. Every requirement, story, limit or behavior above that the owner didn't write or decide
  is listed here as a suggestion, with one line on why. Nothing here is built until the owner approves it; approved
  items move up into the spec, struck items are deleted.
-->

- [Suggestion and why, e.g., "Let people choose the WCAG version: older audits target 2.1. NEEDS OWNER APPROVAL"]
