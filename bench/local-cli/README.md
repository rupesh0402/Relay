# Relay local CLI experiment

The installed claude and gemini commands retain their standard authentication settings. Use this runner for an isolated, single-turn local test. Run from the Relay project folder.

    bench/local-cli/run-local claude "Reply with READY"
    bench/local-cli/run-local gemini "Reply with READY"

Each invocation starts a temporary, authenticated HTTP endpoint on loopback and a separate CLI process with an empty temporary working directory and home. It runs Qwen2.5-Coder-0.5B-Instruct-4bit through Claude Code or Llama-3.2-1B-Instruct-4bit through Gemini CLI. The adapter extracts the delimited user message, omitting client system messages, history and tool definitions. It does not offer interactive coding or native tool calls. Local inference needs Apple Silicon GPU access. The clients may make auxiliary requests. No real provider key or sign-in is passed. No shared global API endpoint is changed.

local.env is ignored by Git. It points to the existing Python environment and MLX model folders on this Mac in the Codex workspace. Keep those files available. For another machine set RELAY_PYTHON, RELAY_QWEN and RELAY_LLAMA to absolute paths. The test used Python 3.11, mlx-lm 0.32.2, mlx 0.33.0, pytest and the Requests test dependencies. The model weights are excluded from this distribution. The user-managed Node installation has Claude Code 2.1.358 and Gemini CLI 0.74.1.

## Reproduce the narrow test

Use only a disposable, trusted checkout. The trial writes a test, uses the partial task and simulates a 5% gate on the claude-local channel. It leaves the gate in that checkout. From the Relay root with npm packages installed, run

    relay="$PWD"
    demo="$(mktemp -d)/requests"
    git clone --depth 1 --branch v2.32.3 https://github.com/psf/requests.git "$demo"
    cp relay.py RELAY.md "$demo/"
    mkdir "$demo/.relay"
    cp .relay/*.cjs .relay/*.py .relay/*.json "$demo/.relay/"
    ln -s "$relay/.relay/node_modules" "$demo/.relay/node_modules"
    cd "$demo"
    "$relay/bench/local-cli/run-local" trial
    git diff -- tests/test_utils.py
    cat .git/relay-demo.json

The harness runs the real implementation to measure the array, sends it through Claude Code, saves that response in Relay, simulates low quota, checks that the next managed turn is blocked and launches a fresh Relay process. Gemini CLI receives the previous reply. The harness checks both values, appends a fixed test template with the observed array, checks stale evidence, runs the utility suite and verifies a fresh resume. It never executes generated code. This is a test of data transfer with explicit copy prompts selected after prompt trials. It does not test independent reasoning or provider billing.

first-attempt.json preserves the initial flawed code proposal. Its match flags only checked for an embedded array. Qwen chose itertools.islice, which was wrong. The harness discarded code and used the exact recorded values. An unrelated test hit a stale temporary file. With a fresh TMPDIR the suite passed. rejected.json is a second run where the stronger checks rejected explanatory text and wrote no test. The earlier attempts used longer prompts. trial.py reproduces only the final transfer test. All numeric token counts are MLX native input tokens for extracted prompts. Repeated requests count separately. They cannot establish savings versus a hosted assistant.
