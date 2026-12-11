# Global chained Git hooks as the universal Commit Gate

Status: accepted

To prevent verification from being bypassed when switching between Claude Code, Codex, Antigravity, Qoder, and plain terminal commits, we mount the Commit Gate through a global `core.hooksPath` managed by `kivi-claude-skills` rather than per-agent hooks or manual per-repo installation.

## Consequences

- The global hook dispatcher must detect and chain each repository's existing `.husky/` or `.git/hooks/` before running gate logic so project-native hooks keep working unchanged.
- Tier 3 (undeclared) repositories must take a fast path (<50ms, non-blocking) so global hooks never slow down lightweight work.
- Existing ad-hoc `Bash(git commit)` syntax checks in `~/.claude/settings.json` will be retired into this single entry point to avoid duplicate maintenance.
