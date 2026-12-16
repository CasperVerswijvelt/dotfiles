import os
import subprocess
import tempfile
import unittest

TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dotfiles-pull")


def git(repo, *args):
    subprocess.run(
        ["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", *args],
        check=True, capture_output=True,
    )


class DotfilesPullTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        root = self.dir.name
        self.origin = os.path.join(root, "origin")
        self.repo = os.path.join(root, "repo")
        subprocess.run(["git", "init", "-q", "-b", "main", self.origin], check=True)
        git(self.origin, "commit", "-q", "--allow-empty", "-m", "one")
        subprocess.run(["git", "clone", "-q", self.origin, self.repo], check=True, capture_output=True)

    def tearDown(self):
        self.dir.cleanup()

    def run_tool(self):
        r = subprocess.run(["bash", TOOL, self.repo], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        return r.stdout

    def test_main_current_is_silent(self):
        self.assertEqual(self.run_tool(), "")

    def test_main_pulls_new_commit(self):
        git(self.origin, "commit", "-q", "--allow-empty", "-m", "two")
        self.assertEqual(self.run_tool(), "")
        log = subprocess.run(["git", "-C", self.repo, "log", "--oneline"], capture_output=True, text=True)
        self.assertIn("two", log.stdout)

    def test_off_main_branch_warns(self):
        git(self.repo, "checkout", "-q", "-b", "feature")
        out = self.run_tool()
        self.assertIn("on branch feature, not main: startup pull skipped", out)

    def test_main_without_upstream_warns(self):
        git(self.repo, "branch", "--unset-upstream")
        self.assertIn("branch main has no upstream: startup pull skipped", self.run_tool())

    def test_detached_head_warns(self):
        git(self.repo, "checkout", "-q", "--detach")
        self.assertIn("detached HEAD", self.run_tool())


if __name__ == "__main__":
    unittest.main()
