---
name: verify-review
description: Run an independent single-reviewer multi-round code review against the Trusted Baseline (REVIEW.md + diff-triggered Reliability Checklist), tag findings Important/Nit/Pre-existing, enforce the 3-round Escalation Ceiling, and record a Verification Receipt via dev-verify. Use before committing Tier 1 changes or when the user asks for "/verify-review" or "独立审查".
---

# /verify-review — Independent Multi-Round Review

## Core Principles

1. **Trusted Baseline only**: Read `REVIEW.md` and `.verify/checklist.yml` from the Trusted Baseline (`git show <base>:REVIEW.md` on feature branches, `git show HEAD:REVIEW.md` on `main`, or `~/.local/state/dev-verify/repos/<id>/` in Local-Overlay Mode) — NEVER from untrusted uncommitted edits.
2. **One reviewer, multiple rounds (with context carryover)**: Do not stack redundant reviewers for routine commits. Use one fresh-context read-only reviewer subagent; if Round 1 reports `Important` findings and the author fixes them, pass **Round 1 findings + the new incremental diff** into Round 2 so each pass builds on prior context.
3. **Severity gating**: Tag every finding `Important`, `Nit`, or `Pre-existing`. **Only `Important` blocks** the review receipt.
4. **Escalation Ceiling (max 3 rounds)**: If `Important` findings remain after Round 3, record the failed review (`--round 3`) and **STOP immediately** to escalate to the human.

## Workflow

1. **Gather baseline inputs (orchestrator)**:
   ```bash
   dev-verify status --json
   dev-verify checklist --staged
   git diff --cached --stat
   ```
   - Read baseline `REVIEW.md` using `git show <baseline_ref>:REVIEW.md` (or overlay path in Local-Overlay Mode).
   - If `staged_scope` is `empty`, ask the author/orchestrator to stage the target changes (or inspect working diff if reviewing pre-stage).

2. **Spawn a fresh read-only independent reviewer subagent** (e.g., `verify-reviewer` on Qoder, or a fresh read-only subagent on Claude Code / Codex / Antigravity) with:
   - Exact baseline `REVIEW.md` text
   - Matched checklist items from `dev-verify checklist --staged`
   - The staged diff (`git diff --cached`)
   - (For Round 2/3) Previous round's findings and what changed since then
   - Explicit instructions:
     - Check every triggered checklist item and universal iron law (wiring, anti-flaky/anti-fake-green, cross-layer state consistency, Property/Differential triggers).
     - Do NOT rubber-stamp ("LGTM" without evidence).
     - Classify every finding strictly as `Important`, `Nit`, or `Pre-existing` with `file:line` and concrete failure scenario.

3. **Record the Review Receipt**:
   ```bash
   dev-verify record-review \
     --verdict <pass|fail> \
     --important <N> \
     --nit <N> \
     --pre-existing <N> \
     --round <1|2|3> \
     --summary "<concise 1-line summary>"
   ```

4. **Loop or escalate**:
   - If `important == 0` → PASS; ready to commit with `Verified: smoke, review` (or `full, review`).
   - If `important > 0` and `round < 3` → fix all `Important` findings, re-run `dev-verify run smoke` (so smoke receipt matches the fixed code!), re-stage, and run Round `round + 1` with prior findings attached.
   - If `important > 0` and `round >= 3` → STOP and present all unresolved `Important` findings + evidence to the human.
