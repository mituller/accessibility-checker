// The lookup page (contracts/ui-states.md). One search form, one results region and one polite live region.
// Results never move focus (FR-008); the skip link and the result's heading lead to them.
import { LoaderCircle } from "lucide-react";
import { useRef, useState } from "react";
import { CriterionView, RESULTS_HEADING_ID } from "@/components/CriterionView";
import { Footer } from "@/components/Footer";
import { LiveRegion } from "@/components/LiveRegion";
import { MatchList } from "@/components/MatchList";
import { SearchForm } from "@/components/SearchForm";
import { StatusMessage } from "@/components/StatusMessage";
import { Button } from "@/components/ui/button";
import { pushAddress, useAddress } from "@/lookup/address";
import { announcement, BUSY_MESSAGE, ERROR_MESSAGE } from "@/lookup/announce";
import { useLookup, type LookupFn, type LookupState } from "@/lookup/state";

const INTRO =
  "Type a success criterion number or name to read its exact W3C wording, level and WCAG versions. " +
  "Answers come from the a11y-audit MCP server, using the W3C's WCAG 2.2 data.";

function ResultsHeading({ visible }: { visible: boolean }) {
  return (
    <h2 id={RESULTS_HEADING_ID} className={visible ? "text-2xl font-semibold" : "sr-only"}>
      Results
    </h2>
  );
}

interface ResultsProps {
  state: LookupState;
  onRetry: () => void;
  onChoose: (number: string) => void;
}

function Results({ state, onRetry, onChoose }: ResultsProps) {
  const tryAgain = (
    <Button type="button" variant="outline" className="mt-3 h-11 px-5 text-base text-foreground" onClick={onRetry}>
      Try again
    </Button>
  );
  if (state.working) {
    return (
      <>
        <ResultsHeading visible={false} />
        <p className="flex items-center gap-2">
          <LoaderCircle aria-hidden="true" focusable="false" className="size-5 animate-spin" />
          Working…
        </p>
      </>
    );
  }
  const { view } = state;
  switch (view.kind) {
    case "idle":
      return (
        <>
          <ResultsHeading visible={false} />
          <p>{INTRO}</p>
        </>
      );
    case "found":
    case "obsolete":
      return <CriterionView criterion={view.criterion} source={view.response.source} />;
    case "multiple":
      return <MatchList response={view.response} onChoose={onChoose} />;
    case "not_found":
      return (
        <>
          <ResultsHeading visible />
          <StatusMessage kind="warning" className="mt-4">
            {view.response.message}
          </StatusMessage>
        </>
      );
    case "busy":
      return (
        <>
          <ResultsHeading visible />
          <StatusMessage kind="warning" className="mt-4" action={tryAgain}>
            {BUSY_MESSAGE}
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

export interface AppProps {
  lookupFn?: LookupFn;
}

export function App({ lookupFn }: AppProps) {
  const lookup = useLookup(lookupFn);
  const { state, name } = lookup;
  const [value, setValue] = useState("");
  const results = useRef<HTMLElement>(null);

  // Searches made here push an address; the address hook's own lookups (load, back, forward) don't.
  const search = (query: string) => {
    if (lookup.search(query)) pushAddress(query);
  };
  const retry = () => {
    // The Try again button goes away while the lookup runs, so keep focus in the results region.
    results.current?.focus();
    lookup.retry();
  };
  const choose = (number: string) => {
    setValue(number);
    search(number);
  };
  useAddress(state, {
    open: (query) => {
      setValue(query);
      lookup.search(query);
    },
    clear: () => {
      setValue("");
      lookup.reset();
    },
  });

  return (
    <div className="mx-auto flex min-h-screen max-w-3xl flex-col px-4 py-6 sm:px-6">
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
        <h1 className="text-3xl font-bold">Look up a WCAG success criterion</h1>
        <SearchForm value={value} onChange={setValue} onSearch={search} error={state.inputError} />
        <section
          id="results"
          ref={results}
          aria-labelledby={RESULTS_HEADING_ID}
          tabIndex={-1}
          className="scroll-mt-4 rounded-md"
        >
          <Results state={state} onRetry={retry} onChoose={choose} />
        </section>
        <LiveRegion message={announcement(state, name)} announcementId={state.announcement} />
      </main>
      <Footer origin={window.location.origin} />
    </div>
  );
}
