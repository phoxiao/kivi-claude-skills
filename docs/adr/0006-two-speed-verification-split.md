# Two-speed verification split (Smoke vs Full)

Status: accepted

Slow pre-commit checks push agents to batch large changes before testing, making root-cause isolation much harder (for example, `opsagent-next`'s 47-item local acceptance matrix takes over 10 minutes). Conversely, skipping real end-to-end execution until release lets integration bugs accumulate silently.

We therefore require Tier 1 and Tier 2 repositories to separate **Smoke Verification** (`smoke`, target ≤60–90s, required for commit receipts) from **Full Verification** (`full`, unbounded duration, run at push/PR/milestone boundaries), recording the level explicitly in the Verification Stamp (`Verified: smoke` vs `Verified: full`).
