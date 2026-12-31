"""Read only usage percentages via the local Codex app-server JSON-RPC protocol."""

import os, json, subprocess, sys, select, time
from pathlib import Path

proc = subprocess.Popen(
    ["codex", "app-server"],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.DEVNULL,
)


def send(method, params, seq=None):
    message = dict(method=method, params=params)
    if seq:
        message["id"] = seq
    proc.stdin.write((json.dumps(message) + "\n").encode())
    proc.stdin.flush()


def receive(seq):
    end = time.monotonic() + 20
    buf = b""
    while time.monotonic() < end:
        if not select.select([proc.stdout], [], [], 1)[0]:
            continue
        chunk = proc.stdout.read1(65536)
        if not chunk:
            break
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            item = json.loads(line)
            if item.get("id") == seq:
                if "error" in item:
                    sys.exit("Codex quota unavailable")
                return item
    sys.exit("Timed out reading Codex status")


try:
    send(
        "initialize",
        dict(clientInfo=dict(name="relay", title="Relay", version="0.3")),
        1,
    )
    receive(1)
    send("initialized", {})
    send("account/rateLimits/read", {}, 2)
    data = receive(2)
    r = subprocess.run(
        [sys.executable, str(Path(__file__).with_name("memory.py")), "monitor"],
        env=dict(os.environ, RELAY_PROVIDER="codex"),
        input=json.dumps(data) + "\n",
        capture_output=True,
        text=True,
    )
    if not r.stdout:
        sys.exit("No recognized quota window")
    print(r.stdout.strip())
    sys.exit(r.returncode)
finally:
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
