#!/usr/bin/env python3
"""Cross-agent CLI for the dev-verify verification protocol."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOL_DIR))

import core  # noqa: E402


TEMPLATES_DIR = TOOL_DIR / "templates"


def _require_repo() -> Path:
    repo = core.find_repo_root()
    if repo is None:
        print("[dev-verify] Not inside a Git repository.", file=sys.stderr)
        sys.exit(1)
    return repo


def cmd_status(args: argparse.Namespace) -> int:
    repo = _require_repo()
    ctx = core.resolve_repo_context(repo)
    smoke_r, smoke_msg = core.load_valid_receipt(ctx, "smoke")
    full_r, full_msg = core.load_valid_receipt(ctx, "full")
    review_r, review_msg = core.load_valid_receipt(ctx, "review")
    changed = sorted(core.get_dirty_tracked_files(repo) | core.get_untracked_files(repo))
    matched = core.match_checklist(ctx, changed)
    mixed, asset_files, code_files = core.check_mixed_asset_commit(ctx)

    info = {
        "repo": str(repo),
        "repo_id": ctx.repo_id,
        "tier": ctx.tier,
        "storage_mode": ctx.storage_mode,
        "gate": ctx.gate,
        "baseline_ref": ctx.baseline_ref,
        "on_default_branch": ctx.on_default_branch,
        "staged_scope": core.classify_staged_scope(ctx),
        "mixed_asset_violation": mixed,
        "receipts": {
            "smoke": "VALID" if smoke_r else smoke_msg,
            "full": "VALID" if full_r else full_msg,
            "review": "VALID" if review_r else review_msg,
        },
        "matched_checklist_items": [m.get("id") for m in matched],
    }
    if args.json:
        print(json.dumps(info, indent=2, ensure_ascii=False))
        return 0

    print(f"Repo:          {repo.name} ({ctx.repo_id})")
    print(f"Tier / Gate:   Tier {ctx.tier} | gate={ctx.gate} | storage={ctx.storage_mode}")
    print(f"Baseline:      {ctx.baseline_ref} (on_default_branch={ctx.on_default_branch})")
    print(f"Staged Scope:  {info['staged_scope']}")
    print(f"Receipts:      smoke={info['receipts']['smoke']} | full={info['receipts']['full']} | review={info['receipts']['review']}")
    print(f"Checklist Hit: {len(matched)} item(s) {info['matched_checklist_items']}")
    if mixed:
        print(f"WARNING:       Mixed commit on main! assets={asset_files} + code={code_files}")
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    repo = _require_repo()
    ctx = core.resolve_repo_context(repo)
    findings = core.run_static_audit(ctx, include_anti_flaky=not args.no_anti_flaky)
    if not findings:
        print("[dev-verify] Static audit passed (0 findings).")
        return 0
    for f in findings:
        loc = f"{f.path}:{f.line}" if f.line else f.path
        print(f"[dev-verify:FAIL] [{f.code}] {loc}: {f.message}", file=sys.stderr)
    return 1


def cmd_checklist(args: argparse.Namespace) -> int:
    repo = _require_repo()
    ctx = core.resolve_repo_context(repo)
    if args.staged:
        changed = [p for _, p in core.get_staged_files(repo)]
    else:
        changed = sorted(core.get_dirty_tracked_files(repo) | core.get_untracked_files(repo))

    matched = core.match_checklist(ctx, changed)
    if args.json:
        print(json.dumps({"baseline_ref": ctx.baseline_ref, "changed_files": changed, "matched": matched}, indent=2, ensure_ascii=False))
        return 0

    if not matched:
        print(f"[dev-verify] 0 reliability checklist items matched (baseline={ctx.baseline_ref}, files={len(changed)}).")
        return 0

    print(f"[dev-verify] {len(matched)} reliability checklist item(s) matched (baseline={ctx.baseline_ref}):")
    for item in matched:
        inc = item.get("incident_ref") or "-"
        files = ", ".join(item.get("matched_files", [])[:4])
        print(f"- [{item.get('id', 'unnamed')}] (ref: {inc}) files: {files}")
        print(f"  Check: {item.get('check', '').strip()}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    repo = _require_repo()
    ctx = core.resolve_repo_context(repo)
    level = args.level  # smoke | full

    if ctx.tier == 3 and not args.cmd:
        print("[dev-verify] Tier 3 repo has no configured verify command. Pass --cmd or run `dev-verify init`.", file=sys.stderr)
        return 1

    # 1. Run static audit on staged changes first (cheap checks first)
    findings = core.run_static_audit(ctx)
    if findings:
        for f in findings:
            loc = f"{f.path}:{f.line}" if f.line else f.path
            print(f"[dev-verify:static-fail] [{f.code}] {loc}: {f.message}", file=sys.stderr)
        core.write_receipt(ctx, level, {"passed": False, "stage": "static-audit", "finding_count": len(findings)})
        return 1

    # 2. Resolve command from Trusted Baseline config (never allow --cmd bypass on Tier 1/2)
    commands = ctx.config.get("commands", {}) or {}
    if args.cmd and ctx.tier in (1, 2):
        print(
            f"[dev-verify:BLOCK] --cmd override is forbidden on Tier {ctx.tier} repos; "
            f"must execute Trusted Baseline ({ctx.baseline_ref}) command.",
            file=sys.stderr,
        )
        return 1
    cmd_str = args.cmd or commands.get(level)
    if not cmd_str:
        print(f"[dev-verify] No `{level}` command configured in baseline ({ctx.baseline_ref}).", file=sys.stderr)
        return 1

    print(f"[dev-verify] Running {level} verification (baseline={ctx.baseline_ref}): {cmd_str}", flush=True)
    started = time.monotonic()
    env = os.environ.copy()
    env["DEV_VERIFY_LEVEL"] = level
    env["DEV_VERIFY_BASELINE"] = ctx.baseline_ref
    proc = subprocess.run(["bash", "-lc", str(cmd_str)], cwd=str(repo), env=env)
    elapsed = round(time.monotonic() - started, 2)
    passed = proc.returncode == 0

    receipt_path = core.write_receipt(
        ctx,
        level,
        {
            "passed": passed,
            "command": str(cmd_str),
            "exit_code": proc.returncode,
            "elapsed_seconds": elapsed,
        },
    )
    core.append_audit_log(
        ctx,
        {
            "event": f"run_{level}",
            "passed": passed,
            "exit_code": proc.returncode,
            "elapsed_seconds": elapsed,
        },
    )

    if passed:
        print(f"[dev-verify:PASS] {level} passed in {elapsed}s -> receipt written to {receipt_path}")
        if level == "smoke" and elapsed > 90:
            print(f"[dev-verify:WARN] Smoke took {elapsed}s (>90s budget). Consider trimming commit-level smoke scope.", file=sys.stderr)
        return 0

    print(f"[dev-verify:FAIL] {level} failed (exit={proc.returncode}, {elapsed}s). Escalation ceiling: max 3 fix rounds before asking human.", file=sys.stderr)
    return proc.returncode or 1


def cmd_record_review(args: argparse.Namespace) -> int:
    repo = _require_repo()
    ctx = core.resolve_repo_context(repo)

    passed = args.verdict == "pass" and args.important == 0
    receipt_path = core.write_receipt(
        ctx,
        "review",
        {
            "passed": passed,
            "verdict": args.verdict,
            "important": args.important,
            "nit": args.nit,
            "pre_existing": args.pre_existing,
            "round": args.round,
            "reviewer": args.reviewer,
            "summary": args.summary,
        },
    )
    core.append_audit_log(
        ctx,
        {
            "event": "record_review",
            "passed": passed,
            "verdict": args.verdict,
            "important": args.important,
            "nit": args.nit,
            "pre_existing": args.pre_existing,
            "round": args.round,
        },
    )
    if passed:
        print(f"[dev-verify:PASS] Review receipt recorded (Important=0, Nit={args.nit}, Pre-existing={args.pre_existing}) -> {receipt_path}")
        return 0
    if args.round >= 3:
        print(
            f"[dev-verify:ESCALATE] Review still has {args.important} Important finding(s) at round {args.round}/3. STOP and escalate to human.",
            file=sys.stderr,
        )
    else:
        print(
            f"[dev-verify:FAIL] Review recorded with {args.important} Important finding(s) (round {args.round}/3).",
            file=sys.stderr,
        )
    return 1


def cmd_hook(args: argparse.Namespace) -> int:
    repo = core.find_repo_root()
    if repo is None:
        return 0
    ctx = core.resolve_repo_context(repo)

    if args.hook_name == "pre-commit":
        # 1. Mixed Verification Asset + production code check on direct-on-main commits
        mixed, asset_files, code_files = core.check_mixed_asset_commit(ctx)
        if mixed:
            msg = (
                f"Mixed commit on default branch touches both Verification Assets ({', '.join(asset_files)}) "
                f"and production/other files ({', '.join(code_files[:4])}). "
                "Split into two commits so a change cannot weaken its own checks."
            )
            core.append_audit_log(ctx, {"event": "pre_commit_mixed", "blocked": ctx.gate == "enforce", "assets": asset_files})
            if ctx.gate == "enforce":
                print(f"[dev-verify:BLOCK] {msg}", file=sys.stderr)
                return 1
            if ctx.gate == "observe":
                print(f"[dev-verify:observe] WOULD BLOCK: {msg}", file=sys.stderr)

        # 2. Fast Static Check on staged changes (runs on all tiers; anti-flaky on Tier 1/2)
        findings = core.run_static_audit(ctx)
        if findings:
            core.append_audit_log(
                ctx,
                {
                    "event": "pre_commit_static",
                    "blocked": ctx.gate == "enforce" or any(f.code == "secret-file" for f in findings),
                    "codes": [f.code for f in findings],
                },
            )
            # Always block staged secret files; obey observe/enforce for syntax/anti-flaky
            has_secret = any(f.code == "secret-file" for f in findings)
            for f in findings:
                loc = f"{f.path}:{f.line}" if f.line else f.path
                prefix = "[dev-verify:BLOCK]" if (has_secret or ctx.gate == "enforce") else "[dev-verify:observe]"
                print(f"{prefix} [{f.code}] {loc}: {f.message}", file=sys.stderr)
            if has_secret or ctx.gate == "enforce":
                return 1
        return 0

    if args.hook_name == "commit-msg":
        if not args.msg_file:
            return 0
        msg_path = Path(args.msg_file)
        if not msg_path.is_file():
            return 0
        commit_msg = msg_path.read_text(encoding="utf-8")

        decision = core.evaluate_commit_gate(ctx, commit_msg)
        core.append_audit_log(
            ctx,
            {
                "event": "commit_gate",
                "allowed": decision.allow,
                "stamp": decision.stamp,
                "reasons": decision.reasons,
                "used_escape_hatch": decision.used_escape_hatch,
                "skip_reason": decision.skip_reason,
            },
        )

        if not decision.allow:
            print("[dev-verify:BLOCK] Commit Gate rejected this commit:", file=sys.stderr)
            for r in decision.reasons:
                print(f"  - {r}", file=sys.stderr)
            return 1

        if decision.reasons and decision.mode == "observe":
            print(f"[dev-verify:observe] WOULD BLOCK ({'; '.join(decision.reasons)}). Allowing in observe mode.", file=sys.stderr)
        elif decision.used_escape_hatch:
            print(
                f"[dev-verify:ESCAPE] Deadlock escape hatch triggered ({decision.skip_reason}); commit allowed and logged as Verified: skipped.",
                file=sys.stderr,
            )

        # Write Verification Stamp trailer ONLY in Repo Mode (never pollute Local-Overlay / company repos)
        if ctx.storage_mode == "repo":
            updated = core.upsert_verified_trailer(commit_msg, decision.stamp)
            msg_path.write_text(updated, encoding="utf-8")
        return 0

    return 0


def _detect_default_commands(repo: Path) -> tuple[str, str]:
    if (repo / "scripts" / "verify.sh").is_file():
        return "./scripts/verify.sh fast", "./scripts/verify.sh all"
    if (repo / "pyproject.toml").is_file() or (repo / "pytest.ini").is_file():
        return "pytest -q", "pytest"
    if (repo / "go.mod").is_file():
        return "go test ./...", "go test -race ./..."
    if (repo / "package.json").is_file():
        return "npm test", "npm test"
    return "echo 'TODO: configure smoke command in .verify/config.yml' && exit 1", "echo 'TODO: configure full command'"


def cmd_init(args: argparse.Namespace) -> int:
    repo = _require_repo()
    global_cfg = core.load_global_config()
    storage_mode = args.mode or core.detect_storage_mode(repo, global_cfg)
    tier = args.tier
    gate = args.gate
    smoke_cmd, full_cmd = _detect_default_commands(repo)
    if args.smoke_cmd:
        smoke_cmd = args.smoke_cmd
    if args.full_cmd:
        full_cmd = args.full_cmd

    config_text = (
        f"tier: {tier}\n"
        f"gate: {gate}  # off | observe | enforce\n"
        f"commands:\n"
        f"  smoke: {json.dumps(smoke_cmd)}\n"
        f"  full: {json.dumps(full_cmd)}\n"
        f"docs_only_globs:\n"
        f"  - \"*.md\"\n"
        f"  - \"docs/**\"\n"
        f"protected_paths: []\n"
    )
    checklist_template = (TEMPLATES_DIR / "checklist.yml").read_text(encoding="utf-8")
    review_template = (TEMPLATES_DIR / "REVIEW.md").read_text(encoding="utf-8")
    feature_map_template = (TEMPLATES_DIR / "feature-map.md").read_text(encoding="utf-8")
    verify_skill_template = (TEMPLATES_DIR / "verify-SKILL.md").read_text(encoding="utf-8")

    if storage_mode == "local-overlay":
        target = core.repo_state_dir(repo)
        target.mkdir(parents=True, exist_ok=True)
        files = {
            target / "config.yml": config_text,
            target / "checklist.yml": checklist_template,
            target / "REVIEW.md": review_template,
        }
        if tier == 1:
            files[target / "feature-map.md"] = feature_map_template
        for path, content in files.items():
            if not path.exists() or args.force:
                path.write_text(content, encoding="utf-8")
                print(f"[dev-verify:init] Wrote {path}")
        print(f"[dev-verify:init] Initialized Local-Overlay Mode (Tier {tier}, gate={gate}) -> {target}")
        return 0

    # Repo Mode
    verify_dir = repo / ".verify"
    verify_dir.mkdir(parents=True, exist_ok=True)
    skill_dir = repo / ".agents" / "skills" / "verify"
    skill_dir.mkdir(parents=True, exist_ok=True)

    files = {
        verify_dir / "config.yml": config_text,
        verify_dir / "checklist.yml": checklist_template,
        repo / "REVIEW.md": review_template,
        skill_dir / "SKILL.md": verify_skill_template,
    }
    if tier == 1:
        files[verify_dir / "feature-map.md"] = feature_map_template

    for path, content in files.items():
        if not path.exists() or args.force:
            path.write_text(content, encoding="utf-8")
            print(f"[dev-verify:init] Wrote {path}")
        else:
            print(f"[dev-verify:init] Kept existing {path} (use --force to overwrite)")

    # Symlink .claude/skills/verify and .qoder/skills/verify -> ../../.agents/skills/verify
    for agent_dir in (".claude", ".qoder"):
        agent_skills = repo / agent_dir / "skills"
        agent_skills.mkdir(parents=True, exist_ok=True)
        agent_link = agent_skills / "verify"
        if not agent_link.exists() and not agent_link.is_symlink():
            agent_link.symlink_to(Path("..") / ".." / ".agents" / "skills" / "verify")
            print(f"[dev-verify:init] Linked {agent_link} -> ../../.agents/skills/verify")

    print(f"[dev-verify:init] Initialized Repo Mode (Tier {tier}, gate={gate}) in {repo}")
    return 0


def cmd_retro(args: argparse.Namespace) -> int:
    repo = _require_repo()
    ctx = core.resolve_repo_context(repo)

    # 1. Scan git log for reverts, quick fixes, and Verified stamps
    log_res = core.run_git(
        repo,
        ["log", f"--since={args.since}", "--format=%H%x1f%s%x1f%(trailers:key=Verified,valueonly)%x1e"],
    )
    reverts: list[str] = []
    fixes: list[str] = []
    stamps: dict[str, int] = {}
    total_commits = 0
    if log_res.returncode == 0 and log_res.stdout:
        for entry in log_res.stdout.split("\x1e"):
            entry = entry.strip()
            if not entry:
                continue
            parts = entry.split("\x1f")
            if len(parts) < 3:
                continue
            sha, subj, verified = parts[0][:8], parts[1].strip(), parts[2].strip() or "unstamped"
            total_commits += 1
            stamps[verified] = stamps.get(verified, 0) + 1
            if re.search(r"\brevert\b", subj, re.IGNORECASE):
                reverts.append(f"{sha} {subj}")
            elif re.match(r"^fix(?:\([^)]+\))?:", subj, re.IGNORECASE):
                fixes.append(f"{sha} {subj}")

    # 2. Scan audit.jsonl for observe would-blocks and escape hatches
    audit_path = ctx.state_dir / "audit.jsonl"
    observe_would_block = 0
    observe_clean = 0
    escape_hatches = 0
    if audit_path.is_file():
        for line in audit_path.read_text(encoding="utf-8").splitlines():
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("event") == "commit_gate":
                if rec.get("used_escape_hatch"):
                    escape_hatches += 1
                if rec.get("gate") == "observe":
                    if rec.get("reasons"):
                        observe_would_block += 1
                    else:
                        observe_clean += 1

    # 3. Rule bloat health checks
    bloat_warnings: list[str] = []
    review_text = core.read_baseline_asset(ctx, "REVIEW.md") or ""
    review_lines = len(review_text.splitlines())
    max_lines = int(ctx.global_config.get("review_md_max_lines", 150))
    if review_lines > max_lines:
        bloat_warnings.append(f"REVIEW.md has {review_lines} lines (>{max_lines} budget); prune stale rules.")

    checklist_text = core.read_baseline_asset(ctx, ".verify/checklist.yml") or ""
    checklist_items = len((core._load_yaml_text(checklist_text).get("items") or [])) if checklist_text else 0
    if checklist_items > 40:
        bloat_warnings.append(f".verify/checklist.yml has {checklist_items} items (>40); prune unused items.")

    grad_target = int(ctx.global_config.get("observe_graduation_commits", 10))
    ready_to_enforce = ctx.gate == "observe" and observe_clean >= grad_target and observe_would_block == 0

    print(f"=== dev-verify retro: {repo.name} (since {args.since}) ===")
    print(f"Tier {ctx.tier} | gate={ctx.gate} | storage={ctx.storage_mode}")
    print(f"Commits scanned: {total_commits} | Stamps: {json.dumps(stamps, ensure_ascii=False)}")
    print(f"Reverts ({len(reverts)}):")
    for r in reverts[:10]:
        print(f"  - {r}")
    print(f"Fix commits ({len(fixes)}):")
    for f in fixes[:15]:
        print(f"  - {f}")
    print(f"Audit log: observe_clean={observe_clean}, observe_would_block={observe_would_block}, escape_hatches={escape_hatches}")
    print(f"Rule health: REVIEW.md={review_lines} lines, checklist={checklist_items} items")
    for w in bloat_warnings:
        print(f"  [BLOAT] {w}")
    if ready_to_enforce:
        print(f"  [READY] {observe_clean} clean observe commits (>= {grad_target}) with 0 would-blocks -> ready to flip gate: enforce!")
    return 0


def cmd_install_hooks(args: argparse.Namespace) -> int:
    hooks_dir = (TOOL_DIR / "hooks").resolve()
    for name in ("pre-commit", "commit-msg"):
        p = hooks_dir / name
        p.chmod(p.stat().st_mode | 0o111)

    cli_path = Path(__file__).resolve()
    cli_path.chmod(cli_path.stat().st_mode | 0o111)

    bin_dir = Path.home() / ".local" / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    link = bin_dir / "dev-verify"
    if link.is_symlink() or link.exists():
        link.unlink()
    link.symlink_to(cli_path)

    if not args.no_git_config:
        subprocess.run(["git", "config", "--global", "core.hooksPath", str(hooks_dir)], check=True)
        print(f"[dev-verify] Configured global core.hooksPath = {hooks_dir}")
    print(f"[dev-verify] Installed CLI symlink = {link} -> {cli_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dev-verify", description="Cross-agent engineering verification protocol CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="Show repository verification status")
    p_status.add_argument("--json", action="store_true")
    p_status.set_defaults(func=cmd_status)

    p_audit = sub.add_parser("audit", help="Run fast static audit on staged changes")
    p_audit.add_argument("--no-anti-flaky", action="store_true")
    p_audit.set_defaults(func=cmd_audit)

    p_check = sub.add_parser("checklist", help="Match diff-triggered reliability checklist from Trusted Baseline")
    p_check.add_argument("--staged", action="store_true")
    p_check.add_argument("--json", action="store_true")
    p_check.set_defaults(func=cmd_checklist)

    p_run = sub.add_parser("run", help="Run smoke or full verification and issue a Verification Receipt")
    p_run.add_argument("level", choices=["smoke", "full"])
    p_run.add_argument("--cmd", help="Override command (primarily for Tier 3 ad-hoc runs)")
    p_run.set_defaults(func=cmd_run)

    p_rev = sub.add_parser("record-review", help="Record an independent review receipt")
    p_rev.add_argument("--verdict", choices=["pass", "fail"], required=True)
    p_rev.add_argument("--important", type=int, default=0)
    p_rev.add_argument("--nit", type=int, default=0)
    p_rev.add_argument("--pre-existing", type=int, default=0, dest="pre_existing")
    p_rev.add_argument("--round", type=int, default=1)
    p_rev.add_argument("--reviewer", default="independent-reviewer")
    p_rev.add_argument("--summary", default="")
    p_rev.set_defaults(func=cmd_record_review)

    p_hook = sub.add_parser("hook", help="Internal Git hook entry point")
    p_hook.add_argument("hook_name", choices=["pre-commit", "commit-msg"])
    p_hook.add_argument("msg_file", nargs="?")
    p_hook.set_defaults(func=cmd_hook)

    p_init = sub.add_parser("init", help="Initialize verification assets for the current repository")
    p_init.add_argument("--tier", type=int, choices=[1, 2], default=2)
    p_init.add_argument("--mode", choices=["repo", "local-overlay"])
    p_init.add_argument("--gate", choices=["off", "observe", "enforce"], default="observe")
    p_init.add_argument("--smoke-cmd")
    p_init.add_argument("--full-cmd")
    p_init.add_argument("--force", action="store_true")
    p_init.set_defaults(func=cmd_init)

    p_retro = sub.add_parser("retro", help="Scan recent commits/audits for rule candidates, bloat, and graduation")
    p_retro.add_argument("--since", default="30 days ago")
    p_retro.set_defaults(func=cmd_retro)

    p_inst = sub.add_parser("install-hooks", help="Install ~/.local/bin/dev-verify and global core.hooksPath")
    p_inst.add_argument("--no-git-config", action="store_true")
    p_inst.set_defaults(func=cmd_install_hooks)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
