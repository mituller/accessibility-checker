// Several matches (FR-004; contracts/ui-states.md "multiple"): the count in words, then each match as a link to
// its own address. No criterion text is shown until one is chosen.
import type { MouseEvent } from "react";
import type { LookupResponse, Match } from "@/lookup/types";
import { RESULTS_HEADING_ID } from "./CriterionView";

export function matchLabel(match: Match): string {
  const level = match.level === null ? "no level (obsolete)" : `Level ${match.level}`;
  return `${match.number} ${match.name}, ${level}`;
}

export function matchesHeading(count: number, query: string): string {
  return `${count} criteria match “${query.trim()}”`;
}

interface MatchListProps {
  response: LookupResponse;
  /** Called instead of a full page load when a match is chosen (US3). */
  onChoose?: (number: string) => void;
}

export function MatchList({ response, onChoose }: MatchListProps) {
  const choose = (event: MouseEvent<HTMLAnchorElement>, number: string) => {
    if (!onChoose || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return;
    event.preventDefault();
    onChoose(number);
  };
  return (
    <div className="space-y-4">
      <h2 id={RESULTS_HEADING_ID} className="text-2xl font-semibold">
        {matchesHeading(response.matches.length, response.query)}
      </h2>
      <p>Choose one to read it.</p>
      <ul className="space-y-2">
        {response.matches.map((match) => (
          <li key={match.number}>
            <a
              href={`/?q=${encodeURIComponent(match.number)}`}
              className="inline-block py-1"
              onClick={(event) => {
                choose(event, match.number);
              }}
            >
              {matchLabel(match)}
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}
