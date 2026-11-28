---
name: verify
description: Project-level real-system Smoke & Full Verification harness. Run before committing code changes to prove the app works end-to-end and issue a content-bound Verification Receipt.
---

# /verify — Project Smoke Verification

## Contract

1. **Smoke means running the real system**: Do not stop at compilation or isolated unit tests when a real process, API, CLI, or browser flow can be exercised. Use `dev-browser` for web UI changes.
2. **Issue a real Verification Receipt**: Always execute through `dev-verify run smoke` (commit-level, target <=90s) or `dev-verify run full` (push/release/milestone) so the receipt is bound to the exact staged/worktree file hashes.
3. **Escalation Ceiling (max 3 rounds)**:
   - Round 1 fails → diagnose root cause (symptom → proximate → root cause), fix, re-run `dev-verify run smoke`.
   - Round 2 fails → re-diagnose, fix, re-run.
   - Round 3 still fails → **STOP immediately** and report structured failure evidence (exact command, exit code, failing logs/screenshot, root-cause hypotheses) to the human. Never loop indefinitely, and never add `sleep` / `.skip` to force green.

## Commands

```bash
# Commit-level fast smoke (<=90s)
dev-verify run smoke

# Release / milestone full verification
dev-verify run full

# Inspect current receipt & diff-triggered checklist
dev-verify status
dev-verify checklist --staged
```

## Project Notes

<!-- Document how to boot local services (e.g., `infra up <project>`), required env vars, and key dev-browser URLs here. -->
