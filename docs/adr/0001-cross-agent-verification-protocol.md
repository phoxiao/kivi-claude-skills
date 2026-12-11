# Cross-agent verification protocol decoupled from single-agent sessions

Status: accepted

Because development happens across Claude Code, Codex, Antigravity, and Qoder rather than Claude Code alone, verification evidence and commit gating cannot rely on Claude Code session history. We decouple the verification contract into an agent-agnostic protocol—combining a shared local Verification Receipt bound to the diff with thin per-agent and Git adapters—so switching coding agents never bypasses checks.

## Considered Options

- **Claude-Code-native session hooks**: Simpler to mirror the original Claude Code blog post, but completely bypassed whenever work is done in Codex, Antigravity, Qoder, or a plain terminal.
- **Agent-agnostic protocol + thin adapters (chosen)**: Slightly more explicit state (an external receipt bound to the exact code tree), in exchange for consistent enforcement across every tool.
