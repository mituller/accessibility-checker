// The page's only network call: one JSON-RPC `tools/call scan_page` to /mcp on the same origin
// (contracts/page-http.md). No `initialize` and no session: the server is stateless. A 429 from API Gateway is
// "busy" with the standard wording; a busy outcome from the tool keeps its own message (the minute's limit or the
// day's, FR-014a). A network failure, a server error or no answer within 30 seconds is "error". Nothing is retried: a scan
// counts against the shared limit, so only the person's "Try again" sends another.
import type { ScanRequest, ScanResponse } from "./types";

export const MCP_ENDPOINT = "/mcp";
export const TIMEOUT_MS = 30_000;

export type ScanOutcomeKind =
  | { kind: "response"; response: ScanResponse }
  | { kind: "input_error"; message: string }
  | { kind: "busy"; message?: string }
  | { kind: "error"; reason: string };

export type FetchLike = (input: string, init: RequestInit) => Promise<Response>;

export interface ScanOptions {
  fetch?: FetchLike;
  signal?: AbortSignal;
}

const TIMED_OUT = "timeout";
let nextRequestId = 1;

function abortError(): DOMException {
  return new DOMException("The scan was replaced by a newer one.", "AbortError");
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

async function read(response: Response): Promise<ScanOutcomeKind> {
  if (response.status === 429) return { kind: "busy" };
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
    const response = structured as unknown as ScanResponse;
    return response.outcome === "busy" ? { kind: "busy", message: response.message } : { kind: "response", response };
  }
  return { kind: "error", reason: "no_structured_content" };
}

/** Scan one page. Rejects with AbortError only when `signal` aborts (a newer scan replaced this one). */
export async function scanPage(request: ScanRequest, options: ScanOptions = {}): Promise<ScanOutcomeKind> {
  const fetchImpl = options.fetch ?? ((input, init) => fetch(input, init));
  const { signal } = options;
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
        params: {
          name: "scan_page",
          arguments: { url: request.url, wcag_version: request.target.wcag_version, level: request.target.level },
        },
      }),
      credentials: "omit",
      cache: "no-store",
      signal: controller.signal,
    });
    return await read(response);
  } catch (error) {
    if (signal?.aborted) throw abortError();
    if (controller.signal.reason === TIMED_OUT) return { kind: "error", reason: "timeout" };
    return { kind: "error", reason: error instanceof Error ? error.name : "network" };
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", onAbort);
  }
}
