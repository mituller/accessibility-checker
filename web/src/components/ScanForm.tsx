// The scan form (FR-001, FR-008; contracts/ui-states.md "Always present"): the address, the WCAG version and the
// level. Native selects: they work with every keyboard, screen reader and zoom level without extra code.
import { useId, type SubmitEvent } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { ScanLevel, ScanTarget, WcagVersion } from "@/scan/types";
import { StatusMessage } from "./StatusMessage";

export const VERSION_OPTIONS: readonly { value: WcagVersion; label: string }[] = [
  { value: "2.2", label: "2.2" },
  { value: "2.1", label: "2.1" },
  { value: "2.0", label: "2.0" },
];
export const LEVEL_OPTIONS: readonly { value: ScanLevel; label: string }[] = [
  { value: "AA", label: "A and AA" },
  { value: "A", label: "A only" },
];

// No outline-none or faint box-shadow ring: the page's global :focus-visible outline applies, as on the input and
// button, and stays visible in forced-colors mode (WCAG 2.4.7, 2.4.13).
const SELECT_CLASS = "h-11 rounded-md border border-input bg-background px-3 text-base text-foreground";

interface ScanFormProps {
  url: string;
  target: ScanTarget;
  onUrlChange: (value: string) => void;
  onTargetChange: (target: ScanTarget) => void;
  onScan: () => void;
  /** The input error, in the tool's words, or null (data-model.md PageState `input_error`). */
  error: string | null;
}

export function ScanForm({ url, target, onUrlChange, onTargetChange, onScan, error }: ScanFormProps) {
  const id = useId();
  const inputId = `${id}-url`;
  const hintId = `${id}-hint`;
  const errorId = `${id}-error`;
  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    onScan();
  };
  return (
    <form role="search" action="/" method="get" onSubmit={submit} className="space-y-4" noValidate>
      <div className="space-y-2">
        <Label htmlFor={inputId} className="text-base">
          Web page address
        </Label>
        <p id={hintId} className="text-sm text-muted-foreground">
          For example https://example.com
        </p>
        <Input
          id={inputId}
          name="url"
          type="url"
          inputMode="url"
          autoComplete="url"
          spellCheck={false}
          value={url}
          onChange={(event) => {
            onUrlChange(event.target.value);
          }}
          aria-describedby={error === null ? hintId : `${hintId} ${errorId}`}
          aria-invalid={error === null ? undefined : true}
          className="h-11 border-input text-base md:text-base"
        />
        {error !== null && (
          <StatusMessage kind="error" id={errorId}>
            {error}
          </StatusMessage>
        )}
      </div>
      <div className="flex flex-wrap items-end gap-4">
        <div className="flex flex-col gap-2">
          <Label htmlFor={`${id}-version`} className="text-base">
            WCAG version
          </Label>
          <select
            id={`${id}-version`}
            name="version"
            value={target.wcag_version}
            onChange={(event) => {
              onTargetChange({ ...target, wcag_version: event.target.value as WcagVersion });
            }}
            className={SELECT_CLASS}
          >
            {VERSION_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>
        <div className="flex flex-col gap-2">
          <Label htmlFor={`${id}-level`} className="text-base">
            Level
          </Label>
          <select
            id={`${id}-level`}
            name="level"
            value={target.level}
            onChange={(event) => {
              onTargetChange({ ...target, level: event.target.value as ScanLevel });
            }}
            className={SELECT_CLASS}
          >
            {LEVEL_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>
        <Button type="submit" className="h-11 px-6 text-base">
          Scan
        </Button>
      </div>
    </form>
  );
}
