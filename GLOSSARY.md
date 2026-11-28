# Verification System

A cross-project engineering verification model that equips coding agents to prove changes work with concrete evidence before code is committed or shipped.

## Language

**Verification Tier**:
One of three governance levels assigned to a repository (Tier 1 Core, Tier 2 Standard, Tier 3 Lightweight) that determines which verification layers and gate strictness apply.
_Avoid_: 项目等级, 严格度, 档位标签

**Verification Protocol**:
The agent-agnostic contract defining how verification is declared, executed, evidenced, and gated, shared across all coding agents rather than bound to a single tool's session runtime.
_Avoid_: Claude hook 规则, 验证插件

**Smoke Verification**:
End-to-end execution against the real running system along user-facing paths within a fast commit budget, producing observable evidence that a change works rather than relying on isolated unit assertions.
_Avoid_: 单测, 编译检查, 冒烟脚本

**Full Verification**:
Comprehensive, slower validation covering full acceptance matrices, container rebuilds, or long-running recovery flows, executed at push, release, or milestone boundaries rather than every commit.
_Avoid_: 回归测试, 慢测试

**Static Check**:
Fast, deterministic pre-flight validation of syntax, types, lint rules, secrets, and test-honesty anti-patterns (such as newly added sleeps or skipped assertions) that runs without starting the full system.
_Avoid_: 验收测试, 完整验证

**Verification Receipt**:
A structured local proof binding a specific code state to the verification steps actually executed and their outcomes, consumed independently of which coding agent ran them.
_Avoid_: 测试日志, 会话历史, 口头汇报

**Verification Stamp**:
The recorded verification summary attached to a commit, including an explicit `"none"` value when a commit was made without verification so unverified changes remain auditable.
_Avoid_: 提交备注, 测试标签

**Commit Gate**:
The commit-time checkpoint with three modes (`off`, `observe`, `enforce`) that checks whether the change being committed satisfies its repository's verification requirements.
_Avoid_: pre-commit 拦截, 强制卡点

**Repo Mode**:
The verification storage mode for owned repositories where verification assets live inside version control and the Verification Stamp is recorded directly on each commit.
_Avoid_: 入库模式, 本地模式

**Local-Overlay Mode**:
The zero-intrusion verification storage mode for shared team or third-party repositories where verification assets and audit stamps live outside the repository without altering its files or commit messages.
_Avoid_: 隔离模式, 公司模式

**Trusted Baseline**:
The immutable reference state from which verification rules and review criteria are read—the default branch for feature branches, or the previous commit when developing directly on main—so a change can never weaken its own checks.
_Avoid_: base 分支, 上个版本

**Verification Asset**:
Any configuration, review rule, reliability checklist, feature map, or smoke harness that judges code changes, which must be modified in a separate change from production code.
_Avoid_: 配置文件, 校验脚本

**Deadlock Escape Hatch**:
The bounded override allowing a commit to proceed with an explicit recorded reason after consecutive Commit Gate blocks within a short window, preventing autonomous agents from stalling indefinitely.
_Avoid_: 强制跳过, --no-verify

**Reliability Checklist**:
A curated set of targeted engineering checks bound to diff triggers and historical incident references, selectively evaluated only when a change touches matching paths or patterns.
_Avoid_: 通用规范, 检查列表

**Finding Severity**:
The three-level classification assigned to every independent review finding—`Important` (blocking), `Nit` (advisory), or `Pre-existing` (out-of-scope legacy defect)—so only high-value defects block delivery.
_Avoid_: 严重程度, 优先级

**Escalation Ceiling**:
The strict three-round retry limit on automated verification or review fixes, after which an agent stops iterating and hands structured failure evidence to a human.
_Avoid_: 重试次数, 超时限制

**Verification Retro**:
The periodic curation cycle that promotes repeated diff-detectable misses into documented rules and prunes stale, unused, or bloated checks.
_Avoid_: 复盘文档, 规则同步


