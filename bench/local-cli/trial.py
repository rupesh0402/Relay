"""Run from a disposable Requests v2.32.3 checkout with Relay installed."""

from pathlib import Path
import tempfile, os

workspace = tempfile.TemporaryDirectory()
os.environ["TMPDIR"] = workspace.name
import sys, subprocess, json, re

runner = Path(__file__).resolve().with_name("local.py")


def run(*args, stdin=None, provider="trial", code=0):
    x = subprocess.run(
        args,
        text=True,
        input=stdin,
        capture_output=True,
        env=dict(
            os.environ, RELAY_PROVIDER=provider, RELAY_WATCH="0", PYTHONPATH="src"
        ),
    )
    if x.returncode != code:
        sys.exit(x.stderr[-1200:] + x.stdout[-300:])
    return x.stdout


def mem(*args, **kw):
    return run("python3", ".relay/memory.py", *args, **kw)


def save(source, done, step):
    return run(
        "python3",
        "relay.py",
        "save",
        "partial",
        "--source",
        source,
        "--goal",
        'Test iter_slices("abcde", 2) with a partial last chunk',
        "--done",
        done,
        "--next",
        step,
        "--files",
        "src/requests/utils.py",
        "tests/test_utils.py",
    )


def observe():
    return json.loads(
        mem(
            "record",
            "partial",
            sys.executable,
            "-c",
            "import json;from requests.utils import iter_slices;print(json.dumps(list(iter_slices('abcde',2))))",
        )
    )


def launch():
    return json.loads(run("node", ".relay/launch.cjs"))


def client(who, prompt):
    response = json.loads(run(sys.executable, str(runner), who, stdin=prompt))
    report[who] = response
    print(response, flush=True)
    return response["calls"][-1]["answer"]


def verify(text, expected):
    try:
        return (
            json.loads(re.sub(r"^```(?:json)?|```$", "", text.strip()).strip())
            == expected
        )
    except ValueError:
        return False


def tests(*args):
    return (
        run(sys.executable, "-m", "pytest", "-q", "tests/test_utils.py", *args)
        .strip()
        .splitlines()[-1]
    )


def finish():
    Path(".git/relay-demo.json").write_text(json.dumps(report, indent=2))
    print("Report: .git/relay-demo.json", flush=True)


assert (
    run("git", "rev-parse", "HEAD").strip()
    == "0e322af87745eff34caffe4df68456ebc20d9068"
)
assert not run("git", "diff", "HEAD", "--", "src", "tests")
report = {"baseline": tests("-k", "iter_slices")}
save(
    "codex", report["baseline"], "Check the actual result before adding the assertion."
)
observed = observe()["observed"]["stdout"]
p = launch()
assert p["observed"]["stdout"] == observed
expected = json.loads(observed)
instruction = "Return the following text unchanged and nothing else:\n"
answer = client("claude", instruction + p["observed"]["stdout"])
report["claude_match"] = verify(answer, expected)
save(
    "claude-local",
    answer,
    "Review the observed list before writing the regression test.",
)
observe()
report["cutoff"] = json.loads(
    mem(
        "monitor",
        stdin='{"rate_limits":{"five_hour":{"used_percentage":95}}}\n',
        provider="claude-local",
        code=5,
    )
)
mem("run", "false", provider="claude-local", code=5)
report["blocked"] = True
p = launch()
assert (
    p["source"] == "claude-local"
    and p["done"] == answer
    and p["observed"]["stdout"] == observed
)
if not report["claude_match"]:
    finish()
    sys.exit("Unverified first handoff, refusing to write.")
review = client("gemini", instruction + p["done"])
report["gemini_match"] = verify(review, expected)
finish()
if not (report["claude_match"] and report["gemini_match"]):
    sys.exit("Output differs from evidence. No write.")
test = Path("tests/test_utils.py")
test.write_text(
    test.read_text()
    + '\n\ndef test_iter_slices_partial_last_chunk():\n    assert list(iter_slices("abcde", 2)) == '
    + observed
    + "\n"
)
report["stale"] = launch()["observed"]
assert "stale" in report["stale"]
report["focused"] = tests("-k", "iter_slices")
report["suite"] = tests()
save("gemini-local", review, "Verify tests in fresh session.")
report["check"] = json.loads(
    mem(
        "record",
        "partial",
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "tests/test_utils.py",
        "-k",
        "iter_slices",
    )
)
report["resumed"] = launch()
assert report["resumed"]["observed"]["exit"] == 0
finish()
