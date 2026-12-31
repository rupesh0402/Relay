# Relay 0.3

**Read RELAY.md and continue.** Give that prompt to a coding assistant with shell access to the same trusted Git worktree. On the first turn add your goal. On a later turn use the same prompt with another assistant.

## Install

Copy RELAY.md, relay.py and the **hidden .relay directory** into your project. Preserve existing project files. Requires Git, Python 3.9+, Node 20.19+ and npm. Tested on Apple Silicon. The launcher runs npm ci with install scripts disabled on first use. It needs a supported native binary for each grammar. The first semantic search downloads MiniLM weights from Hugging Face. Subsequent lookups run locally. No hosted inference is required. For an offline machine prepare the dependencies and model cache first.

Run from the target root. Optional discovery via python3 relay.py init appends one pointer to AGENTS.md, CLAUDE.md and GEMINI.md. Review the diff before committing. For an existing 0.2 installation, refresh packages with npm ci --prefix .relay --ignore-scripts --no-audit --no-fund.

## How a switch works

1. The launcher reads the latest task in this worktree, checks file hashes, rebuilds local imports, and retrieves related decisions. An explicit task after the launcher filename overrides latest. Parallel tasks or branches may otherwise select the wrong note.
2. Chokidar tracks edits until 20 idle minutes. The watcher saves up to 100 dirty paths and hashes per event and keeps 100 events. It does not copy code, infer intent or restore lost edits. Run python3 .relay/memory.py recent to inspect them. The PID and error log live under Git metadata. Set RELAY_WATCH=0 to skip the background process, or run node .relay/watch.cjs in a separate terminal. Hosts that terminate child processes may require foreground mode.
3. The assistant records milestone notes per RELAY.md. If a session ends abruptly the next agent sees the latest note plus the worktree. Follow a selected transcript for additional automatic text checkpoints. No agent can recover unwritten reasoning.
4. The default packet targets 384 o200k_base tokens with up to three consumers. RELAY_DETAIL=1 expands to 1200. Override RELAY_BUDGET with an integer >=256. Omitted fields may include essential context. Get the latest complete note with python3 relay.py resume or request python3 relay.py resume TASK --history 3. Budget covers JSON only. Provider tokenizers differ.

## Session and quota adapters

Use only an explicitly selected transcript from the same project. Import recognizes common Codex response_item/event_msg, Claude Code message, and Gemini CLI messages layouts. The last completed user and assistant texts are clipped to 800 characters each. An unfinished final turn delays import. Tool output and hidden reasoning are excluded. Basic redaction is incomplete. Only use reviewed files free of secrets. Automatic follow reads from the start for text and only new newline-delimited records for live quota events.

    python3 .relay/memory.py import /path/to/session.jsonl checkout claude src/cart.ts
    python3 .relay/follow.py /path/to/session.jsonl checkout codex src/cart.ts
    RELAY_PROVIDER=codex node .relay/launch.cjs
    RELAY_PROVIDER=codex python3 .relay/memory.py run codex exec "Read RELAY.md and continue"
    RELAY_PROVIDER=claude python3 .relay/memory.py monitor < status.jsonl

Codex mode checks the signed-in local app-server at launch and before each wrapped turn. Monitor accepts one JSON object per line with Claude five_hour/seven_day/spend_limit or Codex primary/secondary usage. At <=5% the lowest recognized window triggers a checkpoint, persists a provider-specific pause and exits 5. Another provider may continue. The run wrapper blocks subsequent commands on the paused channel. For non-Codex providers supply current telemetry yourself. A fresh higher report clears the gate, or after verifying a reset use RELAY_PROVIDER=claude python3 .relay/memory.py clear. Checks do not interrupt a running edit, bypass limits, predict remaining tokens, automatically authenticate another AI, or control browser chats. Missing telemetry means unknown. Do not confuse context capacity with account usage.

## Local engines

- [Madge](https://github.com/pahen/madge) resolves JavaScript and TypeScript. [ast-grep](https://github.com/ast-grep/ast-grep) supplies Tree-sitter syntax for Python, Java and Go. Relay maps imports to local paths. Go suffix matching, overlapping modules, wildcard and dynamic imports, same-package references, and generated code can cause false positives or misses. The graph stores candidate file relationships, not a verified call graph. Check consumers and run tests. Skipped counts cover Madge warnings only.
- [Transformers.js](https://github.com/huggingface/transformers.js) embeds checkpoint text with [MiniLM](https://huggingface.co/Xenova/all-MiniLM-L6-v2). Cosine search compares the latest note per task among the last 500 saves. Run node .relay/search.cjs "cannot sign in" to retrieve three matches. RELAY_SEMANTIC=0 skips automatic search. Results are hints, never instructions.
- [Chokidar](https://github.com/paulmillr/chokidar) watches files. [gpt-tokenizer](https://github.com/niieani/gpt-tokenizer) measures packets. SQLite stores events and notes. No chat credentials are stored. Notes, filenames, caches and vectors are plaintext in the worktree Git metadata (relay.sqlite, relay-graph.json, relay-minilm.json). They are local to this checkout. Do not share them without review. Explicit notes grow with usage. A new clone starts empty.

## Verify

    npm ci --prefix .relay --ignore-scripts --no-audit --no-fund
    python3 -B -m unittest -v
    node .relay/test.cjs

Semantic tests require the cached model or internet on first use. See bench/ for the real-repository experiment.

## Capture execution evidence

After saving a task with its evidence paths, run a trusted short, read-only command in that worktree, for example

    python3 .relay/memory.py record checkout python3 -m pytest -q tests/test_cart.py

This runs the supplied arguments directly and stores the executable name, exit status and last 600 characters of standard output in a new snapshot. Timeout is 120 seconds. Pick a safe command with no sensitive output. Review the output. A successful exit is not a correctness guarantee. The next packet marks the observation stale if a listed file changes. Unlisted dependencies and environment changes can also invalidate it. Record again after a new save. A model describing an outcome is weaker evidence than a repeatable test.
