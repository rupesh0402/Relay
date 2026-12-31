"""Local event and handoff adapters. No provider credentials."""

import json, os, re, sqlite3, sys, subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from relay import git, quota, emit, fingerprint

os.chdir(git("rev-parse", "--show-toplevel"))
channel = os.environ.get("RELAY_PROVIDER", "default")
meta = Path(git("rev-parse", "--absolute-git-dir"))
db = sqlite3.connect(meta / "relay.sqlite", timeout=10)
db.executescript("""
CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY,task TEXT,stamp TEXT DEFAULT CURRENT_TIMESTAMP,body TEXT);
CREATE TABLE IF NOT EXISTS observed(id INTEGER PRIMARY KEY,stamp TEXT DEFAULT CURRENT_TIMESTAMP,body TEXT);
CREATE TABLE IF NOT EXISTS gates(provider TEXT PRIMARY KEY,body TEXT);
""")


def checkpoint(reason):
    names = subprocess.check_output(
        ["git", "ls-files", "-mdo", "--exclude-standard", "-z"]
    ).split(b"\0")
    staged = subprocess.check_output(
        ["git", "diff", "--cached", "--name-only", "-z"]
    ).split(b"\0")
    paths = sorted(set(os.fsdecode(p) for p in names + staged if p))
    files = {}
    for f in paths[:100]:
        try:
            files[f] = fingerprint(f)
        except (ValueError, OSError):
            files[f] = "unavailable"
    data = dict(
        reason=reason,
        files=files,
        total=len(paths),
        head=subprocess.run(
            ["git", "rev-parse", "--verify", "HEAD"], capture_output=True, text=True
        ).stdout.strip(),
    )
    with db:
        db.execute("INSERT INTO observed(body) VALUES(?)", (json.dumps(data),))
        db.execute(
            "DELETE FROM observed WHERE id <= (SELECT max(id)-100 FROM observed)"
        )
    return dict(reason=reason, paths=paths[:12], total=len(paths))


def clean(s):
    s = re.sub(
        r"(?i)(?:bearer\s+|(?:api[_-]?key|token|password|secret)\s*[:=]\s*|sk-)[^\s,]+",
        "[redacted]",
        s,
    )
    return s.strip()[:800]


def messages(d):
    if isinstance(d, list):
        for x in d:
            yield from messages(x)
        return
    if not isinstance(d, dict):
        return
    if "messages" in d:
        yield from messages(d["messages"])
        return
    m = d.get("message") or d.get("payload") or d
    if not isinstance(m, dict):
        return
    role = m.get("role", m.get("type"))
    if role not in ("user", "assistant", "gemini", "agent_message", "user_message"):
        return
    text = m.get("content", m.get("message", ""))
    if isinstance(text, list):
        text = " ".join(
            b.get("text", "")
            for b in text
            if isinstance(b, dict)
            and b.get("type", "text") in ("input_text", "output_text", "text")
        )
    if isinstance(text, str) and text.strip():
        yield ("user" if role in ("user", "user_message") else "assistant", clean(text))


def ingest(file, task, source, *files):
    raw = Path(file).read_text()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        data = [json.loads(line) for line in raw.splitlines() if line.strip()]
    pairs = list(messages(data))
    users = [v for k, v in pairs if k == "user"]
    answers = [v for k, v in pairs if k == "assistant"]
    if not users or not answers or pairs[-1][0] != "assistant":
        sys.exit("Expected a completed exchange ending with assistant text")
    note = dict(
        task=task,
        source=source,
        goal=users[-1],
        done=answers[-1],
        next="Verify imported exchange and continue",
        unknown="Unverified transcript excerpt",
        files={f: fingerprint(f) for f in files},
    )
    with db:
        prev = db.execute(
            "SELECT id,body FROM notes WHERE task=? ORDER BY id DESC LIMIT 1", (task,)
        ).fetchone()
        if prev and json.loads(prev[1]) == note:
            emit(dict(unchanged=prev[0]))
            return
        row = db.execute(
            "INSERT INTO notes(task,body) VALUES(?,?)", (task, json.dumps(note))
        )
    emit(dict(saved=row.lastrowid))


def signal(evt):
    payload = evt.get("payload") or {}
    data = payload if payload.get("rate_limits") else evt
    left = quota(data)
    if left is None:
        return None
    action = "pause" if left <= 5 else "continue"
    report = dict(provider=channel, action=action, remaining=left)
    with db:
        if action == "pause":
            report["checkpoint"] = checkpoint("low quota")
        db.execute("REPLACE INTO gates VALUES(?,?)", (channel, json.dumps(report)))
    return report


def latest():
    row = db.execute(
        "SELECT stamp,body FROM observed ORDER BY id DESC LIMIT 1"
    ).fetchone()
    gate = db.execute("SELECT body FROM gates WHERE provider=?", (channel,)).fetchone()
    out = {}
    if row:
        r = json.loads(row[1])
        out["auto"] = dict(
            utc=row[0], reason=r["reason"], paths=list(r["files"])[:8], total=r["total"]
        )
    if gate:
        out["quota"] = json.loads(gate[0])
    emit(out)


if __name__ == "__main__":
    cmd, *args = sys.argv[1:]
    if cmd == "record":
        task, *command = args
        row = db.execute(
            "SELECT body FROM notes WHERE task=? ORDER BY id DESC LIMIT 1", (task,)
        ).fetchone()
        if not row or not command:
            sys.exit("Expected an existing task and a trusted command")
        note = json.loads(row[0])
        if not note.get("files") or any(
            not h or fingerprint(f) != h for f, h in note["files"].items()
        ):
            sys.exit("Save a current snapshot with evidence files first")
        proc = subprocess.run(
            command, stdout=subprocess.PIPE, text=True, errors="replace", timeout=120
        )
        if any(fingerprint(f) != h for f, h in note["files"].items()):
            sys.exit("Evidence changed during check. Save again.")
        note["observed"] = dict(
            program=Path(command[0]).name,
            exit=proc.returncode,
            stdout=clean(proc.stdout[-600:]),
            clipped=len(proc.stdout) > 600,
        )
        with db:
            new = db.execute(
                "INSERT INTO notes(task,body) VALUES(?,?)", (task, json.dumps(note))
            )
        emit(dict(saved=new.lastrowid, observed=note["observed"]))
        sys.exit(proc.returncode)
    elif cmd == "import":
        ingest(*args)
    elif cmd == "latest":
        latest()
    elif cmd == "recent":
        emit(
            [
                dict(utc=t, **json.loads(b))
                for t, b in db.execute(
                    "SELECT stamp,body FROM observed ORDER BY id DESC LIMIT 5"
                )
            ]
        )
    elif cmd == "notes":
        emit(
            [
                dict(id=i, **json.loads(b))
                for i, b in db.execute(
                    "SELECT id,body FROM notes ORDER BY id DESC LIMIT 500"
                )
            ]
        )
    elif cmd == "checkpoint":
        emit(checkpoint("worktree"))
    elif cmd == "clear":
        with db:
            db.execute("DELETE FROM gates WHERE provider=?", (channel,))
    elif cmd == "monitor":
        for line in sys.stdin:
            try:
                r = signal(json.loads(line))
            except (ValueError, AttributeError):
                continue
            if r:
                emit(r)
                sys.stdout.flush()
                if r["action"] == "pause":
                    sys.exit(5)
    elif cmd == "run":
        if channel == "codex":
            check = subprocess.run(
                [sys.executable, str(Path(__file__).with_name("codex-quota.py"))]
            )
            if check.returncode:
                sys.exit(check.returncode)
        row = db.execute(
            "SELECT body FROM gates WHERE provider=?", (channel,)
        ).fetchone()
        if row and json.loads(row[0])["action"] == "pause":
            emit(json.loads(row[0]))
            sys.exit(5)
        try:
            sys.exit(subprocess.call(args))
        finally:
            checkpoint("turn ended")
    else:
        sys.exit("Expected import, latest, notes, checkpoint, clear, monitor or run")
