# Basalt — notes on the scripts

Basalt is its own local inference engine (a Strata fork, basalt.jgulfo.com), not llama.cpp,
vLLM or Strata. It is unpacked **outside this repo** at `C:\basalt-v0.6.0-windows-x64\`
(engine in `bin\`, Python frontend in `serve\`, docs in `docs\`, `.venv` at the archive top,
CUDA 13 runtime DLLs beside the exe). Two model packs are fully downloaded under
`models\`: `Qwen3.8-FN-UD-IQ3_XXS.basalt` (81.59 GB) and `Qwen3.8-FN-UD-IQ4_XS.basalt`
(97,645,345,884 bytes, 90.94 GiB, SHA-256 verified). The launchers, server configurations
and notes live in this `basalt/` folder.

## basalt/start-basalt-iq3xxs-200k-reason-no.bat

Starts the installed Qwen3.8-Flash-Next UD-IQ3_XXS pack with
`qwen38-flash-next-iq3xxs-200k-reason-no.json`.
The Strata `IQ3_S 200K` preset supplies the 204800-token context, int8 KV, GPU 1 as
main with GPU 0 as peer, automatic expert cache and prefill, and sampling defaults
of temperature 0.6, top-p 0.8, top-k 20, min-p 0, presence and frequency penalties 0,
repetition penalty 1 and seed 1. Basalt uses the pack's MTP drafter with a six-token
verification window and suffix drafting disabled. DFlash2 and its draft vocabulary
from Strata have no equivalent for this Basalt pack.

`route-tail-skip: 9` can skip an expert absent from both GPUs when it ranks last
wherever it is selected in the decode window. In a three-prompt coding A/B test
with short inputs and 768 output tokens per prompt, throughput went from 95.2
to 99.0 tokens/s. The generated code differed in all three pairs.

The launcher reserves 1024 MiB of VRAM on the main GPU and caps the resident
expert RAM budget at 31 GiB. A restart with automatic memory sizing failed
while capturing the MTP verification graph.

The web UI and OpenAI/Anthropic APIs are on http://127.0.0.1:8080. Pass `--open` to
open the UI on launch. Stop with Ctrl+C in the launch console. The engine log is
`logs/basalt/<model-id>/engine.log` under the repository root. Basalt and Strata share
port 8080 and both GPUs. Token totals are stored in
`logs/basalt/coding-reason-no.totals.json`.

## basalt/start-basalt-iq4xs-200k-reason-no.bat

Starts the Qwen3.8-Flash-Next UD-IQ4_XS pack with
`qwen38-flash-next-iq4xs-200k-reason-no.json`. It is the IQ3_XXS launcher's
configuration with only the pack changed: the same 204800-token context, int8 KV,
GPU 1 as main with GPU 0 as peer, `vram-reserve-mib 1024`,
`resident-budget-gib 31`, `spec 6`, `route-tail-skip 9`, sampling defaults and
thinking forced off by `serve_reason-no.py`. Token totals go to their own file,
`logs/basalt/coding-reason-no-iq4xs.totals.json`. The engine log is
`logs/basalt/6c2d7bcef46adde5/engine.log`.

The pack was downloaded with `curl.exe` from `jesdga/Qwen3.8-Flash-Next-Basalt`
and its SHA-256 checked against the repository's `lfs.oid`
(`e277c4326319f578b4095aecef2eb3c18efa58e01d7249af63570835ba8a9850`). The download
was interrupted once by a session restart, and the killed run left a 240 MB run of
zeros at the end of what it had written: the file size came out right and curl exited
with code 0, so only the hash check caught it. Always verify the hash after an
interrupted download instead of resuming on top of the existing size.

Placement at start (Basalt 0.6.0; IQ4_XS measured 2026-12-02, IQ3_XXS from its engine
logs of 2026-11-29 and 2026-12-02), 56.2 GiB of experts in all:

| tier | IQ4_XS | IQ3_XXS |
| --- | --- | --- |
| main card (GPU 1) | 3143 slots, 7.22 GiB | 4026 slots, 7.72 GiB |
| peer (GPU 0) | 5731 experts, 13.10 GiB | 6931 experts, 13.10 GiB |
| RAM copy | 31.0 GiB | 31.1 GiB |
| SSD | 2155 experts, 4.9 GiB | 8.4 GiB |

8874 of 24576 experts sit on the GPUs (IQ3_XXS: 10957). From launch to
`/health` reporting `loaded: true` took 40 s. The start prints the same two warnings
as the IQ3_XXS launcher, `host VMM create at 26.00 of 32.10 GiB on CUDA0 failed
(driver code 2)` and `N experts on SSD`.

Throughput A/B against the IQ3_XXS launcher (2026-12-02, temperature 0, three coding
prompts of 51-56 prompt tokens and up to 768 output tokens, one server per pack):

| prompt | IQ4_XS t/s | acc | hit | IQ3_XXS t/s | acc | hit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 91.5 | 84% | 78.8% | 83.6 | 84% | 84.0% |
| 2 | 97.6 | 82% | 85.5% | 104.8 | 80% | 88.9% |
| 3 | 114.7 | 83% | 88.7% | 123.6 | 84% | 91.4% |

The IQ4_XS server had already answered two requests when prompt 1 ran; for IQ3_XXS
prompt 1 was the first request after the load. Over prompts 2 and 3, warm on both
packs, IQ4_XS is 7% slower (106.2 against 114.2 t/s) at the same draft acceptance.
The first request after loading IQ4_XS, a 213-token answer, ran at 56.0 t/s, and a
500-token prose answer with the JSON's sampling defaults at 77.4 t/s (acc 71%).

## basalt/start-basalt-iq4xs-256k-reason-no.bat

Starts the Qwen3.8-Flash-Next UD-IQ4_XS pack with
`qwen38-flash-next-iq4xs-256k-reason-no.json`. It is the 200K IQ4_XS launcher with two
changes: `max-context` is 262144 instead of 204800, and token totals go to their own
file, `logs/basalt/coding-reason-no-iq4xs-256k.totals.json`. Everything else is
unchanged: the same pack, int8 KV, GPU 1 as main with GPU 0 as peer, expert cache
auto, `vram-reserve-mib 1024`, `resident-budget-gib 31`, `prefill auto`, `spec 6`,
`suffix-draft 0`, `route-tail-skip 9`, the same sampling defaults and thinking forced
off by `serve_reason-no.py`.

262144 is Flash-Next's trained context, so no `rope-scaling` is set. The KV grows with
it. The 200K run's engine log has `kv cuda0 667078400 204800 3129134848`, 15,279 bytes
per cell, which puts 262144 cells at about 4,005,292,606 bytes (3.73 GiB): 835 MiB more
than at 204800. The drafter's KV (`kv draft cuda0 44247424 204800 245574016`) adds
about 66 MiB more, so the window costs roughly 900 MiB of extra main-card KV in total.

The engine backs 32,768 cells at start and borrows the rest from the expert cache's
tail: at 204800 that is the last 1,081 slots (2.48 GiB). At 262144 about 385 of those
slots are expected to go to KV, leaving about 700 against the 311 a prompt chunk needs,
so the start should fit. The authority is the start line:

```
elastic KV: about N cells fit in the 1 session (262144 at full context) before the expert cache reaches the 311 slots a prompt chunk needs
```

`N` must be at least 262144; `/v1/status` reports the same figure as
`context.elastic_kv_ceiling`. If it is lower the engine still starts, but a request
past it is refused with a 400: lower `max-context` to the measured ceiling rather than
the KV precision. Watch `N experts on SSD` and the per-request hit rate; the extra KV
is expected to shrink the expert cache (a lower hit rate, more SSD reads at long
contexts) rather than cause an OOM.

`suffix-draft: 0` also avoids the 64 MiB per slot host index that suffix drafting
would take at 262144 tokens.

The engine log is shared with the 200K launcher, `logs/basalt/6c2d7bcef46adde5/engine.log`
(the folder is keyed by the model file), and the server appends to it. Copy the
existing file before the first 256K start to keep the 200K evidence. No measurements
of this configuration are recorded yet; add only real numbers to this section.

## basalt/serve_reason-no.py

Runs the Basalt 0.6.0 Python server from its installation directory using the bundled
venv, with the same `modelfile.cache_root` as the other wrapper (engine logs and
conversation caches under `logs/basalt/<hash>/` in the repository), and replaces
`server.Service` before `server.main()`. It forces `enable_thinking=False` at prompt
preparation even when a client asks for thinking, and drops any `reasoning_effort` a
client sends. The JSON's `reasoning-effort` sets the server default.

## basalt/serve_reason-low.py

The reason-low twin of `serve_reason-no.py`: it runs the Basalt 0.6.0 Python server
from the installation directory with the bundled venv, sets the same
`modelfile.cache_root` (engine logs and conversation caches under
`logs/basalt/<hash>/` in the repository), and replaces `server.Service` before
`server.main()`. Instead of forcing `enable_thinking=False` it forces
`enable_thinking=True` and `reasoning_effort="low"` in `Service.thinking_kwargs`.

A wrapper is needed rather than the JSON key alone. Basalt's `reasoning-effort`
entry is only a default for requests that name no effort, thinking switch or
budget (`serve/service.py`, `Service.thinking_kwargs`); any client field wins
over it. Claude Code sends `thinking: {"type": "adaptive"}`, so without the
override the server default would be bypassed. The override also wins over an
explicit `enable_thinking: false` from a client, deliberately mirroring how
`serve_reason-no.py` wins over a client's thinking-on. Flash-Next's template
accepts `low`, `medium` and `xhigh`; `high` and `max` are mapped to `xhigh`, so
the hard-coded `low` is a valid template value.

Strata's `STRATA_ALLOW_THINKING=1` gate and its `effort_position: "end"` have no
Basalt equivalent; this wrapper is the equivalent of the gate.

## basalt/start-basalt-iq4xs-256k-reason-low.bat

Starts the Qwen3.8-Flash-Next UD-IQ4_XS pack with
`qwen38-flash-next-iq4xs-256k-reason-low.json` and `serve_reason-low.py`: the
256K IQ4_XS launcher with reasoning forced to `low`. Everything not named here
is the 256K reason-no launcher's configuration: 262144-token context, int8 KV,
GPU 1 as main with GPU 0 as peer, expert cache auto, `vram-reserve-mib 1024`,
`resident-budget-gib 31`, `prefill auto`, `spec 6`, `suffix-draft 0`,
`route-tail-skip 9`.

The sampler set comes from the Strata reason configuration
(`strata/qwen3.8-flash-next-iq3_s.coding-reason.json`): temperature 1.0, top-p
0.95, top-k 20, min-p 0, presence and frequency penalties 0, repetition penalty
1, seed 1. The reason-no launcher's 0.6 / 0.8 set stays with the reason-no files.
The level is `low`, not the Strata config's `high`: the Strata launcher maps
`high` to the template's `xhigh`, while this launcher asks for brief thinking.

`spec` stays 6 as in the Basalt launchers. The Strata configuration asks for
`--spec 4` plus DFlash2, which Strata normalises to 6 anyway.

`route-tail-skip 9` is kept even though it is lossy (the start warns): it is the
Basalt launcher's baseline, and the goal here is the reasoning switch alone.

The engine's `answer-room auto` default reserves part of `max_tokens` for closing
the thinking and the answer (a quarter of the cap, between 512 and half the cap),
so a reasoning reply still gets an answer. `reasoning-budget-tokens` stays at 0
(no cap) and `thinking-loop-tokens` at its 256 default; the Strata config sets
neither.

Token totals go to `logs/basalt/coding-reason-low-iq4xs-256k.totals.json`. The
engine log is shared with the other IQ4_XS launchers,
`logs/basalt/6c2d7bcef46adde5/engine.log`. No measurements of this configuration
are recorded yet; add only real numbers to this section.

## basalt/download-progress.ps1

Prints a running download's progress in a console: size in GiB, percent, a bar, the
speed over the last interval, the ETA and the average speed since the script started.
It reads nothing but the target file's size, so it works beside any downloader
(curl, `hf download`). It is not a launcher and starts no engine.

```
powershell -NoExit -ExecutionPolicy Bypass -File basalt\download-progress.ps1 ^
  -File C:\basalt-v0.6.0-windows-x64\models\Qwen3.8-FN-UD-IQ4_XS.basalt ^
  -TotalBytes 97645345884 -IntervalSeconds 60 ^
  -ExitFile logs\basalt\download-iq4xs.exit
```

The status is one line, rewritten in place every interval (a carriage return and
padding to the window width); it is cut to the window width so it never wraps.

- `-File` / `-TotalBytes`: the file being downloaded and its final size in bytes
  (the `size` field of the Hugging Face tree API, `lfs.size` in the model API).
- `-IntervalSeconds` (default 60): the status line is rewritten once per interval.
- `-ExitFile` (optional): a file holding the downloader's exit code. When it appears
  the script prints `DOWNLOAD FINISHED` (code 0 and the full size) or `DOWNLOAD STOPPED`
  (anything else) as its last status line and exits; the window stays open thanks to
  `-NoExit`. The IQ4_XS download writes it after `curl.exe` exits.
- A line ending in `no growth for N s` means the size has not changed; the script does
  not restart anything.
