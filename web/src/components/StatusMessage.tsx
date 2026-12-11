// A status message with all three cues: a color, a word label and an icon (FR-007; data-model.md
// `StatusMessage`). The icon is decorative because the word label carries the meaning. Colors come from the
// theme tokens, which meet 4.5:1 for text and 3:1 for the border and icon (src/theme.test.ts).
import { CircleAlert, CircleCheck, TriangleAlert, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { cn } from "@/lib/utils";

export type StatusKind = "error" | "warning" | "success";

const KINDS: Record<StatusKind, { label: string; icon: LucideIcon; className: string }> = {
  error: { label: "Error:", icon: CircleAlert, className: "border-error-border bg-error-bg text-error" },
  warning: { label: "Warning:", icon: TriangleAlert, className: "border-warning-border bg-warning-bg text-warning" },
  success: { label: "Success:", icon: CircleCheck, className: "border-success-border bg-success-bg text-success" },
};

export function statusLabel(kind: StatusKind): string {
  return KINDS[kind].label;
}

interface StatusMessageProps {
  kind: StatusKind;
  children: ReactNode;
  id?: string;
  action?: ReactNode;
  className?: string;
}

export function StatusMessage({ kind, children, id, action, className }: StatusMessageProps) {
  const { label, icon: Icon, className: colors } = KINDS[kind];
  return (
    <Alert
      id={id}
      data-slot="status-message"
      data-kind={kind}
      className={cn("border-2 text-base [&>svg]:size-5", colors, className)}
    >
      <Icon aria-hidden="true" focusable="false" />
      <AlertDescription className="text-current">
        <p>
          <strong className="font-semibold">{label}</strong> {children}
        </p>
        {action}
      </AlertDescription>
    </Alert>
  );
}
