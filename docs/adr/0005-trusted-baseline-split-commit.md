# Trusted Baseline with split-commit rule for solo-main workflows

Status: accepted

Changes must never be allowed to weaken the checks that judge them. When working on a feature branch, verification rules and `REVIEW.md` are read directly from the default branch (`git show <base>:<path>`). However, several owned repositories have no remote or PR workflow and are developed directly on `main`.

For direct-on-main commits, the Trusted Baseline is `HEAD`, and the Commit Gate blocks any single commit that mixes production code changes with Verification Asset changes (`.verify/`, `REVIEW.md`, `.agents/skills/verify/`, `.claude/skills/verify/`, `.qoder/skills/verify/`), requiring rule updates to be committed separately and explicitly.

## Considered Options

- **Require feature branches and PRs on all Tier 1/2 repos**: Too much ceremony for solo side projects.
- **Warn only on direct-on-main rule edits**: Leaves a silent loophole where an agent relaxes a rule and passes in the same commit.
- **Branch reads default branch; main blocks mixed commits (chosen)**: Preserves solo-main speed while enforcing tamper resistance.
