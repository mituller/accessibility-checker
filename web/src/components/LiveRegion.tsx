// The page's one polite live region (FR-008; contracts/ui-states.md). It announces each outcome in a short
// sentence without moving focus. The text is cleared and set again on each change, so a repeated sentence is
// announced again.
import { useEffect, useState } from "react";

export const ANNOUNCE_DELAY_MS = 100;

interface LiveRegionProps {
  message: string;
  /** Changes on every announcement, so the same sentence is announced again. */
  announcementId: number;
}

export function LiveRegion({ message, announcementId }: LiveRegionProps) {
  const [shown, setShown] = useState<{ id: number; text: string } | null>(null);
  useEffect(() => {
    if (message === "") return undefined;
    const timer = setTimeout(() => {
      setShown({ id: announcementId, text: message });
    }, ANNOUNCE_DELAY_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [message, announcementId]);
  // Until the delay passes, the region is empty, so the new text is a change screen readers announce.
  const text = shown !== null && shown.id === announcementId && shown.text === message ? shown.text : "";
  return (
    <div role="status" aria-live="polite" aria-atomic="true" className="sr-only" data-testid="live-region">
      {text}
    </div>
  );
}
