// W3C text → paragraphs and lists, changing formatting only, never words (research R5; constitution II).
// The tool returns W3C wording with list items as lines starting "- ", and blocks separated by blank lines.

export type Block = { type: "paragraph"; text: string } | { type: "list"; items: string[] };

const LIST_ITEM = /^- /;

/** Split W3C text into blocks. Empty text gives no blocks (data-model.md `Criterion.text`, e.g. 4.1.1). */
export function formatW3cText(text: string): Block[] {
  const blocks: Block[] = [];
  for (const chunk of text.split(/\n\s*\n/)) {
    let paragraph: string[] = [];
    let items: string[] = [];
    const flushParagraph = () => {
      if (paragraph.length > 0) blocks.push({ type: "paragraph", text: paragraph.join(" ") });
      paragraph = [];
    };
    const flushList = () => {
      if (items.length > 0) blocks.push({ type: "list", items });
      items = [];
    };
    for (const raw of chunk.split("\n")) {
      const line = raw.trim();
      if (line === "") continue;
      if (LIST_ITEM.test(line)) {
        flushParagraph();
        items.push(line.replace(LIST_ITEM, ""));
      } else {
        flushList();
        paragraph.push(line);
      }
    }
    flushParagraph();
    flushList();
  }
  return blocks;
}

/** The blocks' words with whitespace normalized, for comparing with the tool's text. */
export function blocksText(blocks: Block[]): string {
  return normalizeWhitespace(blocks.map((b) => (b.type === "paragraph" ? b.text : b.items.join(" "))).join(" "));
}

export function normalizeWhitespace(text: string): string {
  return text.replace(/\s+/g, " ").trim();
}

/** The tool's text with list markers removed and whitespace normalized (what W-09 and E-02 compare against). */
export function toolWords(text: string): string {
  return normalizeWhitespace(
    text
      .split("\n")
      .map((line) => line.trim().replace(LIST_ITEM, ""))
      .join(" "),
  );
}
