// The `scan_page` tool's structured output (specs/004-wcag-url-scan/contracts/scan_page.md). Kept equal to the
// tool by tests/contract/test_web_snapshot.py, which compares scan_page.schema.json with the live tool.

export type WcagVersion = "2.0" | "2.1" | "2.2";
export type ScanLevel = "A" | "AA";
export type ScanOutcome = "completed" | "refused" | "failed" | "busy";
export type ScanErrorReason =
  | "invalid_address"
  | "address_not_allowed"
  | "unreachable"
  | "error_status"
  | "not_html"
  | "too_large"
  | "too_many_redirects"
  | "timed_out"
  | "engine_error"
  | "limit_unavailable";
export type CriterionOutcome = "failed" | "needs_review" | "no_automated_failures" | "not_tested" | "obsolete";
export type Determination = "automated" | "partially automated, needs human review";
export type Impact = "minor" | "moderate" | "serious" | "critical";

export interface ScanTarget {
  wcag_version: WcagVersion;
  level: ScanLevel;
}

export interface PageFacts {
  http_status: number;
  title: string;
  loaded_fully: boolean;
  unscanned_frames: number;
  bytes_loaded: number;
}

export interface Summary {
  failures: number;
  failed_criteria: number;
  needs_review_items: number;
  needs_review_criteria: number;
  best_practice_failures: number;
  no_automated_failures_criteria: number;
  not_tested_criteria: number;
  obsolete_criteria: number;
  text: string;
}

export interface Finding {
  rule_id: string;
  determination: Determination;
  impact: Impact | null;
  locator: string;
  html_excerpt: string;
  what_was_wrong: string;
  help: string;
  help_url: string;
}

export interface CriterionResult {
  number: string;
  name: string;
  level: "A" | "AA" | "AAA" | null;
  understanding_url: string;
  outcome: CriterionOutcome;
  rules: string[];
  findings_total: number;
  findings: Finding[];
}

export interface BestPracticeResult {
  rule_id: string;
  help: string;
  description: string;
  help_url: string;
  findings_total: number;
  findings: Finding[];
}

export interface ScanResponse {
  outcome: ScanOutcome;
  reason: ScanErrorReason | null;
  message: string;
  requested_url: string;
  final_url: string | null;
  target: ScanTarget;
  scanned_at: string;
  page: PageFacts | null;
  summary: Summary | null;
  criteria: CriterionResult[];
  best_practices: BestPracticeResult[];
  engine: { name: "axe-core"; version: string; license: string; url: string };
  source: { standard: string; wcag_version: string; source_url: string; retrieved: string; license_url: string };
}

export interface ScanRequest {
  url: string;
  target: ScanTarget;
}

export const DEFAULT_TARGET: ScanTarget = { wcag_version: "2.2", level: "AA" };
