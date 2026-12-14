# Case study: a scrape that survives the second month

## The situation

A team needed daily price and availability data from a supplier page. The first
version worked for a week, then started failing quietly: the table markup changed,
the job kept exiting 0, and the dashboard showed last month's numbers. Nobody knew
until a buyer quoted a discontinued price.

## What I built

A single-cycle pipeline with the failure modes made explicit.

- **Fetch** retries only what is worth retrying (429 and 5xx), with exponential
  backoff, and gives up loudly after N attempts.
- **Parse** walks the HTML with a real parser and matches header names, so a column
  rename is a config change rather than a code change.
- **Dedupe** fingerprints `(source, title, price)` after normalising whitespace and
  case. Re-running the same day inserts nothing and updates `last_seen`.
- **Alert** has four rules — empty result, error rate above 20%, "parsed but touched
  nothing", and hard failure. Alerts go to stdout or a webhook.

## The outcome

- Second run of the same page reports `inserted=0 updated=5`, which is the proof
  that the dedupe path works rather than a claim that it does.
- A layout change now trips `empty_result` on the first run instead of corrupting a
  month of history.
- Every run and every error is stored, so the question "how often does this fail"
  has an answer.

## Honest limits

Table layouts only; no proxy rotation or anti-bot handling (deliberately — the
right answer is a permitted source or an official API); single process.

_Tools: Python, urllib, html.parser, SQLite, unittest._
