// One failed best-practice check (data-model.md BestPracticeResult; FR-018). Not a WCAG requirement, so it is
// listed in its own section and never counted as a failure.
import type { BestPracticeResult } from "@/scan/types";
import { FindingItem, MoreNote } from "./FindingItem";

export function BestPracticeGroup({ check }: { check: BestPracticeResult }) {
  return (
    <section aria-labelledby={`best-practice-${check.rule_id}`} className="space-y-3">
      <h4 id={`best-practice-${check.rule_id}`} className="text-lg font-semibold">
        {check.help} <span className="font-normal text-muted-foreground">(rule {check.rule_id})</span>
      </h4>
      <p>
        {check.description}. <a href={check.help_url}>More about {check.rule_id}</a>
      </p>
      <ul className="space-y-3">
        {check.findings.map((finding, index) => (
          <FindingItem key={`${finding.rule_id}-${String(index)}`} finding={finding} />
        ))}
      </ul>
      <MoreNote shown={check.findings.length} total={check.findings_total} />
    </section>
  );
}
