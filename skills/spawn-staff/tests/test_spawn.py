import json
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SPAWN = os.path.join(HERE, "..", "scripts", "spawn.sh")

FAKE = """#!/usr/bin/env bash
if [ -n "${FAKE_HERDR_RM:-}" ]; then rm -rf "$FAKE_HERDR_RM"; fi
for a in "$@"; do printf '%s\\n' "$a" >> "$HOME/herdr.log"; done
printf '%s' "${FAKE_HERDR_OUT:-{\\"space\\":\\"s1\\",\\"tab\\":\\"b1\\",\\"terminal\\":\\"t9\\"}}"
exit "${FAKE_HERDR_CODE:-0}"
"""


class SpawnTest(unittest.TestCase):
    def setUp(self):
        self.home = os.path.realpath(tempfile.mkdtemp())
        self.fake = os.path.join(self.home, "fake-herdr-app")
        with open(self.fake, "w") as f:
            f.write(FAKE)
        os.chmod(self.fake, 0o755)
        self.env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": self.home,
            "SPAWN_STAFF_HERDR_APP": self.fake,
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
            "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
        }
        self.proj = os.path.join(self.home, "src", "proj")
        os.makedirs(os.path.join(self.proj, "sub"))
        self.git("init", "-q", "-b", "main")
        with open(os.path.join(self.proj, "sub", "f.txt"), "w") as f:
            f.write("x\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "init")
        self.head = self.git("rev-parse", "HEAD")
        self.handoff = os.path.join(self.home, "handoff.md")
        with open(self.handoff, "w") as f:
            f.write("---\nname: x\n---\n## 목표\nhi\n")
        self.log = os.path.join(self.home, "herdr.log")
        self.staff = os.path.join(self.home, ".claude", "staff", "a")
        self.cj = os.path.join(self.home, ".claude.json")
        self.wt = os.path.join(self.home, ".herdr", "worktrees", "proj", "feature-a")

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def git(self, *args):
        r = subprocess.run(["git", "-C", self.proj] + list(args), env=self.env,
                           capture_output=True, text=True, check=True)
        return r.stdout.strip()

    def run_spawn(self, *extra, branch="feature/a", repo=None, env=None):
        args = [SPAWN, "--repo", repo or self.proj, "--name", "a", "--branch", branch,
                "--handoff-file", self.handoff] + list(extra)
        e = dict(self.env)
        e.update(env or {})
        r = subprocess.run(args, env=e, capture_output=True, text=True)
        self.assertEqual(r.stderr, "", r.stderr)
        return r.returncode, json.loads(r.stdout)

    def branch_exists(self, b):
        return subprocess.run(["git", "-C", self.proj, "show-ref", "--verify", "--quiet",
                               "refs/heads/" + b], env=self.env).returncode == 0

    def trust_entries(self):
        if not os.path.exists(self.cj):
            return {}
        with open(self.cj) as f:
            return json.load(f).get("projects", {})

    def assert_rolled_back(self, branch="feature/a"):
        self.assertFalse(os.path.exists(self.wt))
        self.assertNotIn(self.wt, self.git("worktree", "list", "--porcelain"))
        self.assertFalse(self.branch_exists(branch))
        self.assertFalse(os.path.exists(self.staff))
        self.assertNotIn(self.wt, self.trust_entries())

    def test_dry_run_creates_nothing(self):
        code, out = self.run_spawn("--dry-run")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["worktree"], self.wt)
        self.assertIn("--focus", out["argv"])
        self.assertIn("false", out["argv"])
        self.assertIn('["claude","--dangerously-skip-permissions"]', out["argv"])
        self.assertNotIn("--name", out["argv"])
        self.assertNotIn("space", out)
        self.assertNotIn("tab", out)
        self.assertNotIn("terminal", out)
        self.assertFalse(os.path.exists(self.wt))
        self.assertFalse(os.path.exists(self.staff))
        self.assertFalse(os.path.exists(self.cj))
        self.assertFalse(os.path.exists(self.log))
        self.assertFalse(self.branch_exists("feature/a"))

    def test_success(self):
        code, out = self.run_spawn("--manager", "t2")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["worktree"], self.wt)
        self.assertEqual(out["terminal"], "t9")
        self.assertEqual(out["space"], "s1")
        self.assertEqual(out["tab"], "b1")
        self.assertNotIn("pane", out)
        self.assertTrue(out["created_branch"])
        self.assertFalse(out["dirty"])
        self.assertEqual(out["staff_dir"], self.staff)
        self.assertEqual(subprocess.run(["git", "-C", self.wt, "branch", "--show-current"],
                                        capture_output=True, text=True).stdout.strip(),
                         "feature/a")
        with open(os.path.join(self.staff, "HANDOFF.md")) as f:
            front = f.read().split("---")[1]
        self.assertIn("worktree: %s\n" % self.wt, front)
        self.assertIn("branch: feature/a\n", front)
        self.assertIn("base_commit: %s\n" % self.head, front)
        self.assertIn("manager: t2\n", front)
        self.assertIn("name: a\n", front)
        self.assertIn("created_at: ", front)
        with open(os.path.join(self.staff, "staff.json")) as f:
            sj = json.load(f)
        self.assertEqual(sj["staff_address"], "t9")
        self.assertEqual(sj["space"], "s1")
        self.assertEqual(sj["status"], "starting")
        self.assertEqual(sj["manager"], "t2")
        self.assertEqual(sj["worktree"], self.wt)
        self.assertEqual(self.trust_entries()[self.wt], {"hasTrustDialogAccepted": True})
        with open(self.log) as f:
            argv = f.read().split("\n")
        self.assertEqual(argv[:2], ["do", "space.new"])
        self.assertIn("--tab", argv)
        self.assertEqual(argv[argv.index("--tab") + 1], "a")
        self.assertEqual(argv[argv.index("--folder") + 1], self.wt)
        task = "\n".join(argv[argv.index("--task") + 1:argv.index("--focus")])
        self.assertIn("hc send t2", task)
        self.assertEqual(argv[argv.index("--task") + 2], "--focus")
        self.assertIn(os.path.join(self.staff, "HANDOFF.md"), task)
        self.assertNotIn("--name", argv)

    def test_existing_branch_checked_out(self):
        self.git("branch", "b")
        code, out = self.run_spawn(branch="b")
        self.assertEqual(code, 0, out)
        self.assertFalse(out["created_branch"])

    def test_existing_branch_base_commit_is_branch_tip(self):
        self.git("checkout", "-q", "-b", "b")
        with open(os.path.join(self.proj, "b.txt"), "w") as f:
            f.write("b\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "b")
        tip = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "main")
        self.assertNotEqual(tip, self.head)
        code, out = self.run_spawn("--dry-run", branch="b")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["base_commit"], tip)
        code, out = self.run_spawn(branch="b")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["base_commit"], tip)
        with open(os.path.join(self.staff, "HANDOFF.md")) as f:
            self.assertIn("base_commit: %s\n" % tip, f.read().split("---")[1])
        with open(os.path.join(self.staff, "staff.json")) as f:
            self.assertEqual(json.load(f)["base_commit"], tip)

    def test_branch_in_use_rolls_back(self):
        code, out = self.run_spawn(branch="main")
        self.assertEqual(code, 3, out)
        self.assertEqual(out["error"], "git_failed")
        self.assertIn("cmd", out)
        self.assertIn("stderr", out)
        self.assertTrue(self.branch_exists("main"))
        self.assertFalse(os.path.exists(self.staff))
        self.assertNotIn(os.path.join(self.home, ".herdr", "worktrees", "proj", "main"),
                         self.trust_entries())
        self.assertFalse(os.path.exists(self.log))

    def test_herdr_failure_rolls_back(self):
        for code_env in ("1", "0"):
            with self.subTest(code=code_env):
                code, out = self.run_spawn(env={"FAKE_HERDR_OUT": '{"error":"boom"}',
                                                "FAKE_HERDR_CODE": code_env})
                self.assertEqual(code, 3, out)
                self.assertEqual(out["error"], "herdr_failed")
                self.assertIn("cmd", out)
                self.assertIn("stderr", out)
                self.assertNotIn("warnings", out)
                self.assert_rolled_back()

    def test_herdr_missing_terminal_rolls_back(self):
        code, out = self.run_spawn(env={"FAKE_HERDR_OUT": "not json"})
        self.assertEqual(code, 3, out)
        self.assertEqual(out["error"], "herdr_failed")
        self.assert_rolled_back()

    def test_failing_undo_step_is_warning(self):
        code, out = self.run_spawn(env={"FAKE_HERDR_CODE": "1", "FAKE_HERDR_RM": self.staff})
        self.assertEqual(code, 3, out)
        self.assertEqual(out["error"], "herdr_failed")
        self.assertEqual(len(out["warnings"]), 1, out)
        self.assertEqual(out["warnings"][0]["error"], "rollback_failed")
        self.assert_rolled_back()

    def test_name_taken(self):
        os.makedirs(self.staff)
        code, out = self.run_spawn()
        self.assertEqual(code, 2, out)
        self.assertEqual(out["error"], "name_taken")
        self.assertFalse(os.path.exists(self.wt))
        self.assertFalse(self.branch_exists("feature/a"))
        self.assertFalse(os.path.exists(self.cj))
        self.assertEqual(os.listdir(self.staff), [])

    def test_worktree_exists(self):
        os.makedirs(self.wt)
        code, out = self.run_spawn()
        self.assertEqual(code, 2, out)
        self.assertEqual(out["error"], "worktree_exists")
        self.assertFalse(self.branch_exists("feature/a"))
        self.assertFalse(os.path.exists(self.staff))

    def test_invalid_claude_json(self):
        with open(self.cj, "w") as f:
            f.write("{oops")
        code, out = self.run_spawn()
        self.assertEqual(code, 2, out)
        self.assertEqual(out["error"], "claude_json_invalid")
        self.assertFalse(os.path.exists(self.wt))
        self.assertNotIn(self.wt, self.git("worktree", "list", "--porcelain"))
        self.assertFalse(self.branch_exists("feature/a"))
        self.assertFalse(os.path.exists(self.staff))
        with open(self.cj) as f:
            self.assertEqual(f.read(), "{oops")

    def test_repo_subdir(self):
        code, out = self.run_spawn(repo=os.path.join(self.proj, "sub"))
        self.assertEqual(code, 0, out)
        self.assertEqual(out["worktree"], self.wt)
        self.assertEqual(out["repo"], self.proj)

    def test_dirty_reported(self):
        with open(os.path.join(self.proj, "untracked.txt"), "w") as f:
            f.write("u\n")
        code, out = self.run_spawn()
        self.assertEqual(code, 0, out)
        self.assertTrue(out["dirty"])

    def test_missing_handoff(self):
        self.handoff = os.path.join(self.home, "nope.md")
        code, out = self.run_spawn()
        self.assertEqual(code, 2, out)
        self.assertEqual(out["error"], "handoff_missing")
        self.assertFalse(os.path.exists(self.wt))

    def test_invalid_name(self):
        r = subprocess.run([SPAWN, "--repo", self.proj, "--name", "Bad!", "--branch", "x",
                            "--handoff-file", self.handoff], env=self.env,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(json.loads(r.stdout)["error"], "name_invalid")


if __name__ == "__main__":
    unittest.main()
