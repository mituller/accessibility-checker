// The live region's sentence for each state (contracts/ui-states.md "Live region says").
import { criterionTitle } from "@/components/CriterionView";
import type { LookupState, PageStateName } from "./state";

export const BUSY_MESSAGE = "The service is busy. Try again in a few seconds.";
export const ERROR_MESSAGE = "The lookup service isn't responding.";

export function announcement(state: LookupState, name: PageStateName): string {
  const text = state.query.trim();
  const { view } = state;
  switch (name) {
    case "idle":
      return "";
    case "working":
      return `Looking up ${text}…`;
    case "input_error":
      return `Error: ${state.inputError ?? ""}`;
    case "busy":
      return `Warning: ${BUSY_MESSAGE}`;
    case "error":
      return `Error: ${ERROR_MESSAGE}`;
    case "found":
    case "obsolete":
      if (view.kind !== "found" && view.kind !== "obsolete") return "";
      return name === "obsolete"
        ? `Found ${criterionTitle(view.criterion)}, obsolete`
        : `Found ${criterionTitle(view.criterion)}`;
    case "multiple":
      return view.kind === "multiple" ? `${view.response.matches.length} criteria match ${view.response.query.trim()}` : "";
    case "not_found":
      return view.kind === "not_found" ? `No criterion matches ${view.response.query.trim()}` : "";
  }
}
