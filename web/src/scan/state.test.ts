// T035: the page states (data-model.md PageState) and the input checks (data-model.md ScanRequest.url).
import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ScanOutcomeKind } from "./client";
import { fixture } from "./fixtures";
import messages from "./messages.json";
import { initialState, inputProblem, pageState, reducer, useScan, viewFor, type ScanFn } from "./state";
import { DEFAULT_TARGET } from "./types";

const respond = (name: string): ScanOutcomeKind => ({ kind: "response", response: fixture(name) });

describe("input checks", () => {
  it("refuses empty and blank addresses with the tool's wording", () => {
    expect(inputProblem("")).toBe(messages.empty);
    expect(inputProblem("   \t")).toBe(messages.empty);
  });

  it("counts code points after trimming, up to 2,000", () => {
    expect(inputProblem(` ${"a".repeat(2000)} `)).toBeNull();
    expect(inputProblem("a".repeat(2001))).toBe(messages.tooLong);
    expect(inputProblem("😀".repeat(2000))).toBeNull();
  });
});

describe("views", () => {
  it.each([
    ["results", "results"],
    ["results-many", "results"],
    ["no-failures", "no_failures"],
    ["not-loaded", "results"],
    ["refused-invalid-address", "refused"],
    ["refused-address-not-allowed", "refused"],
    ["failed-unreachable", "failed"],
    ["failed-error-status", "failed"],
    ["failed-timed-out", "failed"],
    ["failed-engine-error", "failed"],
    ["busy", "busy"],
  ])("%s → %s", (name, kind) => {
    expect(viewFor(respond(name)).kind).toBe(kind);
  });

  it("maps busy and error outcomes", () => {
    expect(viewFor({ kind: "busy" })).toEqual({ kind: "busy" });
    expect(viewFor({ kind: "busy", message: "Daily limit." })).toEqual({ kind: "busy", message: "Daily limit." });
    expect(viewFor({ kind: "error", reason: "http_500" })).toEqual({ kind: "error" });
  });
});

describe("reducer", () => {
  const request = { url: "example.com", target: DEFAULT_TARGET };

  it("shows scanning at once and ignores stale answers", () => {
    let state = reducer(initialState, { type: "submit", request, requestId: 1 });
    expect(pageState(state)).toBe("scanning");
    state = reducer(state, { type: "submit", request, requestId: 2 });
    state = reducer(state, { type: "resolved", requestId: 1, outcome: respond("results") });
    expect(pageState(state)).toBe("scanning");
    state = reducer(state, { type: "resolved", requestId: 2, outcome: respond("no-failures") });
    expect(pageState(state)).toBe("no_failures");
  });

  it("turns a tool input error into the input_error state", () => {
    let state = reducer(initialState, { type: "submit", request, requestId: 1 });
    state = reducer(state, { type: "resolved", requestId: 1, outcome: { kind: "input_error", message: "Too long" } });
    expect(pageState(state)).toBe("input_error");
    expect(state.inputError).toBe("Too long");
  });

  it("counts every announcement", () => {
    let state = reducer(initialState, { type: "input_error", message: messages.empty });
    const first = state.announcement;
    state = reducer(state, { type: "input_error", message: messages.empty });
    expect(state.announcement).toBe(first + 1);
  });
});

describe("useScan", () => {
  it("sends nothing for an empty address", () => {
    const scanFn = vi.fn();
    const { result } = renderHook(() => useScan(scanFn));
    act(() => {
      expect(result.current.scan({ url: "  ", target: DEFAULT_TARGET })).toBe(false);
    });
    expect(scanFn).not.toHaveBeenCalled();
    expect(result.current.name).toBe("input_error");
  });

  it("lets the last scan win", async () => {
    const resolvers: ((outcome: ScanOutcomeKind) => void)[] = [];
    const scanFn = vi.fn(
      () =>
        new Promise<ScanOutcomeKind>((resolve) => {
          resolvers.push(resolve);
        }),
    );
    const { result } = renderHook(() => useScan(scanFn));
    act(() => {
      result.current.scan({ url: "first.example", target: DEFAULT_TARGET });
      result.current.scan({ url: "second.example", target: DEFAULT_TARGET });
    });
    await act(async () => {
      resolvers[1]?.(respond("no-failures"));
      resolvers[0]?.(respond("results"));
      await Promise.resolve();
    });
    expect(result.current.name).toBe("no_failures");
    expect(result.current.state.request?.url).toBe("second.example");
  });

  it("retries the same scan", async () => {
    const scanFn = vi.fn<ScanFn>(() => Promise.resolve<ScanOutcomeKind>({ kind: "error", reason: "x" }));
    const { result } = renderHook(() => useScan(scanFn));
    await act(async () => {
      result.current.scan({ url: "a.example", target: { wcag_version: "2.0", level: "A" } });
      await Promise.resolve();
    });
    expect(result.current.name).toBe("error");
    await act(async () => {
      result.current.retry();
      await Promise.resolve();
    });
    expect(scanFn).toHaveBeenCalledTimes(2);
    expect(scanFn.mock.calls[1]?.[0]).toEqual({ url: "a.example", target: { wcag_version: "2.0", level: "A" } });
  });
});
