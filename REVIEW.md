# Independent Code Review Rules (kivi-claude-skills · Trusted Baseline)

> **Trusted Baseline Rule**: Read this file and `.verify/checklist.yml` from `git show HEAD:REVIEW.md` (on `main`) or `git show main:REVIEW.md` (on feature branches).
> **Severity Taxonomy**: Tag every finding **`Important`** (blocks), **`Nit`** (optional), or **`Pre-existing`**.

## 1. Universal Iron Laws

1. **Zero-intrusion guarantee for company/third-party repos**: No script or hook may write files or `Verified:` trailers into Local-Overlay repositories (`sc.supermap.com`, non-owned GitHub repos).
2. **No hook deadlocks or recursion**: Global hooks must always chain local `.husky/` / `.git/hooks/` safely, stay fast (<50ms on Tier 3), and preserve the 2-block Deadlock Escape Hatch in `enforce` mode.
3. **Anti-Flaky & Anti-Fake-Green**: Tests in `tools/dev-verify/tests/` must exercise real temporary git repositories and real hook execution rather than mocking out git.

## 2. Output Format

- **Baseline checked**: `<ref>`
- **Checklist matched**: IDs from `dev-verify checklist --staged`
- **Findings**: `[Important|Nit|Pre-existing] file:line — scenario & fix`
- **Verdict**: `PASS` (`Important == 0`) or `FAIL` (round `N/3`).
