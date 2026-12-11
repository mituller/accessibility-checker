// Footer links (FR-011): the README, WCAG 2.2, and how to use the same lookup from an AI tool.
export const README_URL = "https://github.com/mituller/accessibility-checker#readme";
export const WCAG22_URL = "https://www.w3.org/TR/WCAG22/";

export function mcpAddress(origin: string): string {
  return `${origin}/mcp`;
}

export function Footer({ origin }: { origin: string }) {
  const address = mcpAddress(origin);
  return (
    <footer className="mt-12 border-t border-border pt-6 text-sm">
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
            Use it from an AI tool
          </a>
        </li>
      </ul>
      <section id="use-from-ai-tool" aria-labelledby="use-from-ai-tool-heading" className="mt-6 space-y-2" tabIndex={-1}>
        <h3 id="use-from-ai-tool-heading" className="font-semibold">
          Use it from an AI tool
        </h3>
        <p>
          The same lookup is an MCP tool, <code>get_criterion</code>, at <code>{address}</code>. With Claude Code:
        </p>
        <pre className="overflow-x-auto rounded-md bg-muted p-3 whitespace-pre-wrap">
          <code>{`claude mcp add --transport http a11y-audit ${address}`}</code>
        </pre>
        <p>This page and the MCP tool give the same answers, from the same service and the same limits.</p>
      </section>
    </footer>
  );
}
