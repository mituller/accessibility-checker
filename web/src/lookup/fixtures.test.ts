// W-13: every fixture validates against the snapshot of the tool's output schema (FR-014).
import Ajv from "ajv";
import { describe, expect, it } from "vitest";
import schema from "./get_criterion.schema.json";
import { fixtures } from "./fixtures";

describe("W-13 fixtures match the tool's output schema", () => {
  const validate = new Ajv({ allErrors: true, strict: true }).compile(schema);

  it.each(Object.entries(fixtures))("%s is valid", (_name, fixture) => {
    const valid = validate(fixture);
    expect(validate.errors ?? []).toEqual([]);
    expect(valid).toBe(true);
  });

  it("covers every outcome and both statuses", () => {
    const all = Object.values(fixtures);
    expect(new Set(all.map((f) => f.outcome))).toEqual(new Set(["found", "multiple_matches", "not_found"]));
    expect(new Set(all.flatMap((f) => (f.criterion ? [f.criterion.status] : [])))).toEqual(
      new Set(["current", "obsolete"]),
    );
  });
});
