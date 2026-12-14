# Pitch kit

## 40 words

I build scrapers that are still running in month three: retry with backoff, content
fingerprints so a re-run inserts nothing, run and error logs, and an alert when the
page yields zero rows because the layout changed.

## 120 words

A scraper that works once is a script. One that works for a year is a pipeline: it
retries the failures worth retrying, refuses to duplicate a row it has already seen,
records every run, and tells you when the page stopped matching instead of quietly
writing last month's numbers.

This repo is the reference implementation. The fetch step backs off on 429/5xx and
gives up loudly; parsing matches header names so a rename is a config change;
dedupe fingerprints normalised content, which is why the second run reports
`inserted=0 updated=5`. Four alert rules cover the ways this class of job fails.

It runs offline against a fixture, so you can verify the behaviour before pointing it
at anything.

## 300 words

**Problem.** The first version worked for a week. Then the supplier changed the table
markup, the job kept exiting 0, and the dashboard showed stale prices until a buyer
quoted a discontinued one.

**Decision 1 — retry narrowly.** Only 429 and 5xx are retried, with exponential
backoff; everything else fails immediately with the status code. Retrying a 404 just
burns time.

**Decision 2 — dedupe on content, not on the row id.** `(source, title, price)` is
normalised and hashed. That makes the same page produce zero inserts on the second
run and still update `last_seen`, which is the behaviour you actually want for price
tracking.

**Decision 3 — alerts encode the failure modes.** Empty result, error rate over 20%,
"parsed rows but touched nothing", and hard failure. Each maps to a specific thing
that goes wrong in production, not to a generic "job failed".

**Result.** Layout changes surface on the first run; every run and error is
queryable; the second run proves idempotency in one line of output.

**Limits.** Table layouts only, no proxy rotation or anti-bot handling, single
process, one request per run by design. Point it at sources you are permitted to
read — that constraint is in the README, not buried.

_Tone note: lead with the failure that motivated it; clients recognise that failure._
