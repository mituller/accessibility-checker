// What the page reads from `get_criterion` (data-model.md, LookupResponse). These types mirror the tool's output
// schema; web/src/lookup/get_criterion.schema.json is a committed snapshot of it, kept equal to the live tool by
// tests/contract/test_web_snapshot.py (SN-01), and every fixture is validated against it (W-13).

/** data-model.md `Criterion.level`: null for obsolete criteria. `Match.level` uses the same values. */
export type Level = "A" | "AA" | "AAA" | null;

/** data-model.md `Criterion.status` and `Match.status`. */
export type CriterionStatus = "current" | "obsolete";

/** data-model.md `LookupResponse.outcome`. */
export type Outcome = "found" | "multiple_matches" | "not_found";

export interface DefinedTerm {
  term: string;
  url: string;
}

/** data-model.md `Criterion`. */
export interface Criterion {
  number: string;
  name: string;
  short_id: string;
  level: Level;
  status: CriterionStatus;
  /** data-model.md `Criterion.versions`: the WCAG versions that include it. */
  versions: string[];
  /** data-model.md `Criterion.text`: W3C wording; may be empty for obsolete criteria (4.1.1). */
  text: string;
  /** data-model.md `Criterion.notes`. */
  notes: string[];
  /** data-model.md `Criterion.defined_terms`. */
  defined_terms: DefinedTerm[];
  /** data-model.md `Criterion.understanding_url`. */
  understanding_url: string;
}

/** data-model.md `Match`. */
export interface Match {
  number: string;
  name: string;
  level: Level;
  status: CriterionStatus;
}

/** data-model.md `Source`. */
export interface Source {
  standard: string;
  /** data-model.md `Source.wcag_version`. */
  wcag_version: string;
  source_url: string;
  retrieved: string;
  license_url: string;
}

/** data-model.md `LookupResponse`: `result.structuredContent` of a `tools/call get_criterion`. */
export interface LookupResponse {
  outcome: Outcome;
  /** data-model.md `LookupResponse.message`: shown as written for multiple_matches and not_found. */
  message: string;
  /** data-model.md `LookupResponse.query`. */
  query: string;
  /** data-model.md `LookupResponse.criterion`: set only when outcome is "found". */
  criterion: Criterion | null;
  /** data-model.md `LookupResponse.matches`: set only when outcome is "multiple_matches", sorted by number. */
  matches: Match[];
  /** data-model.md `LookupResponse.source`. */
  source: Source;
}
