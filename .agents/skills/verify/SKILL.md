---
name: verify
description: Smoke and full verification for kivi-claude-skills (runs real-git dev-verify test suite and issues Verification Receipt).
---

# /verify — kivi-claude-skills

Run `dev-verify run smoke` before committing changes to `tools/dev-verify/` or `skills/`.
Max 3 fix rounds before escalating to the human.

```bash
dev-verify run smoke
dev-verify status
```
