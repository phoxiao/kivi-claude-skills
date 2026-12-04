# kivi-claude-skills

Personal Claude Code skills for deployment, debugging, testing, research, and project scaffolding.

## Installation

```bash
# Step 1: 添加仓库为 marketplace
/plugin marketplace add phoxiao/kivi-claude-skills

# Step 2: 从 marketplace 安装插件
/plugin install kivi-claude-skills@phoxiao-kivi-claude-skills
```

### Local Development

```bash
claude --plugin-dir ./path/to/kivi-claude-skills
```

## Skills

| Skill | Description |
|-------|-------------|
| `deploy` | China-server deployment workflow (Docker/GHCR/SSH) |
| `deepfix` | Causal-chain debugging: symptom → root cause before any fix |
| `testloop` | Automated test-fix-retest cycle with dev-browser |
| `fullstack-test-loop` | Full-stack auto test-fix loop (Go/Python/Rust/Node.js + Vue/React/Angular) |
| `scaffold` | Standardized project scaffolding (Go/Python/Vue/Fullstack) |
| `shipit` | One-command git commit, push, and PR |
| `prd` | Structured PRD document generation |
| `task-list` | PRD task decomposition with visual dashboard |
| `research` | Structured research documentation |
| `context-research` | AI research pipeline (HF Papers + web search + synthesis) |
| `autoresearch` | Autonomous ML experiment loop (Karpathy-inspired) |
| `i18n` | Vue 3 internationalization workflow (scan/extract/audit) |
| `hypercontext` | Spatial context awareness with ASCII architecture rendering |
| `deep-read` | Deep reading of long material: triage → traceable evidence layer → bottom-up notes → tension map → inverted Feynman |
| `mac-disk-cleanup` | macOS disk triage and cleanup: scan, classify, migrate to external, scheduled launchd job |
| `mac-app-uninstall` | macOS app uninstall: residue map across ~/Library, KeepAlive LaunchAgent handling, bundle-id-precise matching |
| `tidy` | Directory tidying: recon, semantic classification, dedup, verified staged deletion, index generation |
| `ui-fidelity` | Design→code fidelity loop: per-screen read, state matrix, token extraction, CV diff + VLM review, interaction assertions |
| `ui-deslop` | Strip AI slop from product UI: per-element deletion test, layout takes over the explaining, must-keep list, AGENTS.md rule snippet |
| `autonomous-dev-loop` | Resumable autonomous task loop: fresh-context implementer subagent → orchestrator-run verification gate → independent code review before commit |
| `finding-unknowns` | Surface unknown unknowns before rework: blind spot passes, throwaway prototypes, one-question interviews, decision-first plans, comprehension quizzes |
| `iphone-task` | Run registered flows on a real iPhone via iPhone Mirroring — 京东签到 / 拼多多打卡 / 富途签到, text-anchored, no coordinates |
| `iphone-script-forge` | Promote a raw iPhone recording into a reviewed, replay-tested, registered flow |
| `verify-init` | Onboard a repository to the cross-agent `dev-verify` verification protocol (Tier 1/2, Repo or Local-Overlay mode) |
| `verify-review` | Independent single-reviewer multi-round code review from Trusted Baseline with `Important / Nit / Pre-existing` gating |
| `verify-retro` | Scan git reverts, follow-up fixes, and audit logs to graduate repeatable misses into rules and prune rule bloat |
| `grilling` | Plain-language, visual-first user interview to settle design decisions before building |
| `wayfinder` | Multi-session planning map of decision tickets with plain-language summaries and visual roadmaps |

## Usage

After installation, all skills are available with the `kivi-claude-skills:` prefix:

```
/kivi-claude-skills:deploy
/kivi-claude-skills:shipit
/kivi-claude-skills:deepfix
```

## License

MIT
