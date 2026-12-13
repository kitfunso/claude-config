
## Code Review Rules

- First find what the change claims to do: the PR title and body, or the commit message. Check that the change does that and breaks nothing a user, a caller or a test gate relies on (see Test gates above).
- Read in this order: the types and signatures first; then what is missing (locks, authorization checks, timeouts, unhandled error variants, rollback after a partial failure, idempotency on retry); then dead weight to delete.
- Follow every changed function, export, file path and entry point to each place that calls, imports or runs it, and check that each one still works.
- When you find a bug, look for the same mistake at every other site in the change and report each site.
- Failure classes this repo has repeated: an error handler that swallows the error or hides it behind a text result; a request deadline or timeout that is not passed down to store reads, workers and callbacks; callbacks or writes whose outcome depends on the order in which they land.
