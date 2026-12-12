// The header, matching tuller.dev's: its logo and name, linking back to tuller.dev, then this page's name, and the
// light/dark toggle. The logo is decorative: the link's name is its text.
import { Moon, Sun } from "lucide-react";
import { useTheme } from "@/theme";

export const SITE_URL = "https://tuller.dev/";
export const APP_NAME = "WCAG scanner";

function Logo() {
  return (
    <svg aria-hidden="true" width="40" height="40" viewBox="0 0 48 48" className="shrink-0 text-logo-ink">
      <path d="M45.5 24A21.5 21.5 0 1 1 24 2.5" fill="none" stroke="currentColor" strokeWidth="3" />
      <path d="M24 2.5A21.5 21.5 0 0 1 45.5 24" fill="none" stroke="var(--brand)" strokeWidth="3" />
      <path d="M12 13h24v6.5h-7.75V35h-7.5V19.5H12z" fill="currentColor" />
    </svg>
  );
}

export function ThemeToggle() {
  const { theme, toggle } = useTheme();
  const dark = theme === "dark";
  return (
    <button
      type="button"
      aria-label="Dark theme"
      aria-pressed={dark}
      onClick={toggle}
      className="inline-flex size-11 shrink-0 items-center justify-center rounded-md border border-border bg-transparent text-foreground hover:bg-accent hover:text-accent-foreground"
    >
      {dark ? <Sun aria-hidden="true" className="size-[18px]" /> : <Moon aria-hidden="true" className="size-[18px]" />}
    </button>
  );
}

export function SiteHeader() {
  return (
    <header className="border-b border-border bg-background">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-3.5 sm:px-8">
        <div className="flex flex-wrap items-center gap-x-7 gap-y-1">
          <a href={SITE_URL} className="rounded-md text-foreground no-underline">
            <span className="flex items-center gap-3">
              <Logo />
              <span className="flex flex-col leading-tight">
                <span className="text-lg font-extrabold tracking-tight whitespace-nowrap">Michael Tuller</span>
                <span className="font-mono text-[12.5px] font-medium text-muted-foreground">
                  tuller<span className="text-brand">.dev</span>
                </span>
              </span>
            </span>
          </a>
          <p className="border-s border-border ps-7 text-[15px] font-semibold">{APP_NAME}</p>
        </div>
        <ThemeToggle />
      </div>
    </header>
  );
}
