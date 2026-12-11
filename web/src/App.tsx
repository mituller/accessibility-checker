// The scanner page (contracts/ui-states.md). One scan form, one results region and one polite live region.
// Results never move focus; the skip link and the results heading lead to them.
import { LoaderCircle } from "lucide-react";
import { useRef, useState } from "react";
import { Footer } from "@/components/Footer";
import { LiveRegion } from "@/components/LiveRegion";
import { RESULTS_HEADING_ID, ResultsView } from "@/components/ResultsView";
import { ScanForm } from "@/components/ScanForm";
import { StatusMessage } from "@/components/StatusMessage";
import { Button } from "@/components/ui/button";
import { pushAddress, useAddress } from "@/scan/address";
import { announcement, busyMessage, ERROR_MESSAGE } from "@/scan/announce";
import { useScan, type ScanFn, type ScanState } from "@/scan/state";
import { DEFAULT_TARGET, type ScanTarget } from "@/scan/types";

export const AXE_VERSION = "4.14.1";
export const EVALUATION_URL = "https://www.w3.org/WAI/test-evaluate/";
const INTRO =
  "Enter the address of a public web page. The scanner loads it in a browser, runs automated WCAG checks and " +
  "lists what fails, by success criterion, with the failing elements.";

function ResultsHeading({ visible }: { visible: boolean }) {
  return (
    <h2 id={RESULTS_HEADING_ID} className={visible ? "text-2xl font-semibold" : "sr-only"}>
      Results
    </h2>
  );
}

interface ResultsProps {
  state: ScanState;
  onRetry: () => void;
}

function Results({ state, onRetry }: ResultsProps) {
  const tryAgain = (
    <Button type="button" variant="outline" className="mt-3 h-11 px-5 text-base text-foreground" onClick={onRetry}>
      Try again
    </Button>
  );
  const { view } = state;
  switch (view.kind) {
    case "idle":
      return (
        <>
          <ResultsHeading visible={false} />
          <p>{INTRO}</p>
        </>
      );
    case "scanning":
      return (
        <>
          <ResultsHeading visible={false} />
          <p className="flex items-center gap-2">
            <LoaderCircle aria-hidden="true" focusable="false" className="size-5 shrink-0 motion-safe:animate-spin" />
            <span className="break-words">
              Scanning {state.request?.url.trim()}… This can take up to 25 seconds.
            </span>
          </p>
        </>
      );
    case "results":
    case "no_failures":
      return <ResultsView response={view.response} />;
    case "refused":
      return (
        <>
          <ResultsHeading visible />
          <StatusMessage kind="warning" className="mt-4">
            {view.response.message}
          </StatusMessage>
        </>
      );
    case "failed":
      return (
        <>
          <ResultsHeading visible />
          <StatusMessage kind="error" className="mt-4" action={tryAgain}>
            {view.response.message}
          </StatusMessage>
        </>
      );
    case "busy":
      return (
        <>
          <ResultsHeading visible />
          <StatusMessage kind="warning" className="mt-4" action={tryAgain}>
            {busyMessage(view)}
          </StatusMessage>
        </>
      );
    case "error":
      return (
        <>
          <ResultsHeading visible />
          <StatusMessage kind="error" className="mt-4" action={tryAgain}>
            {ERROR_MESSAGE}
          </StatusMessage>
        </>
      );
  }
}

function AboutResults() {
  return (
    <section aria-labelledby="about-results-heading" className="space-y-2 rounded-md border border-border p-4">
      <h2 id="about-results-heading" className="text-lg font-semibold">
        About these results
      </h2>
      <p>
        The checks are made by axe-core {AXE_VERSION} in a headless browser. Automated checks find only some
        problems: a page with no automated failures can still fail WCAG, and some criteria can only be checked by a
        person. <a href={EVALUATION_URL}>Read the W3C&apos;s guidance on evaluating accessibility</a>.
      </p>
    </section>
  );
}

export interface AppProps {
  scanFn?: ScanFn;
}

export function App({ scanFn }: AppProps) {
  const scanner = useScan(scanFn);
  const { state, name } = scanner;
  const [url, setUrl] = useState("");
  const [target, setTarget] = useState<ScanTarget>(DEFAULT_TARGET);
  const results = useRef<HTMLElement>(null);

  // Scans started here push an address; the address hook's own scans (load, back, forward) don't.
  const scan = () => {
    const request = { url, target };
    if (scanner.scan(request)) pushAddress(request);
  };
  const retry = () => {
    // The Try again button goes away while the scan runs, so keep focus in the results region.
    results.current?.focus();
    scanner.retry();
  };
  useAddress(state, {
    open: (request) => {
      setUrl(request.url);
      setTarget(request.target);
      scanner.scan(request);
    },
    invalid: (address, message) => {
      setUrl(address);
      scanner.refuse(message);
    },
    clear: () => {
      setUrl("");
      setTarget(DEFAULT_TARGET);
      scanner.reset();
    },
  });

  return (
    <div className="mx-auto flex min-h-screen max-w-4xl flex-col px-4 py-6 sm:px-6">
      <a
        href="#results"
        className="sr-only rounded-md bg-background px-3 py-2 focus:not-sr-only focus:absolute focus:start-4 focus:top-4 focus:z-10"
      >
        Skip to results
      </a>
      <header className="mb-6 border-b border-border pb-4">
        <p className="text-lg font-semibold">a11y-audit</p>
      </header>
      <main className="flex-1 space-y-8">
        <h1 className="text-3xl font-bold">Scan a web page for WCAG failures</h1>
        <ScanForm
          url={url}
          target={target}
          onUrlChange={setUrl}
          onTargetChange={setTarget}
          onScan={scan}
          error={state.inputError}
        />
        <AboutResults />
        <section
          id="results"
          ref={results}
          aria-labelledby={RESULTS_HEADING_ID}
          aria-busy={name === "scanning"}
          tabIndex={-1}
          className="scroll-mt-4 rounded-md"
        >
          <Results state={state} onRetry={retry} />
        </section>
        <LiveRegion message={announcement(state, name)} announcementId={state.announcement} />
      </main>
      <Footer origin={window.location.origin} />
    </div>
  );
}
