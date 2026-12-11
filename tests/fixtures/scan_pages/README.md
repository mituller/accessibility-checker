# Scan fixture pages (T014, SC-001)

Each folder holds a page (`index.html`) and `expected.json`, which lists the page's documented automated
failures: WCAG criteria with the axe rule that finds each, criteria and rules axe can only flag for human
review (`needs_review`), best-practice rules that fail, and how many frames
from another site the scan can't enter. The scanner must report at least these; the clean page must have no
automated failures at all for WCAG 2.2 AA.

The tests serve the folder from a local server on `127.0.0.1` (allowed only through the test address policy).
`frames/index.html` loads `cross.html` from a second origin (`localhost` instead of `127.0.0.1`), whose
`{{CROSS_ORIGIN}}` placeholder the test fills in.
