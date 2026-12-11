"""Core engine for the cross-agent dev-verify verification protocol.

Implements:
- Three-tier project governance (Tier 1 Core, Tier 2 Standard, Tier 3 Lightweight)
- Dual storage modes (Repo Mode vs Local-Overlay Mode)
- Trusted Baseline resolution (default branch for feature branches, HEAD + split-commit on main)
- Content-bound Verification Receipts (staged/worktree SHA-256 + HEAD)
- Diff-triggered Reliability Checklist matcher
- Built-in Static Check (staged syntax, secret filenames, anti-flaky/anti-fake-green test diff audit)
- Three-mode Commit Gate (off / observe / enforce) with 2-block Deadlock Escape Hatch
- Lightweight retro scanner for misses, bloat, and observe -> enforce graduation
"""
from __future__ import annotations

import ast
import fnmatch
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


STATE_ROOT = Path(os.environ.get("DEV_VERIFY_STATE_DIR", Path.home() / ".local" / "state" / "dev-verify"))
GLOBAL_CONFIG_PATH = Path(
    os.environ.get("DEV_VERIFY_GLOBAL_CONFIG", Path.home() / ".config" / "dev-verify" / "global.yml")
)

DEFAULT_GLOBAL_CONFIG: dict[str, Any] = {
    "local_overlay_domains": ["sc.supermap.com"],
    "owned_github_owners": ["phoxiao"],
    "escape_hatch_window_seconds": 1800,
    "escape_hatch_max_blocks": 2,
    "review_md_max_lines": 150,
    "observe_graduation_commits": 10,
}

DEFAULT_DOCS_ONLY_GLOBS = [
    "*.md",
    "docs/**",
    "LICENSE*",
    ".gitignore",
]

DEFAULT_ASSET_GLOBS = [
    ".verify/**",
    "REVIEW.md",
    ".agents/skills/verify/**",
    ".claude/skills/verify/**",
    ".qoder/skills/verify/**",
]

SECRET_FILENAME_PATTERNS = [
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.p12",
    "credentials.json",
    "*_credentials.json",
]

SECRET_ALLOWLIST_PATTERNS = [
    ".env.example",
    ".env.sample",
    ".env.template",
    "*.example",
]

TEST_FILE_PATTERNS = [
    "test_*.py",
    "*_test.py",
    "*_test.go",
    "*.test.ts",
    "*.test.tsx",
    "*.test.js",
    "*.test.jsx",
    "*.spec.ts",
    "*.spec.tsx",
    "*.spec.js",
    "*.spec.jsx",
    "tests/**",
    "**/tests/**",
    "__tests__/**",
    "**/__tests__/**",
]

ANTI_FLAKY_RULES: list[tuple[str, re.Pattern[str], str]] = [
    (
        "sleep-in-test",
        re.compile(r"\b(?:time\.sleep|asyncio\.sleep)\s*\(\s*(?!(?:0(?:\.0+)?|0\.0\d*|0\.10*)\s*\))"),
        "Hardcoded sleep >0.1s or variable sleep in test code; use event-driven wait/polling or `# verify: allow-sleep <reason>`.",
    ),
    (
        "wait-for-timeout",
        re.compile(r"\b(?:wait_for_timeout|waitForTimeout)\s*\("),
        "Hardcoded browser wait_for_timeout in test code; use auto-waiting locators or `# verify: allow-sleep <reason>`.",
    ),
    (
        "skipped-test-py",
        re.compile(r"(?:@pytest\.mark\.(?:skip|skipif|xfail)\b|\bpytest\.(?:skip|xfail)\s*\()"),
        "Skipped/xfailed test added; fix root cause or delete with documented reason (`# verify: allow-skip <reason>`).",
    ),
    (
        "skipped-or-only-test-js",
        re.compile(r"\b(?:it|test|describe)\.(?:skip|only|todo)\s*\("),
        "`.skip`/`.only`/`.todo` added in JS/TS test; fix root cause or delete with reason (`// verify: allow-skip <reason>`).",
    ),
    (
        "skipped-test-go",
        re.compile(r"\bt\.Skip(?:f|Now)?\s*\("),
        "`t.Skip` added in Go test; fix root cause or delete with reason (`// verify: allow-skip <reason>`).",
    ),
]

ALLOW_INLINE_RE = re.compile(r"(?:#|//)\s*verify:\s*allow-(?:sleep|skip|flaky)\b", re.IGNORECASE)

TRAILER_VERIFIED_RE = re.compile(r"^Verified:\s*(.+)$", re.MULTILINE)
TRAILER_SKIP_REASON_RE = re.compile(r"^Skip-Verify-Reason:\s*(.+)$", re.MULTILINE)


def _load_yaml_text(text: str) -> dict[str, Any]:
    """Lazily import PyYAML only when a YAML file is actually loaded."""
    if not text.strip():
        return {}
    import yaml  # noqa: PLC0415

    data = yaml.safe_load(text)
    return data if isinstance(data, dict) else {}


def load_global_config() -> dict[str, Any]:
    cfg = dict(DEFAULT_GLOBAL_CONFIG)
    if GLOBAL_CONFIG_PATH.is_file():
        user_cfg = _load_yaml_text(GLOBAL_CONFIG_PATH.read_text(encoding="utf-8"))
        cfg.update(user_cfg)
    return cfg


def run_git(repo: Path, args: list[str], check: bool = False, text: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=str(repo),
        capture_output=True,
        text=text,
        check=check,
    )


def find_repo_root(cwd: Path | None = None) -> Path | None:
    target = cwd or Path.cwd()
    res = run_git(target, ["rev-parse", "--show-toplevel"])
    if res.returncode != 0:
        return None
    return Path(res.stdout.strip()).resolve()


def get_repo_common_dir(repo: Path) -> Path:
    res = run_git(repo, ["rev-parse", "--git-common-dir"])
    if res.returncode != 0:
        return (repo / ".git").resolve()
    raw = Path(res.stdout.strip())
    return raw.resolve() if raw.is_absolute() else (repo / raw).resolve()


def compute_repo_id(repo: Path) -> str:
    common_dir = get_repo_common_dir(repo)
    digest = hashlib.sha256(str(common_dir).encode("utf-8")).hexdigest()[:12]
    safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "-", repo.name).strip("-") or "repo"
    return f"{safe_name}-{digest}"


def repo_state_dir(repo: Path) -> Path:
    return STATE_ROOT / "repos" / compute_repo_id(repo)


def parse_remote_host_and_owner(remote_url: str) -> tuple[str, str]:
    remote_url = remote_url.strip()
    if not remote_url:
        return "", ""
    # SCP-like syntax: git@github.com:owner/repo.git
    scp_match = re.match(r"^(?:[^@]+@)?([^:/]+):([^/]+)/.+", remote_url)
    if scp_match and "://" not in remote_url:
        return scp_match.group(1).lower(), scp_match.group(2).lower()
    parsed = urlparse(remote_url)
    host = (parsed.hostname or "").lower()
    parts = [p for p in parsed.path.strip("/").split("/") if p]
    owner = parts[0].lower() if parts else ""
    return host, owner


def detect_storage_mode(repo: Path, global_cfg: dict[str, Any]) -> str:
    """Return 'repo' for owned repos and 'local-overlay' for company/third-party repos."""
    overlay_dir = repo_state_dir(repo)
    if (overlay_dir / "config.yml").is_file():
        return "local-overlay"
    if (repo / ".verify" / "config.yml").is_file():
        return "repo"

    res = run_git(repo, ["remote", "get-url", "origin"])
    if res.returncode != 0 or not res.stdout.strip():
        return "repo"

    host, owner = parse_remote_host_and_owner(res.stdout.strip())
    overlay_domains = {d.lower() for d in global_cfg.get("local_overlay_domains", [])}
    owned_github = {o.lower() for o in global_cfg.get("owned_github_owners", [])}

    if host in overlay_domains:
        return "local-overlay"
    if host == "github.com" and owned_github and owner not in owned_github:
        return "local-overlay"
    return "repo"


def get_current_branch(repo: Path) -> str:
    res = run_git(repo, ["symbolic-ref", "--short", "HEAD"])
    if res.returncode == 0 and res.stdout.strip():
        return res.stdout.strip()
    return ""


def get_head_commit(repo: Path) -> str:
    res = run_git(repo, ["rev-parse", "--verify", "HEAD"])
    return res.stdout.strip() if res.returncode == 0 else "UNBORN"


def resolve_default_branch(repo: Path, explicit_base: str | None = None) -> str:
    if explicit_base:
        if run_git(repo, ["rev-parse", "--verify", explicit_base]).returncode == 0:
            return explicit_base
    sym = run_git(repo, ["symbolic-ref", "--short", "refs/remotes/origin/HEAD"])
    if sym.returncode == 0 and sym.stdout.strip():
        ref = sym.stdout.strip()
        if run_git(repo, ["rev-parse", "--verify", ref]).returncode == 0:
            return ref
    for candidate in ("main", "master", "origin/main", "origin/master"):
        if run_git(repo, ["rev-parse", "--verify", candidate]).returncode == 0:
            return candidate
    return "HEAD"


def is_on_default_branch(repo: Path, default_branch: str) -> bool:
    cur = get_current_branch(repo)
    if not cur:
        return True
    short_default = default_branch.split("/")[-1]
    return cur == short_default or cur in ("main", "master")


def git_show_text(repo: Path, ref: str, rel_path: str) -> str | None:
    if not ref or ref == "UNBORN":
        return None
    res = run_git(repo, ["show", f"{ref}:{rel_path}"])
    if res.returncode != 0:
        return None
    return res.stdout


def git_show_staged_bytes(repo: Path, rel_path: str) -> bytes | None:
    res = run_git(repo, ["show", f":{rel_path}"], text=False)
    if res.returncode != 0:
        return None
    return res.stdout


@dataclass
class RepoContext:
    repo: Path
    repo_id: str
    state_dir: Path
    storage_mode: str  # "repo" | "local-overlay"
    tier: int  # 1 | 2 | 3
    gate: str  # "off" | "observe" | "enforce"
    baseline_ref: str  # git ref or "local-overlay" or "working-tree-bootstrap"
    default_branch: str
    on_default_branch: bool
    config: dict[str, Any]
    global_config: dict[str, Any]
    bootstrapping: bool = False


def resolve_repo_context(repo: Path) -> RepoContext:
    global_cfg = load_global_config()
    repo_id = compute_repo_id(repo)
    s_dir = repo_state_dir(repo)
    storage_mode = detect_storage_mode(repo, global_cfg)
    default_branch = resolve_default_branch(repo)
    on_default = is_on_default_branch(repo, default_branch)

    if storage_mode == "local-overlay":
        cfg_file = s_dir / "config.yml"
        if cfg_file.is_file():
            cfg = _load_yaml_text(cfg_file.read_text(encoding="utf-8"))
            return RepoContext(
                repo=repo,
                repo_id=repo_id,
                state_dir=s_dir,
                storage_mode="local-overlay",
                tier=int(cfg.get("tier", 3)),
                gate=str(cfg.get("gate", "observe")),
                baseline_ref="local-overlay",
                default_branch=default_branch,
                on_default_branch=on_default,
                config=cfg,
                global_config=global_cfg,
            )
        return RepoContext(
            repo=repo,
            repo_id=repo_id,
            state_dir=s_dir,
            storage_mode="local-overlay",
            tier=3,
            gate="off",
            baseline_ref="local-overlay",
            default_branch=default_branch,
            on_default_branch=on_default,
            config={},
            global_config=global_cfg,
        )

    # Repo mode: resolve Trusted Baseline first!
    head = get_head_commit(repo)
    preferred_ref = "HEAD" if on_default else default_branch
    if preferred_ref == "HEAD" and head == "UNBORN":
        preferred_ref = ""

    baseline_text = git_show_text(repo, preferred_ref, ".verify/config.yml") if preferred_ref else None
    bootstrapping = False

    if baseline_text is not None:
        cfg = _load_yaml_text(baseline_text)
        explicit_base = cfg.get("base_branch")
        if explicit_base and not on_default:
            resolved_explicit = resolve_default_branch(repo, str(explicit_base))
            explicit_text = git_show_text(repo, resolved_explicit, ".verify/config.yml")
            if explicit_text is not None:
                preferred_ref = resolved_explicit
                cfg = _load_yaml_text(explicit_text)
        baseline_ref = preferred_ref
    else:
        # Initial onboarding bootstrap: no .verify/config.yml exists in baseline yet.
        wt_cfg = repo / ".verify" / "config.yml"
        if wt_cfg.is_file():
            cfg = _load_yaml_text(wt_cfg.read_text(encoding="utf-8"))
            baseline_ref = "working-tree-bootstrap"
            bootstrapping = True
        else:
            cfg = {}
            baseline_ref = preferred_ref or "UNBORN"

    tier = int(cfg.get("tier", 3)) if cfg else 3
    gate = str(cfg.get("gate", "observe" if tier in (1, 2) else "off"))

    return RepoContext(
        repo=repo,
        repo_id=repo_id,
        state_dir=s_dir,
        storage_mode="repo",
        tier=tier,
        gate=gate,
        baseline_ref=baseline_ref,
        default_branch=default_branch,
        on_default_branch=on_default,
        config=cfg,
        global_config=global_cfg,
        bootstrapping=bootstrapping,
    )


def read_baseline_asset(ctx: RepoContext, rel_path: str) -> str | None:
    """Read a verification asset from the Trusted Baseline (never from untrusted PR/worktree)."""
    if ctx.storage_mode == "local-overlay":
        name = rel_path.removeprefix(".verify/")
        candidate = ctx.state_dir / name
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8")
        alt = ctx.state_dir / rel_path
        if alt.is_file():
            return alt.read_text(encoding="utf-8")
        return None

    if ctx.bootstrapping:
        p = ctx.repo / rel_path
        return p.read_text(encoding="utf-8") if p.is_file() else None

    return git_show_text(ctx.repo, ctx.baseline_ref, rel_path)


def match_any_glob(path: str, patterns: list[str]) -> bool:
    norm = path.replace("\\", "/").lstrip("./")
    for pat in patterns:
        pat_norm = pat.replace("\\", "/").lstrip("./")
        if fnmatch.fnmatch(norm, pat_norm):
            return True
        if "**" in pat_norm:
            # Handle prefix/** matching both direct children and deep descendants
            prefix = pat_norm.replace("/**", "")
            if pat_norm.endswith("/**") and (norm == prefix or norm.startswith(prefix + "/")):
                return True
            regex_str = (
                "^"
                + re.escape(pat_norm)
                .replace(r"\*\*/", "(?:.+/)?")
                .replace(r"\*\*", ".*")
                .replace(r"\*", "[^/]*")
                .replace(r"\?", "[^/]")
                + "$"
            )
            if re.match(regex_str, norm):
                return True
        elif "/" not in pat_norm and fnmatch.fnmatch(Path(norm).name, pat_norm):
            return True
    return False


def get_asset_globs(ctx: RepoContext) -> list[str]:
    extra = ctx.config.get("protected_paths", []) or []
    return list(DEFAULT_ASSET_GLOBS) + [str(p) for p in extra]


def get_docs_only_globs(ctx: RepoContext) -> list[str]:
    custom = ctx.config.get("docs_only_globs")
    if isinstance(custom, list):
        return [str(p) for p in custom]
    return list(DEFAULT_DOCS_ONLY_GLOBS)


def is_git_state_operation_in_progress(repo: Path) -> str | None:
    """Return operation name if merge/rebase/cherry-pick/revert is active, else None."""
    res = run_git(repo, ["rev-parse", "--git-dir"])
    if res.returncode != 0:
        return None
    raw = Path(res.stdout.strip())
    git_dir = raw.resolve() if raw.is_absolute() else (repo / raw).resolve()
    checks = [
        ("merge", git_dir / "MERGE_HEAD"),
        ("rebase", git_dir / "rebase-merge"),
        ("rebase", git_dir / "rebase-apply"),
        ("rebase", git_dir / "REBASE_HEAD"),
        ("cherry-pick", git_dir / "CHERRY_PICK_HEAD"),
        ("revert", git_dir / "REVERT_HEAD"),
    ]
    for name, marker in checks:
        if marker.exists():
            return name
    return None


def get_staged_files(repo: Path) -> list[tuple[str, str]]:
    """Return list of (status, rel_path) for staged entries without rename collapsing."""
    res = run_git(repo, ["diff", "--cached", "--no-renames", "--name-status", "-z"])
    if res.returncode != 0 or not res.stdout:
        return []
    tokens = [t for t in res.stdout.split("\0") if t]
    out: list[tuple[str, str]] = []
    i = 0
    while i + 1 < len(tokens):
        out.append((tokens[i][0], tokens[i + 1]))
        i += 2
    return out


def get_dirty_tracked_files(repo: Path) -> set[str]:
    """Return paths of tracked files differing from HEAD (staged or unstaged)."""
    paths: set[str] = set()
    for args in (
        ["diff", "--cached", "--name-only", "-z"],
        ["diff", "--name-only", "-z"],
    ):
        res = run_git(repo, args)
        if res.returncode == 0 and res.stdout:
            for p in res.stdout.split("\0"):
                if p:
                    paths.add(p)
    return paths


def get_untracked_files(repo: Path) -> set[str]:
    res = run_git(repo, ["ls-files", "--others", "--exclude-standard", "-z"])
    if res.returncode != 0 or not res.stdout:
        return set()
    return {p for p in res.stdout.split("\0") if p}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def snapshot_worktree_state(ctx: RepoContext) -> dict[str, Any]:
    """Capture exact SHA-256 content hashes of all changed files at verification time."""
    repo = ctx.repo
    head = get_head_commit(repo)
    dirty_tracked = get_dirty_tracked_files(repo)
    untracked = get_untracked_files(repo)
    all_candidates = sorted(dirty_tracked | untracked)

    file_hashes: dict[str, str] = {}
    for rel in all_candidates:
        full = repo / rel
        if full.is_symlink():
            file_hashes[rel] = "SYMLINK:" + sha256_bytes(os.readlink(full).encode("utf-8"))
        elif full.is_file():
            file_hashes[rel] = sha256_bytes(full.read_bytes())
        else:
            file_hashes[rel] = "DELETED"

    docs_globs = get_docs_only_globs(ctx)
    dirty_non_doc_tracked = sorted(p for p in dirty_tracked if not match_any_glob(p, docs_globs))

    write_tree = run_git(repo, ["write-tree"])
    staged_tree = write_tree.stdout.strip() if write_tree.returncode == 0 else ""

    return {
        "head_commit": head,
        "staged_tree_hash": staged_tree,
        "file_hashes": file_hashes,
        "dirty_non_doc_tracked": dirty_non_doc_tracked,
    }


def receipt_matches_staged(ctx: RepoContext, receipt: dict[str, Any]) -> tuple[bool, str]:
    """Verify that a stored Verification Receipt strictly matches the currently staged commit."""
    head = get_head_commit(ctx.repo)
    if receipt.get("head_commit") != head:
        return False, f"HEAD changed since verification ({receipt.get('head_commit', '')[:8]} -> {head[:8]})"

    staged = get_staged_files(ctx.repo)
    if not staged:
        return False, "No staged changes"

    docs_globs = get_docs_only_globs(ctx)
    recorded_hashes: dict[str, str] = receipt.get("file_hashes", {})
    staged_non_doc_paths: set[str] = set()

    for status, rel in staged:
        if match_any_glob(rel, docs_globs):
            continue
        staged_non_doc_paths.add(rel)
        if status == "D":
            expected = recorded_hashes.get(rel)
            if expected != "DELETED":
                return False, f"Staged deletion '{rel}' was not present when verified"
            continue
        blob = git_show_staged_bytes(ctx.repo, rel)
        if blob is None:
            return False, f"Unable to read staged blob for '{rel}'"
        # Check if symlink in index (mode 120000)
        ls_res = run_git(ctx.repo, ["ls-files", "--stage", "--", rel])
        is_symlink = ls_res.returncode == 0 and ls_res.stdout.startswith("120000 ")
        staged_hash = ("SYMLINK:" + sha256_bytes(blob)) if is_symlink else sha256_bytes(blob)
        if recorded_hashes.get(rel) != staged_hash:
            return False, f"Staged file '{rel}' changed after verification"

    # Guard against partial staging of co-verified tracked changes:
    # every tracked non-doc file that was dirty during verification must either be staged now
    # or reverted back to HEAD.
    dirty_when_verified = set(receipt.get("dirty_non_doc_tracked", []))
    still_unstaged = {
        p for p in (dirty_when_verified - staged_non_doc_paths)
        if p in get_dirty_tracked_files(ctx.repo)
    }
    if still_unstaged:
        sample = ", ".join(sorted(still_unstaged)[:3])
        return False, f"Co-verified file(s) left unstaged ({sample}); stage them or re-verify staged subset"

    return True, "ok"


def receipts_dir(ctx: RepoContext) -> Path:
    d = ctx.state_dir / "receipts"
    d.mkdir(parents=True, exist_ok=True)
    return d


def write_receipt(ctx: RepoContext, kind: str, payload: dict[str, Any]) -> Path:
    """Write a receipt of kind 'smoke', 'full', or 'review'."""
    snap = snapshot_worktree_state(ctx)
    data = {
        "kind": kind,
        "repo_id": ctx.repo_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "baseline_ref": ctx.baseline_ref,
        **snap,
        **payload,
    }
    path = receipts_dir(ctx) / f"{kind}.json"
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def load_valid_receipt(ctx: RepoContext, kind: str) -> tuple[dict[str, Any] | None, str]:
    path = ctx.state_dir / "receipts" / f"{kind}.json"
    if not path.is_file():
        return None, f"no {kind} receipt found"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None, f"corrupted {kind} receipt"
    if not data.get("passed", False):
        return None, f"last {kind} receipt did not pass"
    ok, reason = receipt_matches_staged(ctx, data)
    if not ok:
        return None, f"{kind} receipt stale: {reason}"
    return data, "ok"


def append_audit_log(ctx: RepoContext, event: dict[str, Any]) -> None:
    ctx.state_dir.mkdir(parents=True, exist_ok=True)
    log_path = ctx.state_dir / "audit.jsonl"
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "repo": str(ctx.repo),
        "repo_id": ctx.repo_id,
        "tier": ctx.tier,
        "storage_mode": ctx.storage_mode,
        "gate": ctx.gate,
        "branch": get_current_branch(ctx.repo) or "DETACHED",
        "head": get_head_commit(ctx.repo),
        **event,
    }
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


@dataclass
class AuditFinding:
    code: str
    path: str
    line: int
    message: str


def run_static_audit(ctx: RepoContext, include_anti_flaky: bool = True) -> list[AuditFinding]:
    """Fast deterministic Static Check on staged changes only."""
    findings: list[AuditFinding] = []
    staged = get_staged_files(ctx.repo)
    if not staged:
        return findings

    # 1. Secret filename guard & staged syntax checks
    for status, rel in staged:
        if status == "D":
            continue
        if match_any_glob(rel, SECRET_FILENAME_PATTERNS) and not match_any_glob(rel, SECRET_ALLOWLIST_PATTERNS):
            findings.append(
                AuditFinding(
                    code="secret-file",
                    path=rel,
                    line=0,
                    message="Sensitive secret/env file is staged; unstage it before committing.",
                )
            )
            continue

        blob = git_show_staged_bytes(ctx.repo, rel)
        if blob is None:
            continue

        if rel.endswith(".py"):
            try:
                ast.parse(blob.decode("utf-8", errors="strict"), filename=rel)
            except (SyntaxError, UnicodeDecodeError) as exc:
                line = getattr(exc, "lineno", 0) or 0
                findings.append(AuditFinding("py-syntax", rel, line, f"Python syntax error: {exc}"))
        elif rel.endswith(".json"):
            try:
                json.loads(blob.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                line = getattr(exc, "lineno", 0) or 0
                findings.append(AuditFinding("json-syntax", rel, line, f"Invalid JSON: {exc}"))
        elif rel.endswith(".sh"):
            res = subprocess.run(["bash", "-n"], input=blob, capture_output=True)
            if res.returncode != 0:
                err = res.stderr.decode("utf-8", errors="replace").strip()
                findings.append(AuditFinding("sh-syntax", rel, 0, f"Shell syntax error: {err}"))
        elif rel.endswith(".go"):
            try:
                res = subprocess.run(["gofmt", "-e"], input=blob, capture_output=True)
                if res.returncode != 0:
                    err = res.stderr.decode("utf-8", errors="replace").strip()
                    findings.append(AuditFinding("go-syntax", rel, 0, f"Go syntax error: {err}"))
            except FileNotFoundError:
                pass

    # 2. Anti-flaky & anti-fake-green check on ADDED lines of staged test files (Tier 1/2)
    if include_anti_flaky and ctx.tier in (1, 2):
        test_files = [rel for status, rel in staged if status != "D" and match_any_glob(rel, TEST_FILE_PATTERNS)]
        if test_files:
            diff_res = run_git(ctx.repo, ["diff", "--cached", "-U0", "--", *test_files])
            if diff_res.returncode == 0:
                current_file = ""
                current_line = 0
                prev_added_line = ""
                for raw_line in diff_res.stdout.splitlines():
                    if raw_line.startswith("+++ b/"):
                        current_file = raw_line[6:]
                        prev_added_line = ""
                    elif raw_line.startswith("@@ "):
                        m = re.search(r"\+(\d+)", raw_line)
                        current_line = int(m.group(1)) if m else 0
                        prev_added_line = ""
                    elif raw_line.startswith("+") and not raw_line.startswith("+++"):
                        content = raw_line[1:]
                        if not ALLOW_INLINE_RE.search(content) and not ALLOW_INLINE_RE.search(prev_added_line):
                            for code, pattern, msg in ANTI_FLAKY_RULES:
                                if pattern.search(content):
                                    findings.append(AuditFinding(code, current_file, current_line, msg))
                        prev_added_line = content
                        current_line += 1

    return findings


def check_mixed_asset_commit(ctx: RepoContext) -> tuple[bool, list[str], list[str]]:
    """Return (is_violation, asset_files, code_files) for direct-on-main split-commit rule."""
    if ctx.storage_mode != "repo" or ctx.tier not in (1, 2) or ctx.bootstrapping:
        return False, [], []
    if not ctx.on_default_branch:
        return False, [], []

    staged = get_staged_files(ctx.repo)
    asset_globs = get_asset_globs(ctx)
    asset_files: list[str] = []
    other_files: list[str] = []
    for _, rel in staged:
        if match_any_glob(rel, asset_globs):
            asset_files.append(rel)
        else:
            other_files.append(rel)

    return bool(asset_files and other_files), asset_files, other_files


def classify_staged_scope(ctx: RepoContext) -> str:
    """Return 'empty', 'docs-only', 'asset-only', or 'code'."""
    staged = get_staged_files(ctx.repo)
    if not staged:
        return "empty"
    docs_globs = get_docs_only_globs(ctx)
    asset_globs = get_asset_globs(ctx)
    if all(match_any_glob(rel, asset_globs) for _, rel in staged):
        return "asset-only"
    if all(match_any_glob(rel, docs_globs) for _, rel in staged):
        return "docs-only"
    return "code"


def match_checklist(ctx: RepoContext, changed_files: list[str]) -> list[dict[str, Any]]:
    """Read checklist.yml from Trusted Baseline and return items triggered by changed_files."""
    raw = read_baseline_asset(ctx, ".verify/checklist.yml")
    if not raw:
        return []
    data = _load_yaml_text(raw)
    items = data.get("items", [])
    if not isinstance(items, list):
        return []

    matched: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        triggers = item.get("paths") or item.get("triggers") or []
        if isinstance(triggers, str):
            triggers = [triggers]
        hit_files = [f for f in changed_files if match_any_glob(f, [str(t) for t in triggers])]
        if hit_files:
            matched.append({**item, "matched_files": hit_files})
    return matched


def _blocks_file(ctx: RepoContext) -> Path:
    ctx.state_dir.mkdir(parents=True, exist_ok=True)
    return ctx.state_dir / "blocks.json"


def load_recent_blocks(ctx: RepoContext) -> list[float]:
    window = int(ctx.global_config.get("escape_hatch_window_seconds", 1800))
    now = time.time()
    branch = get_current_branch(ctx.repo) or "DETACHED"
    p = _blocks_file(ctx)
    if not p.is_file():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    entries = data.get(branch, [])
    return [float(ts) for ts in entries if now - float(ts) <= window]


def record_block(ctx: RepoContext) -> int:
    branch = get_current_branch(ctx.repo) or "DETACHED"
    p = _blocks_file(ctx)
    data: dict[str, Any] = {}
    if p.is_file():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {}
    recent = load_recent_blocks(ctx)
    recent.append(time.time())
    data[branch] = recent
    p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return len(recent)


def clear_blocks(ctx: RepoContext) -> None:
    branch = get_current_branch(ctx.repo) or "DETACHED"
    p = _blocks_file(ctx)
    if not p.is_file():
        return
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return
    if branch in data:
        data.pop(branch, None)
        p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def upsert_verified_trailer(commit_msg: str, stamp_value: str) -> str:
    """Insert or update `Verified: <stamp_value>` before Git's `#` comment block."""
    lines = commit_msg.splitlines()
    # Split off trailing git comment section (lines starting with #)
    comment_start = len(lines)
    for idx, line in enumerate(lines):
        if line.startswith("#"):
            comment_start = idx
            break
    body_lines = lines[:comment_start]
    comment_lines = lines[comment_start:]

    # Trim trailing blank lines in body
    while body_lines and not body_lines[-1].strip():
        body_lines.pop()

    # Replace existing Verified: trailer if already present
    replaced = False
    for idx in range(len(body_lines) - 1, -1, -1):
        if re.match(r"^Verified:\s*", body_lines[idx]):
            body_lines[idx] = f"Verified: {stamp_value}"
            replaced = True
            break

    if not replaced:
        # Add blank line before trailer block unless last line is already a Git trailer
        trailer_re = re.compile(r"^[A-Za-z][A-Za-z0-9-]+:\s+.+$")
        if body_lines and not trailer_re.match(body_lines[-1]):
            body_lines.append("")
        body_lines.append(f"Verified: {stamp_value}")

    out_lines = body_lines
    if comment_lines:
        out_lines = body_lines + [""] + comment_lines
    return "\n".join(out_lines) + "\n"


@dataclass
class GateDecision:
    allow: bool
    stamp: str
    mode: str
    reasons: list[str] = field(default_factory=list)
    used_escape_hatch: bool = False
    skip_reason: str = ""


def evaluate_commit_gate(ctx: RepoContext, commit_msg: str) -> GateDecision:
    """Evaluate Commit Gate rules for the currently staged changes."""
    # Allow git mechanical history operations (merge/rebase/cherry-pick/revert) without deadlocking
    git_op = is_git_state_operation_in_progress(ctx.repo)
    if git_op is not None:
        existing = TRAILER_VERIFIED_RE.search(commit_msg)
        stamp = existing.group(1).strip() if existing else f"{git_op}"
        return GateDecision(allow=True, stamp=stamp, mode=ctx.gate)

    scope = classify_staged_scope(ctx)
    if scope == "empty":
        # Preserve existing Verified trailer on message-only `git commit --amend`
        existing = TRAILER_VERIFIED_RE.search(commit_msg)
        stamp = existing.group(1).strip() if existing else "none"
        return GateDecision(allow=True, stamp=stamp, mode=ctx.gate)

    if ctx.tier == 3 or ctx.gate == "off":
        return GateDecision(allow=True, stamp="none", mode=ctx.gate)

    if scope == "docs-only":
        return GateDecision(allow=True, stamp="docs-only", mode=ctx.gate)

    if scope == "asset-only":
        return GateDecision(allow=True, stamp="asset-update", mode=ctx.gate)

    # Code commit on Tier 1 or Tier 2:
    full_r, full_err = load_valid_receipt(ctx, "full")
    smoke_r, smoke_err = load_valid_receipt(ctx, "smoke")
    review_r, review_err = load_valid_receipt(ctx, "review")

    has_smoke = full_r is not None or smoke_r is not None
    has_review = review_r is not None

    reasons: list[str] = []
    if not has_smoke:
        reasons.append(f"missing valid smoke/full receipt ({smoke_err})")
    if ctx.tier == 1 and not has_review:
        reasons.append(f"Tier 1 requires valid review receipt ({review_err})")

    # Build stamp from what actually passed
    parts: list[str] = []
    if full_r is not None:
        parts.append("full")
    elif smoke_r is not None:
        parts.append("smoke")
    if has_review:
        parts.append("review")
    stamp = ", ".join(parts) if parts else "none"

    if not reasons:
        clear_blocks(ctx)
        return GateDecision(allow=True, stamp=stamp, mode=ctx.gate)

    # Missing required verification
    skip_match = TRAILER_SKIP_REASON_RE.search(commit_msg)
    skip_reason = skip_match.group(1).strip() if skip_match else ""

    if ctx.gate == "observe":
        return GateDecision(
            allow=True,
            stamp=stamp,
            mode="observe",
            reasons=reasons,
            skip_reason=skip_reason,
        )

    # Enforce mode: check 2-block Deadlock Escape Hatch
    max_blocks = int(ctx.global_config.get("escape_hatch_max_blocks", 2))
    recent_blocks = load_recent_blocks(ctx)
    if len(recent_blocks) >= max_blocks:
        clear_blocks(ctx)
        return GateDecision(
            allow=True,
            stamp="skipped",
            mode="enforce",
            reasons=reasons,
            used_escape_hatch=True,
            skip_reason=skip_reason or "auto-escape-after-2-blocks",
        )

    block_num = record_block(ctx)
    reasons.append(
        f"blocked ({block_num}/{max_blocks} before deadlock escape hatch; run `dev-verify run smoke`"
        + (" and `/verify-review`" if ctx.tier == 1 else "")
        + ")"
    )
    return GateDecision(
        allow=False,
        stamp=stamp,
        mode="enforce",
        reasons=reasons,
        skip_reason=skip_reason,
    )
