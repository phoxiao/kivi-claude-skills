"""Real-git integration & unit tests for the dev-verify cross-agent protocol."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
CLI = TOOL_DIR / "dev_verify.py"
HOOKS_DIR = TOOL_DIR / "hooks"
sys.path.insert(0, str(TOOL_DIR))

import core  # noqa: E402


class DevVerifyRealGitTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="dev-verify-test-")
        self.root = Path(self._tmp.name)
        self.state_dir = self.root / "state"
        self.global_cfg = self.root / "global.yml"
        self.global_cfg.write_text(
            "local_overlay_domains:\n  - sc.supermap.com\nowned_github_owners:\n  - phoxiao\n",
            encoding="utf-8",
        )
        self.env = os.environ.copy()
        self.env["DEV_VERIFY_STATE_DIR"] = str(self.state_dir)
        self.env["DEV_VERIFY_GLOBAL_CONFIG"] = str(self.global_cfg)
        # Ensure test repos always use our exact hooks directory cleanly
        self.env["GIT_AUTHOR_NAME"] = "Test User"
        self.env["GIT_AUTHOR_EMAIL"] = "test@example.com"
        self.env["GIT_COMMITTER_NAME"] = "Test User"
        self.env["GIT_COMMITTER_EMAIL"] = "test@example.com"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run(self, repo: Path, cmd: list[str], check: bool = False) -> subprocess.CompletedProcess:
        return subprocess.run(
            cmd,
            cwd=str(repo),
            env=self.env,
            capture_output=True,
            text=True,
            check=check,
        )

    def _git(self, repo: Path, *args: str, check: bool = False) -> subprocess.CompletedProcess:
        return self._run(repo, ["git", *args], check=check)

    def _cli(self, repo: Path, *args: str, check: bool = False) -> subprocess.CompletedProcess:
        return self._run(repo, [sys.executable, str(CLI), *args], check=check)

    def _make_repo(self, name: str, remote: str | None = None) -> Path:
        repo = self.root / name
        repo.mkdir(parents=True)
        self._git(repo, "init", "-b", "main", check=True)
        self._git(repo, "config", "core.hooksPath", str(HOOKS_DIR), check=True)
        if remote:
            self._git(repo, "remote", "add", "origin", remote, check=True)
        (repo / "README.md").write_text("# Hello\n", encoding="utf-8")
        self._git(repo, "add", "README.md", check=True)
        self._git(repo, "commit", "-m", "chore: initial commit", check=True)
        return repo

    def _commit_assets(self, repo: Path, tier: int, gate: str, smoke_cmd: str = "true") -> None:
        res = self._cli(repo, "init", "--tier", str(tier), "--gate", gate, "--smoke-cmd", smoke_cmd)
        self.assertEqual(res.returncode, 0, res.stderr)
        self._git(repo, "add", ".verify", "REVIEW.md", ".agents", ".claude", ".qoder", check=True)
        c = self._git(repo, "commit", "-m", f"chore(verify): init tier {tier} {gate}")
        self.assertEqual(c.returncode, 0, c.stderr)

    def test_tier3_default_stamps_none_and_blocks_secret_file(self) -> None:
        repo = self._make_repo("tier3-repo")
        (repo / "app.py").write_text("x = 1\n", encoding="utf-8")
        self._git(repo, "add", "app.py", check=True)
        res = self._git(repo, "commit", "-m", "feat: add app")
        self.assertEqual(res.returncode, 0, res.stderr)
        msg = self._git(repo, "log", "-1", "--pretty=%B", check=True).stdout
        self.assertIn("Verified: none", msg)

        # Staging .env must always be blocked even on Tier 3
        (repo / ".env").write_text("SECRET=123\n", encoding="utf-8")
        self._git(repo, "add", "-f", ".env", check=True)
        blocked = self._git(repo, "commit", "-m", "chore: leak secret")
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("secret-file", blocked.stderr)
        self._git(repo, "reset", "HEAD", ".env", check=True)

        # .env.example must be allowed
        (repo / ".env.example").write_text("SECRET=\n", encoding="utf-8")
        self._git(repo, "add", ".env.example", check=True)
        ok = self._git(repo, "commit", "-m", "chore: add env example")
        self.assertEqual(ok.returncode, 0, ok.stderr)

    def test_local_overlay_zero_intrusion_for_company_and_third_party_repos(self) -> None:
        company = self._make_repo("company-app", remote="http://sc.supermap.com/team/cube.git")
        oss = self._make_repo("oss-lib", remote="git@github.com:langfuse/langfuse.git")

        for repo in (company, oss):
            init_res = self._cli(repo, "init", "--tier", "2", "--gate", "enforce", "--smoke-cmd", "true")
            self.assertEqual(init_res.returncode, 0, init_res.stderr)
            # Zero files added to repo working tree!
            self.assertFalse((repo / ".verify").exists())
            self.assertFalse((repo / "REVIEW.md").exists())
            self.assertFalse((repo / ".qoder").exists())
            self.assertEqual(self._git(repo, "status", "--short", check=True).stdout.strip(), "")

        # Enforce gate still works on company repo via Local-Overlay
        (company / "main.py").write_text("print('hi')\n", encoding="utf-8")
        self._git(company, "add", "main.py", check=True)
        blocked = self._git(company, "commit", "-m", "feat: unverified change")
        self.assertNotEqual(blocked.returncode, 0)

        run_ok = self._cli(company, "run", "smoke")
        self.assertEqual(run_ok.returncode, 0, run_ok.stderr)
        committed = self._git(company, "commit", "-m", "feat: verified change")
        self.assertEqual(committed.returncode, 0, committed.stderr)
        # Zero trailer pollution in commit message!
        msg = self._git(company, "log", "-1", "--pretty=%B", check=True).stdout
        self.assertNotIn("Verified:", msg)

    def test_chained_local_hooks_run_before_global_gate(self) -> None:
        repo = self._make_repo("chained-hooks")
        marker = repo / ".local_hook_ran"
        local_pre = repo / ".git" / "hooks" / "pre-commit"
        local_pre.write_text(f"#!/usr/bin/env bash\necho ran > '{marker}'\n", encoding="utf-8")
        local_pre.chmod(0o755)

        husky_dir = repo / ".husky"
        husky_dir.mkdir()
        husky_marker = repo / ".husky_hook_ran"
        husky_pre = husky_dir / "pre-commit"
        husky_pre.write_text(f"#!/usr/bin/env bash\necho husky > '{husky_marker}'\n", encoding="utf-8")
        husky_pre.chmod(0o755)

        githooks_dir = repo / ".githooks"
        githooks_dir.mkdir()
        githooks_pre_marker = repo / ".githooks_pre_ran"
        githooks_pre = githooks_dir / "pre-commit"
        githooks_pre.write_text(f"#!/usr/bin/env bash\necho githooks-pre > '{githooks_pre_marker}'\n", encoding="utf-8")
        githooks_pre.chmod(0o755)

        githooks_msg_marker = repo / ".githooks_msg_ran"
        githooks_msg = githooks_dir / "commit-msg"
        githooks_msg.write_text(
            f"#!/usr/bin/env bash\necho \"$1\" > '{githooks_msg_marker}'\n",
            encoding="utf-8",
        )
        githooks_msg.chmod(0o755)

        (repo / "a.txt").write_text("hello\n", encoding="utf-8")
        self._git(repo, "add", "a.txt", check=True)
        res = self._git(repo, "commit", "-m", "feat: test chaining")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue(marker.is_file())
        self.assertTrue(husky_marker.is_file())
        self.assertTrue(githooks_pre_marker.is_file())
        self.assertTrue(githooks_msg_marker.is_file())
        self.assertIn("COMMIT_EDITMSG", githooks_msg_marker.read_text(encoding="utf-8"))

        # Failing .githooks/pre-commit must block commit before dev-verify passes it
        githooks_pre.write_text("#!/usr/bin/env bash\necho blocked-by-githooks >&2\nexit 1\n", encoding="utf-8")
        githooks_pre.chmod(0o755)
        (repo / "b.txt").write_text("world\n", encoding="utf-8")
        self._git(repo, "add", "b.txt", check=True)
        blocked = self._git(repo, "commit", "-m", "feat: blocked by githooks")
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("blocked-by-githooks", blocked.stderr)

    def test_tier2_receipt_binding_pre_stage_post_edit_and_partial_stage(self) -> None:
        repo = self._make_repo("tier2-enforce")
        self._commit_assets(repo, tier=2, gate="enforce", smoke_cmd="true")

        # 1. Run smoke BEFORE git add -> stage -> commit succeeds!
        (repo / "app.py").write_text("def f(): return 1\n", encoding="utf-8")
        self.assertEqual(self._cli(repo, "run", "smoke").returncode, 0)
        self._git(repo, "add", "app.py", check=True)
        ok = self._git(repo, "commit", "-m", "feat: add f")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn("Verified: smoke", self._git(repo, "log", "-1", "--pretty=%B", check=True).stdout)

        # 2. Edit AFTER smoke invalidates receipt -> BLOCKED
        (repo / "app.py").write_text("def f(): return 2\n", encoding="utf-8")
        self.assertEqual(self._cli(repo, "run", "smoke").returncode, 0)
        (repo / "app.py").write_text("def f(): return 3\n", encoding="utf-8")
        self._git(repo, "add", "app.py", check=True)
        stale = self._git(repo, "commit", "-m", "feat: stale edit")
        self.assertNotEqual(stale.returncode, 0)
        self.assertIn("changed after verification", stale.stderr)

        # 3. Partial staging of co-verified tracked changes -> BLOCKED
        (repo / "b.py").write_text("B = 1\n", encoding="utf-8")
        self._git(repo, "add", "app.py", "b.py", check=True)
        self.assertEqual(self._cli(repo, "run", "smoke").returncode, 0)
        self.assertEqual(self._git(repo, "commit", "-m", "feat: add b").returncode, 0)

        (repo / "app.py").write_text("def f(): return 4\n", encoding="utf-8")
        (repo / "b.py").write_text("B = 2\n", encoding="utf-8")
        self.assertEqual(self._cli(repo, "run", "smoke").returncode, 0)
        self._git(repo, "add", "app.py", check=True)  # leave b.py unstaged!
        partial = self._git(repo, "commit", "-m", "feat: partial stage")
        self.assertNotEqual(partial.returncode, 0)
        self.assertIn("Co-verified file(s) left unstaged", partial.stderr)

    def test_tier1_requires_smoke_and_review_and_docs_only_exempt(self) -> None:
        repo = self._make_repo("tier1-enforce")
        self._commit_assets(repo, tier=1, gate="enforce", smoke_cmd="true")

        # Docs-only commit succeeds without smoke/review
        (repo / "README.md").write_text("# Updated\n", encoding="utf-8")
        self._git(repo, "add", "README.md", check=True)
        doc_res = self._git(repo, "commit", "-m", "docs: update readme")
        self.assertEqual(doc_res.returncode, 0, doc_res.stderr)
        self.assertIn("Verified: docs-only", self._git(repo, "log", "-1", "--pretty=%B", check=True).stdout)

        # Code change: smoke alone is blocked in Tier 1
        (repo / "svc.py").write_text("VALUE = 1\n", encoding="utf-8")
        self._git(repo, "add", "svc.py", check=True)
        self.assertEqual(self._cli(repo, "run", "smoke").returncode, 0)
        no_rev = self._git(repo, "commit", "-m", "feat: add svc")
        self.assertNotEqual(no_rev.returncode, 0)
        self.assertIn("Tier 1 requires valid review receipt", no_rev.stderr)

        # Failed review (Important=1) still blocked
        fail_rev = self._cli(repo, "record-review", "--verdict", "fail", "--important", "1", "--round", "1")
        self.assertNotEqual(fail_rev.returncode, 0)
        still_blocked = self._git(repo, "commit", "-m", "feat: add svc")
        self.assertNotEqual(still_blocked.returncode, 0)

        # Passing review (Important=0, Nit=2) allows commit with Verified: smoke, review
        pass_rev = self._cli(repo, "record-review", "--verdict", "pass", "--important", "0", "--nit", "2", "--round", "2")
        self.assertEqual(pass_rev.returncode, 0, pass_rev.stderr)
        ok = self._git(repo, "commit", "-m", "feat: add svc")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn("Verified: smoke, review", self._git(repo, "log", "-1", "--pretty=%B", check=True).stdout)

    def test_deadlock_escape_hatch_allows_third_attempt(self) -> None:
        repo = self._make_repo("escape-hatch")
        self._commit_assets(repo, tier=2, gate="enforce", smoke_cmd="true")

        (repo / "hotfix.py").write_text("FIX = True\n", encoding="utf-8")
        self._git(repo, "add", "hotfix.py", check=True)

        b1 = self._git(repo, "commit", "-m", "fix: attempt 1")
        self.assertNotEqual(b1.returncode, 0)
        b2 = self._git(repo, "commit", "-m", "fix: attempt 2")
        self.assertNotEqual(b2.returncode, 0)

        # 3rd attempt escapes deadlock with Verified: skipped
        b3 = self._git(repo, "commit", "-m", "fix: attempt 3\n\nSkip-Verify-Reason: db outage")
        self.assertEqual(b3.returncode, 0, b3.stderr)
        msg = self._git(repo, "log", "-1", "--pretty=%B", check=True).stdout
        self.assertIn("Verified: skipped", msg)

    def test_trusted_baseline_prevents_self_weakening_on_branch_and_main(self) -> None:
        repo = self._make_repo("tamper-proof")
        self._commit_assets(repo, tier=2, gate="enforce", smoke_cmd="true")

        # 1. Direct on main: mixed production code + Verification Asset is BLOCKED
        (repo / "app.py").write_text("A = 1\n", encoding="utf-8")
        (repo / "REVIEW.md").write_text("# Weakened\n", encoding="utf-8")
        self._git(repo, "add", "app.py", "REVIEW.md", check=True)
        mixed = self._git(repo, "commit", "-m", "feat: sneak rule change")
        self.assertNotEqual(mixed.returncode, 0)
        self.assertIn("Mixed commit on default branch", mixed.stderr)

        # Asset-only commit on main succeeds with Verified: asset-update
        self._git(repo, "reset", "HEAD", "app.py", check=True)
        asset_only = self._git(repo, "commit", "-m", "chore(verify): update review rules")
        self.assertEqual(asset_only.returncode, 0, asset_only.stderr)
        self.assertIn("Verified: asset-update", self._git(repo, "log", "-1", "--pretty=%B", check=True).stdout)
        (repo / "app.py").unlink()

        # 2. Feature branch: weakening .verify/config.yml to gate: off is IGNORED (reads from main!)
        self._git(repo, "checkout", "-b", "feat/bypass-attempt", check=True)
        (repo / ".verify" / "config.yml").write_text("tier: 2\ngate: off\ncommands:\n  smoke: 'true'\n", encoding="utf-8")
        (repo / "evil.py").write_text("EVIL = 1\n", encoding="utf-8")
        self._git(repo, "add", ".verify/config.yml", "evil.py", check=True)
        blocked = self._git(repo, "commit", "-m", "feat: try bypassing gate")
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("missing valid smoke/full receipt", blocked.stderr)

    def test_anti_flaky_diff_audit_and_allow_comment(self) -> None:
        repo = self._make_repo("anti-flaky")
        self._commit_assets(repo, tier=2, gate="enforce", smoke_cmd="true")

        tests_dir = repo / "tests"
        tests_dir.mkdir()
        (tests_dir / "test_sample.py").write_text(
            "import time\ndef test_bad():\n    time.sleep(2)\n    assert True\n",  # verify: allow-sleep test fixture
            encoding="utf-8",
        )
        self._git(repo, "add", "tests/test_sample.py", check=True)
        blocked = self._git(repo, "commit", "-m", "test: add flaky sleep")
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("sleep-in-test", blocked.stderr)

        # Short polling sleep <= 0.1s is allowed without pragma
        (tests_dir / "test_sample.py").write_text(
            "import time\ndef test_poll():\n    time.sleep(0.1)\n    assert True\n",  # verify: allow-sleep test fixture
            encoding="utf-8",
        )
        self._git(repo, "add", "tests/test_sample.py", check=True)
        self.assertEqual(self._cli(repo, "run", "smoke").returncode, 0)
        poll_ok = self._git(repo, "commit", "-m", "test: allow <=0.1s poll sleep")
        self.assertEqual(poll_ok.returncode, 0, poll_ok.stderr)

        # Explicit allow-sleep comment is permitted for >0.1s
        (tests_dir / "test_sample.py").write_text(
            "import time\ndef test_ttl():\n    time.sleep(2)  # verify: allow-sleep testing 2s TTL expiry\n    assert True\n",
            encoding="utf-8",
        )
        self._git(repo, "add", "tests/test_sample.py", check=True)
        self.assertEqual(self._cli(repo, "run", "smoke").returncode, 0)
        ok = self._git(repo, "commit", "-m", "test: allow documented ttl sleep")
        self.assertEqual(ok.returncode, 0, ok.stderr)

    def test_adversarial_regressions_cmd_override_rename_amend_and_precommit_args(self) -> None:
        repo = self._make_repo("adversarial-regressions")
        self._commit_assets(repo, tier=2, gate="enforce", smoke_cmd="true")

        # 1. --cmd override must be rejected on Tier 1/2 (cannot mint fake receipt with --cmd true)
        (repo / "x.py").write_text("X = 1\n", encoding="utf-8")
        override = self._cli(repo, "run", "smoke", "--cmd", "true")
        self.assertNotEqual(override.returncode, 0)
        self.assertIn("forbidden on Tier 2", override.stderr)

        # 2. git mv REVIEW.md + code edit on main must STILL be blocked as mixed commit (--no-renames)
        self._git(repo, "mv", "REVIEW.md", "REVIEW_MOVED.md", check=True)
        self._git(repo, "add", "x.py", check=True)
        mixed_mv = self._git(repo, "commit", "-m", "feat: rename review while editing code")
        self.assertNotEqual(mixed_mv.returncode, 0)
        self.assertIn("Mixed commit on default branch", mixed_mv.stderr)
        self._git(repo, "reset", "--hard", "HEAD", check=True)

        # 3. Message-only `git commit --amend` preserves existing Verified: smoke trailer
        (repo / "y.py").write_text("Y = 1\n", encoding="utf-8")
        self._git(repo, "add", "y.py", check=True)
        self.assertEqual(self._cli(repo, "run", "smoke").returncode, 0)
        self.assertEqual(self._git(repo, "commit", "-m", "feat: add y").returncode, 0)
        self.assertIn("Verified: smoke", self._git(repo, "log", "-1", "--pretty=%B", check=True).stdout)

        amend = self._git(repo, "commit", "--amend", "-m", "feat: add y (fixed typo)\n\nVerified: smoke")
        self.assertEqual(amend.returncode, 0, amend.stderr)
        self.assertIn("Verified: smoke", self._git(repo, "log", "-1", "--pretty=%B", check=True).stdout)

        # 4. Chained pre-commit hook receives 0 bogus arguments (not its own filename!)
        arg_log = repo / ".precommit_argc"
        local_pre = repo / ".git" / "hooks" / "pre-commit"
        local_pre.write_text(f"#!/usr/bin/env bash\necho $# > '{arg_log}'\n", encoding="utf-8")
        local_pre.chmod(0o755)
        (repo / "README.md").write_text("# Arg check\n", encoding="utf-8")
        self._git(repo, "add", "README.md", check=True)
        self.assertEqual(self._git(repo, "commit", "-m", "docs: check argc").returncode, 0)
        self.assertEqual(arg_log.read_text(encoding="utf-8").strip(), "0")

    def test_checklist_matcher_and_retro_and_trailer_comments(self) -> None:
        repo = self._make_repo("checklist-retro")
        self._commit_assets(repo, tier=2, gate="observe", smoke_cmd="true")

        (repo / "src").mkdir()
        (repo / "src" / "parser.py").write_text("def parse(x): return x\n", encoding="utf-8")
        self._git(repo, "add", "src/parser.py", check=True)
        chk = self._cli(repo, "checklist", "--staged", "--json")
        self.assertEqual(chk.returncode, 0, chk.stderr)
        data = json.loads(chk.stdout)
        ids = [m["id"] for m in data["matched"]]
        self.assertIn("property-test-invariants", ids)

        # Commit in observe mode succeeds with warning and logs audit
        obs = self._git(repo, "commit", "-m", "feat: add parser")
        self.assertEqual(obs.returncode, 0, obs.stderr)
        self.assertIn("WOULD BLOCK", obs.stderr)

        retro = self._cli(repo, "retro", "--since", "7 days ago")
        self.assertEqual(retro.returncode, 0, retro.stderr)
        self.assertIn("observe_would_block=1", retro.stdout)

        # Unit test trailer insertion before # git comment lines and idempotent replacement
        raw = "feat: hello\n\n# Please enter the commit message\n# On branch main\n"
        stamped = core.upsert_verified_trailer(raw, "smoke")
        self.assertTrue(stamped.index("Verified: smoke") < stamped.index("# Please enter"))
        restamped = core.upsert_verified_trailer(stamped, "smoke, review")
        self.assertEqual(restamped.count("Verified:"), 1)
        self.assertIn("Verified: smoke, review", restamped)

    def test_qoder_skill_symlink_and_asset_protection(self) -> None:
        repo = self._make_repo("qoder-compat")
        self._commit_assets(repo, tier=2, gate="enforce", smoke_cmd="true")

        # Repo Mode init creates .qoder/skills/verify -> ../../.agents/skills/verify
        qoder_link = repo / ".qoder" / "skills" / "verify"
        self.assertTrue(qoder_link.is_symlink())
        self.assertEqual(os.readlink(qoder_link), "../../.agents/skills/verify")
        self.assertTrue((qoder_link / "SKILL.md").is_file())
        self.assertEqual(
            (qoder_link / "SKILL.md").read_text(encoding="utf-8"),
            (repo / ".agents" / "skills" / "verify" / "SKILL.md").read_text(encoding="utf-8"),
        )

        # Tampering with .qoder/skills/verify symlink alongside production code on main is BLOCKED
        qoder_link.unlink()
        qoder_link.symlink_to("../../.agents/skills/other")
        (repo / "app.py").write_text("X = 1\n", encoding="utf-8")
        self._git(repo, "add", ".qoder/skills/verify", "app.py", check=True)
        mixed = self._git(repo, "commit", "-m", "feat: mix qoder verify skill and code")
        self.assertNotEqual(mixed.returncode, 0)
        self.assertIn("Mixed commit on default branch", mixed.stderr)


if __name__ == "__main__":
    unittest.main()
