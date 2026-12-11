// T035: the page's one request to /mcp and how each answer maps to an outcome (contracts/page-http.md).
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { scanPage, TIMEOUT_MS } from "./client";
import { fixture } from "./fixtures";
import { DEFAULT_TARGET } from "./types";

type FetchArgs = [input: string, init: RequestInit];

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function toolResult(structuredContent: unknown) {
  return { jsonrpc: "2.0", id: 1, result: { content: [], structuredContent, isError: false } };
}

function fakeFetch(...responses: (Response | Error)[]) {
  const queue = [...responses];
  return vi.fn((..._args: FetchArgs): Promise<Response> => {
    const next = queue.shift();
    if (next === undefined) throw new Error("unexpected extra request");
    return next instanceof Error ? Promise.reject(next) : Promise.resolve(next);
  });
}

const REQUEST = { url: " example.com ", target: { wcag_version: "2.1" as const, level: "A" as const } };

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("request shape", () => {
  it("sends one JSON-RPC tools/call scan_page to /mcp, with no initialize", async () => {
    const fetch = fakeFetch(jsonResponse(toolResult(fixture("results"))));
    const outcome = await scanPage(REQUEST, { fetch });
    expect(outcome).toEqual({ kind: "response", response: fixture("results") });
    expect(fetch).toHaveBeenCalledTimes(1);
    const [url, init] = fetch.mock.calls[0] ?? [];
    expect(url).toBe("/mcp");
    expect(init?.method).toBe("POST");
    const headers = new Headers(init?.headers);
    expect(headers.get("Content-Type")).toBe("application/json");
    expect(headers.get("Accept")).toBe("application/json, text/event-stream");
    expect(JSON.parse(init?.body as string)).toMatchObject({
      jsonrpc: "2.0",
      method: "tools/call",
      params: { name: "scan_page", arguments: { url: " example.com ", wcag_version: "2.1", level: "A" } },
    });
    expect(init?.credentials).toBe("omit");
  });
});

describe("busy", () => {
  it("treats a 429 as busy, without retrying", async () => {
    const fetch = fakeFetch(new Response("", { status: 429 }));
    expect(await scanPage({ url: "a.example", target: DEFAULT_TARGET }, { fetch })).toEqual({ kind: "busy" });
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it("treats the busy outcome as busy, keeping the tool's message", async () => {
    const busy = fixture("busy");
    const fetch = fakeFetch(jsonResponse(toolResult(busy)));
    expect(await scanPage({ url: "a.example", target: DEFAULT_TARGET }, { fetch })).toEqual({
      kind: "busy",
      message: busy.message,
    });
  });
});

describe("errors", () => {
  it.each([500, 502, 503, 504])("treats HTTP %i as an error", async (status) => {
    const fetch = fakeFetch(new Response("", { status }));
    expect(await scanPage({ url: "a.example", target: DEFAULT_TARGET }, { fetch })).toEqual({
      kind: "error",
      reason: `http_${String(status)}`,
    });
  });

  it("treats a network failure as an error", async () => {
    const fetch = fakeFetch(new TypeError("Failed to fetch"));
    expect(await scanPage({ url: "a.example", target: DEFAULT_TARGET }, { fetch })).toEqual({
      kind: "error",
      reason: "TypeError",
    });
  });

  it("gives up after 30 seconds", async () => {
    const fetch = vi.fn(
      (_input: string, init: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          init.signal?.addEventListener("abort", () => {
            reject(new DOMException("aborted", "AbortError"));
          });
        }),
    );
    const pending = scanPage({ url: "a.example", target: DEFAULT_TARGET }, { fetch });
    await vi.advanceTimersByTimeAsync(TIMEOUT_MS);
    expect(TIMEOUT_MS).toBe(30_000);
    expect(await pending).toEqual({ kind: "error", reason: "timeout" });
  });

  it("treats a JSON-RPC error or missing content as an error", async () => {
    const rpc = fakeFetch(jsonResponse({ jsonrpc: "2.0", id: 1, error: { code: -32600, message: "bad" } }));
    expect((await scanPage({ url: "a", target: DEFAULT_TARGET }, { fetch: rpc })).kind).toBe("error");
    const empty = fakeFetch(jsonResponse({ jsonrpc: "2.0", id: 1, result: { content: [], isError: false } }));
    expect((await scanPage({ url: "a", target: DEFAULT_TARGET }, { fetch: empty })).kind).toBe("error");
  });

  it("returns the tool's input error text", async () => {
    const body = {
      jsonrpc: "2.0",
      id: 1,
      result: { content: [{ type: "text", text: "The address is too long." }], isError: true },
    };
    expect(await scanPage({ url: "a", target: DEFAULT_TARGET }, { fetch: fakeFetch(jsonResponse(body)) })).toEqual({
      kind: "input_error",
      message: "The address is too long.",
    });
  });
});

describe("cancelling", () => {
  it("rejects with AbortError when a newer scan replaces it", async () => {
    const controller = new AbortController();
    const fetch = vi.fn(
      (_input: string, init: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          init.signal?.addEventListener("abort", () => {
            reject(new DOMException("aborted", "AbortError"));
          });
        }),
    );
    const pending = scanPage({ url: "a", target: DEFAULT_TARGET }, { fetch, signal: controller.signal });
    controller.abort();
    await expect(pending).rejects.toMatchObject({ name: "AbortError" });
  });
});
