// W-02, W-06, W-07, W-08: the page state machine (data-model.md PageState; research R6).
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { LookupOptions, LookupOutcome } from "./client";
import { fixtures, type FixtureName } from "./fixtures";
import messages from "./messages.json";
import {
  initialState,
  inputProblem,
  pageState,
  reducer,
  useLookup,
  WORKING_DELAY_MS,
  type LookupFn,
  type PageStateName,
} from "./state";

function resolvedWith(outcome: LookupOutcome) {
  const submitted = reducer(initialState, { type: "submit", query: "q", requestId: 1 });
  return reducer(submitted, { type: "resolved", requestId: 1, outcome });
}

describe("W-02 outcome mapping", () => {
  it.each<[FixtureName, PageStateName]>([
    ["found-1.4.3", "found"],
    ["found-2.4.7", "found"],
    ["obsolete-4.1.1", "obsolete"],
    ["multiple-contrast", "multiple"],
    ["not-found-9.9.9", "not_found"],
  ])("%s → %s", (name, expected) => {
    expect(pageState(resolvedWith({ kind: "response", response: fixtures[name] }))).toBe(expected);
  });

  it("maps busy, error and a tool input error", () => {
    expect(pageState(resolvedWith({ kind: "busy" }))).toBe("busy");
    expect(pageState(resolvedWith({ kind: "error", reason: "http_500" }))).toBe("error");
    expect(pageState(resolvedWith({ kind: "input_error", message: "x" }))).toBe("input_error");
  });

  it("starts idle", () => {
    expect(pageState(initialState)).toBe("idle");
  });
});

interface Deferred {
  query: string;
  signal: AbortSignal | undefined;
  resolve: (outcome: LookupOutcome) => void;
}

function deferredLookup() {
  const calls: Deferred[] = [];
  const fn = vi.fn<LookupFn>(
    (query: string, options: LookupOptions) =>
      new Promise<LookupOutcome>((resolve) => {
        calls.push({ query, signal: options.signal, resolve });
      }),
  );
  return { fn, calls };
}

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("W-06 last search wins", () => {
  it("cancels the first lookup and shows only the second's result", async () => {
    const { fn, calls } = deferredLookup();
    const { result } = renderHook(() => useLookup(fn));
    act(() => {
      result.current.search("contrast");
    });
    act(() => {
      result.current.search("1.4.3");
    });
    expect(calls[0]?.signal?.aborted).toBe(true);
    await act(async () => {
      calls[1]?.resolve({ kind: "response", response: fixtures["found-1.4.3"] });
      calls[0]?.resolve({ kind: "response", response: fixtures["multiple-contrast"] });
      await Promise.resolve();
    });
    expect(result.current.name).toBe("found");
    expect(result.current.state.query).toBe("1.4.3");
  });

  it("Try again re-runs the same query", async () => {
    const { fn, calls } = deferredLookup();
    const { result } = renderHook(() => useLookup(fn));
    act(() => {
      result.current.search("1.4.3");
    });
    await act(async () => {
      calls[0]?.resolve({ kind: "busy" });
      await Promise.resolve();
    });
    expect(result.current.name).toBe("busy");
    act(() => {
      result.current.retry();
    });
    expect(fn).toHaveBeenCalledTimes(2);
    expect(calls[1]?.query).toBe("1.4.3");
  });
});

describe("W-07 input limits", () => {
  it.each([
    ["empty", "", messages.empty],
    ["spaces only", "   ", messages.empty],
    ["201 characters", "x".repeat(201), messages.tooLong],
  ])("%s → input_error with the tool's wording and no request", (_name, query, expected) => {
    const { fn } = deferredLookup();
    const { result } = renderHook(() => useLookup(fn));
    let sent = true;
    act(() => {
      sent = result.current.search(query);
    });
    expect(sent).toBe(false);
    expect(fn).not.toHaveBeenCalled();
    expect(result.current.name).toBe("input_error");
    expect(result.current.state.inputError).toBe(expected);
  });

  it("sends 200 characters with spaces around them, because the tool trims first", () => {
    const query = `  ${"x".repeat(200)}  `;
    expect(inputProblem(query)).toBeNull();
    const { fn } = deferredLookup();
    const { result } = renderHook(() => useLookup(fn));
    act(() => {
      result.current.search(query);
    });
    expect(fn).toHaveBeenCalledWith(query, expect.anything());
  });

  it("counts characters, not UTF-16 units", () => {
    expect(inputProblem("😀".repeat(200))).toBeNull();
    expect(inputProblem("😀".repeat(201))).toBe(messages.tooLong);
  });
});

describe("W-08 working delay", () => {
  it("shows working only after 1 second", async () => {
    const { fn, calls } = deferredLookup();
    const { result } = renderHook(() => useLookup(fn));
    act(() => {
      result.current.search("1.4.3");
    });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(WORKING_DELAY_MS - 1);
    });
    expect(result.current.name).toBe("idle");
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1);
    });
    expect(result.current.name).toBe("working");
    await act(async () => {
      calls[0]?.resolve({ kind: "response", response: fixtures["found-1.4.3"] });
      await Promise.resolve();
    });
    expect(result.current.name).toBe("found");
  });

  it("never shows working for a quick answer", async () => {
    const { fn, calls } = deferredLookup();
    const { result } = renderHook(() => useLookup(fn));
    act(() => {
      result.current.search("1.4.3");
    });
    await act(async () => {
      calls[0]?.resolve({ kind: "response", response: fixtures["found-1.4.3"] });
      await vi.advanceTimersByTimeAsync(WORKING_DELAY_MS * 2);
    });
    expect(result.current.name).toBe("found");
  });
});
