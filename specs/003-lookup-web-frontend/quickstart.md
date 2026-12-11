# Quickstart: Criterion Lookup Web Page (003)

How to run the page locally, check it, and check it live. Expected page behavior is in
[ui-states.md](contracts/ui-states.md). HTTP details are in [page-http.md](contracts/page-http.md).

## 1. Prerequisites

- Python 3.12 and `uv`, as for features 001 and 002.
- Node 22 LTS and npm.
- Docker, for the container tests.
- For the manual review (SC-002): a Mac with Safari and VoiceOver, and an iPhone or iPad with Safari and
  VoiceOver.

## 2. Run it locally

1. Start the server in HTTP mode, with allowed hosts unset, as in local development:

   ```sh
   uv run a11y-audit --transport http --port 8000
   ```

2. In another terminal, start the page's development server. It sends `/mcp` to port 8000:

   ```sh
   cd web && npm ci && npm run dev
   ```

3. Open the address it prints, and look up "1.4.3".

To try the built single file served by the Python server, as in production:

```sh
cd web && npm run build && cd .. && A11Y_WEB_DIR=web/dist uv run a11y-audit --transport http --port 8000
```

Then open http://127.0.0.1:8000/.

## 3. Automated checks

| Check | Command | Expected |
|---|---|---|
| Web lint and types | `cd web && npm run lint && npm run typecheck` | No errors |
| Web unit and component tests | `cd web && npm test` | All pass, with no axe violations in component tests |
| End-to-end, all browsers | `cd web && npx playwright test` (starts the built page and the server itself) | All pass in Chromium, Firefox, WebKit and Edge |
| Python | `uv run pytest` | All pass, including the page route and origin tests |
| Container | `uv run pytest -m container` | The image serves `/` and `/mcp` |
| Infra | `uv run --group infra pytest tests/infra` | The `GET /` route exists, and the limits are unchanged |

## 4. Validation scenarios

Run these against the live address `https://a11y.<domain>/` after the first deploy. Record results in a
"Results" section at the end of this file.

| # | Scenario | How | Expected | Checks |
|---|---|---|---|---|
| 1 | Page loads | Open `/` | Heading, search field and links. No console errors | US1, FR-011 |
| 2 | Look up by number | Search "1.4.3" | The criterion view, matching the tool's answer | US1, FR-003 |
| 3 | Look up by name | Search "focus visible" | 2.4.7 Focus Visible | US1 |
| 4 | Several matches | Search "contrast", then choose 1.4.6 | 3 matches listed, then 1.4.6 shown | US2, FR-004 |
| 5 | Obsolete | Search "4.1.1" | Obsolete in words, no level, versions 2.0 and 2.1 | US2, FR-005 |
| 6 | Not found and input errors | Search "9.9.9", then nothing, then 201 characters | The not-found warning, then field errors announced | US2, FR-006 |
| 7 | Shared link and history | Open `/?q=1.4.6` in a private window. Then search three criteria and press back twice | 1.4.6 shown. Each earlier criterion comes back, and the title changes with it | US3, FR-009 |
| 8 | Same answers as the tool | `uv run scripts/remote_check.py --url https://a11y.<domain>/mcp --full --page` | The tool comparison and the page check both pass | SC-001, FR-014 |
| 9 | Busy | Run `burst_check.py` in one terminal, and search in the page at the same time | One quiet retry, then the busy warning with Try again. Try again works a few seconds later | FR-012 |
| 10 | Speed | Search 10 criteria while warm. Then search once after 1 hour idle | Each warm result within 2 s. The cold one within 10 s, showing "Working…" | SC-004 |
| 11 | Reflow and zoom | 320 px wide window, and 400% zoom, in every state | No horizontal scrolling or lost content | SC-005 |
| 12 | Keyboard only | Do scenarios 2 to 7 with the keyboard only, in Chrome, Firefox, Safari and Edge | Everything works. Focus is always visible and never hidden | US1 #5, SC-002 |
| 13 | VoiceOver, macOS and iOS | Do scenarios 2 to 7 with VoiceOver and Safari, on a Mac and on an iPhone or iPad | Results are announced, headings lead to them, fields and errors are labeled | SC-002 |
| 14 | Broken page rolls back | Drill like feature 002 scenario 12, with a version whose page fails to render in Lambda only | The page check fails, `live` goes back, and both checks pass again | FR-015 |
| 15 | No tracking | Browser dev tools: storage and network on a lookup | No cookies, no storage, no third-party requests. Only `/` and `/mcp` | FR-013 |
| 16 | Cost | After a month: Cost Explorer filtered by `project=a11y-audit` | The page adds under $1 | SC-006 |

## 5. Demo (about 3 minutes)

1. Open `https://a11y.<domain>/` and look up "1.4.3". Point out the exact W3C text, the level and versions, and
   the Understanding link.
2. Look up "contrast" and choose 1.4.6 from the three matches. Copy the address and open it in a new tab.
3. Look up "4.1.1" and show it reported as obsolete.
4. Turn on VoiceOver and repeat step 1, to show the result announced and reachable by heading.
5. Show the footer's "Use it from an AI tool" section: the same answers from an MCP client.
