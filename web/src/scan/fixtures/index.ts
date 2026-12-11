// Results recorded from the real `scan_page` tool by scripts/record_scan_fixtures.py (T033). Tests and the
// mocked end-to-end runs use them, so the page is tested against what the server really sends.
import type { ScanResponse } from "../types";

const files = import.meta.glob<{ default: unknown }>("./*.json", { eager: true });

export const fixtures: Record<string, ScanResponse> = Object.fromEntries(
  Object.entries(files).map(([path, module]) => [path.slice(2, -5), module.default as ScanResponse]),
);

export function fixture(name: string): ScanResponse {
  const found = fixtures[name];
  if (found === undefined) throw new Error(`no recorded scan result named ${name}`);
  return found;
}
