import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import trust  # noqa: E402
from stafflib import StaffError  # noqa: E402


class TrustTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.old_home = os.environ.get("HOME")
        os.environ["HOME"] = self.tmp
        self.cj = os.path.join(self.tmp, ".claude.json")

    def tearDown(self):
        if self.old_home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = self.old_home
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, data):
        with open(self.cj, "w") as f:
            json.dump(data, f)

    def read(self):
        with open(self.cj) as f:
            return json.load(f)

    def test_path(self):
        self.assertEqual(trust.claude_json_path(), self.cj)

    def test_creates_file_when_missing(self):
        undo = trust.set_trust("/w")
        self.assertEqual(self.read(), {"projects": {"/w": {"hasTrustDialogAccepted": True}}})
        self.assertEqual(undo, {"created": True, "previous": None})

    def test_keeps_other_keys(self):
        self.write({"numStartups": 5, "projects": {"/x": {"a": 1}}})
        trust.set_trust("/w")
        d = self.read()
        self.assertEqual(d["numStartups"], 5)
        self.assertEqual(d["projects"]["/x"], {"a": 1})
        self.assertTrue(d["projects"]["/w"]["hasTrustDialogAccepted"])

    def test_existing_entry(self):
        self.write({"projects": {"/w": {"hasTrustDialogAccepted": False, "lastCost": 1}}})
        undo = trust.set_trust("/w")
        d = self.read()
        self.assertTrue(d["projects"]["/w"]["hasTrustDialogAccepted"])
        self.assertEqual(d["projects"]["/w"]["lastCost"], 1)
        self.assertEqual(undo, {"created": False, "previous": False})
        trust.remove_trust("/w", undo)
        d = self.read()
        self.assertIs(d["projects"]["/w"]["hasTrustDialogAccepted"], False)
        self.assertEqual(d["projects"]["/w"]["lastCost"], 1)

    def test_existing_entry_without_flag_restores_by_removing_key(self):
        self.write({"projects": {"/w": {"lastCost": 1}}})
        undo = trust.set_trust("/w")
        self.assertEqual(undo, {"created": False, "previous": None})
        trust.remove_trust("/w", undo)
        self.assertEqual(self.read(), {"projects": {"/w": {"lastCost": 1}}})

    def test_remove_created(self):
        self.write({"projects": {"/w": {"hasTrustDialogAccepted": True}, "/x": {"a": 1}}})
        trust.remove_trust("/w", {"created": True, "previous": None})
        self.assertEqual(self.read(), {"projects": {"/x": {"a": 1}}})

    def test_invalid_json_untouched(self):
        with open(self.cj, "w") as f:
            f.write("{oops")
        with self.assertRaises(StaffError) as cm:
            trust.set_trust("/w")
        self.assertEqual(cm.exception.error, "claude_json_invalid")
        with open(self.cj) as f:
            self.assertEqual(f.read(), "{oops")

    def test_atomic_no_temp_left(self):
        trust.set_trust("/w")
        self.assertEqual(os.listdir(self.tmp), [".claude.json"])

    def test_preserves_mode(self):
        self.write({})
        os.chmod(self.cj, 0o600)
        trust.set_trust("/w")
        self.assertEqual(os.stat(self.cj).st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
