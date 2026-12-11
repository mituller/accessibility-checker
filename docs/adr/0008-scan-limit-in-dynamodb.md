# ADR-0008: A DynamoDB item for the shared scan limit

- **Status:** Accepted
- **Date:** 2026-12-11
- **Related:** ADR-0002 (public access with throttling), ADR-0007 (scanning in Lambda), feature 004
  (`specs/004-wcag-url-scan/`, FR-014, research R6 and R12)

## Context

Scans cost far more than lookups: a browser for up to 25 seconds at 2 GB. Feature 004 limits scans to 10 a minute
in total, shared by everyone, with no per-person limit (clarified 2026-12-11).

Scans and lookups both arrive as `POST /mcp`, so API Gateway can't throttle scans on their own. Lambda's reserved
concurrency limits how many run at once, not how many start a minute. Each Lambda copy has its own memory, so an
in-process counter would allow 10 per copy. An exact limit across all copies needs one shared, writable record.

Principle VIII allows a database only when a spec requires it and an ADR justifies it. FR-014 requires it (and
FR-014a's daily cap lives in the same item: the UTC day and a count, at no extra cost); this ADR
justifies it.

## Decision

- **One table, one item.** On-demand billing, tagged `project=a11y-audit`, with an expiry attribute so the item
  disappears when unused. The item holds the start times of the most recent scans (at most 10) and a version
  number.
- **Rolling window.** Before a scan, the server reads the item, drops times older than 60 seconds, and writes it
  back with the new time only if fewer than 10 remain. The write is conditional on the version it read, so two
  scans can't both take the last slot. A lost race is retried once; then the scan is refused as busy.
- **What counts.** Only scans whose address passed the check. Refused addresses don't use a slot.
- **Fail closed.** If DynamoDB can't be reached, the scan is refused with "a problem on our side". Failing open
  could let cost run away.
- **Least privilege.** The function may call only `dynamodb:GetItem` and `dynamodb:PutItem`, on this table only.
  CloudFormation's execution policy (the access stack, ADR-0005) gains one statement, `ScanLimitTable`, listing
  the table management actions it needs (create, describe, update, delete, time to live, backups, tags) on this
  table's exact ARN only, with no wildcard actions and no other tables.
- **Locally**, without the table name set, the same limit is kept in memory.

## Consequences

- **Good:** an exact limit for everyone, whatever the number of Lambda copies.
- **Good:** cost under a cent a month at demo use, and under $1 a month even if someone keeps the limit full
  (research R12).
- **Bad:** a second AWS service to deploy, and one more permission.
- **Bad:** the limit is shared: one person scanning constantly blocks everyone else. Accepted for now; a per-person
  limit (AWS WAF, about $5–7 a month) can come later if that happens.
- **Not stored:** nothing about the pages scanned. The item holds times only.
- **Revisit if:** the limit needs to be per person, or a second shared value is needed (then consider a table
  design for both).
