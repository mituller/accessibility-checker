// One failed or needs-review criterion (contracts/ui-states.md `results`): an h4 with its number, name and level,
// the outcome in words, the Understanding link, and its findings.
import type { CriterionOutcome, CriterionResult } from "@/scan/types";
import { cn } from "@/lib/utils";
import { FindingItem, MoreNote } from "./FindingItem";
import { isColored, OUTCOME_STYLES, OutcomeBadge } from "./OutcomeBadge";

export const OUTCOME_WORDS: Record<CriterionOutcome, string> = {
  failed: "failed",
  needs_review: "needs human review",
  no_automated_failures: "no automated failures found",
  not_tested: "not tested automatically",
  obsolete: "obsolete",
};

export function criterionTitle(criterion: CriterionResult): string {
  const level = criterion.level === null ? "no level" : `Level ${criterion.level}`;
  return `${criterion.number} ${criterion.name} (${level})`;
}

export function CriterionGroup({ criterion }: { criterion: CriterionResult }) {
  return (
    <section
      aria-labelledby={`criterion-${criterion.number}`}
      className={cn(
        "space-y-3 rounded-md border border-border p-4",
        isColored(criterion.outcome) && ["border-s-4", OUTCOME_STYLES[criterion.outcome].edge],
      )}
    >
      <h4 id={`criterion-${criterion.number}`} className="text-lg font-semibold">
        {criterionTitle(criterion)}
      </h4>
      <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
        {isColored(criterion.outcome) ? (
          <OutcomeBadge outcome={criterion.outcome}>Outcome: {OUTCOME_WORDS[criterion.outcome]}.</OutcomeBadge>
        ) : (
          <span>Outcome: {OUTCOME_WORDS[criterion.outcome]}.</span>
        )}
        <a href={criterion.understanding_url}>Understanding {criterion.number}</a>
      </p>
      <ul className="space-y-3">
        {criterion.findings.map((finding, index) => (
          <FindingItem key={`${finding.rule_id}-${String(index)}`} finding={finding} />
        ))}
      </ul>
      <MoreNote shown={criterion.findings.length} total={criterion.findings_total} />
    </section>
  );
}

export function CriterionLinks({ criteria, note }: { criteria: CriterionResult[]; note?: string }) {
  return (
    <ul className="list-disc space-y-1 ps-6">
      {criteria.map((criterion) => (
        <li key={criterion.number}>
          <a href={criterion.understanding_url}>{criterionTitle(criterion)}</a>
          {note !== undefined && <span>. {note}</span>}
        </li>
      ))}
    </ul>
  );
}
