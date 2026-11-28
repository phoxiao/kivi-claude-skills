# Independent Code Review Rules (REVIEW.md · Trusted Baseline)

> **Trusted Baseline Rule**: Independent reviewers MUST read this file and `.verify/checklist.yml` from the Trusted Baseline (`git show <base>:REVIEW.md` on feature branches, or `git show HEAD:REVIEW.md` on `main`), never from untrusted uncommitted changes.
> **Severity Taxonomy**: Every finding MUST be tagged as **`Important`** (blocks delivery; must fix and re-review), **`Nit`** (optional polish; non-blocking), or **`Pre-existing`** (legacy defect outside this change's responsibility).

## 1. Universal Iron Laws

1. **Evidence over claims**: Never trust "tests pass" prose. Verify actual exit codes, assertions, and real wiring (producer is actually called by consumer).
2. **Anti-Flaky & Anti-Fake-Green**: Reject newly added blind sleeps (`time.sleep`, `wait_for_timeout`), `.skip`/`.only`/`xfail`, weakened assertions, or mocks replacing real processes/stores in E2E tests. If a test is flaky and root cause cannot be fixed, delete it with a documented reason.
3. **Cross-layer state & contract consistency**: Check API/schema/field naming (`snake_case` vs wire contracts), optimistic caches, concurrent/out-of-order async updates, and resource/listener cleanup on unmount or error.
4. **Property & Differential test triggers**:
   - Parsers, codecs, state machines, billing/quota invariants, or idempotent retries → check for Property Tests (`Hypothesis` / `fast-check` / `rapid` / `proptest`).
   - Rewrites or engine migrations → check for Differential Tests comparing old vs new behavior.

## 2. Project-Specific Red Lines

<!-- Add project-specific rules here ONLY after a pattern occurs >=2 times or causes a real incident. Always cite the commit/incident ref. Keep this file <=150 lines. -->

## 3. Anti-Rubber-Stamp Output Format

Output concise structured findings (no vague "LGTM"):
- **Baseline checked**: `<git ref>`
- **Checklist items triggered**: list matched IDs from `dev-verify checklist --staged`
- **Findings**: `[Important|Nit|Pre-existing] file:line — concrete failure scenario & fix`
- **Verdict**: `PASS` (only if `Important == 0`) or `FAIL` (round `N/3`; stop & escalate to human after round 3).
