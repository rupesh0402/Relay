"""Use a dedicated disposable checkout of Requests 2.32.3, never the user's project."""

import ast, json, os, subprocess, sys, time
from pathlib import Path
from mlx_lm import load, generate

root = Path(__file__).resolve().parents[1]
repo, first, second, result = map(lambda p: Path(p).resolve(), sys.argv[1:])
os.chdir(repo)


def run(*args):
    return subprocess.check_output(args, text=True)


commit = run("git", "rev-parse", "HEAD").strip()
assert commit == "0e322af87745eff34caffe4df68456ebc20d9068"
assert not run("git", "diff", "HEAD", "--", "src", "tests")
sys.path.insert(0, str(repo / "src"))
from requests.utils import iter_slices

assert (
    Path(sys.modules["requests.utils"].__file__).resolve()
    == repo / "src/requests/utils.py"
)


def extract(file, name):
    code = Path(file).read_text()
    fn = next(
        n
        for n in ast.walk(ast.parse(code))
        if isinstance(n, ast.FunctionDef) and n.name == name
    )
    return ast.get_source_segment(code, fn)


file = "src/requests/utils.py"
small = extract(file, "iter_slices")
context = "\n\n".join(
    [
        small,
        extract("src/requests/models.py", "iter_content"),
        extract("tests/test_utils.py", "test_iter_slices"),
    ]
)
goal = "Document iter_slices and check a partial final chunk."
question = (
    "From this Requests code, summarize iter_slices in one sentence for a maintainer.\n"
    + context
)


def call(model, tok, text):
    ids = tok.apply_chat_template(
        [{"role": "user", "content": text}], add_generation_prompt=True, tokenize=True
    )
    start = time.monotonic()
    response = generate(model, tok, prompt=ids, max_tokens=80, verbose=False)
    return dict(
        input=len(ids),
        output_reencoded=len(tok.encode(response, add_special_tokens=False)),
        seconds=round(time.monotonic() - start, 2),
        response=response,
    )


a, at = load(str(first))
initial = call(a, at, question)
print("First model:", initial, flush=True)
del a, at
run(
    "python3",
    "relay.py",
    "save",
    "slices",
    "--source",
    first.name,
    "--goal",
    goal,
    "--done",
    initial["response"],
    "--next",
    "Supply expected values for a regression assertion.",
    "--files",
    file,
)
packet = run("node", str(root / ".relay/start.cjs"))
info = json.loads(packet)
assert info["task"] == "slices" and info["evidence"][0][1] == "unchanged"
assert (
    file
    in json.loads(Path(".git/relay-graph.json").read_text())["edges"][
        "src/requests/models.py"
    ]
)
b, bt = load(str(second))
cases = [("abcde", 2), ("abcdefg", 3), ("hi", 5)]
results = {}
recorded = []
for value, size in cases:
    code = f"import sys,json;sys.path.insert(0,'src');from requests.utils import iter_slices;print(json.dumps(list(iter_slices({value!r},{size}))))"
    capture = json.loads(
        run(
            "python3",
            str(root / ".relay/memory.py"),
            "record",
            "slices",
            sys.executable,
            "-c",
            code,
        )
    )
    new = json.loads(run("node", str(root / ".relay/start.cjs")))
    assert new["observed"] == capture["observed"]
    recorded.append(new["observed"])
for key, prefix in [
    ("replay", question + "\nAssistant: " + initial["response"]),
    ("relay", packet),
    ("guided", (root / "RELAY.md").read_text() + "\n" + packet + small),
    ("focused", small),
    ("observed", packet),
    ("observed_replay", question + "\nAssistant: " + initial["response"]),
]:
    rows = []
    for value, size in cases:
        task = f'\nComplete the test: assert list(iter_slices("{value}", {size})) == ...\nReturn only the expected JSON array of strings. No explanation.'
        if key.startswith("observed"):
            task += (
                "\nCopy the measured array exactly from this successful local execution: "
                + recorded[len(rows)]["stdout"]
            )
        row = call(b, bt, prefix + task)
        expected = list(iter_slices(value, size))
        try:
            s = row["response"]
            predicted = ast.literal_eval(s[s.index("[") : s.index("]") + 1])
        except (ValueError, SyntaxError):
            predicted = None
        row.update(
            value=value, size=size, expected=expected, correct=expected == predicted
        )
        print(key, row, flush=True)
        rows.append(row)
    results[key] = rows


def tokens(s):
    return len(bt.encode(s, add_special_tokens=False))


report = dict(
    commit=commit,
    first=first.name,
    second=second.name,
    initial=initial,
    packet=info,
    observed=recorded,
    input_tokens={k: sum(x["input"] for x in v) for k, v in results.items()},
    correct={k: sum(x["correct"] for x in v) for k, v in results.items()},
    packet_tokens=tokens(packet),
    instruction_tokens=tokens((root / "RELAY.md").read_text()),
    cases=results,
)
result.write_text(json.dumps(report, indent=2) + "\n")
