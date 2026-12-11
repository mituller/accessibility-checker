// W-09: formatting W3C text changes no words (research R5; CR-003).
import { describe, expect, it } from "vitest";
import { fixtures } from "./fixtures";
import { blocksText, formatW3cText, toolWords } from "./format";

describe("W-09 text formatting", () => {
  const criteria = Object.entries(fixtures).flatMap(([name, f]) => (f.criterion ? [[name, f.criterion] as const] : []));

  it.each(criteria)("%s: the words equal the tool's text", (_name, criterion) => {
    expect(blocksText(formatW3cText(criterion.text))).toBe(toolWords(criterion.text));
    for (const note of criterion.notes) {
      expect(blocksText(formatW3cText(note))).toBe(toolWords(note));
    }
  });

  it("makes 1.4.3's three exceptions a list after its paragraph", () => {
    const blocks = formatW3cText(fixtures["found-1.4.3"].criterion?.text ?? "");
    expect(blocks.map((b) => b.type)).toEqual(["paragraph", "list"]);
    const list = blocks[1];
    expect(list?.type === "list" ? list.items.map((i) => i.split(":")[0]) : []).toEqual([
      "Large Text",
      "Incidental",
      "Logotypes",
    ]);
  });

  it("gives no blocks for empty text (4.1.1)", () => {
    expect(formatW3cText("")).toEqual([]);
  });

  it("keeps a hyphen that isn't a list marker", () => {
    expect(formatW3cText("Non-text content - with a dash")).toEqual([
      { type: "paragraph", text: "Non-text content - with a dash" },
    ]);
  });
});
