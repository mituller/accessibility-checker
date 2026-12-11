// One success criterion (FR-003, FR-005; contracts/ui-states.md "found" and "obsolete").
// The page's own labels ("Level", "W3C text", ...) stay visibly separate from the W3C wording, which sits in its
// own bordered block and is never rewritten (CR-003, CR-004).
import type { Criterion, Source } from "@/lookup/types";
import { StatusMessage } from "./StatusMessage";
import { W3cText } from "./W3cText";

export const RESULTS_HEADING_ID = "results-heading";

/** "2.0, 2.1 and 2.2" */
export function listInWords(items: string[]): string {
  if (items.length <= 1) return items.join("");
  return `${items.slice(0, -1).join(", ")} and ${items[items.length - 1] ?? ""}`;
}

export function criterionTitle(criterion: Pick<Criterion, "number" | "name">): string {
  return `${criterion.number} ${criterion.name}`;
}

const OBSOLETE_STATUS = "obsolete. Removed in WCAG 2.2";

interface CriterionViewProps {
  criterion: Criterion;
  source: Source;
}

export function CriterionView({ criterion, source }: CriterionViewProps) {
  const obsolete = criterion.status === "obsolete";
  const title = criterionTitle(criterion);
  const hasText = criterion.text.trim() !== "";
  return (
    <div className="space-y-6">
      <h2 id={RESULTS_HEADING_ID} className="text-2xl font-semibold">
        {title}
      </h2>

      {obsolete && (
        <StatusMessage kind="warning">
          {criterion.number} is obsolete. It was removed in WCAG 2.2 and has no conformance level.
        </StatusMessage>
      )}

      <dl className="grid grid-cols-1 gap-x-6 gap-y-2 sm:grid-cols-[max-content_1fr]">
        <dt className="font-semibold">Level</dt>
        <dd>{criterion.level ?? "none (obsolete)"}</dd>
        <dt className="font-semibold">Status</dt>
        <dd>{obsolete ? OBSOLETE_STATUS : "current"}</dd>
        <dt className="font-semibold">In WCAG versions</dt>
        <dd>{listInWords(criterion.versions)}</dd>
        <dt className="font-semibold">Source</dt>
        <dd>W3C WCAG {source.wcag_version}</dd>
      </dl>

      {hasText && (
        <section aria-labelledby="w3c-text-heading" className="space-y-2">
          <h3 id="w3c-text-heading" className="text-lg font-semibold">
            W3C text
          </h3>
          <div className="space-y-3 border-s-4 border-border ps-4">
            <W3cText text={criterion.text} />
          </div>
        </section>
      )}

      {criterion.notes.length > 0 && (
        <section aria-labelledby="w3c-notes-heading" className="space-y-2">
          <h3 id="w3c-notes-heading" className="text-lg font-semibold">
            Notes (W3C)
          </h3>
          <ol className="list-decimal space-y-3 border-s-4 border-border ps-10">
            {criterion.notes.map((note) => (
              <li key={note} className="space-y-2">
                <W3cText text={note} />
              </li>
            ))}
          </ol>
        </section>
      )}

      {criterion.defined_terms.length > 0 && (
        <section aria-labelledby="w3c-terms-heading" className="space-y-2">
          <h3 id="w3c-terms-heading" className="text-lg font-semibold">
            Defined terms (W3C)
          </h3>
          <ul className="flex flex-wrap gap-x-4 gap-y-2">
            {criterion.defined_terms.map((term) => (
              <li key={term.url}>
                <a href={term.url} className="inline-block py-0.5">
                  {term.term}
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}

      <p>
        <a href={criterion.understanding_url}>Understanding {title} (W3C)</a>
      </p>

      <p className="text-sm text-muted-foreground">
        Source: {source.standard} {source.wcag_version}, from the{" "}
        <a href={source.source_url}>W3C WCAG {source.wcag_version} data</a>, retrieved {source.retrieved}. Copyright
        W3C, used under the <a href={source.license_url}>W3C Document License</a>.
      </p>
    </div>
  );
}
