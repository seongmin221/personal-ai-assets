"""install.sh 테스트. 가짜 저장소와 임시 대상 폴더만 쓴다 (실제 ~/.claude/skills 는 건드리지 않는다)."""
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALL = os.path.join(ROOT, "install.sh")


class InstallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(os.path.join(self.repo, "skills"))
        shutil.copy(INSTALL, self.repo)
        for name in ("alpha", "beta", "gamma"):
            d = os.path.join(self.repo, "skills", name)
            os.makedirs(d)
            with open(os.path.join(d, "SKILL.md"), "w") as f:
                f.write("---\nname: %s\n---\n" % name)
        os.makedirs(os.path.join(self.repo, "skills", "not-a-skill"))  # SKILL.md 없음
        self.target = os.path.join(self.tmp, "target")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_install(self, *args):
        return subprocess.run(["bash", os.path.join(self.repo, "install.sh"), "--target", self.target, *args],
                              capture_output=True, text=True)

    def link(self, name):
        return os.path.join(self.target, name)

    def src(self, name):
        return os.path.join(self.repo, "skills", name)

    def test_installs_all_by_default(self):
        r = self.run_install()
        self.assertEqual(r.returncode, 0, r.stderr)
        for name in ("alpha", "beta", "gamma"):
            self.assertTrue(os.path.islink(self.link(name)))
            self.assertEqual(os.readlink(self.link(name)), self.src(name))
        self.assertFalse(os.path.lexists(self.link("not-a-skill")))
        self.assertIn("installed: alpha", r.stdout)

    def test_only_listed_skills(self):
        r = self.run_install("--skills", "alpha,gamma")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.islink(self.link("alpha")))
        self.assertTrue(os.path.islink(self.link("gamma")))
        self.assertFalse(os.path.lexists(self.link("beta")))

    def test_repeatable_option(self):
        r = self.run_install("-s", "beta", "-s", "alpha")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.islink(self.link("alpha")))
        self.assertTrue(os.path.islink(self.link("beta")))
        self.assertFalse(os.path.lexists(self.link("gamma")))

    def test_unknown_skill_installs_nothing(self):
        r = self.run_install("--skills", "alpha,nope")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("nope", r.stderr)
        self.assertFalse(os.path.lexists(self.link("alpha")))

    def test_empty_skill_list_is_usage_error(self):
        for value in ("", ",", " , "):
            r = self.run_install("--skills", value)
            self.assertEqual(r.returncode, 2, (value, r.stderr))
            self.assertIn("usage", r.stderr.lower())
            self.assertFalse(os.path.lexists(self.target))

    def test_names_are_trimmed(self):
        r = self.run_install("--skills", "alpha, beta")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.islink(self.link("beta")))

    def test_refuses_target_that_is_repo_skills_folder(self):
        os.symlink(os.path.join(self.repo, "skills"), self.target)
        r = self.run_install("-s", "alpha")
        self.assertEqual(r.returncode, 2)
        self.assertTrue(os.path.isdir(self.src("alpha")))
        self.assertFalse(os.path.islink(self.src("alpha")))

    def test_rerun_is_up_to_date(self):
        self.run_install("-s", "alpha")
        r = self.run_install("-s", "alpha")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("up to date: alpha", r.stdout)
        self.assertEqual(os.readlink(self.link("alpha")), self.src("alpha"))

    def test_updates_link_pointing_elsewhere(self):
        os.makedirs(self.target)
        old = os.path.join(self.tmp, "old-alpha")
        os.makedirs(old)
        os.symlink(old, self.link("alpha"))
        r = self.run_install("-s", "alpha")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("updated: alpha", r.stdout)
        self.assertEqual(os.readlink(self.link("alpha")), self.src("alpha"))
        self.assertTrue(os.path.isdir(old))  # 예전 대상은 건드리지 않는다

    def test_updates_broken_link(self):
        os.makedirs(self.target)
        os.symlink(os.path.join(self.tmp, "gone"), self.link("alpha"))
        r = self.run_install("-s", "alpha")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(os.readlink(self.link("alpha")), self.src("alpha"))

    def test_real_folder_is_backed_up_not_deleted(self):
        os.makedirs(self.link("alpha"))
        with open(os.path.join(self.link("alpha"), "SKILL.md"), "w") as f:
            f.write("old copy")
        r = self.run_install("-s", "alpha")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(os.readlink(self.link("alpha")), self.src("alpha"))
        self.assertEqual(sorted(os.listdir(self.target)), ["alpha"])  # 백업은 스킬 폴더 밖에 둔다
        backup_dir = self.target + ".backup"
        backups = [n for n in os.listdir(backup_dir) if n.startswith("alpha-")]
        self.assertEqual(len(backups), 1)
        with open(os.path.join(backup_dir, backups[0], "SKILL.md")) as f:
            self.assertEqual(f.read(), "old copy")
        self.assertIn("backup", r.stdout)

    def test_dry_run_changes_nothing(self):
        r = self.run_install("--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.lexists(self.target))
        self.assertIn("alpha", r.stdout)

    def test_list(self):
        r = self.run_install("--list")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.split(), ["alpha", "beta", "gamma"])
        self.assertFalse(os.path.lexists(self.target))

    def test_bad_option(self):
        r = self.run_install("--bogus")
        self.assertEqual(r.returncode, 2)
        self.assertIn("usage", r.stderr.lower())


if __name__ == "__main__":
    unittest.main()
