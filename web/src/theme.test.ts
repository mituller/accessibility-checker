// FR-007 and contracts/ui-states.md "Display rules": every text color meets 4.5:1 and every border, icon and
// focus color meets 3:1 against its background, in the light and the dark scheme. Reads src/index.css.
import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

// Read from disk: Vitest replaces CSS imports, even ?raw ones, with empty strings.
const css = readFileSync(path.join(import.meta.dirname, "index.css"), "utf8");

function tokens(block: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const match of block.matchAll(/--([a-z-]+):\s*(#[0-9a-f]{6});/gi)) {
    const [, name, value] = match;
    if (name && value) out[name] = value;
  }
  return out;
}

const light = tokens(css.slice(css.indexOf(":root {"), css.indexOf(".dark {")));
const dark = { ...light, ...tokens(css.slice(css.indexOf(".dark {"), css.indexOf("@layer base {"))) };

function luminance(hex: string): number {
  const channels = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  const [r = 0, g = 0, b = 0] = channels.map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (hi + 0.05) / (lo + 0.05);
}

const TEXT_PAIRS: [string, string][] = [
  ["foreground", "background"],
  ["muted-foreground", "background"],
  ["muted-foreground", "muted"],
  ["foreground", "muted"],
  ["link", "background"],
  ["primary-foreground", "primary"],
  ["accent-foreground", "accent"],
  ["error", "error-bg"],
  ["warning", "warning-bg"],
  ["success", "success-bg"],
  ["link", "error-bg"],
  ["link", "warning-bg"],
  ["link", "muted"],
];

const NON_TEXT_PAIRS: [string, string][] = [
  ["ring", "background"],
  ["input", "background"],
  ["brand", "background"],
  ["logo-ink", "background"],
  ["error-border", "error-bg"],
  ["warning-border", "warning-bg"],
  ["success-border", "success-bg"],
  ["error-border", "background"],
  ["warning-border", "background"],
  ["success-border", "background"],
  ["ring", "error-bg"],
  ["ring", "warning-bg"],
];

describe.each([
  ["light", light],
  ["dark", dark],
])("%s scheme", (_scheme, theme) => {
  const color = (name: string) => {
    const value = theme[name];
    if (!value) throw new Error(`missing token --${name}`);
    return value;
  };

  it.each(TEXT_PAIRS)("text %s on %s is at least 4.5:1", (fg, bg) => {
    expect(contrast(color(fg), color(bg))).toBeGreaterThanOrEqual(4.5);
  });

  it.each(NON_TEXT_PAIRS)("%s on %s is at least 3:1", (fg, bg) => {
    expect(contrast(color(fg), color(bg))).toBeGreaterThanOrEqual(3);
  });
});
