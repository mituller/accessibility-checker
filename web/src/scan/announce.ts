// The live region's sentence for each state (contracts/ui-states.md "Announced").
import messages from "./messages.json";
import type { PageStateName, ScanState } from "./state";

export const BUSY_MESSAGE = messages.busy;
export const ERROR_MESSAGE = "The scan service isn't responding. Try again in a minute.";
export const NO_FAILURES_SENTENCE = "No automated failures found. This doesn't mean the page meets WCAG.";

/** The tool's own busy wording when it sent one (the day's limit, say), else the standard sentence. */
export function busyMessage(view: ScanState["view"]): string {
  return view.kind === "busy" && view.message ? view.message : BUSY_MESSAGE;
}

export function announcement(state: ScanState, name: PageStateName): string {
  const { view } = state;
  switch (name) {
    case "idle":
      return "";
    case "scanning":
      return `Scanning ${state.request?.url.trim() ?? ""}`;
    case "input_error":
      return `Error: ${state.inputError ?? ""}`;
    case "busy":
      return `Warning: ${busyMessage(view)}`;
    case "error":
      return `Error: ${ERROR_MESSAGE}`;
    case "refused":
      return view.kind === "refused" ? `Warning: ${view.response.message}` : "";
    case "failed":
      return view.kind === "failed" ? `Error: ${view.response.message}` : "";
    case "no_failures":
      return NO_FAILURES_SENTENCE;
    case "results":
      return view.kind === "results" ? `Scan finished: ${view.response.summary?.text ?? ""}` : "";
  }
}
