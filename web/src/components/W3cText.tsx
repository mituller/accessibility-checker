// W3C wording as paragraphs and lists, words unchanged (research R5).
import { formatW3cText } from "@/lookup/format";

export function W3cText({ text }: { text: string }) {
  const blocks = formatW3cText(text);
  return (
    <>
      {blocks.map((block, index) =>
        block.type === "paragraph" ? (
          // Blocks have no identity beyond their position in the fixed W3C text, so the index is the key.
          <p key={index}>{block.text}</p>
        ) : (
          <ul key={index} className="list-disc space-y-1 ps-6">
            {block.items.map((item, i) => (
              <li key={i}>{item}</li>
            ))}
          </ul>
        ),
      )}
    </>
  );
}
