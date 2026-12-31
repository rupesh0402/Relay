# Relay 0.3 | Requests handoff trial

The short handoff reduced receiver input by about 60% compared with replaying a focused investigation. Including the full start file and rereading the function reduced that advantage to about 18%. The models made frequent mistakes. The most reliable result came from recording what ran and asking the receiver to repeat the measurement.

## Measured input tokens and correct responses

Each cell shows summed receiver prompt tokens for three separate prompts and successful cases out of three. Counts use the receiver's actual native chat template. Percentages compare against the corresponding replay. Output tokens are excluded.

| Context | Qwen to Llama | Llama to Qwen |
|---|---:|---:|
| Replay of investigation | 2,204 · 0/3 | 2,147 · 0/3 |
| Packet | 896 · 0/3 (59.3% fewer) | 845 · 1/3 (60.6% fewer) |
| Start file + packet + function | 1,799 · 0/3 (18.4% fewer) | 1,751 · 1/3 (18.4% fewer) |
| Function alone | 392 · 0/3 | 374 · 0/3 |
| Replay + measurement | 2,258 · 0/3 | 2,201 · 0/3 |
| Packet + measurement | 950 · 3/3 (57.9% fewer) | 899 · 3/3 (59.2% fewer) |

## What actually ran

Requests v2.32.3, commit 0e322af87745eff34caffe4df68456ebc20d9068. The utility suite passed 203 tests, skipped 13 and issued six warnings. The graph found 16 downstream candidates for src/requests/utils.py, including the models.py caller. An isolated harness on Apple Silicon ran Qwen2.5-Coder-0.5B-Instruct and Llama-3.2-1B-Instruct (both 4-bit) in both directions. The sender summarized iter_slices after seeing the function, a caller and a test. The receiver predicted expected arrays for three examples. The harness compared answers with the real implementation.

Qwen attributed decoding behavior from the caller to iter_slices and its summary hit the output cap. Replay included the original summarization instruction, which sometimes distracted the receiver. In the second experiment both conditions were given the observed answer explicitly and asked to copy it. The difference demonstrates a narrow transfer test, not better reasoning. Actual tool startup, provider billing, background instructions, caching and human intervention are outside this comparison. These are independent prompts on a single function, not a production savings estimate or a live hosted-client switch. When the relevant function is known, reading only that function was cheapest.

## Reproduce

See bench/README.md, bench/trial.py and the four JSON result files. The script automates the sender save and receiver load. No model weights are included. For typical work, save a note, record a trusted test with the record command, then ask the next assistant to read RELAY.md and continue. Review stale files and rerun tests before relying on saved observations.
