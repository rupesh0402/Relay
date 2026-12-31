# Reproducing the switch

Use a disposable checkout, Apple Silicon with Metal, Python 3.11, mlx-lm 0.32.2, mlx 0.33.0, transformers 5.27.1 and the normal Requests dependencies. Prepare the pinned npm dependencies in the Relay root. Download local MLX folders mlx-community/Qwen2.5-Coder-0.5B-Instruct-4bit and mlx-community/Llama-3.2-1B-Instruct-4bit from Hugging Face according to their licenses. Model weights are excluded from Relay.

    git clone --depth 1 --branch v2.32.3 https://github.com/psf/requests.git /tmp/relay-requests
    cp relay.py /tmp/relay-requests/
    python bench/trial.py /tmp/relay-requests /path/to/Qwen2.5-Coder-0.5B-Instruct-4bit /path/to/Llama-3.2-1B-Instruct-4bit results.json

The script checks the commit and loads Requests from the checkout. It extracts the function, one caller and an existing test. Qwen supplies a summary. The harness saves that actual answer with a predetermined goal and next action. Llama gets fresh independent prompts for three cases per condition. Its native chat-template input IDs are counted, including the task and model-specific prompt framing. No chat history is shared outside the supplied text. The first literal list in each response is compared to the actual function output, ignoring surrounding prose. No generated code executes.

Replay includes the original investigation and Qwen response. Relay includes the packet alone. Guided includes the complete RELAY.md, packet and function, emulating a first read with source verification. Focused includes only the function. No condition includes shell interaction or tool schema overhead. This tests transfer of a single narrow task, not independent tool use. It does not measure subscription credits, cached tokens, or hosted provider bills. Initial investigation cost is shared. Output lengths are re-encoded separately. The receiver does not automatically run its own tests, so correctness is checked externally.

Two additional conditions were added after the initial comparison. For each input the harness runs the checked-out implementation and captures the output with Relay record. It checks that start.cjs returns the same observation. It then appends the observed array and a copy instruction to either the original packet or the replay. This tests faithful transfer of measured behavior. It explicitly gives both receivers the answer and cannot establish independent reasoning or specification correctness. The first runs are results.json and reverse.json. The expanded runs are observations.json and observations-reverse.json.
