# Feature Map (E2E Smoke Grading Rubric)

> Describe the real user-facing flows that Smoke Verification (`/verify`) must prove work end-to-end.
> Keep this focused on observable behavior from the user's point of view (entry points, commands/URLs, key selectors, expected outcomes).

## Core Flows (Commit-Level `smoke`, target <=90s)

| Flow ID | User Path / Entry | How to Drive | Expected Observable Evidence |
| --- | --- | --- | --- |
| `SMOKE-01` | App / service startup & health | `<start command / URL>` | Process starts cleanly, health endpoint returns 200, zero uncaught errors |
| `SMOKE-02` | Primary happy-path user flow | `<API call or dev-browser steps>` | Real state persisted and visible on reload / subsequent read |

## Extended Flows (Release / Milestone `full`)

| Flow ID | Scenario | Command / Script | Pass Criteria |
| --- | --- | --- | --- |
| `FULL-01` | Full regression / recovery matrix | `<full verify command>` | All checks exit 0 with zero skipped tests |
