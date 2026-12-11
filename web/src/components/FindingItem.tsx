// One failing element (data-model.md Finding; FR-004, FR-006). Every label is in words: the determination and
// impact are never shown by color or icon alone.
import type { Finding } from "@/scan/types";

export function FindingItem({ finding }: { finding: Finding }) {
  return (
    <li className="space-y-2 rounded-md border border-border p-3">
      <p className="font-medium">
        <a href={finding.help_url}>{finding.help}</a> <span className="text-muted-foreground">(rule {finding.rule_id})</span>
      </p>
      <dl className="grid gap-x-3 gap-y-1 sm:grid-cols-[max-content_1fr]">
        <dt className="font-semibold">Element</dt>
        <dd className="min-w-0 break-words">
          <code className="rounded bg-muted px-1">{finding.locator}</code>
        </dd>
        <dt className="font-semibold">Markup</dt>
        <dd className="min-w-0">
          <code className="block overflow-x-auto rounded bg-muted p-2 whitespace-pre-wrap break-words">
            {finding.html_excerpt}
          </code>
        </dd>
        {finding.what_was_wrong !== "" && (
          <>
            <dt className="font-semibold">What was wrong</dt>
            <dd className="min-w-0 whitespace-pre-line break-words">{finding.what_was_wrong}</dd>
          </>
        )}
        <dt className="font-semibold">Determination</dt>
        <dd>{finding.determination}</dd>
        <dt className="font-semibold">Impact</dt>
        <dd>{finding.impact ?? "not given"}</dd>
      </dl>
    </li>
  );
}

export function MoreNote({ shown, total }: { shown: number; total: number }) {
  if (total <= shown) return null;
  return <p className="text-muted-foreground">And {total - shown} more not listed.</p>;
}
