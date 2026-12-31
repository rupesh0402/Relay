import tempfile, subprocess, sys, unittest, json
from pathlib import Path
from relay import quota


class Test(unittest.TestCase):
    def test_limits(self):
        self.assertEqual(
            quota({"result": {"rateLimits": {"primary": {"usedPercent": 95}}}}), 5
        )
        self.assertEqual(
            quota({"rate_limits": {"seven_day": {"used_percentage": 99}}}), 1
        )
        self.assertIsNone(quota({"context_window": {"used_percentage": 99}}))

    def test_switch(self):
        with tempfile.TemporaryDirectory() as d:

            def call(*args, code=0):
                p = subprocess.run(
                    [
                        sys.executable,
                        str(Path(__file__).resolve().with_name("relay.py")),
                        *args,
                    ],
                    cwd=d,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(p.returncode, code, p.stderr)
                return p.stdout

            subprocess.check_call(["git", "init", "-q"], cwd=d)
            (Path(d) / "RELAY.md").touch()
            call("init")
            call("init")
            self.assertEqual((Path(d) / "CLAUDE.md").read_text().count("relay-v2"), 1)
            f = Path(d) / "foo.py"
            f.write_text("foo=1")
            subprocess.check_call(["git", "add", "foo.py"], cwd=d)
            self.assertEqual(json.loads(call("impact", "foo"))["total"], 1)
            call(
                "save",
                "a",
                "--source",
                "one",
                "--goal",
                "fix",
                "--done",
                "edited",
                "--next",
                "test",
                "--files",
                "foo.py",
            )
            self.assertIn("unchanged", call("resume", "a"))
            f.write_text("foo=2")
            self.assertIn("changed", call("guard", "a", "--remaining", "5", code=5))
            self.assertNotIn("edited", call("resume", "b"))
            self.assertIn("continue", call("guard", "a", "--remaining", "6"))
