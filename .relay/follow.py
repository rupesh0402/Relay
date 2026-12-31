"""Follow a user-selected export, never discover unrelated conversations."""

import sys, time, os, json
from pathlib import Path
from memory import ingest, signal, checkpoint

if len(sys.argv) < 4:
    sys.exit("follow.py FILE TASK PROVIDER [EVIDENCE ...]")
p, task, provider, *files = sys.argv[1:]
p = Path(p).resolve()
if not p.is_file():
    sys.exit("Select an existing transcript file")
import memory

memory.channel = provider
stamp = None
position = p.stat().st_size
while True:
    stat = p.stat()
    if stamp != stat.st_mtime_ns:
        if stat.st_size < position:
            position = 0
        with p.open("rb") as f:
            f.seek(position)
            for line in f:
                if not line.endswith(b"\n"):
                    break
                position += len(line)
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(event, dict):
                    continue
                r = signal(event)
                if r and r["action"] == "pause":
                    try:
                        ingest(p, task, provider, *files)
                    except (SystemExit, ValueError):
                        pass
                    print(json.dumps(r), flush=True)
                    sys.exit(5)
        try:
            ingest(p, task, provider, *files)
            stamp = stat.st_mtime_ns
            sys.stdout.flush()
        except (SystemExit, ValueError):
            pass
    time.sleep(2)
