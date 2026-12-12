# A11y Audit MCP Server Constitution

An MCP server that helps people and AI agents find, understand and fix accessibility issues against the Web Content Accessibility Guidelines (WCAG). This constitution governs every spec, plan, task and line of code in the repository.

## Core Principles

### I. Accessible by Default

- Everything the project ships for people to read or use (documentation, demo pages, dashboards, error messages) MUST conform to WCAG 2.2 Level AA.
- Tool responses MUST be usable as plain text: no meaning conveyed only by color, emoji, icon or layout; severity and status MUST be spelled out in words.
- Responses MUST be structured (headings or labeled fields) so screen-reader users and agents can navigate them.

**Rationale:** An accessibility tool that is itself inaccessible undermines its own purpose and credibility.

### II. Source Fidelity and Attribution

- Normative and informative W3C content (success criteria, techniques, glossary terms) MUST be returned unchanged in wording. Converting HTML to plain text or Markdown is allowed only when it changes formatting, not words.
- Every response that includes W3C content MUST name the WCAG version and link to the source page (Understanding or Techniques URL).
- Project-authored guidance (explanations, suggested fixes, model output) MUST be returned in separate, clearly labeled fields and MUST never be mixed into or presented as W3C text.
- The bundled WCAG data MUST carry a manifest recording source URL, retrieval date and SHA-256 hash.

**Rationale:** W3C's terms of use require attribution and unchanged content, and users must always be able to tell the standard apart from our interpretation of it.

### III. Honest Results

- Every finding MUST be labeled by how it was determined: automated, partially automated, or requires human review.
- The server MUST NOT state or imply that a page conforms to WCAG. It reports what was tested and what was found.
- Audit results MUST list the criteria in the requested target (version and level) that were not tested automatically, so untested never reads as passed.
- Audits MUST respect the requested target: criteria are filtered by the `versions` they apply to and by level. Obsolete criteria (for example 4.1.1 Parsing) MUST be reported as obsolete, never as failures.

**Rationale:** Automated tools catch only part of WCAG. Overstating results causes real harm to the people accessibility work is meant to serve.

### IV. Spec-Driven, Right-Sized Features

- **Build what the owner asked for.** A spec MUST contain only what the owner wrote or decided. Anything else the author thinks is needed MUST be listed in the spec's "Added by the author" section, and is not built until the owner approves it.
- **Decide the visible things first, in plain words.** Before planning, the spec MUST say what the person will see, including how errors, warnings and success look, and where the results come from (data, engine or outside service). The owner MUST approve both in plain words; for a feature with a page, the approval is of a mock-up or screenshot with sample data.
- **No new dependencies by default.** A new engine, library, service or cloud permission MUST be put to the owner as a plain-language question and approved before planning continues. An ADR records the decision; it does not replace the owner's approval.
- **Size the process to the change.**
  - *Small change*: a fix, or a change to wording, style or layout that adds no tool, service, dependency or permission. No Spec Kit: a direct change, a short pull request description, and tests for what changed.
  - *Feature*: everything else. Spec Kit flow: specify → plan → tasks → implement. Run `clarify` only when the spec leaves decisions open, and `analyze` when the feature has more than 15 tasks.
- **Keep the documents short.** A spec SHOULD fit on one page. A feature SHOULD have no more than 20 tasks; more means it should be split. Each feature MUST be small enough to ship and demo on its own.
- Significant technical decisions (framework, hosting, data storage, auth, checking engine) MUST be recorded as Architecture Decision Records in `docs/adr/`.

**Rationale:** Feature 004 grew from one sentence to 21 requirements and about 1,450 lines of documents, mostly additions the owner never asked for. Two decisions the owner cared about, the checking engine and the colors of results, were never put to them plainly. Right-sized steps keep AI-assisted work reviewable and keep the owner in charge of what gets built.

### V. Tested and Measured (NON-NEGOTIABLE)

- Every MCP tool MUST have contract tests covering its input schema, output schema and error cases, run with an in-memory MCP client in CI.
- The WCAG data layer MUST have tests that check counts, the hierarchy and the criterion-to-axe-tag mapping against the bundled data.
- Any output produced by an LLM or a trained model MUST be scored against a versioned evaluation set, with a recorded pass threshold. A change that drops the score below the threshold MUST NOT merge.
- Tests for a task MUST be written before or alongside the code, never after the feature is declared done.
- Test runs scale with the change: while working, run the tests for the code touched; run the full suite once before each commit. The cross-browser end-to-end suite runs in CI, and locally only when the page itself changed.

**Rationale:** Tool consumers are AI agents that cannot see our intent, only our behavior. Tests and evaluations are the contract.

### VI. Secure and Least Privilege

- Tools MUST be read-only. No tool modifies external systems.
- Any tool that fetches a URL MUST block private, loopback and link-local addresses (including cloud metadata endpoints), re-check after redirects, and enforce timeouts and response-size limits.
- Cloud roles MUST grant only the permissions a component needs. Wildcard actions or resources require an ADR.
- Secrets MUST live in a managed secret store, never in code, config files or logs.
- Audited page content MUST NOT be stored beyond the request that fetched it.

**Rationale:** A server that fetches arbitrary URLs on request is a classic attack surface. Security is a design input, not a later review.

### VII. Cost-Aware and Observable

- The deployment MUST have a monthly budget alarm. Designs SHOULD scale to zero or near zero when idle.
- Logs MUST be structured (JSON), MUST include a request ID and tool name, and MUST NOT include secrets, tokens or audited page content.
- Each tool MUST emit latency and error metrics.

**Rationale:** This is a demonstration project with real users. It must be cheap to keep running and easy to diagnose.

### VIII. Simplicity and Portability

- Prefer the simplest design that meets the spec. Add a database, queue or new service only when a spec requires it and an ADR justifies it.
- Framework-specific code MUST stay in a thin server layer. Domain logic (WCAG data, mapping, auditing) MUST be plain Python with no MCP framework imports, so it can move between frameworks and FastMCP major versions.
- Dependencies MUST be pinned with a lockfile.

**Rationale:** Small surfaces are easier to secure, test and explain, and the MCP ecosystem is still changing quickly.

## Technology Constraints

- **Language:** Python 3.12 or later, managed with `uv`.
- **MCP framework:** FastMCP 4.x, pinned below 5.0 (ADR-0003). Moving to 5.x requires an ADR and a passing contract-test suite.
- **Transport:** Streamable HTTP for the hosted server; stdio supported for local use.
- **Auditing engine:** axe-core run in headless Chromium through Playwright.
- **Standards data:** W3C WCAG 2.2 JSON, bundled with the build and refreshed on a schedule. Never fetched at request time.
- **Cloud:** AWS. Infrastructure MUST be defined as code with AWS CDK (Python). Hosting target is decided in ADR-0001.
- **Web frontend:** TypeScript, React, Tailwind CSS and shadcn/ui, built with Vite, pinned with `package-lock.json` (ADR-0006).
- **Quality gates:** `ruff` (lint and format), a type checker (`pyright` or `mypy`), `pytest`. For the web frontend: ESLint, `tsc`, and its unit and end-to-end tests.

## Development Workflow

- One branch per feature spec. Branch and spec directory names match.
- Every feature plan MUST include a Constitution Check covering the principles the feature touches, and how the plan satisfies each, or why an exception is justified. Principles it doesn't touch are named once as not applicable, not discussed.
- A change to the container image, its entrypoint or the browser's launch flags MUST be smoke-tested on the deploy target (a temporary Lambda function, deleted afterwards) before merging. Docker allows calls that Lambda refuses; two deploys of feature 004 failed this way.
- CI MUST run, in order: lint → type check → unit and contract tests → evaluations (when the feature includes model output) → `cdk synth`. The web frontend's lint, type check and tests run in the same order, beside the Python ones, and deploys wait for both.
- A feature is done when its acceptance criteria pass, its documentation meets Principle I, and its demo works end to end.

## Governance

- This constitution overrides other project conventions. Where a spec or plan conflicts with it, the constitution wins until it is amended.
- Amendments are made by pull request that updates this file, the Sync Impact Report, and any affected templates.
- Versioning follows semantic versioning: MAJOR for removing or redefining a principle, MINOR for adding a principle or section, PATCH for clarifications.
- When `/speckit.analyze` runs, its findings that conflict with this constitution MUST be resolved before implementation.

**Version**: 2.0.0 | **Ratified**: 2026-12-09 | **Last Amended**: 2026-12-11
