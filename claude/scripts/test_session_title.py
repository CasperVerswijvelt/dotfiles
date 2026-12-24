import json
import os
import subprocess
import tempfile
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "session-title.sh")


def custom(title):
    return json.dumps({"type": "custom-title", "customTitle": title, "sessionId": "s"}, separators=(",", ":"))


class SessionTitleTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.calls = os.path.join(self.dir, "calls")
        stub = os.path.join(self.dir, "claude")
        with open(stub, "w") as f:
            f.write(f'#!/bin/sh\necho called >> "{self.calls}"\necho new title\n')
        os.chmod(stub, 0o755)

    def run_hook(self, lines=None, **extra):
        path = os.path.join(self.dir, "transcript.jsonl")
        if lines is not None:
            with open(path, "w") as f:
                f.write("\n".join(lines))
        env = dict(os.environ, PATH=self.dir + os.pathsep + os.environ["PATH"])
        env.pop("SESSION_TITLE_HOOK", None)
        data = {"prompt": "hello", "cwd": self.dir, "transcript_path": path, **extra}
        p = subprocess.run([HOOK], input=json.dumps(data), capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)["hookSpecificOutput"]["sessionTitle"] if p.stdout.strip() else None

    def assertGenerated(self, title):
        self.assertEqual(title, "NEW-TITLE")
        self.assertTrue(os.path.exists(self.calls))

    def test_last_title_wins_without_claude(self):
        lines = [custom("OLD"), "not json " + custom("BROKEN"), custom("LATEST"), '{"type":"custom-title","cus']
        self.assertEqual(self.run_hook(lines), "LATEST")
        self.assertFalse(os.path.exists(self.calls))

    def test_title_survives_exactly(self):
        self.assertEqual(self.run_hook([custom('APP: TWO  "WORDS" \\ é')]), 'APP: TWO  "WORDS" \\ é')

    def test_quoted_title_line_is_ignored(self):
        quoted = json.dumps({"type": "user", "message": {"content": custom("QUOTED")}})
        nested = json.dumps({"type": "user", "toolUseResult": json.loads(custom("NESTED"))})
        self.assertEqual(self.run_hook([custom("REAL"), quoted, nested]), "REAL")
        self.assertGenerated(self.run_hook([quoted, nested]))

    def test_no_title_generates(self):
        self.assertGenerated(self.run_hook([custom("")]))

    def test_missing_transcript_generates(self):
        self.assertGenerated(self.run_hook())
        self.assertGenerated(self.run_hook(transcript_path=""))

    def test_named_session_outputs_nothing(self):
        self.assertIsNone(self.run_hook([custom("OLD")], session_title="NAMED"))
        self.assertFalse(os.path.exists(self.calls))


if __name__ == "__main__":
    unittest.main()
