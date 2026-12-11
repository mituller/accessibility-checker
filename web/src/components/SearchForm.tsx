// The search form (FR-001, FR-006; contracts/ui-states.md "Always present").
import { useId, type SubmitEvent } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { StatusMessage } from "./StatusMessage";

interface SearchFormProps {
  value: string;
  onChange: (value: string) => void;
  onSearch: (value: string) => void;
  /** The input error, in the tool's words, or null (data-model.md PageState `input_error`). */
  error: string | null;
}

export function SearchForm({ value, onChange, onSearch, error }: SearchFormProps) {
  const id = useId();
  const inputId = `${id}-query`;
  const hintId = `${id}-hint`;
  const errorId = `${id}-error`;
  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    onSearch(value);
  };
  return (
    <form role="search" action="/" method="get" onSubmit={submit} className="space-y-3" noValidate>
      <Label htmlFor={inputId} className="text-base">
        Criterion number or name
      </Label>
      <p id={hintId} className="text-sm text-muted-foreground">
        For example 1.4.3, or Contrast (Minimum)
      </p>
      <div className="flex flex-wrap gap-3">
        <Input
          id={inputId}
          name="q"
          type="search"
          value={value}
          onChange={(event) => {
            onChange(event.target.value);
          }}
          aria-describedby={error === null ? hintId : `${hintId} ${errorId}`}
          aria-invalid={error === null ? undefined : true}
          autoComplete="off"
          spellCheck={false}
          className="h-11 min-w-0 flex-[1_1_14rem] border-input text-base md:text-base"
        />
        <Button type="submit" className="h-11 px-6 text-base">
          Look up
        </Button>
      </div>
      {error !== null && (
        <StatusMessage kind="error" id={errorId}>
          {error}
        </StatusMessage>
      )}
    </form>
  );
}
