# ADR-0007: Scanning pages in the Lambda function, with Chromium behind an egress proxy

- **Status:** Accepted
- **Date:** 2026-12-11
- **Related:** ADR-0001 (Lambda hosting), ADR-0002 (public access with throttling), ADR-0008 (scan limit),
  feature 004 (`specs/004-wcag-url-scan/`, research R1–R4)

## Context

Feature 004 adds `scan_page`: load one public web page as a visitor's browser would, run axe-core on it, and report
what fails WCAG. The constitution names the engine (axe-core in headless Chromium through Playwright) and requires
that any tool fetching URLs blocks private, loopback and link-local addresses (including cloud metadata),
re-checks after redirects, and enforces time and size limits (Principle VI).

The scanner is public. Anyone can ask it to load any address, so the browser runs code chosen by strangers.

## Decision

- **Where:** in the existing function and image. The image adds Chromium's headless shell for Linux arm64,
  installed by Playwright. Memory goes from 1024 MB to 2048 MB. A browser is launched for each scan and closed after
  it, with a fresh profile in `/tmp`.
- **Egress proxy:** each scan starts an HTTP proxy on 127.0.0.1 inside the server, and Chromium sends all traffic
  through it, loopback included (`--proxy-bypass-list=<-loopback>`). For every connection the proxy resolves the
  host itself, refuses it if any address is not globally routable, connects to the address it checked (so DNS
  rebinding can't swap it), and counts bytes against the 10 MB limit. Redirects are new requests, so they're
  checked again. Only ports 80 and 443.
- **Before loading:** the address entered gets the same check, so refused addresses are reported without fetching
  anything.
- **Browser settings:** WebRTC limited to proxied connections, service workers blocked, downloads refused, nothing
  clicked or typed. The browser starts with a scrubbed environment: no AWS credentials and no Lambda variables.
- **Time:** 25 seconds per scan, counted from when the request arrived, so a cold start leaves the browser less
  time instead of running past API Gateway's 29 seconds.

## The sandbox

Chromium's process sandbox needs Linux user namespaces, which Lambda doesn't provide, so Chromium runs with
`--no-sandbox`. Page code then runs in renderer processes without that extra containment.

Chromium also runs with `--no-zygote`. Even without the sandbox, its zygote changes process credentials before
forking, and Lambda refuses that ("credentials.cc: Operation not permitted"), so every new page crashed on the first
deploy. Docker allows the call, so only Lambda shows the failure. Measured on Lambda (2026-12-11): with
`--no-zygote`, the first launch from a cold image takes about 7 seconds, and later launches about 1 second.
`--single-process` also avoids the zygote but crashes on Lambda. The server runs under `tini` so the browser's
exited child processes are reaped instead of piling up as zombies when it is PID 1 (Docker). Not `tini -s`: Lambda
also refuses the child-subreaper call, tini exits, and the server never starts (the second deploy failed this way).

What the proxy covers: every request the page makes through the browser's network stack (documents, scripts,
images, frames, fetches, WebSockets). A test proves that ordinary page traffic can't reach loopback, the Lambda
runtime API port, the metadata address or private ranges.

What it doesn't cover: a page that exploits a Chromium bug to run its own native code could open sockets directly,
skipping the proxy. That's a residual risk against Principle VI's "MUST block private, loopback and link-local
addresses".

Mitigations:

- The browser has no AWS credentials in its environment.
- The function's role can only write its own logs and read and write one DynamoDB item (ADR-0008). Lambda functions
  outside a VPC can't reach private networks, and Lambda has no instance metadata service.
- Each scan gets a new browser and profile, closed afterwards.
- Chromium is kept current: the Playwright pin is updated at least monthly and on any Chromium security release.

**Accepted** by the owner on 2026-12-11 for a public demo service.

## Consequences

- **Good:** no new service; scale to zero; the alias rollback covers the scanner; one place enforces the address,
  redirect and size rules.
- **Good:** cost stays small: about $0.20 a month at 500 scans (feature 004 research R12).
- **Bad:** a bigger image (about 700 MB) and slower cold starts.
- **Bad:** the residual sandbox risk above.
- **Revisit if:** the function's role gains any permission beyond logs and the scan-limit item, the service starts
  handling anything private, or a Chromium exploit is seen in the wild against headless browsers. The next step is a
  separate scanner function with no permissions at all, invoked by the server.
