import json, os, subprocess, tempfile, time, unittest
from pathlib import Path
from shutil import copyfile

ROOT = Path(__file__).resolve().parent
D = ROOT / ".relay"


class Integration(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.cmd("git", "init", "-q")
        copyfile(ROOT / "relay.py", self.root / "relay.py")

    def cmd(self, *args, data=None, code=0, channel="default"):
        r = subprocess.run(
            args,
            cwd=self.root,
            text=True,
            capture_output=True,
            input=data,
            env=dict(os.environ, RELAY_PROVIDER=channel),
        )
        self.assertEqual(r.returncode, code, r.stderr)
        return r.stdout

    def memory(self, *args, **kw):
        return self.cmd("python3", D / "memory.py", *args, **kw)

    def put(self, name, content):
        f = self.root / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content)

    def test_graph(self):
        for f, s in {
            "pkg/cart.py": "from .price import cost",
            "pkg/price.py": "cost=10",
            "api/User.java": "package api; public class User {}",
            "App.java": "import api.User; class App {}",
            "billing/fee.go": "package billing",
            "main.go": 'package main\nimport "site.org/app/billing"',
        }.items():
            self.put(f, s)
        self.cmd("node", D / "start.cjs")
        edges = json.loads((self.root / ".git/relay-graph.json").read_text())["edges"]
        for a, b in [
            ("pkg/cart.py", "pkg/price.py"),
            ("App.java", "api/User.java"),
            ("main.go", "billing/fee.go"),
        ]:
            self.assertIn(b, edges[a])

    def test_quota(self):
        self.memory(
            "monitor",
            data='{"params":{"rateLimits":{"primary":{"usedPercent":95}}}}\n',
            code=5,
        )
        self.memory("run", "touch", "no", code=5)
        self.assertFalse((self.root / "no").exists())
        self.memory("run", "touch", "yes", channel="other")
        self.assertTrue((self.root / "yes").exists())
        self.memory(
            "monitor", data='{"rate_limits":{"five_hour":{"used_percentage":30}}}\n'
        )
        self.memory("run", "touch", "now")
        self.assertTrue((self.root / "now").exists())

    def test_import_search(self):
        sessions = {
            "codex": [
                {
                    "type": "response_item",
                    "payload": {
                        "role": role,
                        "content": [{"type": "output_text", "text": text}],
                    },
                }
                for role, text in [
                    ("user", "repair credential validation"),
                    ("assistant", "password reset login authentication"),
                ]
            ],
            "claude": [
                {"message": {"role": role, "content": text}}
                for role, text in [
                    ("user", "cart cost"),
                    ("assistant", "apply sales tax token=private"),
                ]
            ],
            "gemini": {
                "messages": [
                    {"type": "user", "content": "colour palette"},
                    {"type": "gemini", "content": "blue background"},
                ]
            },
        }
        for name, session in sessions.items():
            self.put(
                "session",
                (
                    json.dumps(session)
                    if name == "gemini"
                    else "\n".join(map(json.dumps, session))
                ),
            )
            self.memory("import", "session", name, name)
        self.assertNotIn("private", self.memory("notes"))
        result = json.loads(
            self.cmd("node", D / "search.cjs", "cannot sign in to my account")
        )
        self.assertEqual(result[0]["task"], "codex")
        packet = json.loads(self.cmd("node", D / "start.cjs"))
        self.assertEqual(packet["task"], "gemini")

    def test_watcher(self):
        proc = subprocess.Popen(
            ["node", D / "watch.cjs"], cwd=self.root, stdout=subprocess.PIPE, text=True
        )
        try:
            import select

            self.assertTrue(select.select([proc.stdout], [], [], 10)[0])
            proc.stdout.readline()
            self.put("edited.py", "x=2")
            self.assertTrue(select.select([proc.stdout], [], [], 10)[0])
            self.assertIn("edited.py", proc.stdout.readline())
            self.assertIn("edited.py", self.memory("latest"))
        finally:
            proc.terminate()
            proc.wait(timeout=10)
            proc.stdout.close()

    def test_follow(self):
        import select

        self.put(
            "log.jsonl",
            '{"role":"user","content":"goal"}\n{"role":"assistant","content":"first"}\n',
        )
        proc = subprocess.Popen(
            ["python3", D / "follow.py", "log.jsonl", "job", "claude"],
            cwd=self.root,
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            self.assertTrue(select.select([proc.stdout], [], [], 10)[0])
            self.assertIn("saved", proc.stdout.readline())
            with (self.root / "log.jsonl").open("a") as out:
                out.write(
                    '{"role":"user","content":"next"}\n{"role":"assistant","content":"second"}\n'
                )
                out.write('{"rate_limits":{"five_hour":{"used_percentage":96}}}\n')
            self.assertEqual(proc.wait(timeout=12), 5)
            self.assertIn("second", self.cmd("python3", "relay.py", "resume"))
            self.assertIn("pause", self.memory("latest", channel="claude"))
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=5)
            proc.stdout.close()

    def test_observed(self):
        self.put("lib.py", "x=42")
        self.cmd(
            "python3",
            "relay.py",
            "save",
            "math",
            "--goal",
            "test",
            "--done",
            "edited",
            "--source",
            "trial",
            "--next",
            "review",
            "--files",
            "lib.py",
        )
        self.memory("record", "math", "python3", "-c", "from lib import x; print(x)")
        result = json.loads(self.cmd("node", D / "start.cjs"))
        self.assertEqual(result["observed"]["stdout"], "42")
        self.put("lib.py", "x=0")
        result = json.loads(self.cmd("node", D / "start.cjs"))
        self.assertIn("stale", result["observed"])
