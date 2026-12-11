// The page address and title (FR-009; data-model.md `PageAddress`; research R7).
//
// `/` is the empty page and `/?q=<text>` a lookup of <text> as typed. Each search pushes a history entry; loading
// an address, or going back or forward to one, runs its lookup without pushing another.
import { useEffect, useRef } from "react";
import type { LookupState } from "./state";

const SITE = "WCAG lookup";

/** The query in a location's search string, or null when there is none. */
export function queryFrom(search: string): string | null {
  const query = new URLSearchParams(search).get("q");
  return query === null || query === "" ? null : query;
}

/** The address for a query: `/` when empty, otherwise `/?q=<text>` URL-encoded. */
export function addressFor(query: string): string {
  return query === "" ? "/" : `/?q=${encodeURIComponent(query)}`;
}

/** The page title for a state (R7). */
export function titleFor(state: LookupState): string {
  const { view } = state;
  if (view.kind === "found" || view.kind === "obsolete") {
    return `${view.criterion.number} ${view.criterion.name} – ${SITE}`;
  }
  if (view.kind === "idle" && state.query === "") return SITE;
  return `Search: ${state.query} – ${SITE}`;
}

/** Record a search in the history, unless the address already names it. */
export function pushAddress(query: string): void {
  const next = addressFor(query);
  if (`${window.location.pathname}${window.location.search}` !== next) window.history.pushState(null, "", next);
}

interface AddressHandlers {
  /** Show `query` in the field and look it up. */
  open: (query: string) => void;
  /** Back to the empty page. */
  clear: () => void;
}

/**
 * Look up the address's query on load and on back or forward, and keep the title in step with the state.
 */
export function useAddress(state: LookupState, handlers: AddressHandlers): void {
  const latest = useRef(handlers);
  useEffect(() => {
    latest.current = handlers;
  });

  useEffect(() => {
    const follow = () => {
      const query = queryFrom(window.location.search);
      if (query === null) latest.current.clear();
      else latest.current.open(query);
    };
    const initial = queryFrom(window.location.search);
    if (initial !== null) latest.current.open(initial);
    window.addEventListener("popstate", follow);
    return () => {
      window.removeEventListener("popstate", follow);
    };
  }, []);

  useEffect(() => {
    document.title = titleFor(state);
  }, [state]);
}
