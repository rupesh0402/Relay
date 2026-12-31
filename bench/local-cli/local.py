"""Single-turn local inference adapter for the Relay demo. No tool execution."""

import os, sys, subprocess, tempfile, json, threading, secrets
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
from mlx_lm import load, generate

provider = sys.argv[1]
assert provider in ("claude", "gemini")
claude = provider == "claude"
model_name = os.environ["RELAY_QWEN" if claude else "RELAY_LLAMA"]
model, tok = load(model_name)
key = secrets.token_hex(24)
calls = []


class Adapter(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, s, mime="application/json"):
        b = s.encode()
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):
        if key not in (
            self.headers.get("x-api-key"),
            self.headers.get("x-goog-api-key"),
            self.headers.get("Authorization", "").removeprefix("Bearer "),
        ):
            return self.send_error(403)
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "countTokens" in self.path or "count_tokens" in self.path:
            return self.reply(json.dumps({"totalTokens": 0, "input_tokens": 0}))
        if not any(
            s in self.path
            for s in ["generateContent", "streamGenerateContent", "/messages"]
        ):
            return self.send_error(404)
        messages = body.get("messages") or body.get("contents")
        content = messages[-1].get("content") if claude else messages[-1]["parts"]
        text = (
            content
            if isinstance(content, str)
            else "\n".join(b.get("text", "") for b in content)
        )
        if "RELAY_INPUT_BEGIN" not in text:
            return self.send_error(400)
        prompt = text.split("RELAY_INPUT_BEGIN")[-1].split("RELAY_INPUT_END")[0].strip()
        ids = tok.apply_chat_template(
            [dict(role="user", content=prompt)],
            tokenize=True,
            add_generation_prompt=True,
        )
        answer = generate(model, tok, prompt=ids, max_tokens=120, verbose=False)
        n = len(ids)
        m = len(tok.encode(answer, add_special_tokens=False))
        calls.append(
            dict(
                model=Path(model_name).name, input=n, output_reencoded=m, answer=answer
            )
        )
        if not claude:
            data = json.dumps(
                dict(
                    candidates=[
                        dict(
                            content=dict(parts=[dict(text=answer)], role="model"),
                            finishReason="STOP",
                            index=0,
                        )
                    ],
                    usageMetadata=dict(
                        promptTokenCount=n,
                        candidatesTokenCount=m,
                        totalTokenCount=n + m,
                    ),
                )
            )
            if "streamGenerateContent" in self.path:
                return self.reply("data: " + data + "\n\n", "text/event-stream")
            return self.reply(data)
        msg = dict(
            id="msg_relay",
            type="message",
            role="assistant",
            content=[],
            model=body["model"],
            stop_reason=None,
            stop_sequence=None,
            usage=dict(input_tokens=n, output_tokens=0),
        )
        if not body.get("stream"):
            msg.update(content=[dict(type="text", text=answer)], stop_reason="end_turn")
            msg["usage"]["output_tokens"] = m
            return self.reply(json.dumps(msg))
        events = [
            dict(type="message_start", message=msg),
            dict(
                type="content_block_start",
                index=0,
                content_block=dict(type="text", text=""),
            ),
            dict(
                type="content_block_delta",
                index=0,
                delta=dict(type="text_delta", text=answer),
            ),
            dict(type="content_block_stop", index=0),
            dict(
                type="message_delta",
                delta=dict(stop_reason="end_turn", stop_sequence=None),
                usage=dict(output_tokens=m),
            ),
            dict(type="message_stop"),
        ]
        self.reply(
            "".join(
                "event: " + e["type"] + "\ndata: " + json.dumps(e) + "\n\n"
                for e in events
            ),
            "text/event-stream",
        )


server = HTTPServer(("127.0.0.1", 0), Adapter)
server.timeout = 0.15
url = "http://127.0.0.1:" + str(server.server_port)
prompt = "RELAY_INPUT_BEGIN\n" + sys.stdin.read() + "\nRELAY_INPUT_END"
with tempfile.TemporaryDirectory() as home:
    env = dict(
        HOME=home,
        PATH=os.environ["PATH"],
        LANG="en_US.UTF-8",
        TERM="dumb",
        NO_PROXY="localhost,127.0.0.1",
        HTTPS_PROXY="http://127.0.0.1:1",
        CI="true",
        DISABLE_AUTOUPDATER="1",
        CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
        GEMINI_TELEMETRY_ENABLED="false",
    )
    if claude:
        env.update(
            ANTHROPIC_BASE_URL=url, ANTHROPIC_API_KEY=key, CLAUDE_CONFIG_DIR=home
        )
        cmd = [
            "claude",
            "-p",
            "--tools",
            "",
            "--no-session-persistence",
            "--max-turns",
            "1",
            "--output-format",
            "json",
            prompt,
        ]
    else:
        config = Path(home) / ".gemini"
        config.mkdir(exist_ok=True)
        (config / "settings.json").write_text(
            json.dumps(
                {
                    "security": {"auth": {"selectedType": "gemini-api-key"}},
                    "general": {"enableAutoUpdate": False},
                }
            )
        )
        env.update(
            GEMINI_CLI_TRUST_WORKSPACE="true",
            GOOGLE_GEMINI_BASE_URL=url,
            GEMINI_API_KEY=key,
            GEMINI_CLI_HOME=home,
        )
        cmd = ["gemini", "-p", prompt, "--output-format", "json"]
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(1) as pool:
        task = pool.submit(
            subprocess.run,
            cmd,
            cwd=home,
            env=env,
            text=True,
            capture_output=True,
            timeout=60,
        )
        while not task.done():
            server.handle_request()
        proc = task.result()
    if proc.returncode or not calls:
        sys.exit(
            (proc.stderr + proc.stdout)[-1200:].replace(key, "[local]")
            + " local calls="
            + str(len(calls))
        )
    result = json.loads(proc.stdout)
    reply = result.get("result" if claude else "response", "")
    if not reply or reply.strip() != calls[-1]["answer"].strip():
        sys.exit("CLI response mismatch " + str(result)[:350])
    print(json.dumps(dict(cli=provider, calls=calls)))
