---
name: verify-retro
description: Periodic verification retrospective and rule-pruning workflow. Scans recent git reverts, follow-up fix commits, observe-mode audit logs, and rule bloat to propose repeatable diff-detectable rules (>=2 occurrences), prune stale checks, and evaluate observe -> enforce graduation. Use when the user says "/verify-retro", "规则复盘", "验证体系体检", or "能不能切 enforce 了".
---

# /verify-retro — Turn Misses Into Rules & Prune Bloat

## Core Discipline

- **High bar for adding rules**: Only propose a new `REVIEW.md` or `.verify/checklist.yml` rule if the failure pattern occurred **at least twice** (or caused a severe incident), **is detectable from a diff**, and includes a concrete `incident_ref` (commit hash / PR / incident ID).
- **Mandatory human approval + isolated commit**: Never silently edit `REVIEW.md` or `.verify/checklist.yml` inside a feature change. Present candidate additions & deletions to the user; once approved, commit Verification Asset updates in their own standalone commit.
- **Anti-bloat pruning**: Rules and tests only grow if left unchecked. Actively remove obsolete, redundant, or never-triggered rules and keep `REVIEW.md` concise (`<=150` lines).

## Workflow

1. **Collect telemetry**:
   ```bash
   dev-verify retro --since "30 days ago"
   ```
2. **Analyze misses**:
   - Inspect listed `revert` commits, `fix:` commits shortly following `feat:` commits, `escape_hatches`, and `Verified: none/skipped` commits.
   - Group root causes. Discard one-off typos or issues unobservable in a diff.
   - For each pattern with **>=2 occurrences**, draft:
     - `id`, `paths` glob trigger, 1–2 sentence `check`, and `incident_ref` hashes (for `.verify/checklist.yml`), OR a crisp bullet under `REVIEW.md` Section 2.
3. **Analyze bloat & stale tests**:
   - Flag `REVIEW.md` over 150 lines or `.verify/checklist.yml` over 40 items.
   - Identify rules targeting deleted paths or outdated conventions; propose deletions.
4. **Evaluate `observe -> enforce` graduation**:
   - If `gate: observe` has `>=10` clean commits with `0` false-positive would-blocks (or all would-blocks were genuine missing verifications), recommend flipping `.verify/config.yml` from `gate: observe` to `gate: enforce`.
5. **Present concise proposal & apply only after confirmation**:
   - Show three compact lists: **Add Rules**, **Prune Rules**, **Gate Graduation**.
   - Upon approval, apply changes and commit them as a standalone Verification Asset commit (`chore(verify): 规则复盘与裁剪`).
