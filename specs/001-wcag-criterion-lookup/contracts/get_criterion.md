# Contract: `get_criterion` MCP tool

**Feature**: [../spec.md](../spec.md) | **Data model**: [../data-model.md](../data-model.md)

Read-only. Annotations: `readOnlyHint: true`, `idempotentHint: true`, `openWorldHint: false`.

**Description shown to agents**: "Look up one WCAG 2.2 success criterion by number (for example 1.4.3), name (for
example Contrast (Minimum) or part of a name) or W3C identifier (for example contrast-minimum). Returns the exact W3C
wording, level, the WCAG versions that include it, informative notes, linked glossary terms and the Understanding
page link. If several criteria match, returns a list to choose from."

## Input schema

The schema sets no length limits on purpose. The tool checks length itself, so an error can explain the limit in
words (spec FR-009); a schema rejection would give only a generic validation message.

```json
{
  "type": "object",
  "properties": {
    "query": {
      "type": "string",
      "description": "Success criterion number, name or W3C identifier. 1 to 200 characters after trimming spaces."
    }
  },
  "required": ["query"],
  "additionalProperties": false
}
```

## Output schema (structured content)

```json
{
  "type": "object",
  "required": ["outcome", "message", "query", "criterion", "matches", "source"],
  "properties": {
    "outcome": { "enum": ["found", "multiple_matches", "not_found"] },
    "message": { "type": "string" },
    "query": { "type": "string" },
    "criterion": {
      "oneOf": [
        { "type": "null" },
        {
          "type": "object",
          "required": ["number", "name", "short_id", "level", "status", "versions", "text", "notes",
                       "defined_terms", "understanding_url"],
          "properties": {
            "number": { "type": "string" },
            "name": { "type": "string" },
            "short_id": { "type": "string" },
            "level": { "enum": ["A", "AA", "AAA", null] },
            "status": { "enum": ["current", "obsolete"] },
            "versions": { "type": "array", "items": { "enum": ["2.0", "2.1", "2.2"] }, "minItems": 1 },
            "text": { "type": "string" },
            "notes": { "type": "array", "items": { "type": "string" } },
            "defined_terms": {
              "type": "array",
              "items": {
                "type": "object",
                "required": ["term", "url"],
                "properties": { "term": { "type": "string" }, "url": { "type": "string" } }
              }
            },
            "understanding_url": { "type": "string" }
          }
        }
      ]
    },
    "matches": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["number", "name", "level", "status"],
        "properties": {
          "number": { "type": "string" },
          "name": { "type": "string" },
          "level": { "enum": ["A", "AA", "AAA", null] },
          "status": { "enum": ["current", "obsolete"] }
        }
      }
    },
    "source": {
      "type": "object",
      "required": ["standard", "wcag_version", "source_url", "retrieved", "license_url"],
      "properties": {
        "standard": { "const": "Web Content Accessibility Guidelines (WCAG)" },
        "wcag_version": { "type": "string" },
        "source_url": { "type": "string" },
        "retrieved": { "type": "string", "format": "date" },
        "license_url": { "type": "string" }
      }
    }
  }
}
```

Invariants (contract tests check these):

- `found` → `criterion` is an object and `matches` is empty.
- `multiple_matches` → `criterion` is null and `matches` has 2 or more items, sorted by number.
- `not_found` → `criterion` is null and `matches` is empty.
- `criterion.status == "obsolete"` ⇔ `criterion.level` is null.
- `query` repeats the input as received (before trimming).

## Text content (rendering of the same result)

Markdown, with every value labeled in words. W3C text sits under its own heading, separate from labels the server adds.
Example for `"1.4.1"`:

```markdown
# Success Criterion 1.4.1 Use of Color

- Level: A
- Status: current
- In WCAG versions: 2.0, 2.1, 2.2
- Understanding page: https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html

## W3C text (WCAG 2.2)

Color is not used as the only visual means of conveying information, indicating an action, prompting a response,
or distinguishing a visual element.

## Notes (informative)

- This success criterion addresses color perception specifically. Other forms of perception are covered in
  Guideline 1.3 including programmatic access to color and other visual presentation coding.

---
Source: Web Content Accessibility Guidelines (WCAG) 2.2, https://www.w3.org/WAI/WCAG22/wcag.json, retrieved 2026-12-09.
```

Sections with nothing to show ("Notes (informative)", "Defined terms") are left out. For an obsolete criterion,
`Level: none (obsolete)` and `Status: obsolete. Removed in WCAG 2.2`. For `multiple_matches`, a heading, the
message, then one line per match: `- 1.4.3 Contrast (Minimum), Level AA`. For `not_found`, a heading and the message.

## Errors

Reported as MCP tool errors (`isError: true`) with a message in words. No structured content.

| Case | Message |
|---|---|
| `query` missing, not a string, or extra fields | Rejected by the input schema before the tool runs |
| `query` longer than 200 characters | "The query is too long. Enter at most 200 characters, such as a number like 1.4.3 or a name like Contrast (Minimum)." |
| `query` empty or only whitespace | "Enter a success criterion number such as 1.4.3, or a name such as Contrast (Minimum)." |
| Unexpected internal failure | "The lookup failed because of a server error. Try again." (details only in logs) |
