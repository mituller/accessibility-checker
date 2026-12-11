// The page's state machine (data-model.md `PageState`; contracts/ui-states.md).
//
// Nine states: idle, scanning, results, no_failures, input_error, refused, failed, busy and error. A scan shows
// "scanning" at once (scans take seconds). A newer scan cancels an older one, so the last scan always wins. Try
// again re-runs the same scan. Empty and over-2,000-character addresses are refused here, with the tool's own
// wording (messages.json) and no request, after trimming white space as the tool does.
import { useCallback, useEffect, useReducer, useRef } from "react";
import { scanPage as defaultScan, type ScanOptions, type ScanOutcomeKind } from "./client";
import messages from "./messages.json";
import type { ScanRequest, ScanResponse } from "./types";

export type PageStateName =
  | "idle"
  | "scanning"
  | "results"
  | "no_failures"
  | "input_error"
  | "refused"
  | "failed"
  | "busy"
  | "error";

/** What the results region shows. */
export type View =
  | { kind: "idle" }
  | { kind: "scanning" }
  | { kind: "results" | "no_failures" | "refused" | "failed"; response: ScanResponse }
  /** `message` is the tool's wording, when it sent one (the minute's limit or the day's); otherwise BUSY_MESSAGE. */
  | { kind: "busy"; message?: string }
  | { kind: "error" };

export interface ScanState {
  /** The last scan sent, as typed. */
  request: ScanRequest | null;
  view: View;
  /** Set when the last submit was refused before sending (empty, too long, or an invalid address setting). */
  inputError: string | null;
  /** Identifies the current scan; answers for older ones are ignored. */
  requestId: number;
  /** Counts changes worth announcing, so a repeated sentence is announced again. */
  announcement: number;
}

export type Action =
  | { type: "submit"; request: ScanRequest; requestId: number }
  | { type: "resolved"; requestId: number; outcome: ScanOutcomeKind }
  | { type: "input_error"; message: string }
  | { type: "reset" };

export const initialState: ScanState = {
  request: null,
  view: { kind: "idle" },
  inputError: null,
  requestId: 0,
  announcement: 0,
};

/** The trimmed address's problem, in the tool's words, or null when it can be sent (data-model.md ScanRequest.url). */
export function inputProblem(url: string): string | null {
  const trimmed = url.trim();
  if (trimmed === "") return messages.empty;
  // Count code points, as Python's len() does, not UTF-16 units or graphemes.
  // eslint-disable-next-line @typescript-eslint/no-misused-spread -- code points are intended here
  if ([...trimmed].length > messages.maxLength) return messages.tooLong;
  return null;
}

/** The view for a tool answer (data-model.md ScanResult.outcome). */
export function viewFor(outcome: ScanOutcomeKind): View | { kind: "input_error"; message: string } {
  switch (outcome.kind) {
    case "busy":
      return outcome.message ? { kind: "busy", message: outcome.message } : { kind: "busy" };
    case "error":
      return { kind: "error" };
    case "input_error":
      return { kind: "input_error", message: outcome.message };
    case "response": {
      const { response } = outcome;
      switch (response.outcome) {
        case "completed":
          if (response.summary === null) return { kind: "error" };
          return { kind: response.summary.failures === 0 ? "no_failures" : "results", response };
        case "refused":
          return { kind: "refused", response };
        case "failed":
          return { kind: "failed", response };
        case "busy":
          return { kind: "busy", message: response.message };
      }
    }
  }
}

export function reducer(state: ScanState, action: Action): ScanState {
  switch (action.type) {
    case "submit":
      return {
        ...state,
        request: action.request,
        view: { kind: "scanning" },
        inputError: null,
        requestId: action.requestId,
        announcement: state.announcement + 1,
      };
    case "resolved": {
      if (action.requestId !== state.requestId) return state;
      const view = viewFor(action.outcome);
      const announcement = state.announcement + 1;
      if (view.kind === "input_error") {
        return { ...state, view: { kind: "idle" }, inputError: view.message, announcement };
      }
      return { ...state, view, announcement };
    }
    case "input_error":
      return { ...state, view: { kind: "idle" }, inputError: action.message, announcement: state.announcement + 1 };
    case "reset":
      return { ...initialState, requestId: state.requestId, announcement: state.announcement };
  }
}

/** The state's name, as in data-model.md `PageState`. */
export function pageState(state: ScanState): PageStateName {
  if (state.inputError !== null) return "input_error";
  return state.view.kind;
}

export type ScanFn = (request: ScanRequest, options: ScanOptions) => Promise<ScanOutcomeKind>;

export interface UseScan {
  state: ScanState;
  name: PageStateName;
  /** Start a scan. Returns false, and sends nothing, when the address is empty or too long. */
  scan: (request: ScanRequest) => boolean;
  /** Show an input error without scanning (an invalid version or level in the address). */
  refuse: (message: string) => void;
  /** Re-run the last scan (Try again). */
  retry: () => void;
  /** Back to the empty page, cancelling any scan. */
  reset: () => void;
}

export function useScan(scanFn: ScanFn = defaultScan): UseScan {
  const [state, dispatch] = useReducer(reducer, initialState);
  const controller = useRef<AbortController | null>(null);
  const counter = useRef(0);
  const last = useRef<ScanRequest | null>(null);

  const cancel = useCallback(() => {
    controller.current?.abort();
    controller.current = null;
  }, []);

  useEffect(() => cancel, [cancel]);

  const run = useCallback(
    (request: ScanRequest) => {
      cancel();
      const requestId = ++counter.current;
      const current = new AbortController();
      controller.current = current;
      last.current = request;
      dispatch({ type: "submit", request, requestId });
      scanFn(request, { signal: current.signal }).then(
        (outcome) => {
          if (current.signal.aborted) return;
          dispatch({ type: "resolved", requestId, outcome });
        },
        (error: unknown) => {
          if (current.signal.aborted) return;
          dispatch({ type: "resolved", requestId, outcome: { kind: "error", reason: String(error) } });
        },
      );
    },
    [cancel, scanFn],
  );

  const scan = useCallback(
    (request: ScanRequest) => {
      const problem = inputProblem(request.url);
      if (problem !== null) {
        cancel();
        dispatch({ type: "input_error", message: problem });
        return false;
      }
      run(request);
      return true;
    },
    [cancel, run],
  );

  const refuse = useCallback(
    (message: string) => {
      cancel();
      dispatch({ type: "input_error", message });
    },
    [cancel],
  );

  const retry = useCallback(() => {
    if (last.current !== null) run(last.current);
  }, [run]);

  const reset = useCallback(() => {
    cancel();
    last.current = null;
    dispatch({ type: "reset" });
  }, [cancel]);

  return { state, name: pageState(state), scan, refuse, retry, reset };
}
