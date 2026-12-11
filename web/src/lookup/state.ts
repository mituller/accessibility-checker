// The page's state machine (data-model.md `PageState`; research R6).
//
// Nine states: idle, working, found, obsolete, multiple, not_found, input_error, busy and error. A search starts
// a lookup; "working" shows only after 1 s, so quick answers don't flash. A newer search cancels an older one, so
// the last search always wins. Try again re-runs the same query. Empty and over-200-character searches are refused
// here, with the tool's own wording (messages.json) and no request, after trimming white space as the tool does.
import { useCallback, useEffect, useReducer, useRef } from "react";
import { lookup as defaultLookup, type LookupOptions, type LookupOutcome } from "./client";
import messages from "./messages.json";
import type { Criterion, LookupResponse } from "./types";

export const WORKING_DELAY_MS = 1000;

export type PageStateName =
  | "idle"
  | "working"
  | "found"
  | "obsolete"
  | "multiple"
  | "not_found"
  | "input_error"
  | "busy"
  | "error";

/** What the results region shows. */
export type View =
  | { kind: "idle" }
  | { kind: "found" | "obsolete"; response: LookupResponse; criterion: Criterion }
  | { kind: "multiple" | "not_found"; response: LookupResponse }
  | { kind: "busy" }
  | { kind: "error" };

export interface LookupState {
  /** The last query sent, as typed. */
  query: string;
  view: View;
  /** True while a lookup has been running for at least 1 s. */
  working: boolean;
  /** Set when the last submit was refused before sending (empty or too long). */
  inputError: string | null;
  /** Identifies the current lookup; answers for older ones are ignored. */
  requestId: number;
  /** Counts changes worth announcing, so a repeated sentence is announced again. */
  announcement: number;
}

export type Action =
  | { type: "submit"; query: string; requestId: number }
  | { type: "working"; requestId: number }
  | { type: "resolved"; requestId: number; outcome: LookupOutcome }
  | { type: "input_error"; message: string }
  | { type: "reset" };

export const initialState: LookupState = {
  query: "",
  view: { kind: "idle" },
  working: false,
  inputError: null,
  requestId: 0,
  announcement: 0,
};

/** The trimmed query's problem, in the tool's words, or null when it can be sent (FR-006). */
export function inputProblem(query: string): string | null {
  const trimmed = query.trim();
  if (trimmed === "") return messages.empty;
  // Count code points, as Python's len() does, not UTF-16 units or graphemes.
  // eslint-disable-next-line @typescript-eslint/no-misused-spread -- code points are intended here
  if ([...trimmed].length > messages.maxLength) return messages.tooLong;
  return null;
}

/** The view for a tool answer (data-model.md `LookupResponse.outcome`, `Criterion.status`). */
export function viewFor(outcome: LookupOutcome): View | { kind: "input_error"; message: string } {
  switch (outcome.kind) {
    case "busy":
      return { kind: "busy" };
    case "error":
      return { kind: "error" };
    case "input_error":
      return { kind: "input_error", message: outcome.message };
    case "response": {
      const { response } = outcome;
      if (response.outcome === "found" && response.criterion) {
        const kind = response.criterion.status === "obsolete" ? "obsolete" : "found";
        return { kind, response, criterion: response.criterion };
      }
      if (response.outcome === "multiple_matches") return { kind: "multiple", response };
      if (response.outcome === "not_found") return { kind: "not_found", response };
      return { kind: "error" };
    }
  }
}

export function reducer(state: LookupState, action: Action): LookupState {
  switch (action.type) {
    case "submit":
      return { ...state, query: action.query, working: false, inputError: null, requestId: action.requestId };
    case "working":
      return action.requestId === state.requestId
        ? { ...state, working: true, announcement: state.announcement + 1 }
        : state;
    case "resolved": {
      if (action.requestId !== state.requestId) return state;
      const view = viewFor(action.outcome);
      const announcement = state.announcement + 1;
      if (view.kind === "input_error") return { ...state, working: false, inputError: view.message, announcement };
      return { ...state, view, working: false, announcement };
    }
    case "input_error":
      return { ...state, working: false, inputError: action.message, announcement: state.announcement + 1 };
    case "reset":
      return { ...initialState, requestId: state.requestId, announcement: state.announcement };
  }
}

/** The state's name, as in data-model.md `PageState`. */
export function pageState(state: LookupState): PageStateName {
  if (state.inputError !== null) return "input_error";
  if (state.working) return "working";
  return state.view.kind;
}

export type LookupFn = (query: string, options: LookupOptions) => Promise<LookupOutcome>;

export interface UseLookup {
  state: LookupState;
  name: PageStateName;
  /** Start a lookup. Returns false, and sends nothing, when the query is empty or too long. */
  search: (query: string) => boolean;
  /** Re-run the last query (Try again). */
  retry: () => void;
  /** Back to the empty page, cancelling any lookup. */
  reset: () => void;
}

export function useLookup(lookupFn: LookupFn = defaultLookup): UseLookup {
  const [state, dispatch] = useReducer(reducer, initialState);
  const controller = useRef<AbortController | null>(null);
  const workingTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const counter = useRef(0);
  const lastQuery = useRef("");

  const cancel = useCallback(() => {
    controller.current?.abort();
    controller.current = null;
    if (workingTimer.current !== null) clearTimeout(workingTimer.current);
    workingTimer.current = null;
  }, []);

  useEffect(() => cancel, [cancel]);

  const run = useCallback(
    (query: string) => {
      cancel();
      const requestId = ++counter.current;
      const current = new AbortController();
      controller.current = current;
      lastQuery.current = query;
      dispatch({ type: "submit", query, requestId });
      workingTimer.current = setTimeout(() => {
        dispatch({ type: "working", requestId });
      }, WORKING_DELAY_MS);
      lookupFn(query, { signal: current.signal }).then(
        (outcome) => {
          if (current.signal.aborted) return;
          if (workingTimer.current !== null) clearTimeout(workingTimer.current);
          dispatch({ type: "resolved", requestId, outcome });
        },
        (error: unknown) => {
          if (current.signal.aborted) return;
          if (workingTimer.current !== null) clearTimeout(workingTimer.current);
          dispatch({ type: "resolved", requestId, outcome: { kind: "error", reason: String(error) } });
        },
      );
    },
    [cancel, lookupFn],
  );

  const search = useCallback(
    (query: string) => {
      const problem = inputProblem(query);
      if (problem !== null) {
        cancel();
        dispatch({ type: "input_error", message: problem });
        return false;
      }
      run(query);
      return true;
    },
    [cancel, run],
  );

  const retry = useCallback(() => {
    if (lastQuery.current !== "") run(lastQuery.current);
  }, [run]);

  const reset = useCallback(() => {
    cancel();
    lastQuery.current = "";
    dispatch({ type: "reset" });
  }, [cancel]);

  return { state, name: pageState(state), search, retry, reset };
}
