// A finished scan (contracts/ui-states.md `results` and `no_failures`): the heading, target and time, the summary,
// then the sections in a fixed order. Sections with nothing in them are left out.
import { NO_FAILURES_SENTENCE } from "@/scan/announce";
import type { CriterionOutcome, ScanResponse } from "@/scan/types";
import { BestPracticeGroup } from "./BestPracticeGroup";
import { CriterionGroup, CriterionLinks } from "./CriterionGroup";
import { type ColoredOutcome, OutcomeIcon, OUTCOME_STYLES } from "./OutcomeBadge";
import { StatusMessage } from "./StatusMessage";

export const RESULTS_HEADING_ID = "results-heading";

export const SECTION_HEADINGS = {
  failed: "Failures",
  needs_review: "Needs human review",
  no_automated_failures: "No automated failures found",
  not_tested: "Not tested automatically",
  obsolete: "Obsolete",
  best_practices: "Best practices (not WCAG requirements)",
} as const;

export function targetWords(response: ScanResponse): string {
  const { wcag_version, level } = response.target;
  return `WCAG ${wcag_version}, ${level === "A" ? "level A only" : "levels A and AA"}`;
}

export function timeWords(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return `${date.toLocaleString("en-GB", { dateStyle: "long", timeStyle: "short", timeZone: "UTC" })} UTC`;
}

function Section({
  id,
  heading,
  outcome,
  children,
}: {
  id: string;
  heading: string;
  outcome?: ColoredOutcome;
  children: React.ReactNode;
}) {
  return (
    <section aria-labelledby={id} className="space-y-4">
      <h3 id={id} className="flex items-center gap-2 text-xl font-semibold">
        {outcome !== undefined && <OutcomeIcon outcome={outcome} />}
        {heading}
      </h3>
      {children}
    </section>
  );
}

export function ResultsView({ response }: { response: ScanResponse }) {
  const { summary, page } = response;
  const of = (outcome: CriterionOutcome) => response.criteria.filter((c) => c.outcome === outcome);
  const failed = of("failed");
  const review = of("needs_review");
  const clean = of("no_automated_failures");
  const untested = of("not_tested");
  const obsolete = of("obsolete");
  const noFailures = summary !== null && summary.failures === 0;
  const notes: string[] = [];
  if (page !== null && !page.loaded_fully) {
    notes.push("The page didn't finish loading, so it was scanned as far as it had loaded.");
  }
  if (page !== null && page.unscanned_frames > 0) {
    notes.push(
      page.unscanned_frames === 1
        ? "1 frame from another site wasn't scanned."
        : `${String(page.unscanned_frames)} frames from other sites weren't scanned.`,
    );
  }
  return (
    <div className="space-y-8">
      <div className="space-y-2">
        <h2 id={RESULTS_HEADING_ID} className="text-2xl font-semibold break-words">
          Results for {response.final_url ?? response.requested_url}
        </h2>
        <p className="text-muted-foreground">
          {targetWords(response)}. Scanned <time dateTime={response.scanned_at}>{timeWords(response.scanned_at)}</time>
          .
        </p>
        {noFailures && (
          <p
            data-outcome="no_automated_failures"
            className={`flex items-start gap-2 rounded-md border-2 p-3 text-lg font-semibold ${OUTCOME_STYLES.no_automated_failures.badge}`}
          >
            <OutcomeIcon outcome="no_automated_failures" />
            {NO_FAILURES_SENTENCE}
          </p>
        )}
        {summary !== null && <p className="text-lg">{summary.text}</p>}
        {notes.map((note) => (
          <StatusMessage key={note} kind="warning">
            {note}
          </StatusMessage>
        ))}
      </div>
      {failed.length > 0 && (
        <Section id="section-failed" heading={SECTION_HEADINGS.failed} outcome="failed">
          {failed.map((criterion) => (
            <CriterionGroup key={criterion.number} criterion={criterion} />
          ))}
        </Section>
      )}
      {review.length > 0 && (
        <Section id="section-review" heading={SECTION_HEADINGS.needs_review} outcome="needs_review">
          {review.map((criterion) => (
            <CriterionGroup key={criterion.number} criterion={criterion} />
          ))}
        </Section>
      )}
      {clean.length > 0 && (
        <Section
          id="section-clean"
          heading={SECTION_HEADINGS.no_automated_failures}
          outcome="no_automated_failures"
        >
          <p>The automated checks found nothing here. A person still needs to check these criteria.</p>
          <CriterionLinks criteria={clean} />
        </Section>
      )}
      {untested.length > 0 && (
        <Section id="section-untested" heading={SECTION_HEADINGS.not_tested}>
          <p>No automated check covers these criteria. A person needs to check them.</p>
          <CriterionLinks criteria={untested} />
        </Section>
      )}
      {obsolete.length > 0 && (
        <Section id="section-obsolete" heading={SECTION_HEADINGS.obsolete}>
          <CriterionLinks criteria={obsolete} note="Removed in WCAG 2.2; never counted as a failure" />
        </Section>
      )}
      {response.best_practices.length > 0 && (
        <Section id="section-best-practices" heading={SECTION_HEADINGS.best_practices}>
          <p>These checks aren't WCAG requirements and aren't counted as failures.</p>
          {response.best_practices.map((check) => (
            <BestPracticeGroup key={check.rule_id} check={check} />
          ))}
        </Section>
      )}
    </div>
  );
}
