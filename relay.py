"""Local project handoffs. Python 3.9+, Git."""

import argparse, hashlib, json, os, sqlite3, subprocess, sys
from pathlib import Path


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))


def fingerprint(name):
    p = Path(name)
    if (
        p.is_absolute()
        or ".." in p.parts
        or p.resolve() != Path.cwd() / p
        or ".git" in p.parts
    ):
        raise ValueError("Use repo-relative, non-symlink paths")
    if not p.exists():
        return None
    if not p.is_file():
        raise ValueError("Expected a regular file")
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def quota(data):
    obj = data.get("result") or data.get("params") or data
    limits = obj.get("rateLimits") or obj.get("rate_limits") or {}
    remaining = []
    for k in ("primary", "secondary", "five_hour", "seven_day", "spend_limit"):
        w = limits.get(k) or {}
        used = w.get("usedPercent", w.get("used_percentage"))
        if type(used) in (int, float) and 0 <= used <= 100:
            remaining.append(100 - used)
    return min(remaining, default=None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest="cmd", required=True)
    cmds.add_parser("init")
    for name in ("save", "resume", "guard"):
        p = cmds.add_parser(name)
        p.add_argument("task", nargs="?" if name == "resume" else None)
        if name == "save":
            for key in (
                "goal",
                "done",
                "next",
                "source",
                "decision",
                "checks",
                "unknown",
            ):
                p.add_argument(
                    "--" + key, required=key in ("goal", "done", "next", "source")
                )
            p.add_argument("--files", nargs="+", required=True)
        elif name == "resume":
            p.add_argument("--history", type=int, default=1, choices=range(1, 11))
        else:
            p.add_argument("--remaining", type=float)
    cmds.add_parser("impact").add_argument("symbol")
    a = parser.parse_args()
    os.chdir(git("rev-parse", "--show-toplevel"))
    if a.cmd == "impact":
        if not a.symbol.isidentifier():
            parser.error("Use one identifier")
        r = subprocess.run(
            ["git", "grep", "-I", "-l", "-w", "-F", "-e", a.symbol, "--"],
            capture_output=True,
            text=True,
        )
        if r.returncode > 1:
            raise ValueError(r.stderr)
        hits = r.stdout.splitlines()
        emit(
            dict(
                candidates=hits[:30],
                total=len(hits),
                scope="tracked lexical matches only",
            )
        )
        return 0
    if a.cmd == "init":
        marker = "<!-- relay-v2 -->"
        guide = (
            marker
            + "\nRead RELAY.md before starting or continuing work. Use its checkpoint workflow.\n"
        )
        if not Path("RELAY.md").is_file():
            parser.error("Copy RELAY.md alongside relay.py before init")
        for file in ("AGENTS.md", "CLAUDE.md", "GEMINI.md"):
            p = Path(file)
            if p.is_symlink():
                raise ValueError("Refusing symlink " + file)
            if not p.exists() or marker not in p.read_text():
                with p.open("a") as f:
                    f.write("\n" + guide)
        return 0
    db = sqlite3.connect(Path(git("rev-parse", "--absolute-git-dir")) / "relay.sqlite")
    db.execute(
        "CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, task TEXT, stamp TEXT DEFAULT CURRENT_TIMESTAMP, body TEXT)"
    )
    if a.cmd == "resume" and a.task is None:
        latest = db.execute(
            "SELECT task FROM notes ORDER BY id DESC LIMIT 1"
        ).fetchone()
        a.task = latest[0] if latest else None
    if a.cmd == "save":
        body = vars(a).copy()
        del body["cmd"]
        body["files"] = {f: fingerprint(f) for f in a.files}
        body["head"] = (
            git("rev-parse", "--verify", "HEAD")
            if subprocess.run(
                ["git", "rev-parse", "--verify", "--quiet", "HEAD"],
                stdout=subprocess.DEVNULL,
            ).returncode
            == 0
            else None
        )
        with db:
            row = db.execute(
                "INSERT INTO notes(task,body) VALUES(?,?)", (a.task, json.dumps(body))
            )
        emit(dict(saved=row.lastrowid))
        return 0
    if a.cmd == "guard":
        left = a.remaining if a.remaining is not None else quota(json.load(sys.stdin))
        if left is None:
            emit(dict(action="unknown", advice="save at milestones"))
            return 2
        if not 0 <= left <= 100:
            raise ValueError("Expected 0 to 100")
        emit(dict(remaining=left, action="save_and_pause" if left <= 5 else "continue"))
        if left > 5:
            return 0
    rows = db.execute(
        "SELECT id,stamp,body FROM notes WHERE task=? ORDER BY id DESC LIMIT ?",
        (a.task, getattr(a, "history", 1)),
    ).fetchall()
    status = git("status", "--short", "--untracked-files=normal").splitlines()
    emit(dict(worktree=status[:20], total=len(status), snapshots=len(rows)))
    for i, t, b in rows:
        note = json.loads(b)
        note["files"] = {
            f: (
                "changed"
                if fingerprint(f) != h
                else "absent" if h is None else "unchanged"
            )
            for f, h in note["files"].items()
        }
        emit(dict(id=i, utc=t, reported=note))
    return 5 if a.cmd == "guard" else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (
        ValueError,
        OSError,
        sqlite3.Error,
        subprocess.CalledProcessError,
        AttributeError,
    ) as e:
        sys.exit(str(e))
