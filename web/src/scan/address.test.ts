// T039: the page address, history and titles (FR-019; data-model.md PageAddress).
import { describe, expect, it } from "vitest";
import { addressFor, hostOf, INVALID_LEVEL, INVALID_VERSION, parseAddress, SITE, titleFor } from "./address";
import { initialState } from "./state";

describe("parseAddress", () => {
  it("is empty without a url", () => {
    expect(parseAddress("")).toEqual({ kind: "empty" });
    expect(parseAddress("?url=")).toEqual({ kind: "empty" });
    expect(parseAddress("?version=2.1")).toEqual({ kind: "empty" });
  });

  it("uses the defaults for a missing version or level", () => {
    expect(parseAddress("?url=example.com")).toEqual({
      kind: "scan",
      request: { url: "example.com", target: { wcag_version: "2.2", level: "AA" } },
    });
  });

  it("reads the version and level", () => {
    expect(parseAddress("?url=https%3A%2F%2Fa.example%2Fx%3Fy%3D1&version=2.0&level=A")).toEqual({
      kind: "scan",
      request: { url: "https://a.example/x?y=1", target: { wcag_version: "2.0", level: "A" } },
    });
  });

  it("refuses invalid values", () => {
    expect(parseAddress("?url=a.example&version=3.0")).toEqual({
      kind: "invalid",
      url: "a.example",
      message: INVALID_VERSION,
    });
    expect(parseAddress("?url=a.example&level=AAA")).toEqual({ kind: "invalid", url: "a.example", message: INVALID_LEVEL });
  });
});

describe("addressFor", () => {
  it("round-trips", () => {
    const request = { url: "https://a.example/path?q=1&r=2#top", target: { wcag_version: "2.1", level: "A" } } as const;
    const address = addressFor(request);
    expect(address.startsWith("/?url=")).toBe(true);
    expect(parseAddress(address.slice(1))).toEqual({ kind: "scan", request });
  });
});

describe("titles", () => {
  it("names the host", () => {
    expect(titleFor(initialState)).toBe(SITE);
    const state = { ...initialState, request: { url: "https://www.example.com/a/b", target: initialState.request?.target ?? { wcag_version: "2.2", level: "AA" } } } as const;
    expect(titleFor(state)).toBe("Scan of www.example.com – WCAG scanner");
    expect(hostOf("example.org/x")).toBe("example.org");
    expect(hostOf("not a url")).toBe("not a url");
  });
});
