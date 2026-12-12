// Footer links: the README, WCAG 2.2, and how to run the same scan from an AI tool (FR-015, US4).
export const README_URL = "https://github.com/mituller/accessibility-checker#readme";
export const WCAG22_URL = "https://www.w3.org/TR/WCAG22/";
export const EXAMPLE_PROMPT =
  "Use a11y-audit to scan https://example.com for WCAG 2.2 AA failures, then explain how to fix each one.";

export function mcpAddress(origin: string): string {
  return `${origin}/mcp`;
}

export function Footer({ origin }: { origin: string }) {
  const address = mcpAddress(origin);
  return (
    <footer className="border-t border-border">
      <div className="mx-auto max-w-4xl px-5 py-6 text-sm sm:px-8">
        <h2 className="sr-only">About this page</h2>
        <ul className="flex flex-wrap gap-x-6 gap-y-2">
          <li>
            <a href={README_URL} className="inline-block py-0.5">
              Project README
            </a>
          </li>
          <li>
            <a href={WCAG22_URL} className="inline-block py-0.5">
              WCAG 2.2 (W3C)
            </a>
          </li>
          <li>
            <a href="#use-from-ai-tool" className="inline-block py-0.5">
              Scan from an AI tool
            </a>
          </li>
        </ul>
        <section id="use-from-ai-tool" aria-labelledby="use-from-ai-tool-heading" className="mt-6 space-y-2" tabIndex={-1}>
          <h3 id="use-from-ai-tool-heading" className="font-semibold">
            Scan from an AI tool
          </h3>
          <p>
            The same scan is an MCP tool, <code>scan_page</code>, at <code>{address}</code>. With Claude Code:
          </p>
          <pre className="overflow-x-auto rounded-md bg-muted p-3 whitespace-pre-wrap">
            <code>{`claude mcp add --transport http a11y-audit ${address}`}</code>
          </pre>
          <p>Then ask, for example:</p>
          <blockquote className="border-s-4 border-border ps-3">
            <p>{EXAMPLE_PROMPT}</p>
          </blockquote>
          <p>This page and the MCP tool give the same findings, from the same service and the same limits.</p>
        </section>
      </div>
    </footer>
  );
}
