// W-01, W-03, W-04, W-05: the page's one request to /mcp, its single retry on 429, and its failures
// (contracts/page-http.md; FR-012; research R6).
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { lookup, RETRY_DELAY_MS, TIMEOUT_MS } from "./client";
import { fixtures } from "./fixtures";

type FetchArgs = [input: string, init: RequestInit];

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function toolResult(structuredContent: unknown, id = 1) {
  return { jsonrpc: "2.0", id, result: { content: [], structuredContent, isError: false } };
}

function fakeFetch(...responses: (Response | Error)[]) {
  const queue = [...responses];
  return vi.fn((..._args: FetchArgs): Promise<Response> => {
    const next = queue.shift();
    if (next === undefined) throw new Error("unexpected extra request");
    return next instanceof Error ? Promise.reject(next) : Promise.resolve(next);
  });
}

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("W-01 request shape", () => {
  it("sends one JSON-RPC tools/call to /mcp, with no initialize", async () => {
    const fetch = fakeFetch(jsonResponse(toolResult(fixtures["found-1.4.3"])));
    const outcome = await lookup(" sc 1.4.3 ", { fetch });
    expect(outcome).toEqual({ kind: "response", response: fixtures["found-1.4.3"] });
    expect(fetch).toHaveBeenCalledTimes(1);
    const [url, init] = fetch.mock.calls[0] ?? [];
    expect(url).toBe("/mcp");
    expect(init?.method).toBe("POST");
    const headers = new Headers(init?.headers);
    expect(headers.get("Content-Type")).toBe("application/json");
    expect(headers.get("Accept")).toBe("application/json, text/event-stream");
    const body = JSON.parse(init?.body as string) as Record<string, unknown>;
    expect(body).toMatchObject({
      jsonrpc: "2.0",
      method: "tools/call",
      params: { name: "get_criterion", arguments: { query: " sc 1.4.3 " } },
    });
    expect(typeof body.id).toBe("number");
    expect(init?.credentials).toBe("omit");
  });
});

describe("W-03 busy retry", () => {
  it("retries a 429 once after 2 seconds, then succeeds", async () => {
    const fetch = fakeFetch(new Response("", { status: 429 }), jsonResponse(toolResult(fixtures["found-1.4.3"])));
    const pending = lookup("1.4.3", { fetch });
    await vi.advanceTimersByTimeAsync(RETRY_DELAY_MS - 1);
    expect(fetch).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1);
    await expect(pending).resolves.toEqual({ kind: "response", response: fixtures["found-1.4.3"] });
    expect(fetch).toHaveBeenCalledTimes(2);
  });

  it("reports busy after a second 429, and never sends a third request", async () => {
    const fetch = fakeFetch(new Response("", { status: 429 }), new Response("", { status: 429 }));
    const pending = lookup("1.4.3", { fetch });
    await vi.advanceTimersByTimeAsync(RETRY_DELAY_MS * 5);
    await expect(pending).resolves.toEqual({ kind: "busy" });
    expect(fetch).toHaveBeenCalledTimes(2);
  });
});

describe("W-04 other failures are errors, not retried", () => {
  it.each([
    ["HTTP 500", () => new Response("oops", { status: 500 })],
    ["HTTP 403", () => new Response("Forbidden Origin", { status: 403 })],
    ["HTTP 421", () => new Response("Misdirected Request", { status: 421 })],
    ["network failure", () => new TypeError("Failed to fetch")],
    ["JSON-RPC error", () => jsonResponse({ jsonrpc: "2.0", id: 1, error: { code: -32603, message: "x" } })],
    ["not JSON", () => new Response("<html>", { status: 200 })],
    ["no structured content", () => jsonResponse({ jsonrpc: "2.0", id: 1, result: { content: [] } })],
  ])("%s → error", async (_name, make) => {
    const fetch = fakeFetch(make());
    const outcome = await lookup("1.4.3", { fetch });
    expect(outcome.kind).toBe("error");
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it("passes on a tool input error with its text", async () => {
    const body = {
      jsonrpc: "2.0",
      id: 1,
      result: { content: [{ type: "text", text: "Enter a success criterion number" }], isError: true },
    };
    const outcome = await lookup("", { fetch: fakeFetch(jsonResponse(body)) });
    expect(outcome).toEqual({ kind: "input_error", message: "Enter a success criterion number" });
  });
});

describe("W-05 timeout", () => {
  it("gives up after 15 seconds with an error", async () => {
    const fetch = vi.fn(
      (_input: string, init: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          init.signal?.addEventListener("abort", () => {
            reject(new DOMException("aborted", "AbortError"));
          });
        }),
    );
    const pending = lookup("1.4.3", { fetch });
    await vi.advanceTimersByTimeAsync(TIMEOUT_MS);
    await expect(pending).resolves.toEqual({ kind: "error", reason: "timeout" });
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it("rejects with AbortError when the caller cancels, so a newer search can win", async () => {
    const controller = new AbortController();
    const fetch = vi.fn(
      (_input: string, init: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          init.signal?.addEventListener("abort", () => {
            reject(new DOMException("aborted", "AbortError"));
          });
        }),
    );
    const pending = lookup("1.4.3", { fetch, signal: controller.signal });
    controller.abort();
    await expect(pending).rejects.toMatchObject({ name: "AbortError" });
  });

  it("cancels the retry wait too", async () => {
    const controller = new AbortController();
    const fetch = fakeFetch(new Response("", { status: 429 }));
    const pending = lookup("1.4.3", { fetch, signal: controller.signal });
    await vi.advanceTimersByTimeAsync(100);
    controller.abort();
    await expect(pending).rejects.toMatchObject({ name: "AbortError" });
    expect(fetch).toHaveBeenCalledTimes(1);
  });
});
