---
name: verify-init
description: Onboard any repository into the cross-agent dev-verify verification system (Tier 1 Core or Tier 2 Standard, Repo Mode or Local-Overlay Mode). Use when the user says "接入验证体系", "初始化 verify", "/verify-init", or wants to add .verify/, REVIEW.md, and a project /verify skill to a repo.
---

# /verify-init — Onboard a Repository to `dev-verify`

## Purpose

Set up a repository with the cross-agent verification protocol (`.verify/config.yml`, `.verify/checklist.yml`, `REVIEW.md`, `.agents/skills/verify/SKILL.md` + `.claude/skills/verify` and `.qoder/skills/verify` symlinks, and `.verify/feature-map.md` for Tier 1) — or zero-intrusion Local-Overlay files for company/third-party repos.

## Workflow

1. **Inspect the repo first**:
   - Check `dev-verify status` to see detected `storage_mode` (`repo` vs `local-overlay`) and current Tier.
   - Inspect build/test/E2E scripts (`scripts/verify.sh`, `Makefile`, `pyproject.toml`, `package.json`, `go.mod`, `compose.yaml`, `README.md`, existing `REVIEW.md`).
2. **Choose Tier & Gate**:
   - **Tier 1 (Core/Production)**: needs `smoke` + `review` receipts and `.verify/feature-map.md`.
   - **Tier 2 (Standard)**: needs `smoke` receipt (`review` recommended).
   - **Always start in `gate: observe`** so you can verify zero false positives over ~10 commits before switching to `gate: enforce`.
3. **Scaffold baseline files**:
   ```bash
   dev-verify init --tier <1|2> --gate observe [--mode repo|local-overlay]
   ```
4. **Tailor for the actual project (never leave placeholder commands!)**:
   - Configure `commands.smoke` in `.verify/config.yml` so it runs real fast verification in **<=60–90s** (static checks + unit/API/browser smoke).
   - Configure `commands.full` for the comprehensive acceptance/regression suite.
   - List any repo-specific harness files (e.g. `scripts/verify.sh`, `tests/conftest.py`) under `protected_paths` so direct-on-main commits cannot mix code + harness edits.
   - Populate `.agents/skills/verify/SKILL.md` with exact startup commands (`infra up <project>`, env vars, `dev-browser` URLs).
   - For Tier 1, fill `.verify/feature-map.md` with real user paths and add project-specific triggers to `.verify/checklist.yml`.
5. **Validate and commit assets separately**:
   - Run `dev-verify status` and `dev-verify run smoke` to prove the smoke command actually passes fast.
   - Commit the verification assets as their own standalone commit (e.g. `chore(verify): 接入跨 Agent 验证体系 (observe 模式)`), never mixed with business code.
