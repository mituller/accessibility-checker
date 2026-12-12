// The outcome of a criterion, in color, words and an icon together (constitution Principle I; FR-006): failed in
// red, needs review in yellow, no automated failures in green. The icon is decorative; the words carry the meaning.
// Colors come from the theme's error, warning and success tokens, checked by src/theme.test.ts.
import { CircleCheck, CircleX, TriangleAlert, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import type { CriterionOutcome } from "@/scan/types";

export type ColoredOutcome = Extract<CriterionOutcome, "failed" | "needs_review" | "no_automated_failures">;

export const OUTCOME_STYLES: Record<ColoredOutcome, { icon: LucideIcon; badge: string; edge: string; ink: string }> = {
  failed: {
    icon: CircleX,
    badge: "border-error-border bg-error-bg text-error",
    edge: "border-s-error-border",
    ink: "text-error-border",
  },
  needs_review: {
    icon: TriangleAlert,
    badge: "border-warning-border bg-warning-bg text-warning",
    edge: "border-s-warning-border",
    ink: "text-warning-border",
  },
  no_automated_failures: {
    icon: CircleCheck,
    badge: "border-success-border bg-success-bg text-success",
    edge: "border-s-success-border",
    ink: "text-success-border",
  },
};

export function isColored(outcome: CriterionOutcome): outcome is ColoredOutcome {
  return outcome in OUTCOME_STYLES;
}

/** A small pill: the outcome's icon and words, in its colors. */
export function OutcomeBadge({ outcome, children }: { outcome: ColoredOutcome; children: React.ReactNode }) {
  const { icon: Icon, badge } = OUTCOME_STYLES[outcome];
  return (
    <span
      data-outcome={outcome}
      className={cn("inline-flex items-center gap-1.5 rounded-md border-2 px-2 py-0.5 font-semibold", badge)}
    >
      <Icon aria-hidden="true" focusable="false" className="size-4 shrink-0" />
      <span>{children}</span>
    </span>
  );
}

/** The outcome's icon alone, in its color, for beside a heading that already says the outcome in words. */
export function OutcomeIcon({ outcome }: { outcome: ColoredOutcome }) {
  const { icon: Icon, ink } = OUTCOME_STYLES[outcome];
  return <Icon aria-hidden="true" focusable="false" className={cn("size-5 shrink-0", ink)} />;
}
