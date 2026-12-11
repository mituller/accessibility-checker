// The page address and title (FR-019; data-model.md `PageAddress`; contracts/ui-states.md "Address and history").
//
// `/` is the empty page and `/?url=<address>&version=<2.0|2.1|2.2>&level=<A|AA>` a scan; a missing version or
// level means the default. Each scan pushes a history entry; loading an address, or going back or forward to one,
// runs its scan without pushing another. An invalid version or level is an input error and nothing is scanned.
import { useEffect, useRef } from "react";
import type { ScanState } from "./state";
import { DEFAULT_TARGET, type ScanLevel, type ScanRequest, type WcagVersion } from "./types";

export const SITE = "WCAG scanner";
const VERSIONS: readonly WcagVersion[] = ["2.0", "2.1", "2.2"];
const LEVELS: readonly ScanLevel[] = ["A", "AA"];
export const INVALID_VERSION = "The WCAG version in the address isn't one this scanner checks. Choose 2.2, 2.1 or 2.0.";
export const INVALID_LEVEL = 'The level in the address isn\'t one this scanner checks. Choose "A and AA" or "A only".';

export type Parsed =
  | { kind: "empty" }
  | { kind: "scan"; request: ScanRequest }
  | { kind: "invalid"; url: string; message: string };

/** The scan a location's search string names, if any. */
export function parseAddress(search: string): Parsed {
  const params = new URLSearchParams(search);
  const url = params.get("url");
  if (url === null || url === "") return { kind: "empty" };
  const version = params.get("version") ?? DEFAULT_TARGET.wcag_version;
  const level = params.get("level") ?? DEFAULT_TARGET.level;
  if (!(VERSIONS as readonly string[]).includes(version)) return { kind: "invalid", url, message: INVALID_VERSION };
  if (!(LEVELS as readonly string[]).includes(level)) return { kind: "invalid", url, message: INVALID_LEVEL };
  return {
    kind: "scan",
    request: { url, target: { wcag_version: version as WcagVersion, level: level as ScanLevel } },
  };
}

/** The address for a scan: `/?url=…&version=…&level=…`, URL-encoded. */
export function addressFor(request: ScanRequest): string {
  const params = new URLSearchParams({
    url: request.url,
    version: request.target.wcag_version,
    level: request.target.level,
  });
  return `/?${params.toString()}`;
}

/** The host name of a typed address, for the title; the typed text when it can't be parsed. */
export function hostOf(url: string): string {
  const text = url.trim();
  try {
    return new URL(/^[a-z][a-z0-9+.-]*:/i.test(text) ? text : `https://${text}`).hostname || text;
  } catch {
    return text;
  }
}

/** The page title for a state. */
export function titleFor(state: ScanState): string {
  if (state.request === null) return SITE;
  return `Scan of ${hostOf(state.request.url)} – ${SITE}`;
}

/** Record a scan in the history, unless the address already names it. */
// The search part of the address the page last showed: set on load, on back or forward, and by a scan's
// pushState. A popstate that leaves it unchanged moved only the fragment (the skip link's #results), so it
// starts no scan.
let shownSearch = "";

export function pushAddress(request: ScanRequest): void {
  const next = addressFor(request);
  if (`${window.location.pathname}${window.location.search}` !== next) window.history.pushState(null, "", next);
  shownSearch = window.location.search;
}

interface AddressHandlers {
  /** Show the scan in the form and run it. */
  open: (request: ScanRequest) => void;
  /** Show the address in the form with an input error, and scan nothing. */
  invalid: (url: string, message: string) => void;
  /** Back to the empty page. */
  clear: () => void;
}

/** Run the address's scan on load and on back or forward, and keep the title in step with the state. */
export function useAddress(state: ScanState, handlers: AddressHandlers): void {
  const latest = useRef(handlers);
  useEffect(() => {
    latest.current = handlers;
  });

  useEffect(() => {
    const follow = () => {
      shownSearch = window.location.search;
      const parsed = parseAddress(window.location.search);
      if (parsed.kind === "empty") latest.current.clear();
      else if (parsed.kind === "invalid") latest.current.invalid(parsed.url, parsed.message);
      else latest.current.open(parsed.request);
    };
    shownSearch = window.location.search;
    if (parseAddress(window.location.search).kind !== "empty") follow();
    const onPop = () => {
      if (window.location.search !== shownSearch) follow();
    };
    window.addEventListener("popstate", onPop);
    return () => {
      window.removeEventListener("popstate", onPop);
    };
  }, []);

  useEffect(() => {
    document.title = titleFor(state);
  }, [state]);
}
