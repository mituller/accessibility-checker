// The page's only network call: one JSON-RPC `tools/call get_criterion` to /mcp on the same origin
// (contracts/page-http.md; research R2, R6). No `initialize` and no session: the server is stateless.
// A 429 from the shared limit is retried once after 2 s; a second 429 is "busy" (FR-012). Everything else that
// isn't a tool answer is an "error", not retried.
import type { LookupResponse } from "./types";

export const MCP_ENDPOINT = "/mcp";
export const RETRY_DELAY_MS = 2000;
export const TIMEOUT_MS = 15_000;

export type LookupOutcome =
  | { kind: "response"; response: LookupResponse }
  | { kind: "input_error"; message: string }
  | { kind: "busy" }
  | { kind: "error"; reason: string };

export type FetchLike = (input: string, init: RequestInit) => Promise<Response>;

export interface LookupOptions {
  fetch?: FetchLike;
  signal?: AbortSignal;
}

const TIMED_OUT = "timeout";
let nextRequestId = 1;

function abortError(): DOMException {
  return new DOMException("The lookup was replaced by a newer one.", "AbortError");
}

function wait(ms: number, signal: AbortSignal | undefined): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(abortError());
      return;
    }
    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    function onAbort() {
      clearTimeout(timer);
      reject(abortError());
    }
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

type Attempt = { kind: "http"; response: Response } | { kind: "failed"; reason: string };

async function attempt(query: string, fetchImpl: FetchLike, signal: AbortSignal | undefined): Promise<Attempt> {
  const controller = new AbortController();
  const timer = setTimeout(() => {
    controller.abort(TIMED_OUT);
  }, TIMEOUT_MS);
  const onAbort = () => {
    controller.abort();
  };
  signal?.addEventListener("abort", onAbort, { once: true });
  try {
    const response = await fetchImpl(MCP_ENDPOINT, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json, text/event-stream" },
      body: JSON.stringify({
        jsonrpc: "2.0",
        id: nextRequestId++,
        method: "tools/call",
        params: { name: "get_criterion", arguments: { query } },
      }),
      credentials: "omit",
      cache: "no-store",
      signal: controller.signal,
    });
    return { kind: "http", response };
  } catch (error) {
    if (signal?.aborted) throw abortError();
    if (controller.signal.reason === TIMED_OUT) return { kind: "failed", reason: "timeout" };
    return { kind: "failed", reason: error instanceof Error ? error.name : "network" };
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", onAbort);
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

async function read(response: Response): Promise<LookupOutcome> {
  if (!response.ok) return { kind: "error", reason: `http_${response.status}` };
  let body: unknown;
  try {
    body = await response.json();
  } catch {
    return { kind: "error", reason: "invalid_json" };
  }
  if (!isRecord(body) || "error" in body || !isRecord(body.result)) return { kind: "error", reason: "rpc_error" };
  const result = body.result;
  if (result.isError === true) {
    const content = Array.isArray(result.content) ? (result.content as unknown[]) : [];
    const message = content
      .map((block) => (isRecord(block) && typeof block.text === "string" ? block.text : ""))
      .join("");
    return { kind: "input_error", message };
  }
  const structured = result.structuredContent;
  if (isRecord(structured) && typeof structured.outcome === "string") {
    return { kind: "response", response: structured as unknown as LookupResponse };
  }
  return { kind: "error", reason: "no_structured_content" };
}

/** Look up `query` (sent as typed; the tool trims it). Rejects with AbortError only when `signal` aborts. */
export async function lookup(query: string, options: LookupOptions = {}): Promise<LookupOutcome> {
  const fetchImpl = options.fetch ?? ((input, init) => fetch(input, init));
  const { signal } = options;
  for (let tries = 0; ; tries++) {
    const result = await attempt(query, fetchImpl, signal);
    if (result.kind === "failed") return { kind: "error", reason: result.reason };
    if (result.response.status !== 429) return read(result.response);
    if (tries >= 1) return { kind: "busy" };
    await wait(RETRY_DELAY_MS, signal);
  }
}
