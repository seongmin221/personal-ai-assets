import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import stafflib  # noqa: E402
from stafflib import StaffError  # noqa: E402

GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]


def git(cwd, *args):
    subprocess.run(GIT + list(args), cwd=cwd, check=True, capture_output=True)


class StafflibTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.old_home = os.environ.get("HOME")
        os.environ["HOME"] = self.tmp

    def tearDown(self):
        if self.old_home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = self.old_home
        shutil.rmtree(self.tmp, ignore_errors=True)

    def raises(self, code, fn, *a):
        with self.assertRaises(StaffError) as cm:
            fn(*a)
        self.assertEqual(cm.exception.error, code)

    def test_validate_name(self):
        for n in ["fix-login", "a", "a_b-1"]:
            stafflib.validate_name(n)
        for n in ["", "A", "x" * 33, "a/b", "한", "a\n"]:
            self.raises("name_invalid", stafflib.validate_name, n)

    def test_validate_manager(self):
        for m in [None, "t2", "vps/t7"]:
            stafflib.validate_manager(m)
        for m in ["t2; rm", "", "t2\n"]:
            self.raises("manager_invalid", stafflib.validate_manager, m)

    def test_slug(self):
        self.assertEqual(stafflib.slug("feature/ABC-1-x"), "feature-ABC-1-x")
        self.assertEqual(stafflib.slug("feature/로그인-수정"), "feature-로그인-수정")
        self.assertEqual(stafflib.slug("--a--"), "a")
        s = stafflib.slug("///")
        self.assertTrue(s.startswith("branch-"))
        self.assertEqual(len(s), 15)
        self.assertNotEqual(s, stafflib.slug("!!!"))

    def test_worktrees_root(self):
        p = os.path.join(self.tmp, "settings.json")

        def write(text):
            with open(p, "w") as f:
                f.write(text)

        self.assertEqual(stafflib.worktrees_root(p), os.path.join(self.tmp, ".herdr", "worktrees"))
        write(json.dumps({"worktrees": {"directory": "~/wt"}}))
        self.assertEqual(stafflib.worktrees_root(p), os.path.join(self.tmp, "wt"))
        write(json.dumps({"worktrees": {"directory": "/abs/wt"}}))
        self.assertEqual(stafflib.worktrees_root(p), "/abs/wt")
        write(json.dumps({"worktrees": {"directory": "rel/wt"}}))
        self.raises("bad_settings", stafflib.worktrees_root, p)
        write(json.dumps({"worktrees": {"directory": ""}}))
        self.raises("bad_settings", stafflib.worktrees_root, p)
        write("{not json")
        self.raises("bad_settings", stafflib.worktrees_root, p)

    def test_repo_info(self):
        proj = os.path.join(self.tmp, "proj")
        os.makedirs(os.path.join(proj, "sub"))
        git(proj, "init", "-q")
        with open(os.path.join(proj, "sub", "f.txt"), "w") as f:
            f.write("x")
        git(proj, "add", ".")
        git(proj, "commit", "-q", "-m", "init")
        info = stafflib.repo_info(proj)
        self.assertEqual(info["name"], "proj")
        self.assertIs(info["dirty"], False)
        self.assertEqual(len(info["head"]), 40)
        with open(os.path.join(proj, "new.txt"), "w") as f:
            f.write("y")
        self.assertIs(stafflib.repo_info(proj)["dirty"], True)
        self.assertEqual(stafflib.repo_info(os.path.join(proj, "sub"))["top"], proj)
        other = os.path.join(self.tmp, "other")
        git(proj, "worktree", "add", "-q", "-b", "b2", other)
        info = stafflib.repo_info(other)
        self.assertEqual(info["name"], "proj")
        self.assertEqual(info["top"], other)
        nonrepo = os.path.join(self.tmp, "plain")
        os.makedirs(nonrepo)
        self.raises("not_git_repo", stafflib.repo_info, nonrepo)

    def test_first_message(self):
        m = stafflib.first_message("fix-login", "/w/HANDOFF.md", "t2")
        for s in ['You are staff "fix-login"', "/w/HANDOFF.md", "delete the HANDOFF.md", "hc send t2"]:
            self.assertIn(s, m)
        self.assertNotIn("\n", m)
        self.assertIn("Manager: t2", m)
        m0 = stafflib.first_message("fix-login", "/w/HANDOFF.md", None)
        self.assertNotIn("hc send", m0)
        self.assertNotIn("\n", m0)

    def test_fill_handoff(self):
        text = "---\nworktree: ?\ntitle: t\n---\nbody\n"
        out = stafflib.fill_handoff(text, {"worktree": "/w", "base_commit": "abc"})
        self.assertEqual(out, "---\nworktree: /w\ntitle: t\nbase_commit: abc\n---\nbody\n")
        out = stafflib.fill_handoff("body\n", {"a": "1", "b": None})
        self.assertEqual(out, "---\na: 1\nb: null\n---\nbody\n")


if __name__ == "__main__":
    unittest.main()
