# Basalt — notes on the scripts

Basalt is its own local inference engine (a Strata fork, basalt.jgulfo.com), not llama.cpp,
vLLM or Strata. The launchers and benchmarks target **Basalt 0.11.0** at
`C:\Basalt\basalt-v0.11.0-windows-x64\`, outside this repo. The Windows x64 ZIP
(106,434,979 bytes) was checked against the GitHub release asset SHA-256 before extraction and is
kept in `C:\Basalt\.basalt-v0.11.0-download\`. Before first launch, create a Python 3.13 `.venv`
in the new install with `uv sync --locked --python 3.13`. The 0.11.0 binary, configs and wrappers
have not been run on this stand.

The previous install at `C:\Basalt\basalt-v0.10.0-windows-x64\` is kept for rollback. To
roll back a launcher, change its `cd /d` line to that directory. The benchmarks use `INSTALL` in
`basalt/bench/quality_live.py` and `basalt/bench/route_tail_skip.py`.
The official `basalt-v0.10.0-windows-x64.zip` (98,286,673 bytes, SHA-256
`4b73a23ae413702caa71bf60c27fcbc089a5cdb1756b135b4dc9d1ab848a19b6`) had its size and SHA-256
checked against the release's `release.json` before extraction on 2026-12-21 (the manifest's
minisign signature was not verified; its `min_driver` is 580 and the stand runs 617.42). The
archive has no CUDA libraries and no Python environment, and since 0.8.0 it carries
`pyproject.toml` and `uv.lock` instead of `requirements.txt`: `uv sync --locked` with the stand's
Python 3.13.0 made the `.venv`, with the nine packages 0.7.3's `requirements.txt` pinned and
tqdm's `colorama`. The CUDA 13 DLLs are shared from `C:\Basalt\cuda13\bin`, not copied into the
active engine's `bin\`. Since 0.8.0 the engine needs only the two cuBLAS DLLs there:
`basalt doctor` reports `cuBLAS 13.10.0 (C:\Basalt\cuda13\bin\cublas64_13.dll)`. The other four
stay there for the older installs. The launchers and the A/B harness put that directory first in
the child `PATH` without changing the user or system `PATH`. For manual `basalt.exe` or
`basalt-bench.exe` runs, use `set "PATH=C:\Basalt\cuda13\bin;%PATH%"` in `cmd.exe` first. The
archive stays in `C:\Basalt\.basalt-v0.10.0-download\`.

The 0.7.3 install (`basalt-v0.7.3-windows-x64.zip`, 81,687,865 bytes, SHA-256
`7da2e73c36262bec8d7d320eea5ac13eb8257989ff031332bd4975535ab11fbb`, its `.venv` made from
`requirements.txt`) is unchanged for rollback.

The `.basalt` format and JSON config stay at version 2. `max-running` and `stall-seconds`
were introduced in the 0.7.0 release; since 0.7.2 the default `max-running` is one across
models. The three IQ4_XS configs and the three Mistral 5 Nano ones omit it, as does the Muse
Glimmer one; the five
NVFP4-DQ6_K configs and the Qwen4 one keep their explicit values (4 and 4 slots).
Historical measurements below and in the calculator keep the engine version they ran on.

On 2026-12-11, all five NVFP4 configs loaded on 0.7.3, answered a short API request and
stopped cleanly (262144 or 512000 context; expert-profile writes disabled for the smoke test).
All four IQ3_XXS/IQ4_XS configs with the checked-in settings failed during loading with
`peer experts: stream: out of memory`. Reserving 1536 MiB on the peer did not fix the IQ
starts. The same four unmodified IQ configs loaded on 0.7.0, answered a short API request
at their expected context limit and stopped cleanly. The launchers and the A/B harness moved
to 0.10.0 on 2026-12-21, with checks that did not load a model: `basalt --version`
prints `v0.10.0`, `basalt doctor` finds no problems, `basalt config check` accepts all nine
configs (it prints nothing on success), and the four wrappers import `serve` from the new
`.venv` and answer `--help`. The Mistral 5 Nano start on 0.10.0 is recorded below; the four IQ
configs were not load-tested on that version.

What changed between 0.7.3 and 0.10.0 that a launcher meets at its first start. The bullets come
from the release notes of 0.8.0, 0.9.0 and 0.10.0; none of the engine behaviour was observed on
the stand.

- `basalt serve` runs the `doctor` checks first. The launchers start the Python frontend
  directly, so whether they get the same check was not verified.
- A start refused for its settings exits 78 and is not retried.
- An idle conversation parks once its 15-second grace ends, where the check used to wait for the
  next command.
- The start line prints `verify-window=` where 0.7.3 printed `spec=`.
- The 45 % cap on the page-locked expert copy was lifted on native Linux only; on Windows it
  stays.
- A `/v1/messages` context overflow opens with the wording Anthropic clients look for to
  compact, and an enabled `fit-max-tokens` logs the cap it shortened.
- `basalt-probe` is gone; `bin\` holds `basalt`, `basalt-bench`, `basalt-device` and
  `basalt-vision`.

The Qwen4-35B-A3B pack, `Qwen4-35B-A3B-NVFP4.basalt` (34,384,266,479 bytes, 32.02 GiB),
was downloaded from `jesdga/Qwen4-35B-A3B-Basalt` with `curl.exe` on 2026-12-06 from
`.../resolve/main/Qwen4-35B-A3B-NVFP4.basalt` (the `blob/main` URL is the HTML page, not the
file); its SHA-256, `bf3508be2b110236fe6142182821ef774a7dce3fa18f0c5dc94cd7c49d2531fb` (the
Hugging Face `lfs.oid`), was verified before the `.part` file was renamed.
`basalt/qwen4-a3b-nvfp4-500k-reason-xhigh.cmd` below uses it. The 0.7.3,
0.7.0, 0.6.2 (with upstream `main` build `59183ab50d` overlaid on 2026-12-04) and 0.6.0 installs
remain unchanged for rollback. Four model packs are
fully downloaded under `C:\Basalt\models\`: `Qwen3.8-FN-UD-IQ3_XXS.basalt` (81.59 GB),
`Qwen3.8-FN-UD-IQ4_XS.basalt`
(97,645,345,884 bytes, 90.94 GiB, SHA-256 verified), `Qwen3.8-FN-NVFP4-DQ6_K.basalt`
(131,681,979,197 bytes, 122.64 GiB; the size matches the Hugging Face tree API, the
SHA-256 has not been recomputed locally) and `Qwen4-35B-A3B-NVFP4.basalt`
(34,384,266,479 bytes, 32.02 GiB, SHA-256 verified). The launchers, server configurations
and notes live in this `basalt/` folder.

A fifth pack, `Mistral-5-Nano-Preview-MXFP4.basalt` (59,214,119,810 bytes, 55.15 GiB), was
downloaded on 2026-12-22 from `jesdga/Mistral-5-Nano-Basalt` with a detached `curl.exe`
(`-C - --retry 5 --retry-all-errors`, 21:50 to 23:23 at about 10.6 MB/s); its SHA-256,
`a4112e8130f4ac34979a4e3b41ef93327786e5cb85a8ccc64d8a25a653fcc200` (the Hugging Face
`lfs.oid`), was verified after the download. It is the first pack started on 0.10.0 (see
its section below). On that date `C:\Basalt\models\` held the IQ4_XS, NVFP4-DQ6_K, Qwen4 and
Mistral files; no `Qwen3.8-FN-UD-IQ3_XXS.basalt` was there.

A sixth pack, `Muse-Glimmer-1.5-30B-NVFP4.basalt` (19,307,681,408 bytes, 17.98 GiB), was
downloaded on 2026-12-26 from `jesdga/Muse-Glimmer-1.5-Basalt` with a detached `curl.exe`
(`-L -C - --retry 5 --retry-all-errors`, from `.../resolve/main/Muse-Glimmer-1.5-30B-NVFP4.basalt`
into a `.part` file, 14:36 to 15:07 at about 9.9 MiB/s, exit code 0), while
`download-progress.ps1` printed its progress (the section below); its SHA-256,
`81e22de281e86879333edc91f5a0b1c9e0bbd98c58f9a6da013921260cab385e` (the Hugging Face `lfs.oid`),
was verified before the `.part` file was renamed. It is the first launcher added on 0.11.0.

## basalt/qwen38-flash-next-iq3xxs-200k-reason-no.cmd

Removed. The launcher and `qwen38-flash-next-iq3xxs-200k-reason-no.json` are no longer in the
repository (the JSON was deleted on 2026-12-23), and no `Qwen3.8-FN-UD-IQ3_XXS.basalt` was under
`C:\Basalt\models\` on 2026-12-22. The section stays because the IQ4_XS sections and their
placement table are written against this launcher; everything below describes it as it ran,
and is not a configuration that can be started.

It started the installed Qwen3.8-Flash-Next UD-IQ3_XXS pack with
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

## basalt/qwen38-flash-next-iq4xs-200k-reason-no.cmd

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

## basalt/qwen38-flash-next-iq4xs-256k-reason-no.cmd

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

## basalt/scripts/serve_reason-no.py

Runs the Basalt Python server (see the active install above) from
its installation directory using the install's venv, with the same `modelfile.cache_root` as
the other wrapper (engine logs and
conversation caches under `logs/basalt/<hash>/` in the repository), and replaces
`server.Service` before `server.main()`. It forces `enable_thinking=False` at prompt
preparation even when a client asks for thinking, and drops any `reasoning_effort` a
client sends. The JSON's `reasoning-effort` sets the server default.

## basalt/scripts/serve_reason-low.py

The reason-low twin of `serve_reason-no.py`: it runs the Basalt Python server from the active
installation with its venv, sets the same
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

## basalt/qwen38-flash-next-iq4xs-256k-reason-low.cmd

Starts the Qwen3.8-Flash-Next UD-IQ4_XS pack with
`qwen38-flash-next-iq4xs-256k-reason-low.json` and `serve_reason-low.py`: the
256K IQ4_XS launcher with reasoning forced to `low`. Everything not named here
is the 256K reason-no launcher's configuration: 262144-token context, int8 KV,
GPU 1 as main with GPU 0 as peer, expert cache auto, `vram-reserve-mib 1024`,
`resident-budget-gib 31`, `prefill auto`, `spec 6`, `suffix-draft 0`,
`route-tail-skip 7`.

The sampler set comes from the Strata reason configuration
(`strata/qwen3.8-flash-next-iq3_s.coding-reason.json`): temperature 1.0, top-p
0.95, top-k 20, min-p 0, presence and frequency penalties 0, repetition penalty
1, seed 1. The reason-no launcher's 0.6 / 0.8 set stays with the reason-no files.
The level is `low`, not the Strata config's `high`: the Strata launcher maps
`high` to the template's `xhigh`, while this launcher asks for brief thinking.

`spec` stays 6 as in the Basalt launchers. The Strata configuration asks for
`--spec 4` plus DFlash2, which Strata normalises to 6 anyway.

`route-tail-skip 7` was chosen from a measured sweep of `6`, `7`, `8` and `9` plus the
unflagged reference (`basalt/bench/route_tail_skip.py`, 2026-12-03; three rounds, one
server per arm, round-robin). Weighted decode over the three coding prompts, median of
three rounds; the eight-expression check is out of 24 (three rounds of eight):

| arm | decode tok/s | acceptance | expressions | long context |
| --- | ---: | ---: | ---: | ---: |
| off (exact) | 94.08 | 0.793 | 23/24 | 45.6 tok/s at 198,081 tokens |
| 9 | 94.80 | 0.806 | 23/24 | |
| 8 | 102.28 | 0.794 | 24/24 | |
| 7 | 110.72 | 0.808 | 24/24 | 53.0 tok/s at 198,081 tokens |
| 6 | 109.53 | 0.762 | 22/24 | |

`7` is 16.8% faster than `9` and 17.7% faster than `off`; at 198,081 tokens it decodes
16.2% faster than `off` (53.0 against 45.6 tok/s, acceptance 65% against 70%, fewer SSD
reads) and still returns the needle. Acceptance (0.808) is the best of the five, and
the expression check is 24/24 against `off`'s 23/24. `6` is not faster than `7` and loses
accuracy (22/24) and acceptance (0.762), so it is not used. Every arm started with
`context.elastic_kv_ceiling` 262144, refused no request, and showed no OOM or TDR; PCIe
replays stayed 0/0. All three coding answers ended at the 2048-token cap
(`finish=length`), and each arm's output was identical across its three rounds but
differed from every other arm's, so the text comparison is not a quality score.

The engine's final per-flag `dropped` report needs a graceful engine exit, and the
harness stops the server with `taskkill /T /F`, so the percentage is not recorded; the
start line `warning: --route-tail-skip 7 drops low-ranked missed experts` confirms the
flag was on for every arm.

The engine's `answer-room auto` default reserves part of `max_tokens` for closing
the thinking and the answer (a quarter of the cap, between 512 and half the cap),
so a reasoning reply still gets an answer. `reasoning-budget-tokens` stays at 0
(no cap) and `thinking-loop-tokens` at its 256 default; the Strata config sets
neither.

Token totals go to `logs/basalt/coding-reason-low-iq4xs-256k.totals.json`. The
engine log is shared with the other IQ4_XS launchers,
`logs/basalt/6c2d7bcef46adde5/engine.log`.

At 262144 the start reports 3143 main-card slots (7.22 GiB), 31.0 GiB of expert RAM and
7872 experts on SSD (18.0 GiB) — far more SSD-heavy than the 204800 run's 2155 experts
(4.9 GiB), because the KV takes the expert cache's tail. The elastic ceiling is exactly
262144 (`context.elastic_kv_ceiling`), so 256K fits. The 198k request grew the backed KV
to 217,088 cells and shrank the expert cache from 3143 to 2340 slots without an error.

## basalt/qwen38-flash-next-nvfp4-dq6k-256k-reason-low.cmd

Starts the Qwen3.8-Flash-Next NVIDIA NVFP4-DQ6_K pack with
`qwen38-flash-next-nvfp4-dq6k-256k-reason-low.json` and `serve_reason-low.py`, so thinking
is forced on at `reasoning_effort="low"` regardless of what a client asks. The pack is
NVIDIA's official checkpoint (`nvidia/Qwen3.8-Flash-Next-NVFP4`, revision `fc694b54`) with
the dense projections as Q6_K; its tokenizer, MTP drafter and vision projector come from a
UD-Q4_K_XL base pack. It is 131,681,979,197 bytes (122.64 GiB) and its sections include
`vision/mmproj`, `mtp/dense`, 48 layers, 512 routed experts with top-10, and a 262144
trained context. The pack's own sampling defaults (temperature 1.0, top-p 0.95, top-k 20)
are the JSON's, so they are repeated only to keep the file self-describing.

**This launcher needs 0.7.0 or newer.** The JSON uses `max-running` (the slots the KV pool
may open) and `stall-seconds` (the stall timeout), which 0.6.2 lacks: a model-entry key the
engine has no flag for stopped the start (`--max-running is not an engine flag`). Both are
release features in 0.7.0 (`src/program/cli/arguments.cpp` parses them; `--stall-seconds`
defaults to 60 and this config sets 120; `--max-running` caps the slots at up to 64).
The 0.6.2 equivalent of `max-running` was `parallel`.

Cards are `gpu 0,1` with `gpu-mode peer`, so **GPU 0 is the main card**, unlike the
`1,0` of the other Basalt launchers. The KV is `int8` (required for more than one slot on
Flash-Next), `max-context` is the trained 262144, and `vram-reserve-mib 1024`,
`peer-reserve-mib 800`, `ram-reserve-mib 4096`, `prefill auto`, `spec 8`,
`suffix-draft 3`, `route-tail-skip 7`, `prompt-cache 6`, `prompt-cache-root 2048`,
`checkpoint-pool-mib 4096`, `resident-experts` on and `vision dynamic` are from the
configuration. The alias is `qwen3.8-fn-nvfp4`; `fit-max-tokens` clamps `max_tokens` to
the remaining context instead of a 400.

`max-running 4` means four slots, each reaching the whole 262144 (Flash-Next has elastic
KV, not a KV pool). The authority is the start line
`elastic KV: about N cells fit in the 4 sessions (262144 at full context) ...` and
`/v1/status` `context.elastic_kv_ceiling`; the engine starts even when `N` is below
262144 and refuses a request past it with a 400, so lower `max-context` rather than the KV
precision. Four slots are not covered by any measurement in this file.

The pack needs about 129 GiB of RAM in the 0.6.0 changelog's two-card row, while this
bench has 96 GB (93.7 GiB). The 2026-12-04 start nevertheless placed every expert:
`experts live in VRAM 8.8 GiB (14%), peer GPU 14.5 GiB (23%), RAM 40.0 GiB (63%), file (SSD)
0.0 GiB (0%); 63.3 GiB in all` — the NVFP4 expert bytes are smaller than the dense RAM row
suggests, so nothing is read from the file. The start took 42 s (`loaded 69.0GiB
cuda0=13.3GiB cuda1=0.0GiB ram=55.7GiB`, `kv 0.8/15.1GiB cuda0 elastic slots=4`,
`slots 4 × up to 262144 ctx`, `elastic KV: about 584704 cells fit in the 4 sessions
(1048576 at full context)`, 1244 MiB VRAM free). The engine log is
`logs/basalt/<hash>/engine.log`, the folder keyed by the model file (this pack:
`logs/basalt/aefd5d98dc650ed4/engine.log`).
`expert-profile-save` is the absolute `C:/Basalt/models/qwen38-nvfp4-learned.prof`, so the
learned profile lands in `C:\Basalt\models\qwen38-nvfp4-learned.prof`, not in this
repository. A relative engine path would resolve from the install root — the `.cmd` does
`cd /d "C:\Basalt\basalt-v0.11.0-windows-x64"` — which does not hold the models either.

Token totals go to `logs/basalt/coding-reason-low-nvfp4-dq6k-256k.totals.json`. Four slots
are still not load-tested: the 2026-12-04 run only started the server and checked `/health`.
Benchmark numbers are in
`basalt/bench/results/basalt-bench-nvfp4-dq6k-256k-reason-low.json` (section at the end of
this file).

`route-tail-skip 6` was chosen from the four-arm sweep in
`basalt/bench/results/route-tail-skip-nvfp4-dq6k-256k-sweep.json`: over three rounds the
coding decode median went 99.39 (`off`) -> 108.36 (`8`) -> 112.93 (`7`) -> 119.86 (`6`)
tok/s, so `6` is 20.6% faster than `off` and 6.1% faster than `7`, and the eight-expression
check stayed 72/72 in all three rounds. Its acceptance is 0.7433 against 0.7490 for `7`;
that is draft verification, not output quality. It is still a lossy flag: the start prints
`warning: --route-tail-skip 6 drops low-ranked missed experts` and the engine marks the run
LOSSY. The earlier `off` vs `7` A/B and the `r6` needle run found that the pack itself
misses the ~198k needle in every arm (`finish=stop` after about 285-297 tokens), unlike
IQ4_XS, so long-context recall is a property of this pack/config, not of the flag; at
198,081 tokens the needles decoded 78.8 (`off`), 101.8 (`7`) and 92.3 (`6`) tok/s at the
same ~2.31k t/s prefill, so the short-prompt ordering did not repeat there. One server at a
time: the harness starts and stops its own engine, so the launcher must be stopped first.

## basalt/scripts/serve_reason-medium.py

The `medium` twin of `serve_reason-low.py`: it runs the Basalt Python server from the active
installation with its venv, sets the same `modelfile.cache_root` (engine logs and conversation caches under
`logs/basalt/<hash>/` in the repository), and replaces `server.Service` before `server.main()`.
It forces `enable_thinking=True` and `reasoning_effort="medium"` in `Service.thinking_kwargs`.

The wrapper, not the JSON key, is what guarantees the level. Basalt's `reasoning-effort` entry
is only a default for requests that name no effort, thinking switch or budget
(`serve/service.py`, `Service.thinking_kwargs`), and Claude Code always sends
`thinking: {"type": "adaptive"}`, which would bypass the default. Like the low wrapper, the
override also wins over a client's explicit `enable_thinking: false`. Flash-Next's template
accepts `low`, `medium` and `xhigh`; `high` and `max` are mapped to `xhigh`, so `medium` is a
valid template value and no mapping is involved.

## basalt/qwen38-flash-next-nvfp4-dq6k-256k-reason-medium.cmd

Starts the Qwen3.8-Flash-Next NVIDIA NVFP4-DQ6_K pack with
`qwen38-flash-next-nvfp4-dq6k-256k-reason-medium.json` and `serve_reason-medium.py`, so
thinking is forced on at `reasoning_effort="medium"` regardless of what a client asks. It is
the NVFP4 256K reason-low launcher with only the effort level and the totals file changed:
262144 trained context, int8 KV, `gpu 0,1` with `gpu-mode peer` (GPU 0 is the main card),
`max-running 4`, `fit-max-tokens`, `vision dynamic`, `vram-reserve-mib 1024`,
`peer-reserve-mib 800`, `ram-reserve-mib 4096`, `resident-experts`, `prefill auto`, `spec 8`,
`suffix-draft 3`, `route-tail-skip 7`, `prompt-cache 6`, `prompt-cache-root 2048`,
`checkpoint-pool-mib 4096`, `stall-seconds 120`, the same sampling defaults
(temperature 1.0, top-p 0.95, top-k 20, min-p 0, presence 0, repetition 1.0) and the same
absolute `expert-profile-save`. `route-tail-skip 7` mirrors the reason-low configuration's
current value. Like that launcher it needs 0.7.0 or newer for `max-running` and `stall-seconds`;
the 0.6.2 release rejects the config.

The alias stays `qwen3.8-fn-nvfp4`, so a client configured for that ID keeps working across
the low and medium launchers; the active level is a property of the launch, not of the model
ID. Only one of the two can run at a time — port 8080 and both cards.

Only the effort and the totals path differ from the reason-low JSON, so the start, placement
and elastic ceiling are expected to match that run (`elastic KV: about 584704 cells fit in the
4 sessions`, see above). The engine log is shared with the other NVFP4 launcher,
`logs/basalt/aefd5d98dc650ed4/engine.log`. Token totals go to
`logs/basalt/coding-reason-medium-nvfp4-dq6k-256k.totals.json`. No run of this launcher is
recorded yet; add only real numbers to this section.

## basalt/scripts/serve_reason-xhigh.py

The `xhigh` twin of `serve_reason-low.py`: it runs the Basalt Python server from the active
installation with its venv, sets the same `modelfile.cache_root` (engine logs and conversation caches under
`logs/basalt/<hash>/` in the repository), and replaces `server.Service` before `server.main()`.
It forces `enable_thinking=True` and `reasoning_effort="xhigh"` in `Service.thinking_kwargs`.

As with the low and medium wrappers, the wrapper rather than the JSON key is what guarantees
the level: Basalt's `reasoning-effort` entry is only a default for requests that name no
effort, thinking switch or budget, and Claude Code always sends `thinking: {"type": "adaptive"}`,
which would bypass it. The override also wins over a client's explicit `enable_thinking: false`.
Flash-Next's template accepts `low`, `medium` and `xhigh` directly; `high` and `max` are mapped
to `xhigh`, so `xhigh` skips that mapping and is the deepest level the template renders.

## basalt/scripts/serve_reason-xhigh-sampled.py

The `xhigh` wrapper with the samplers pinned as well. It is `serve_reason-xhigh.py` as far as the
setup goes (the installed server, its venv, the same `modelfile.cache_root`, `server.Service`
replaced before `server.main()`), and `XHighSampledService.thinking_kwargs` still forces
`enable_thinking=True` and `reasoning_effort="xhigh"`. What it adds is `with_defaults`, the one
place where a request's sampling and the defaults meet: the server's method returns the defaults
under the request's own values, and both paths call it, `Service.run` (Chat Completions and
Anthropic's `/v1/messages`) and `ServiceRaw.run_raw` (`/v1/completions`). The wrapper lays
`PINNED` over that result, so the engine receives `temperature 1.0`, `top_p 0.95` and `top_k 64`
whatever the JSON says and whatever a client sends. The `or {}` is for a model without defaults,
where the server's method hands the request's dict back as it is, `None` included.

A request's `thinking` field is not the only thing that bypasses a JSON key: so do `temperature`,
`top_p` and `top_k`. Writing the three into a configuration, as `muse-glimmer-nvfp4-512k-reason-xhigh-t100.json`
does, only sets the default for a request that leaves the field out, which is why this wrapper
exists beside the keys.

What the pin leaves alone: every other field stays the client's or the default's (`seed`, `min_p`,
the penalties, `logit_bias`, `thinking_temperature`, `relaxed_drafting`, `stop`, the grammar). A
greedy request is not greedy on this wrapper: `temperature 0` and `top_k 1` become 1.0 and 64, so
the checkers of `quality_ab.py`, `route_tail_skip.py` and the identity prompts of
`speed_sweep.py --identity`, which all send `temperature 0`, must not run through it. They start
`serve_reason-xhigh.py` (`BASE_WRAPPER`). The three values are the Muse Glimmer pack's own, so a
request that leaves the fields out draws from the distribution it draws from on the xhigh wrapper.

Checked on 2026-12-26 with engine 0.11.0's server and no model:

- The class alone, built with `__new__`. `with_defaults({"temperature": 0, "top_p": 1, "top_k": 0,
  "seed": 7})` gave `temperature 1.0, top_p 0.95, top_k 64` and kept `seed 7`; with the defaults set
  to other values and the request empty it gave the pinned three and the defaults' other keys;
  `with_defaults(None)` gave the pinned three; `thinking_kwargs({"enable_thinking": False,
  "reasoning_effort": "low"})` gave `enable_thinking True, reasoning_effort "xhigh"`.
- Once through the HTTP server, started with `--mock-engine --port 8099` and `MockEngine` replaced
  by a subclass that prints the sampling it receives. A Chat Completions request asking
  `temperature 0, top_p 1, top_k 0, seed 7`, a Messages request with `temperature 0.2, top_k 1`
  and a `/v1/completions` request with `temperature 0` all reached the engine as
  `temperature 1.0, top_p 0.95, top_k 64`, the first with its `seed 7`. The scripted engine stands
  where the model would be; what the Muse Glimmer engine writes at these values is the pack's own
  behaviour and is not measured here.

## basalt/qwen38-flash-next-nvfp4-dq6k-256k-reason-xhigh.cmd

Starts the Qwen3.8-Flash-Next NVIDIA NVFP4-DQ6_K pack with
`qwen38-flash-next-nvfp4-dq6k-256k-reason-xhigh.json` and `serve_reason-xhigh.py`, so thinking
is forced on at `reasoning_effort="xhigh"` regardless of what a client asks. It is the NVFP4
256K reason-low launcher with the effort level, the totals file and the absence of
`route-tail-skip` changed: 262144
trained context, int8 KV, `gpu 0,1` with `gpu-mode peer` (GPU 0 is the main card),
`max-running 4`, `fit-max-tokens`, `vision dynamic`, `vram-reserve-mib 1024`,
`peer-reserve-mib 800`, `ram-reserve-mib 4096`, `resident-experts`, `prefill auto`, `spec 8`,
`suffix-draft 3`, `prompt-cache 6`, `prompt-cache-root 2048`,
`checkpoint-pool-mib 4096`, `stall-seconds 120`, the same sampling defaults
(temperature 1.0, top-p 0.95, top-k 20, min-p 0, presence 0, repetition 1.0) and the same
absolute `expert-profile-save`. `route-tail-skip` is deliberately absent: it was removed from
the JSON in `df1de9d` (2026-12-06), so this launcher is lossless; the reason-low launcher keeps
7. Like that launcher it needs 0.7.0 or newer for `max-running` and `stall-seconds`;
the 0.6.2 release rejects the config.

The alias stays `qwen3.8-fn-nvfp4`, so a client configured for that ID keeps working across
the low, medium and xhigh launchers; the active level is a property of the launch, not of the
model ID. Only one of them can run at a time — port 8080 and both cards.

The effort and the totals path differ from the reason-low JSON and `route-tail-skip` is
absent, so the start, placement and elastic ceiling are expected to match that run's
(`elastic KV: about 584704 cells fit in the 4 sessions`, see above) apart from the flag's
absence. The engine log is shared with the other NVFP4 launchers,
`logs/basalt/aefd5d98dc650ed4/engine.log`. Token totals go to
`logs/basalt/coding-reason-xhigh-nvfp4-dq6k-256k.totals.json`.

Run 2026-12-06 on engine 0.7.0 (the binary reports `v0.7.0`): `/props` `build_info` is
`basalt 0.7.0`, `/health` reports `loaded: true` at `max_context 262144`, and the engine log
says `session is up (engine 0.7.0)`. The start loaded 68.4 GiB in 41.5 s —
`cuda0=13.5GiB cuda1=0.0GiB ram=54.9GiB` — with `kv 0.8/15.1GiB cuda0 elastic slots=4` and
`slots 4 × up to 262144 ctx, others queue`. Unlike 0.6.2/main, the console announces the
config's `max-running=4` and `stall-seconds=120`. It also prints `warning: prompt split: off
(CUDA1's weights: dense_i8: the pack has no  section)`; what that warning means on this pack
is not established yet. One 59-token prompt answered `finish=stop` with 29 completion tokens
at 63.9 t/s, acceptance 79 %, `hit=54.8% pcie=32.1%`; after the stop both cards were empty and
port 8080 was free.

The engine's `answer-room auto` (see the IQ4_XS reason-low section) applies here unchanged,
since neither the JSON nor the wrapper sets `reasoning-budget-tokens`.

## basalt/qwen38-flash-next-nvfp4-dq6k-256k-reason-xhigh-opt.cmd

Starts the Qwen3.8-Flash-Next NVIDIA NVFP4-DQ6_K pack with
`qwen38-flash-next-nvfp4-dq6k-256k-reason-xhigh-opt.json` and `serve_reason-xhigh.py`, so
thinking is forced on at `reasoning_effort="xhigh"` regardless of what a client asks. It is the
xhigh launcher tuned for one Claude Code client without any lossy flag: `route-tail-skip`,
`route-prior` and `relaxed-drafting` are all off, `kv` stays `int8` (measured lossless against
fp16), and the pack, 262144 context, `gpu 0,1` with `gpu-mode peer` (GPU 0 is the main card),
`fit-max-tokens`, `vision dynamic`, `vram-reserve-mib 1024`, `peer-reserve-mib 800`,
`ram-reserve-mib 4096`, `resident-experts`, `spec 8`, `suffix-draft 3`, `prompt-cache 6`,
`prompt-cache-root 2048`, `stall-seconds 120` and the absolute `expert-profile-save` stay as in
the xhigh launcher.

Four settings differ:

- `max-running 1` instead of 4. One Claude Code client runs one request at a time, and the
  engine documentation says more slots cost KV and expert-cache VRAM. The 0.7.0 start logged
  `0.11 GiB of KV cache and state per slot (262144 tokens)` and `the slots beyond the solo one
  take 0.34 GiB of VRAM on CUDA0 that the expert cache would otherwise hold`; the three extra
  `suffix-draft` indexes cost 3 × 64 MiB of host RAM at this context. Parallel requests now
  queue.
- `checkpoint-pool-mib 2048` instead of 4096. With one slot and `prompt-cache 6`, six
  Flash-Next checkpoints are about 6 × 118 MB = 708 MB, so 2 GiB still holds them; the other
  2 GiB of page-locked RAM go to the RAM expert copy and its lendable slots. The 4-slot start
  kept only 1744 of its 3496 lendable slots' experts in RAM because of that limit. The pool is
  held from start and a pool below two checkpoints stops the start; 2048 is far above that.
- `prefill auto:32768` instead of `auto`. It is the same ceiling the NVFP4 auto path already
  used (the docs give 32,768 for packs whose expert blobs exceed 1.5 MiB), pinned in the file.
- Sampling is the project's coding profile: temperature 0.6, top-p 0.8, top-k 20, min-p 0,
  presence 0, repetition 1.0, instead of the checkpoint's 1.0 / 0.95. A sharper distribution
  is steadier for code and is expected to raise draft acceptance; it changes the sampling
  policy, not the numerics.

`expert-profile-save` points at the same `C:/Basalt/models/qwen38-nvfp4-learned.prof` as the
xhigh launcher. The profile is an expert ranking, not a slot count, and both launchers run the
same coding workload, so sharing it lets either start warm; the file does not exist yet, so
both start from the shipped `data/profiles/qwen4exp-48x512.prof`. The alias stays
`qwen3.8-fn-nvfp4`; only one Basalt launcher can run at a time (port 8080 and both cards).
Token totals go to `logs/basalt/coding-reason-xhigh-opt-nvfp4-dq6k-256k.totals.json`. The
engine log is the pack-keyed `logs/basalt/aefd5d98dc650ed4/engine.log`.

Run 2026-12-06 on engine 0.7.0, A/B against the xhigh launcher with the same
`serve_reason-xhigh.py` wrapper (`route_tail_skip.py --arms off --rounds 1`, one round per arm,
`expert-profile-save` removed from both temporary copies). Three coding prompts of 2048 tokens
each at the config's samplers, then three checked requests of eight Python expressions at
temperature 0:

| arm | decode tok/s (3 prompts) | acceptance | expressions | 198k prefill | 198k decode |
| --- | --- | ---: | ---: | ---: | ---: |
| xhigh (4 slots, 4096) | 71.18 (69.1/74.4/68.4) | 0.7144 | 23/24 | 2,137.9 t/s | 59.7 |
| xhigh-opt (1 slot, 2048) | 83.22 (87.9/80.6/79.5) | 0.7630 | 24/24 | 2,194.9 t/s | 63.7 |

`xhigh-opt` is 16.9% faster over the three coding prompts and 6.7% faster at 198,093 tokens;
its draft acceptance is 4.9 points higher. Both arms returned `ORBITAL-7741` at 198,093 tokens
(`finish=stop`, 72 tokens), so the needle misses recorded in the `route-tail-skip` sections
belong to the reason-low effort, not to xhigh. The single 23/24 is variant 1 of the baseline
missing expression `g` (`sum(i * i for i in range(5) if i % 2 == 0)` = 20); the opt arm
returned 24/24. One round per arm, so the decode figure is the configuration's gain, not a
median. The samplers also changed (1.0/0.95 to 0.6/0.8), which raises acceptance on its own,
so the number is the whole configuration's, not a single-knob effect. Both arms ran on 0.7.0,
whose known single-request speculative regression applies to both; absolute numbers are not
0.6.x numbers.

A manual start of the same config reported `elastic KV: about 262144 cells fit in the 1
session`, `/v1/status` `elastic_kv_ceiling` 262144, 63.57 GiB of experts in page-locked RAM,
3501 GPU cache slots, 3191 of the 3501 lendable slots with a RAM copy (the 4-slot xhigh start
kept 1744 of 3496), SSD 0%, 988 MiB of VRAM free and PCIe replays 0/0. The 4-slot A/B arm
backed a 576,768-cell aggregate pool; the 1-slot arm backs exactly one full 262,144 context,
which is the configured maximum. The launcher remains the lossless arm of the speed/accuracy
choice: `route-tail-skip 7` measured +15% decode on this pack (113.0 against 98.1 tok/s,
2026-12-04) but is lossy, and stays out.

## basalt/qwen38-flash-next-nvfp4-dq6k-256k-reason-low-opt.cmd

Starts the Qwen3.8-Flash-Next NVIDIA NVFP4-DQ6_K pack with
`qwen38-flash-next-nvfp4-dq6k-256k-reason-low-opt.json` and the xhigh-opt launcher's wrapper,
`serve_reason-xhigh.py`. The file is `qwen38-flash-next-nvfp4-dq6k-256k-reason-xhigh-opt.json`
with three keys changed: `reasoning-effort` is `low`, and the samplers are the checkpoint's
temperature 1.0 and top-p 0.95 instead of the coding profile's 0.6 / 0.8. Everything else is as
in the xhigh-opt section above: 262144 context, `max-running 1`, `fit-max-tokens`, `gpu 0,1`
with `gpu-mode peer`, `spec 8`, `suffix-draft 3`, and no `route-tail-skip`, `route-prior` or
`relaxed-drafting`.

The name reads `low`, but the wrapper wins: it pins `reasoning_effort="xhigh"` over the JSON's
default and over anything a client sends, so the effort in effect is `xhigh`. What separates
this launcher from xhigh-opt is the sampling alone (1.0 / 0.95 against 0.6 / 0.8). Starting it
through `serve_reason-low.py` would run the file at `low`; that change has not been made.

Token totals go to `logs/basalt/coding-reason-xhigh-opt-nvfp4-dq6k-256k.totals.json`, the
xhigh-opt launcher's file, so the two launchers add to the same totals. The alias stays
`qwen3.8-fn-nvfp4`. No measurements of this configuration are recorded; add only real numbers
to this section.

## basalt/qwen4-a3b-nvfp4-500k-reason-xhigh.cmd

Starts the Qwen4-35B-A3B NVFP4 pack with `qwen4-a3b-nvfp4-500k-reason-xhigh.json` and
`serve_reason-xhigh.py`, so thinking is forced on at `reasoning_effort="xhigh"` regardless
of what a client asks. The pack is `Qwen4-35B-A3B-NVFP4.basalt` (34,384,266,479 bytes,
32.02 GiB, SHA-256 verified above), from `jesdga/Qwen4-35B-A3B-Basalt`, built from Qwen's
official BF16 checkpoint with RadixArk's DFlash 2 drafter. It runs the `qwen4exp`
architecture, the one Flash-Next runs: 40 layers (30 gated delta-net, 10 QSA sparse
attention with an indexer), hidden size 2,048, 16 attention heads with 2 KV heads of 256,
256 routed experts per layer (top-8) plus one shared expert, and a native context of
1,048,576. The file holds the n-gram (PLE) table as IQ4_NL — about 11 GiB, most of the
file — the dense projections and output head as int8, the experts as calibrated NVFP4, and
the MTP and DFlash 2 drafters plus the vision tower.

**Two cards, `gpu 0,1` with `gpu-mode peer`, GPU 0 main.** This is the first launcher for
the pack: Basalt's model matrix lists `gpu-mode peer` for Qwen4 as "not measured", unlike
Flash-Next's measured up-to-four cards, so the first start was the test (it passes, see the
run below). The architecture id is
the same `qwen4exp`, so the rows the configuration reference calls "Flash-Next only" are
expected to apply here too; the start log's per-flag `dropped` lines are the check. DFlash 2
runs on one card only, so with two cards the engine uses the pack's MTP drafter by default;
`--drafter` is deliberately not set, and `dflash2` is not asked for because it has no layer
split. `spec` stays at the default 8.

`max-context` is 512000 (500 × 1024, like the other launchers' 262144 = 256 × 1024).
1,048,576 is native, so no `rope-scaling` is set. `kv` is `int8` — Qwen4's other value is
`fp16`, and int8 is the recommended one. The geometry is the same 10 attention layers of
2 KV heads by 256 as Qwen3.6-35B-A3B, whose int8 cache Basalt documents at 10.3 KiB per
position; 512000 positions are therefore about 5.0 GiB. The authority is the start's
`KV pool ...` line: it must back one conversation of the whole 512000. If it does not, lower
`max-context` rather than the KV precision — the engine still starts and refuses a request
past the pool with a 400.

`max-running 4` allows four requests at once, each slot's cells and recurrent state coming
from the shared KV pool; a lone request still reaches the whole 512000. Concurrency itself
is not load-tested.

`ple-io ram` locks the ~11 GiB IQ4_NL n-gram table in RAM instead of reading its rows from
the SSD, which the model card calls the faster choice when the memory is there; this bench
has 95.7 GiB. `docs/platforms.md` notes that on Windows the default `direct` reads through
the file cache. If the engine refuses the RAM copy, drop the key.

`resident-experts` keeps the experts the GPUs cannot hold in the pinned RAM tier, which is
the documented 16 GB-card path. `vram-reserve-mib 1024`, `peer-reserve-mib 800`,
`ram-reserve-mib 4096` and `stall-seconds 120` follow the NVFP4-DQ6_K launchers; the stall
timeout is raised because a prompt layer reading experts from RAM or the SSD can take
longer than the 60 s default. `expert-profile-save` writes a learned placement to
`C:/Basalt/models/qwen4-a3b-learned.prof`; the start places from the shipped
`data/profiles/qwen4exp-40x256.prof`, which was learned on an RTX 5060 Ti. The
`prompt-cache`, `prompt-cache-root` and `checkpoint-pool-mib` values are the engine's
defaults, repeated to keep the file self-describing.

Sampling is the checkpoint's own `generation_config.json` (temperature 1.0, top-p 0.95,
top-k 20, min-p 0, presence 0, repetition 1.0). Qwen4's encoder takes `xhigh`, `high`, `low`
and `off`; `xhigh` is the deepest, and the wrapper is what guarantees it because Claude Code
always sends `thinking: {"type": "adaptive"}`, which would bypass the JSON default.

`vision dynamic` is on and reads images with the in-engine encoder; video stays off because
no FFmpeg DLLs sit beside `basalt.exe`.

`route-tail-skip` is deliberately absent: it is lossy, the matrix lists it off for Qwen4,
and no sweep of it exists on this pack. `suffix-draft` and `prefill` are absent because the
configuration reference names only Flash-Next (and Qwen3.8-27B for suffix drafting).

The alias is `qwen4-35b-a3b`, so a client ID is independent of the effort level and of the
raw Qwen name. One server at a time: port 8080 and both cards, and `basalt-bench` starts
its own engine, so the launcher must be stopped first. Token totals go to
`logs/basalt/qwen4-a3b-500k-reason-xhigh.totals.json`. The engine log is
`logs/basalt/<hash>/engine.log`, keyed by the model file.

Run 2026-12-06 on engine 0.7.0 (`/props` `build_info` `basalt 0.7.0`): **peer mode works on
this pack**, though Basalt lists it as unmeasured. `/health` reports `loaded: true` at
`max_context 512000`, with 4 total slots and the `qwen4 encoder` chat template. The start
loaded 19.9 GiB in 26.6 s: the n-gram table went into system RAM first (10.7 GiB at
4,953 MB/s, 2.4 s), then weights to `cuda0 13.4GiB` and `ram 6.5GiB`. The engine's own tier
line is clearer about the second card: `experts live in VRAM 10.9 GiB (65%), peer GPU 6.0
GiB (35%), RAM 0.0 GiB (0%), file (SSD) 0.0 GiB (0%); 16.9 GiB in all`, with `gpus: RTX
5060 Ti dense, KV, 6607 experts (10.9 GiB); RTX 5060 Ti 3633 experts (6.0 GiB), prompt
layers 20-39`; nvidia-smi showed 15.2 GiB on GPU 0 and 6.3 GiB on GPU 1. The server's
summary line prints that second-card share as `ram=6.5GiB` with `cuda1=0.0GiB`, which is a
label inconsistency in the summary, not a missing placement.

`resident-experts` held a 17.55 GiB page-locked RAM copy of experts as the adaptive swap
source (`auto peer-excl=off ram-experts=17.5GB pool=15`), while every live expert sat in
the two GPU caches; `FileExpertSource` placed 6,607 lendable slots and the prompt path
borrows 4,235 `CUDA0` slots. `kv 0.9/23.8GiB cuda0 elastic slots=4` and the start's
`elastic KV: about 903936 cells fit in the 4 sessions (2048000 at full context)` —
`/v1/status` `elastic_kv_ceiling` 899,072 — so one conversation of the whole 512,000 fits;
the ceiling is 1.7 times the configured context. 878 MiB of VRAM stayed free with
everything loaded. The prompt chunk is 52,480 tokens, and `prompt split` gives CUDA1
layers 20-39 of a long prompt (chunks up to 24,576 tokens, links 28.7/28.7 GB/s, 9,634 MiB
free on that card). The MTP drafter is the one in use (`mtp: draft head over 106,568
tokens`, 512 context rows), as expected with two cards; DFlash 2 is not invoked. The
checkpoint pool made 20 checkpoints of 63.1 MiB (1,325 MiB page-locked).

The start prints `warning: the device-planned MoE tail is off: an expert format the kernels
do not cover`. That is the device MoE tail the lossy routing flags need, so
`route-tail-skip` could not run on this pack even if it were asked for; it is off in the
JSON. Video stays off for lack of FFmpeg DLLs.

One 28-token prompt answered `finish=stop` with 21 completion tokens at 161.7 t/s,
acceptance 86 %, `dl=2.6`, `ttft=0.4s`, `hit=100.0% pcie=11.1%`; the reply carried a
thinking block, so `xhigh` is active through the wrapper. RAM stood at 50.9 of 95.7 GiB
used, 46.45 GiB free. PCIe replays stayed 0/0 through the run, and after the stop both
cards were empty and port 8080 was free. No long-context request was run: the 500k window
is supported by the elastic ceiling above, not yet by a measured prompt. The learned
profile was not written because the server was force-stopped before its exit save.

## basalt/mistral5-nano-mxfp4-512k-reason-high.cmd

Starts Mistral's Mistral 5 Nano Preview with `mistral5-nano-mxfp4-512k-reason-high.json` and
`serve_reason-medium.py`, so thinking is forced on at Mistral's `high` effort regardless of
what a client asks.

The file was `mistral5-nano-mxfp4-262k-reason-high.json` with a 262144 window until
2026-12-23, when in three commits the sampling keys were written out, `max-context` became
524288 and the file took its `512k` name. Everything described below and every measurement in
this section was taken on that 262144 predecessor; this section records no run of the 512k file
itself. The later peer/tensor comparison is in the
`mistral5-nano-mxfp4-512k-reason-high-tensor.cmd` section.

The pack is `Mistral-5-Nano-Preview-MXFP4.basalt` (55.15 GiB, SHA-256
verified above), from `jesdga/Mistral-5-Nano-Basalt`, built from Mistral's release checkpoint
`NemoChonk-Nano-95B-A7B-Preview`: 95B parameters, about 7B active a token. It runs the
`mistral5` architecture, which Basalt 0.9.0 added: 72 sublayers (32 DeltaProduct mixers, 8
sparse attention layers, 28 MoE and 4 dense MLP), hidden size 3,072, 512 routed experts a
layer (top 10) beside a shared expert, a native context of 1,048,576, the release's own MTP
drafter and the Pixtral vision tower. The routed experts are the release's MXFP4 bits, as
released; everything else is MXFP8, BF16 or F32.

The settings are the ones the model card and `docs/models/mistral5.md` of 0.10.0 name; the
launchers for the Qwen packs are the pattern for the form, not for the keys.

**Two cards, `gpu 0,1` with `gpu-mode peer`, GPU 0 main.** A layer split is refused for this
model. The cards cannot reach each other (no P2P on this board), so the peer trades through
the host; the start says so (`warning: peer exchange through the host: cards 0 and 1 cannot
reach each other`).

`max-context` is 262144 (256 × 1024, as the Flash-Next 256K launchers). The model's native
length is 1,048,576, so nothing is scaled. The pool's cells take about 6.4 KB a position on
this model, so the whole window is about 1.6 GiB beside 201 MiB of state a slot; the start's
own line is `KV pool 1841 MiB (cells 1640, a slot's state 201)`. A larger window would cost
expert copies on a 16 GB card: 1,048,576 positions are 6.4 GiB.

`kv` is `int8`: Mistral 5 Nano takes `fp8` (its default) and `int8`, the same rows with the
same scales and bytes, and the model card's speed tables are measured with `int8`.

`spec 4` is Mistral 5 Nano's own default (the anchor and three MTP drafts; the other packs'
8 is not its value), repeated to keep the file self-describing. `vision dynamic` is the one
image mode this model has; without it a request with an image gets a 400. The vision tower
(3.1 GiB) is staged in page-locked RAM.

`reasoning-effort high` is the template's own name for its default level. Mistral 5 Nano takes
`low`, `high` and `max`; its template maps `medium` to `high`, `xhigh` to `max` and `none` to
`low`, and the model always reasons, so `serve_reason-no.py` cannot switch thinking off for
it. The launcher therefore uses the existing `serve_reason-medium.py`, which pins
`reasoning_effort="medium"`, and no new wrapper was added; Claude Code's
`thinking: {"type": "adaptive"}` would bypass the JSON key. For `max` use
`serve_reason-xhigh.py`, for `low` `serve_reason-low.py`.

`fit-max-tokens` clamps a client's `max_tokens` instead of refusing the request with a 400;
Claude Code sends 32768 on every request; the 229376/32768 pair is below the 524288 window,
and no pair has been recorded for it. `ram-reserve-mib 4096`, `stall-seconds 120`, `prompt-cache 6` and
`prompt-cache-root 2048` follow the other launchers.

Deliberately absent, because the configuration reference scopes them to Flash-Next and
Qwen4-35B-A3B or to other models, and the start would print them as `dropped`:
`resident-experts`, `expert-profile-save` (the start places from the shipped
`data/profiles/mistral5-72x512.prof`), `ple-io` (the pack has no n-gram table), `prefill`,
`drafter`, and the lossy `route-tail-skip`, `route-prior` and `relaxed-drafting`, which
Mistral 5 Nano does not take at all.

Also absent on purpose:

- `peer-reserve-mib`. The Qwen launchers set 800; here the default must stay. On Windows the
  RAM experts are pinned through host VMM, whose limit follows the cards' free memory, and a
  peer filled to its reserve leaves room for only part of the RAM tier. With the default
  reserve the start is meant to leave the peer extra headroom for the prompt copies; an
  explicit value is used as given.
- `vram-reserve-mib`: the model's own default is 512 MiB, and the start log says so.
- `max-running`: omitted, so one slot (the default since 0.7.2).
- The sampling keys, in the 262144 file: the pack carries Mistral's own settings from
  `params.json`, so a request that leaves a field out gets those. The 512k file writes the same
  values out. The start line prints `temp=1.0 top_p=1.0 min_p=0.005`.

The alias is `mistral5-nano`. Token totals go to
`logs/basalt/mistral5-nano-512k-reason-high.totals.json` (`...-262k-...` until the rename); the
engine log is
`logs/basalt/1d60ae4189ee0485/engine.log`, keyed by the model file.

**First start, 2026-12-22, on engine 0.10.0** (`/v1/status` `engine: "0.10.0"`) — the first
launcher of this folder started on that version. `basalt config check` accepted the file
silently before it. `basalt ... --gpu-plan` answers `mode: "peer"` for these cards but
`memory: null`, `mistral5: this model's start sizes its memory as it allocates, with no dry
run`, so the start itself was the only placement check.

Loaded in 25 s; the weights read at 4,518 MB/s. What the start printed, in its words:

```
gpus: peer; RTX 5060 Ti (nvidia-smi 0) main, share 0.50; RTX 5060 Ti (nvidia-smi 1) peer, share 0.50 (bandwidth)
VRAM reserve: 512 MiB (the model's default)
1 slot: KV pool 1841 MiB (cells 1640, a slot's state 201), shared scratch 51 MiB
auto     ram-experts=34.4GB pool=15
ram      floor 4.9 GiB of 76.5 GiB free
placed   cuda0 4.3GiB 2.5s
placed   cuda1 14.2GiB 12.8s
placed   ram 33.5GiB 14.2s
peer GPU 1: 4553 experts
expert homes of 512 per layer: main card 0, second card 157, RAM 355, file 0; main card copies 83 (10358 MiB free as the tier opened)
VRAM expert tier 7.49 GiB, 83 of 512 experts per layer (16%); CPU pool 15 workers
weights: 4.28 GiB on the card, experts (MXFP4) 21.67 GiB on the cards (240 of 512 a layer), 32.14 GiB in RAM, embedding 1.50 GiB in RAM; context 262144, int8 KV, MTP drafts 3
RAM allocation: warning: host VMM cap reached on shared (8.88 GiB pinned, 9.54 GiB limit; req 1.11 GiB, host_cap 9.54 GiB (CUDA0 DXGI non-local budget 47.09 GiB, mapping allowance 23.67 GiB, used 4.97 GiB, reserve 1.18 GiB), nvml_free 1.35 GiB, cuda_free 0.61 GiB, vram_cap 20.46 GiB); keeping remaining spans pagea ...
RAM expert tier: 8.88 GiB CUDA-pinned through host VMM
warning: RAM expert tier: 21 of 29 layers not pinned, locked: none (kept pageable)
warning: peer exchange through the host: cards 0 and 1 cannot reach each other
gpus: RTX 5060 Ti dense, KV, 83 of 512 experts per layer (7.5 GiB); RTX 5060 Ti 4553 experts, layers 0-28
checkpoint pool: 9 checkpoints of 30.2 MiB and one for a save, 302 MiB page-locked
```

The main card holds only the dense weights and copies of experts (no homes), the peer a block
of experts from every layer, and 355 of 512 experts a layer live in RAM. **Most of that RAM
tier is not pinned**: 8.88 GiB of 32.14 GiB went through host VMM before its cap, and 21 of
the 29 expert layers stay pageable. No `peer headroom for prompt copies` line was printed,
so the headroom `docs/models/mistral5.md` describes did not appear on this start; the docs say
a pageable layer is copied to the main card at about half the rate in every prompt chunk and
keeps its experts on the CPU in decode. No long prompt was run in that first session to see
what that costs; the comparison below has one.

Two requests, one at a time, through `/v1/chat/completions`:

| prompt | generated (reasoning) | tg | acc | dl | ttft | hit | pcie |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 22 tokens, "Reply with exactly the word: ready" | 29 (26) | 77.2 t/s | 36 % | 1.8 | 0.7 s | 76.4 % | 33.3 % |
| 35 tokens, a Python function to merge two sorted lists | 487 (321) | 84.7 t/s | 65 % | 2.2 | 0.3 s | 57.1 % | 35.9 % |

Both ended `finish=stop` with a `reasoning_content` block and a correct `content`; the second
accepted 263 of 405 drafts over 224 decode windows. These are two short prompts, not a
benchmark: the 22- and 35-token reads ran as decode windows (33 and 124 tok/s), so no prompt
read rate was measured. `/v1/status` afterwards showed `context.max_positions 262144`, one
serving slot, `vision` enabled and available, `reasoning.supported_efforts ["high"]`,
`default_effort "high"`, GPU 0 at 12,953 MiB and GPU 1 at 14,668 MiB, RAM 50.3 of 95.7 GiB.
PCIe replays were 0/0 on both cards before and after.

The server was then force-stopped (its `python.exe` and `basalt.exe` ended, as the Qwen4 run
above was): port 8080 was free, both cards back at 0 MiB and RAM at 84.5 GiB free. The totals
file holds the two requests (57 prompt, 516 written tokens). Not run: an image, a tool call and
more than one slot.

**Peer against one card, 2026-12-22, same engine.** The question was what the second card is
worth on this stand, given that most of the RAM tier stays pageable beside it. The one-card arm
is this configuration with `gpu "0"` and no `gpu-mode` (a temporary JSON under `logs/basalt/`,
started through `serve_reason-medium.py` directly; nothing tracked was added). Both arms loaded
cold, answered the same short request and then the same 28,302-token prompt: 700 numbered
"record" lines of made-up words with one passphrase in the middle, the passphrase asked for at
the end. Each figure is one request on one start, with the pack's own sampling (temperature
1.0), so the two arms generated different token counts.

| | peer, `gpu 0,1` | one card, `gpu 0` |
| --- | --- | --- |
| loaded (`/health` `loaded: true`) | 21 s | 27 s |
| expert homes a layer: main / second / RAM | 0 / 157 / 355 | 0 / 0 / 512 |
| experts on the cards, in RAM | 21.67 GiB, 32.14 GiB | 7.49 GiB (copies), 46.31 GiB |
| RAM tier pinned through host VMM | 8.88 GiB | 36.75 GiB |
| layers not pinned (kept pageable) | 21 of 29 | 6 of 29 |
| `mapping allowance` in the VMM cap line | 23.67 GiB | 47.09 GiB |
| RAM in use with the model idle | 50.4 GiB | 63.3 GiB |
| short request, decode | 447 tokens, 81.9 t/s | 381 tokens, 61.9 t/s |
| 28,302-token prompt read | 2272 t/s, ttft 12.5 s | 3283 t/s, ttft 8.7 s |
| decode after the long prompt | 85.6 t/s | 59.0 t/s |

Both arms found the passphrase. The second card raises decode by about a third (77–86 t/s
against 57–62 t/s over the three requests of each arm, counting the first start's) and lowers
the long prompt's read by about the same share. The cause is in the cap line: with both cards
in use the host VMM mapping allowance is 23.67 GiB, half the 47.09 GiB of the one-card start
(the `CUDA0 DXGI non-local budget` is 47.09 GiB in both), so the peer start pins 8.88 GiB of
its 32.14 GiB RAM tier and leaves 21 layers pageable, where one card pins 36.75 GiB and leaves
6. `docs/models/mistral5.md` says a pageable layer is copied to the main card at about half
the rate in every prompt chunk, which is the slower read; in decode those layers keep their
experts on the CPU, and the peer's own 157 experts a layer still repay that here.

The launcher keeps `gpu 0,1`: an agent's turns spend far more time decoding than reading once
a prefix is checkpointed, and the difference on a 28K prompt is 3.8 s. For a workload of long,
uncached prompts and short answers the one-card placement reads faster; it is this file with
`gpu "0"` and `gpu-mode` removed, at 63 GiB of RAM in use. Not measured: whether the allowance
can be raised, images, tool calls, more than one slot. PCIe replays were 0/0 on both cards
after both runs; each server was force-stopped and left the cards at 0 MiB.

## basalt/download-progress.ps1

Prints a running download's progress in a console: size in GiB, percent, a bar, the
speed over the last interval, the ETA and the average speed since the script started.
It reads nothing but the target file's size, so it works beside any downloader
(curl, `hf download`). It is not a launcher and starts no engine.

```
powershell -NoExit -ExecutionPolicy Bypass -File basalt\download-progress.ps1 ^
  -File C:\Basalt\models\Qwen3.8-FN-UD-IQ4_XS.basalt ^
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

## calculator/qwen38-flash-next-config-calculator.html

Both calculators, V2's sources (`calculator-v2/`) and their build and check scripts live in
`calculator/` at the repository root. The catalog, the fixtures and the run documents they read
stay in `basalt/bench/`.

An offline, single-file calculator for Qwen3.8-Flash-Next NVFP4-DQ6_K on the two-card
bench. Open the HTML directly in a browser. Basalt 0.7.3 supplies the rules and the settings
reference; the numeric anchors are historical Basalt 0.7.0 measurements from 2026-12-06. It
does not call the engine, generate a launch config, or predict exact performance.

- **Request scenario** describes the workload: tokens after the chat template (including media),
  reused prefix, requested output cap, estimated thinking and visible tokens, simultaneous
  arrivals, image and output mode. The warm-prefix scenario records actual assumed reuse, not
  just a repeated substring. Choosing a scenario does not change model settings.
- **Configuration profile** changes server/engine settings without changing the workload.
  The calculator starts at xhigh-opt. The initial reference is the historical xhigh arm
  (four slots, T1.0/P0.95 and a 4096 MiB checkpoint pool), not Basalt's defaults. New profiles
  are candidates: quick edit, seeded A/B, four clients, long session and structured output.
  Profile and reference rows are always evaluated on the same active scenario. Pinning keeps
  settings, not a second workload. Old state JSON still loads; `expectedTokens` is split into
  estimated thinking and answer tokens on import. State JSON is not the engine's config format.
- **Request timeline** separates admission, queue, fresh prefill, TTFT, TTFA (first visible
  token or start of a tool call) and completion. The last of a wave of simultaneous arrivals
  waits for each preceding wave to finish; this is a heuristic, not a simulation of batching.
  Image encoding, time to restore a prefix, API buffering and total throughput are not
  predicted. The context margin is eight tokens, `fit-max-tokens` clamps generation rather
  than prompt length, and `answer-room` uses the effective cap. Thinking closure cost depends
  on the tokenizer and is estimated. A refused request has no answer metrics.
- **Dependencies** is a searchable offline reference, filterable by stage and criterion. It
  checks one modeled change at a time; it also lists documented flags that are qualitative,
  unmodeled, or not applicable on Flash-Next/Windows. The five radar axes are decode, TTFA,
  relative code accuracy, stability and repeatability; real units and missing values are in
  the table. There is no code score for JSON, tools, images or flags with unmodeled impact on
  output. Greedy is not a quality or cross-run identity guarantee; the sampled seed comparison
  assumes the same history and order, one request at a time. Route-tail-skip's measured speed
  gain was specific to its experiment and is not included in predicted decode.

The 0.7.0 A/B anchors were 83.22 and 63.7 tok/s for xhigh-opt at short and 198,093-token
prompts, and 71.18 and 59.7 for xhigh. The arms changed slots, checkpoint pool, prefill
settings and samplers together; the model cannot isolate the effect of one of those settings.
The 24/24 result was a small Python-expression check at temperature 0, not a general coding
benchmark. The index is not a probability. To recalibrate on 0.7.3, repeat on the same hardware,
pack, prompt and session history, changing one variable at a time. Measure cold and warm runs
separately. Record per-stream and total decode tok/s, TTFT/TTFA, failures and truncation,
repeated-output agreement and actual code/schema/tool-argument checks.

On desktop the controls and analysis panes scroll independently; at 980 px and below they
stack. Query parameters `?theme=light|dark` and `?tab=radar|bars|context|map|deps` select a
view. `#selftest` or `?selftest=1` runs the self-test on load. Local state is optional and guarded;
use the copy/paste UI to carry state between browsers.

Verification from the repository root:

```
node calculator\verify-calculator.mjs
node calculator\verify-calculator.mjs "C:/Basalt/basalt-v0.7.3-windows-x64/docs"
node calculator\verify-calculator-cdp.mjs
powershell -ExecutionPolicy Bypass -File calculator\verify-calculator.ps1
```

The second command additionally checks coverage against the local 0.7.3 docs. Its path stays on
the 0.7.3 install: V1's tables were built from that version's docs, and the install remains on
disk for rollback. The Node model
check extracts `MODEL_START..MODEL_END`; the Chrome/Edge CDP check exercises scenarios, profiles,
search/filter, keyboard navigation, disabled/invalid results and the two-pane layout at 1440
and 360 px without external page requests. CDP profiles and screenshots stay in the gitignored
`logs/calc-verify/` directory. No Basalt server is needed for either check.

## basalt/bench/route_tail_skip.py

A standard-library A/B for the engine's `--route-tail-skip` on the 256K reason-low
configuration given by `--config` (default: the IQ4_XS one,
`qwen38-flash-next-iq4xs-256k-reason-low.json`). `--wrapper` (default
`basalt/scripts/serve_reason-low.py`) selects the Python server wrapper, so the same harness can drive
the xhigh launchers with `serve_reason-xhigh.py`. For each arm it writes a temporary copy
of the configuration under `logs/basalt-bench-rt/` (named `<config stem>-<arm>.json`) with
only `route-tail-skip` changed (`off` removes the key) and `expert-profile-save` removed
from both `engine` and the model entry, so a run never rewrites the learned placement and
both arms start from the same profile. `route-tail-skip` is likewise removed from both
places before a value is set, so `off` stays off when the base config carries a top-level
value. It then starts the wrapper given by `--wrapper` with the
bundled venv and `--totals-file none`, waits for `/health` (`loaded`, `max_context`
262144), sends one warm request, three coding prompts of 2048 tokens at the config's
samplers, and three checked requests (eight Python expressions, `temperature 0`,
`max_tokens 1024`), then stops the server and keeps the engine log lines that name the
flag. Arms run round-robin; every run appends to the `--results` file (default
`basalt/bench/results/route-tail-skip-iq4xs-256k.json`).

```
python -I basalt\bench\route_tail_skip.py --rounds 3
python -I basalt\bench\route_tail_skip.py --smoke --results logs\basalt-bench-rt\smoke.json
python -I basalt\bench\route_tail_skip.py --needle-arms off,r7
python -I basalt\bench\route_tail_skip.py --config basalt\qwen38-flash-next-nvfp4-dq6k-256k-reason-low.json ^
  --arms off,r7 --rounds 3 --results basalt\bench\results\route-tail-skip-nvfp4-dq6k-256k.json
python -I basalt\bench\route_tail_skip.py --config basalt\qwen38-flash-next-nvfp4-dq6k-256k-reason-xhigh-opt.json ^
  --wrapper basalt\scripts\serve_reason-xhigh.py --arms off --rounds 1 --needle-arms off ^
  --results logs\basalt-bench-rt\xhigh-opt.json
```

`--needle-arms` runs the long-context check instead: a fact in the middle of a
~198,000-token prompt, then a request for the code, recording prefill and decode tok/s
and whether the code came back. The harness stops the server with `taskkill /T /F`, so the
engine does not write its final `route-tail-skip R: ... dropped` / `TIER` lines; the
start's lossy warning and the measured throughput carry the flag evidence instead. One
server at a time: port 8080 and both cards must be free before a run. The server starts from the harness's own
`INSTALL`, the 0.11.0 install.

## basalt/bench/speed_sweep.py

Standard-library A/B of one launcher's configurations on speed, one arm at a time, built on the quality harness's
client, preflight, session and configuration helpers (`quality_live.py`); like `quality_ab.py` and
`route_tail_skip.py` it starts one server at a time on port 8080 with both cards, from a temporary copy of the
launch configuration under `logs/speed-sweep/`, stops only what it started, and refuses a busy stand. `live.bind()`
takes the pack, the window and the engine-refused keys from the `--config` file, so the same script drives the Muse
Glimmer and the Flash-Next launchers. `--config` defaults to the Muse Glimmer xhigh launcher's file, which it
followed to `muse-glimmer-nvfp4-512k-reason-xhigh.json` on 2026-12-26: a default sweep now runs at 524288,
while the recorded sweep below ran at 262144. `--arms` names a group of its table (`engine`: placement and KV arms; 
`sampling`: temperature, top-p, top-k and thinking-temperature arms) or writes one arm out
(`name=key=value;key=value`, the overrides as `quality_ab.py --set` spells them); `--only` keeps named arms;
`--identity` adds twelve greedy prompts whose token streams are compared with the baseline's (the tracked document
holds hashes, never the text). Every chosen arm runs once per round and a `baseline-end` arm closes the sweep, so a
drift of the stand shows against the baseline's own first rounds; each round starts its own server and takes about
three minutes. The verdict `faster` needs the arm's worst round above the baseline's best round;
`no_difference_detected` is the honest third answer. The budget ledger (`logs/speed-sweep/budget.json`) is
cumulative like the quality harness's: a round that does not fit is left as `not_run(budget)`, and a one-off run
passes its own `--ledger`.

```
python -I basalt\bench\speed_sweep.py --dry-run --arms engine
python -I basalt\bench\speed_sweep.py --arms engine --rounds 2 --identity
python -I basalt\bench\speed_sweep.py --arms sampling --rounds 2 --results logs\speed-sweep\sweep-sampling.json
```

## basalt/bench/results/basalt-bench-muse-glimmer-nvfp4-256k.json

The aggregate of six `basalt-bench` runs of this launcher's configuration, 2026-12-26, engine 0.11.0: `--gpu 0,1
--gpu-mode split --max-context 262144 --seed 1 -t conv,struct,prose -p 16384,65536,131072`, one cold engine per
run, raw runs and engine logs under `logs/basalt-bench-muse/` (gitignored). Decode tok/s:

| arm | conversation | structured | prose |
| --- | ---: | ---: | ---: |
| `spec 16`, `kv int8` (the launcher, two runs) | 68.3 / 68.9 | 313.7 / 313.6 | 52.5 / 52.5 |
| `spec 8`, `kv int8` | 67.4 | 172.2 | 52.0 |
| `spec 0`, `kv int8` (the floor) | 27.1 | 26.8 | 27.1 |
| `spec 16`, `kv fp16` (two runs) | 71.6 / 71.6 | 305.4 / 304.9 | 50.2 / 50.0 |

The drafter is everything: without it the pack writes 27 tok/s, so the verify window costs about 37 ms and speed is
acceptance. `spec 8` halves structured output against `spec 16` (172 against 314), so the pack's own window of 16
stays. `kv fp16` is mixed and slower overall: +4.8 % conversation, −2.8 % structured, −4.4 % prose, against int8 —
the launcher keeps int8, the value the author's quality table is measured with. Prefill: 3,320–3,334 tok/s at 16K,
2,337–2,364 at 64K, 1,676–1,701 at 131K; conversation acceptance 29.3–34.8 %, structured 98.1–98.7 %, prose
24.2–24.3 % (conv and prose are sampled, so their texts differ between runs).

## basalt/bench/results/speed-sweep-muse-glimmer-nvfp4-256k.json

The aggregate of the speed sweeps of this launcher's neighbouring configurations, 2026-12-26, engine 0.11.0, one
server per round through `speed_sweep.py` (three coding prompts, a conversation, a prose and a JSON prompt each
round; full per-row documents with hashes but no reply text stay under `logs/speed-sweep/`, gitignored). Every
row is at `max-context 262144`, the window the launcher had that day under its then name
`muse-glimmer-nvfp4-256k-reason-xhigh.json`, which is the name the document's `config` field carries; the
launcher has been at 524288 since, and its sweep has not been run there. The
`engine` arms (two rounds each, plus the twelve greedy identity prompts) all land within ±0.5 % of the baseline's
71.0 tok/s — `share-1-1` 71.2, `gpu-1-0` 71.2, `pool-full` 71.3, `baseline-end` 71.4 — and none takes the verdict
`faster`; `kv-fp16` is `slower` at −1.7 %. This is the 37 ms verify window of the bench above speaking: no
placement or KV change moves acceptance, so nothing moves speed.

The `sampling` arms (two rounds each against the same workload):

| arm | tok/s | vs base | verdict | tok/window | acceptance |
| --- | ---: | ---: | --- | ---: | ---: |
| baseline | 71.2 | — | — | 3.18 | 0.32 |
| top-p 0.8 | 78.1 | +9.9 % | faster | 3.50 | 0.35 |
| temperature 0.6 | 72.2 | +1.6 % | faster | 3.24 | 0.31 |
| top-k 20 | 71.3 | +0.2 % | no difference | 3.18 | 0.30 |
| temperature 0.6 + top-p 0.8 | 71.1 | 0.0 % | no difference | 3.18 | 0.31 |
| temperature 0.8 | 69.9 | −1.7 % | slower | 3.13 | 0.31 |
| thinking-temperature 0.8 | 69.2 | −2.7 % | slower | 3.10 | 0.30 |
| thinking-temperature 0.6 | 71.2 | +0.2 % | no difference | 3.20 | 0.31 |

A third round of top-p 0.8 on a fresh server confirmed it: 78.8 tok/s against a closing baseline of 71.0, verdict
`faster` again — its three rounds (78.1, 78.1, 78.8) sit wholly above every baseline round (70.9–71.4). The
mechanism is the pack's own sampling (temperature 1.0, top-p 0.95, top-k 64): cutting the tail at top-p 0.8 raises
draft acceptance, and on this pack acceptance is speed. Temperature 0.6 alone helps little, and combined with
top-p 0.8 it gives the gain back. None of this is adopted: a sampling change alters the distribution the model
writes from, so it needs the quality A/B (`quality_ab.py --stage B2 --cold --set top-p=0.8`, about 1.6 h) before
it can go into a launcher, and that A/B has not run. The greedy identity check also found the baseline giving
different tokens on some of its twelve prompts between its own server starts (as in B1 on Flash-Next), so the
identity counts are against the baseline's set of answers, not one answer.

The standard built-in benchmark (`bin\basalt-bench.exe`; there is no `basalt bench`
subcommand) on the NVFP4-DQ6_K pack, 2026-12-04, run from
`C:\Basalt\basalt-v0.6.2-windows-x64`:

```
bin\basalt-bench.exe --model C:\Basalt\models\Qwen3.8-FN-NVFP4-DQ6_K.basalt ^
  --gpu 0,1 --gpu-mode peer --kv int8 --max-context 262144 ^
  --resident-experts --vram-reserve-mib 1024 --peer-reserve-mib 800 ^
  --ram-reserve-mib 4096 --prefill auto --spec 8 --suffix-draft 3 --seed 1 ^
  -t conv,struct,prose -p 16384 -o json ^
  --logs C:\MyProjecs\llamacpp\logs\basalt-bench-nvfp4
```

The bench starts its own engine, so the server must be stopped first: one model on both
cards plus ~56 GiB of resident experts leaves no room for two engines. It replaces the
built-in `--max-context` (sized to the fixtures) with the launcher's 262144 and omits the
server-only `prompt-cache*`, `checkpoint-pool-mib` and `expert-profile-save` (a run must not
rewrite the learned profile). Engine log, draft log and stderr progress are in
`logs/basalt-bench-nvfp4\` (gitignored). No `lossy` flags were used.

2026-12-04, engine 0.6.2 @ `59183ab50d`, CUDA toolkit 13.0.88, driver 617.42, power limit
180 W, one repetition (the values are `-o json`'s `summary`):

| test | tok/s | acceptance | draft len |
| --- | --- | --- | --- |
| pp16384 | 1850.01 | — | — |
| tg conv | 76.27 | 71.09 % | 2.14 |
| tg struct | 170.77 | 98.48 % | 6.89 |
| tg prose | 72.67 | 66.70 % | 1.93 |

Engine ready in 38 s (69.0 GiB loaded). Expert tiers from `peer_tier`: VRAM 8.7 GiB (14 %),
peer 14.5 GiB (23 %), RAM 40.0 GiB (63 %), SSD 0.0 GiB; `elastic_kv_ceiling` 565760,
`vram_free_mib` 782 at the end, no spill. `pp16384` read 16676 tokens at 1850 t/s engine
(1514 t/s wall).

## basalt/bench/results/route-tail-skip-nvfp4-dq6k-256k.json

The `route_tail_skip.py` A/B on the NVFP4-DQ6_K 256K reason-low configuration
(`--config basalt/qwen38-flash-next-nvfp4-dq6k-256k-reason-low.json`), 2026-12-04, engine
main build `59183ab50d` placed over the 0.6.2 install. Two arms, `off` (key removed) and
`r7` (`route-tail-skip 7`), round-robin, three rounds, one server per arm. Port 8080 and
both cards were free before the run; PCIe replays stayed 0/0. `expert-profile-save` was
removed from the temporary copies, so the learned profile was neither read nor written.

| arm | decode tok/s (3 rounds) | median | acceptance | expressions | 198k decode |
| --- | --- | ---: | ---: | ---: | ---: |
| off | 96.67, 98.55, 98.13 | 98.13 | 0.7487 | 24/24 | 78.8 tok/s |
| r7 | 111.21, 113.00, 114.69 | 113.0 | 0.7637 | 24/24 | 101.8 tok/s |

`r7` is 15.2% faster on the coding prompts and 29.2% faster at 198,081 tokens (prefill
unchanged at about 2.31k t/s); the round ranges do not overlap. Every coding answer stopped
at the 2048-token cap (`finish=length`). The engine log names the flag only in the `r7` arms
(`warning: --route-tail-skip 7 drops low-ranked missed experts`) and shows no OOM, TDR or
SSD spill; the elastic ceiling was 584,704 (`off`) and 584,448 (`r7`) cells, and the 198k
request grew the backed KV to 202,408 cells, shrinking the expert cache from 3412 to 2322
slots.

The needle check misses in **both** arms: the answer never contains `ORBITAL-7741`, finishes
with `stop` after about 285 (`off`) / 297 (`r7`) tokens, and both reasonings drift into
repeating the filler. On the IQ4_XS pack the same prompt returns the code in both arms, so
this is a property of the NVFP4-DQ6_K pack/build at about 198k, not of `route-tail-skip`;
the flag neither fixes nor worsens it. This A/B made `7` the provisional choice; the
four-arm sweep below then moved the launcher to `6`, which is faster on the short prompts
at the same measured accuracy.

## basalt/bench/results/route-tail-skip-nvfp4-dq6k-256k-sweep.json

A four-arm sweep on the same configuration and packs as the A/B above, 2026-12-04, engine
main build `59183ab50d`, three rounds round-robin, one server per arm: `off`, `r6`, `r7`,
`r8`. Port 8080 and both cards were free; PCIe replays 0/0. The temporary copies had
`route-tail-skip` removed from **both** the `engine` block and the model entry before a
value was set, so `off` is truly off even after the launcher gained a top-level value, and
`expert-profile-save` was removed as before.

| arm | decode tok/s (3 rounds) | median | acceptance | expressions |
| --- | --- | ---: | ---: | ---: |
| off | 94.52, 99.39, 100.91 | 99.39 | 0.7507 | 72/72 |
| r8 | 108.36, 108.23, 110.13 | 108.36 | 0.7465 | 71/72 |
| r7 | 109.47, 114.30, 112.93 | 112.93 | 0.7490 | 72/72 |
| r6 | 119.86, 118.51, 123.87 | 119.86 | 0.7433 | 72/72 |

`r6` is 6.1% faster than `r7` by median (means 120.75 against 112.23, +7.6%) and the round
ranges do not overlap; both hold 72/72. Its acceptance is 0.6 points lower (`r6` 0.7403 to
0.7437 against `r7` 0.7451 to 0.7506), but acceptance measures draft verification, not
output quality. `r8` is slower than `r7` and had one round at 23/24, so the eight-expression
check has noise. On NVFP4 the knee sits one stop lower than on IQ4_XS, where `6` was slower
than `7` (109.53 against 110.72) and lost accuracy (22/24); the pack's placement differs
(63% of experts in RAM, 0% on SSD, 4 slots). The engine log named the flag in every flagged
arm and no OOM, TDR or SSD spill occurred. The `r6` needle run in this file also misses
(`finish=stop` after 288 tokens, "There is no secret access code in the provided text."):
92.3 tok/s decode at 198,081 tokens and 2,311.8 t/s prefill, so the launcher takes `6`.
One server at a time: the harness starts and stops its own engine.

## calculator/qwen38-flash-next-config-calculator-v2.html

A separate offline page based on the unchanged V1 model code. The Answer Quality tab shows ten criteria and their
checks, mechanisms and sources; it never uses V1's heuristic indices and never combines criteria into a total.
Resources and Latency labels the 0.7.0 anchors as historical; matching stand data, when available, are labeled separately.
Dependencies supports criterion, evidence-level and text filters. V2 stores state, reference and theme under its own
`qwen-calc-v2-*` keys. V1 state import carries settings only. Quality run import is validated separately and is in-memory.

Use the Quality Pilot scenario for the frozen suite. Set `prompt-cache=0` for the cold pilot, whose root checkpoints are
also disabled; pin the matching A configuration and select B. The comparison checks the engine version, pack and template
hashes, fixed configuration, verified effective settings and scenario. An altered setting replaces the number with a
mismatch; lack of observations and a measured zero are different. B−A always retains the orientation stored in the run.

No verified quality A/B is embedded yet. B0 is an admission test, B1 is a repeatability diagnostic, and neither attempt
of B2 reached arm B. The browser comparison path uses a test fixture, never part of the shipped measurement index.

## calculator/build-calculator-v2.mjs

Builds the single-file page from V1's style and model, `calculator/calculator-v2/`, `basalt/bench/catalog/` and the local
verified-run index. It checks the inline application syntax and validates the data with the same code the browser uses.
Run it without options to rebuild or with `--check` to compare the page byte for byte with that build. The embedded form
retains aggregates and effective settings, not prompts, replies, or per-row data.

## basalt/bench/quality_ab.py

Standard-library runner for the local stand. `--dry-run` prints the plan without starting a server. Live blocks use
one server and both GPUs, temporary configs and append-only raw replies under `logs/quality-ab/`. On a busy port or GPU
nothing is stopped. The runner stops only the tree it starts; a timeout aborts later blocks and does not fabricate outcomes
for requests never sent. The shared ledger reserves cleanup time and blocks work outside the remaining budget. If the host
forcibly ends a session before cleanup, account for that block in the ledger before resuming.

```powershell
python -I basalt/bench/quality_ab.py --dry-run --stage B2 --cold --set temperature=1.0
python -I basalt/bench/quality_ab.py --dry-run --stage B3-thinking --cold
python -I basalt/bench/quality_ab.py --dry-run --stage B3-drafting --cold
python -I basalt/bench/quality_ab.py --dry-run --stage B4
```

`--cold` disables both conversation and root checkpoints in both arms. A unique session ID is not a cache reset:
classify a successful request as cold only when engine reuse telemetry reports zero. `--resume --output PATH` needs the
same plan, suite, wrappers and settings. Do not mix the interrupted 13 Dec run (profile cache enabled) with the cold
16 Dec run. `--publish` means copying a validated local document into `basalt/bench/results/`, not making a network request.

The run documents of 12–16 December (B0, B1 and both B2 attempts) were written on 0.7.3; the
harness now targets 0.11.0. `--resume` compares the protocol digest (stage, suite, port, arms,
blocks), not the engine version. Do not resume a document written on an older engine on 0.11.0. Start B2 again in a new document; the ledger under `logs/quality-ab/` keeps
the seconds already spent.

## basalt/bench/quality_core.py

Deterministic checkers: final answer, closed-book references, JSON constraints, context facts, perturbations, and stated
confidence. No generated code is executed; the checkers do not use a model judge.

## basalt/bench/quality_stats.py

Scoring, outcomes and document validation. Pairs are joined on case, variant and seed before clustering by task; the
bootstrap resamples clusters, not individual seeds. A missing denominator does not yield a zero. The compact calculator
checks the stored point estimates against the rows; the Python runner computes the bootstrap interval.

## basalt/bench/quality_plan.py

Builds the request order and resource estimates from case sets, seeds and effective planned factors without starting the
engine. B2 alternates arm order by tier; B3 isolates the wrapper, exact drafting, or a sampler setting.

## basalt/bench/quality_live.py

Local HTTP/SSE client, effective-settings probes, CUDA-path isolation, Windows Job Object ownership, and GPU telemetry.
`INSTALL` names the 0.11.0 install, the one the launchers use; `quality_ab.py` imports it from here.
The full `nvidia-smi -q` output supplies PCIe counters when the installed driver does not accept `-d PCIE`. Missing counters
remain missing. A timed-out buffered socket is not reused.

## basalt/bench/quality_smoke.py

B0 probes readiness, a short streamed reply, the rendered template and admission at the context boundary. It reports
engine behavior, not a quality score.

## basalt/bench/quality_long.py

Materializes B4 using the installed template and tokenizer: 8192, 32768 and 120000 tokens with facts near the beginning,
middle or end. The prompt size is checked with the live tokenizer. The fact position is stored only when detokenized prefixes
verify the boundary; a separate estimate is retained. These probes were tested offline, not run on the stand.

## basalt/bench/quality_cases/

The pilot is generated deterministically: 95 pilot and 5 held-out tasks, with sealed checks and expected values. The
separate nine-case long-context suite can be checked without GPU; its live tokenizer/materializer stage is deferred.

## basalt/bench/test_quality_ab.py

Python tests without a live inference engine: scorers, statistics, fixture validation, planning and a loopback API stub.
Run `python -I basalt/bench/test_quality_ab.py`. The `basalt/bench/fixtures/` documents are synthetic and never embedded.
The stub answers `/health` with the window of the configuration the harness is bound to (`live.MAX_CONTEXT`), so a
suite that binds another launcher (`test_speed_sweep.py`, to the Muse Glimmer xhigh file) is answered that launcher's
window; until 2026-12-26 the figure was fixed at 262144, and the sweep's stub test failed once that launcher moved
to 524288.

## calculator/verify-calculator-v2.mjs

Checks V1 model identity, reproducible HTML build, validators, import, profile/scenario matching and offline size and
network constraints. Run directly or via `node calculator/verify-calculator.mjs --v2`.

## calculator/verify-calculator-v2-cdp.mjs

Exercises the built page using Chrome/Edge at desktop and mobile widths, including import, A/B mismatch and recovery,
keyboard handling and unavailable storage. Screenshots stay in ignored logs. Run directly or via
`node calculator/verify-calculator-cdp.mjs --v2`. The PowerShell check runs both versions.

## calculator/load-models.mjs

Loads the model and quality blocks in a fresh Node VM for the checks, without loading the page in a browser.

## basalt/bench/results/quality-ab-index.json

The checked-in list of verified quality runs embedded into V2. Empty: no comparable paired quality result has been
measured on this stand. B0, B1 and the partial B2 documents remain in ignored logs, not in this index.

## basalt/qwen38-flash-next-quality-research.md

Russian evidence catalog and stand results. B0 passed version, pack, short reply and window admission. B1: 8/12 greedy
and 28/36 seeded text matches; no comparable token streams. The first B2 stopped at 120 rows of A with reuse. The cold
retry saved 49 valid A rows with no reused tokens, then Basalt reported 120 seconds without progress and Windows logged
GPU driver/display errors. Its processes were stopped, leaving port 8080 and both cards free. B3 was not started after
the GPU fault; B4–B6 were deferred by the approved scope. No stable quality effect is inferred.

## basalt/mistral5-nano-mxfp4-512k-reason-max.cmd

Starts Mistral 5 Nano Preview with `mistral5-nano-mxfp4-512k-reason-max.json`, the same pack and
the same model, engine and server keys as `mistral5-nano-mxfp4-512k-reason-high.json` (the
section above). The JSON differs from the `high` one in one key: `reasoning-effort` is `max`
there against `high`. The launcher still starts `serve_reason-medium.py`, which pins Mistral's
`high`, and writes its totals to `logs/basalt/mistral5-nano-512k-reason-high.totals.json`, the
`high` launcher's file, so the `max` launcher today runs the `high` effort and adds to the same
totals. For `max` the template's own name is `max`
(`serve_reason-xhigh.py` pins `xhigh`, which the template maps to `max`); that change has not
been made.

The sampling keys are written out in both files (in the 262144 `high` JSON they were left out):

```json
"temperature": 1.0,
"top-p": 1.0,
"top-k": 0,
"min-p": 0.005,
"presence-penalty": 0.0,
"frequency-penalty": 0.0,
"repetition-penalty": 1.0
```

They are the recommended settings, which are also the pack's own from `params.json`: the start
line of the `high` launcher prints `temp=1.0 top_p=1.0 min_p=0.005`. `top-k` 0 is off (the
reference takes an integer of at least -1; 0 and -1 mean no limit), and the three penalties are
off. Writing them changes nothing a request that leaves the fields out gets; the file now says
them itself.

The keys are hyphenated (`top-p`, `min-p`), as the configuration reference and the Qwen
launchers write them. The underscored names (`top_p`, `min_p`) are the fields of a request and
of the start line, not of the JSON.

A request's own field still wins over these defaults (`docs/configuration/sampling.md`). Claude
Code sends its own samplers, so this file does not pin what it generates with; `/props` reports
what is in effect.

## basalt/mistral5-nano-mxfp4-512k-reason-high-tensor.cmd

Text-only twin of `mistral5-nano-mxfp4-512k-reason-high.cmd` for Basalt 0.11.0.
`mistral5-nano-mxfp4-512k-reason-high-tensor.json` changes only `gpu-mode` from `peer` to
`tensor` and removes `vision`, which tensor mode does not support. Use the existing `peer`
launcher for images. The two RTX 5060 Ti cards (0,1) split each layer and exchange results
through host memory on this stand, where CUDA reports no P2P. The engine runs one slot,
524288 context, INT8 KV and `spec 4` (one verified anchor and three MTP drafts). The
`serve_reason-medium.py` wrapper still pins Mistral's `high`; the alias remains `mistral5-nano`.
Token totals go to `logs/basalt/mistral5-nano-512k-reason-high-tensor.totals.json`.

A/B on 2026-12-23: on three 63–64-token inputs with 1024 generated tokens each, median decode
was 153.8 tok/s (138.6–161.5) vs 87.9 tok/s (84.7–93.3) on `peer`. On two ~12.5k-token inputs,
median prompt processing took 4.41 s vs 3.54 s, but the whole response still took less time:
11.66 s vs 15.22 s. Both modes passed 16/16 deterministic checks (eight short tasks, two seeds),
with no truncation on those tasks. This does not establish quality equivalence or measure speed
with a full 512k window.

## basalt/muse-glimmer-nvfp4-512k-reason-xhigh.cmd

Starts Meta's Muse Glimmer 1.5 30B with `muse-glimmer-nvfp4-512k-reason-xhigh.json` and
`serve_reason-xhigh.py`, so thinking is forced on at the template's deepest level, `xhigh` (a
reasoning strength of 512), regardless of what a client asks. It is the first launcher for this
pack. **Its window was changed to 524288 on 2026-12-26.** Until then the launcher was
`muse-glimmer-nvfp4-256k-reason-xhigh` with `max-context 262144`, and everything measured in this
section (the first start below, the bench and the sweep) was measured there, at 262144; the
launcher and its files were renamed for the new window in the same change. Nothing has run at
524288: the numbers below are the 262144 window's and are kept as that window's record.

The pack is `Muse-Glimmer-1.5-30B-NVFP4.basalt` (19,307,681,408 bytes, 17.98 GiB, SHA-256
verified above), from `jesdga/Muse-Glimmer-1.5-Basalt`. It is a repack of Meta's NVFP4 release
`meta-models/Muse-Glimmer-1.5-30B-NVFP4` (revision `10be8b0abc62ea899ac715f7d9ad29517b203604`)
and its drafter (`meta-models/Muse-Glimmer-1.5-30B-NVFP4-assistant`, revision
`29586efd3008f8df8f0c6fd573ec283e3cd85e43`), rounded nothing again: one file holds the weights,
the tokenizer and chat format, the vision tower and the release's DFlash 2 drafter. The model
runs the `museglimmer` architecture, which Basalt 0.10.0 added: dense, 52 layers, hidden size
6,656, 32 query heads with 2 key/value heads of 128, a native context of 1,048,576. Every fourth
layer (3, 7, ..., 51) attends every position; the other 39 attend a window of 2,048. The model
card's distance to the BF16 model is its author's figure, not a stand measurement: mean KLD
0.0493, top-1 agreement 93.09% over 417 conversations with `--kv int8`.

The settings are the ones `docs/models/museglimmer.md` and `docs/models/models.json` of 0.11.0
name; the Mistral launchers are the pattern for the form, not for the keys.

**Two cards, `gpu 0,1` with `gpu-mode split`, GPU 0 main.** A dense model has no experts to lend,
so `peer` is refused for it, and `tensor` is scoped to Qwen4-35B-A3B and Mistral 5 Nano. The
pack's 14.6 GiB of weights and its 1.74 GiB drafter do not fit one 16 GB card beside the
embedding and the head; the guide names two 16 GB cards as the split's use. Without `gpu-share`
the main card takes every layer it has room for at the context and GPU 1 the rest. The split's
tokens and logits are bitwise those of one card at every `--kv`.

`max-context` is 524288 (512 × 1024) since 2026-12-26. It was 262144 (256 × 1024, as the
Flash-Next 256K launchers), the context `models.json` recommends for the model, and it is twice
that recommendation; no prompt longer than 262,144 tokens has been read on this pack. 1,048,576
is native, so nothing is scaled. `kv` is
`int8`, one of the two values `models.json` recommends and the one the author's quality table is
measured with: 6.9 KiB a position on the 13 global layers, so the whole window is about 3.4 GiB
(1.7 GiB at 262144),
beside the window rings of the 39 window layers (156 MiB with fp16; `int8` and `fp8` quantize
those too). The model's other values are `fp16` (its default, 13 KiB a position) and `nvfp4`
(3.7 KiB, Meta's recipe for the release).

`spec 16` is the pack's own default with a drafter (five drafter layers draft a block of 16
tokens in one pass, and the target checks the drafts), repeated to keep the file
self-describing. `vision dynamic` is the only image mode this model has: the tower is staged in
page-locked RAM and streams in while a request's pictures are encoded. Video stays off because
no FFmpeg DLLs sit beside `basalt.exe`.

`reasoning-effort xhigh` is the template's deepest level. The template takes `low`, `medium`,
`high` and `xhigh` (reasoning strengths of 8, 32, 256 and 512) and has no switch that turns the
reasoning off: `max` is `xhigh`, `none` and `minimal` are `low`. `serve_reason-no.py` therefore
cannot switch thinking off for this model either; it renders `low` and the model still opens its
reasoning message. Claude Code's `thinking: {"type": "adaptive"}` would bypass the JSON key, so
the wrapper is what guarantees the level. For `low` use `serve_reason-low.py` and for `medium`
`serve_reason-medium.py`; no launcher for those levels exists.

`fit-max-tokens` clamps a client's `max_tokens` instead of refusing the request with a 400;
Claude Code sends 32768 on every request, and the 229376/32768 pair is below both the 262144
and the 524288 window.
`ram-reserve-mib 4096`, `stall-seconds 120`, `prompt-cache 6` and `prompt-cache-root 2048`
follow the other launchers.

Deliberately absent:

- `max-running`: omitted, so one slot (the default since 0.7.2).
- `vram-reserve-mib` and `peer-reserve-mib`: the model's own defaults stay.
- The sampling keys: the pack carries its own settings, so a request that leaves a field out
  gets those. The start line prints them.
- `resident-experts`, `ple-io`, `expert-profile-save`, `prefill`, `drafter` and
  `suffix-draft`: the configuration reference scopes them to the MoE packs, to Qwen4-35B-A3B or
  to Flash-Next, and the pack has only the DFlash 2 drafter.
- The lossy `route-tail-skip`, `route-prior` and `relaxed-drafting`: `data/flags.toml` lists
  them for other models, and no sweep of them exists on this pack.

The alias is `muse-glimmer-1.5`, so a client ID is independent of the effort level and of
Meta's raw name. One server at a time: port 8080 and both cards, and `basalt-bench` starts its
own engine, so the launcher must be stopped first. Token totals go to
`logs/basalt/muse-glimmer-512k-reason-xhigh.totals.json`; the file was renamed with the launcher
on 2026-12-26 and keeps the counts it had under the 256K name. The engine log is
`logs/basalt/<hash>/engine.log`, keyed by the model file.

Checks that load no model, 2026-12-26, on engine 0.11.0 (`basalt --version` prints
`v0.11.0 (14a54d7236)`): `basalt config check` accepted the file silently and `basalt doctor`
reported `no problems found` (its one warning is the absent FFmpeg, so video is off), before the
first start at 262144 and again after the window was changed to 524288.

**Dry run at 524288, 2026-12-26**, after the window was changed. It loads nothing:

```
bin\basalt.exe --model C:\Basalt\models\Muse-Glimmer-1.5-30B-NVFP4.basalt --gpu 0,1 --gpu-mode split ^
    --kv int8 --max-context 524288 --spec 16 --vision --gpu-plan
```

It answered `mode: "split"`, `verdict: "fits"`, with an empty `warning` and `error`:

| | card 0 (`main`) | card 1 (`split`) |
| --- | ---: | ---: |
| weights, bytes | 11,087,337,064 | 7,126,373,152 |
| KV for the window, bytes | 1,814,620,160 | 2,036,910,080 |
| KV a position, bytes | 3,264 | 3,808 |
| positions the KV backs | about 555,900 | about 535,000 |
| used, bytes | 13,779,374,696 | 9,732,895,008 |

Its `largest_context` is 1,048,576 for `int8`, `fp8` and `nvfp4` and 724,992 for `fp16`, as at
262144. The larger window moves the cut: at 262144 the same dry run gave 12,175,841,000 and
6,036,820,640 bytes of weights, and the first start below cut after layer 30. At 524288 the main
card holds less weight and more KV, so the cut falls earlier; the plan does not name the layer,
and the pool backs one conversation of the whole window with little room for a second. The
sweep's baseline (71.2 tok/s on its workload) was measured at 262144, and a different cut may
give a different decode speed; that was not measured. The dry run is a plan, not a start.

**First start, 2026-12-26, on engine 0.11.0** (`/v1/status` `engine: "0.11.0"`), the first
start of this pack, at the 262144 window the launcher then had. Before it, the dry run

```
bin\basalt.exe --model C:\Basalt\models\Muse-Glimmer-1.5-30B-NVFP4.basalt --gpu 0,1 --gpu-mode split ^
    --kv int8 --max-context 262144 --spec 16 --vision --gpu-plan
```

loaded nothing and answered `mode: "split"`, `verdict: "fits"`: card 0 `main` with 12,175,841,000
bytes of weights, card 1 `split` with 6,036,820,640. Its `largest_context` is 1,048,576 for
`int8`, `fp8` and `nvfp4` and 724,992 for `fp16`, so the whole native window fits this split at
`int8`; the launcher then kept 262144, the context `models.json` recommends.

Loaded in 3.6 s, with the pack still in the OS page cache after the download. The summary line
prints `ctx=262144 kv=int8 verify-window=16 temp=1.0 top_p=0.95 top_k=64 vision=gpu0` (so the
pack's own sampling is temperature 1.0, top-p 0.95, top-k 64), then `loaded 16.3GiB 3.6s
cuda0=11.0GiB cuda1=5.3GiB`. What the engine log says, in its words:

```
gpus: split; RTX 5060 Ti (nvidia-smi 0) main; RTX 5060 Ti (nvidia-smi 1) split (main card first)
museglimmer: drafter: DFlash 2, 5 layers, blocks of 16, 1.74 GiB on the card as the release stores it
museglimmer: image encoder: 1.62 GiB staged in page-locked RAM (its kernels' 66 MiB inside the card's spare), a request's pictures take 0.72 GiB of the card while they are read, 0.50 GiB of it lent by the prompt path's buffers
museglimmer: weights: 16.33 GiB of NVFP4 as the release stores them over 2 cards; context 262144 x 1 sessions
museglimmer: KV pool: 10.07 GiB over the cards for the running slots' logits (106 MiB each at least), rings and cells, 499641 positions in all (6.9 KiB each)
gpus: RTX 5060 Ti layers 0-30, embedding, head, image encoder's room; RTX 5060 Ti layers 31-51
serve: checkpoint pool: 9 checkpoints of 41.4 MiB and one for a save, 414 MiB page-locked
serve: 2960 MiB of VRAM free with everything loaded
```

The cut falls after layer 30: the main card holds 31 layers, the embedding, the head and the
drafter, the second card layers 31-51. The pool backs 499,641 positions, so one conversation of
the whole 262144 fits with room for another. The launcher's console printed no `dropped` line
and no warning.

Three requests through `/v1/chat/completions`, one at a time, each with `max_tokens 4096` and
the pack's own sampling:

| prompt | generated (reasoning) | tg | drafts accepted | dl | ttft |
| --- | ---: | ---: | ---: | ---: | ---: |
| 159 tokens (159 read), "Reply with exactly the word: ready" | 58 (48) | 47.9 t/s | 51 of 191 (27 %) | 3.9 | 0.9 s |
| 172 tokens, a Python function to merge two sorted lists | 691 (579) | 97.0 t/s | 536 of 1580 | - | 0.4 s |
| the same request again, 170 of 172 tokens reused | 743 (636) | 94.7 t/s | 568 of 1215 | - | 0.3 s |

All three ended `finish=stop` with a `reasoning_content` block and a `content` (`ready` the
first time, a `merge_sorted` function the third), so `xhigh` is active through the wrapper. The
second prompt was read at 386 tok/s. These are three short prompts, not a benchmark: the first
request also paid the warm-up (219 tok/s over 0.7 s, 47.9 t/s). `/health` reported `loaded: true`
at `max_context 262144`; `/v1/status` showed `context.max_positions 262144`, one serving slot,
`vision` enabled and available, `reasoning.supported_efforts ["xhigh"]` with
`default_effort "xhigh"` (the wrapper's pin, as with Mistral's `["high"]`) and
`input_modalities ["text", "image"]`. nvidia-smi showed 12,392 MiB on GPU 0 and 6,278 MiB on
GPU 1 with the model idle, RAM at 16.3 of 95.7 GiB. The engine log is
`logs/basalt/fce2ba4b3a6d801c/engine.log`; the totals file holds the three requests (503 prompt
tokens, 1,492 written).

**PCIe replays in this split.** `nvidia-smi -q` `Replays Since Reset` stayed 0 on GPU 0. On
GPU 1 it read 146 after the first request, 169 before the third and 182 after it: the second
request added 23 and the third 13, so in split mode the second card's link retransmits, where
the Mistral 5 Nano runs above ended at 0/0. That counter is 16 bits and GPU 1's has rolled
over nine times, so its value before this start is not known; the growth is what was measured.
Whether the replays cost anything was not measured.

Not run: an image, a tool call, more than one slot, the quality A/B of a sampling arm, and anything at
524288. Measured on 2026-12-26, at 262144,
engine 0.11.0: the standard bench and the speed sweep of this launcher's neighbouring configurations
(`basalt/bench/results/basalt-bench-muse-glimmer-nvfp4-256k.json`,
`basalt/bench/results/speed-sweep-muse-glimmer-nvfp4-256k.json`, the sections above and below). In short: the
drafter is everything (27 tok/s without it, the verify window about 37 ms), `spec 16` and `kv int8` are the right
picks, no placement or KV arm of the sweep is faster, and the one real lever found is the sampling policy, whose
best arm (top-p 0.8, +9.9 %) is not adopted because its quality A/B has not run. The server was then force-stopped:
port 8080 was free and both cards back at 0 MiB.

## basalt/muse-glimmer-nvfp4-512k-reason-xhigh-t100.cmd

Starts Meta's Muse Glimmer 1.5 30B with `muse-glimmer-nvfp4-512k-reason-xhigh-t100.json` and
`serve_reason-xhigh-sampled.py`. The JSON is `muse-glimmer-nvfp4-512k-reason-xhigh.json` with three
keys added to the model entry: `temperature 1.0`, `top-p 0.95` and `top-k 64`. They are the
settings the launcher was asked for (`temperature 1.0`, `top_p 0.95`, `top_k 64`,
`reasoning_effort xhigh`) under the configuration's own spellings; `reasoning-effort xhigh` was
already there. The wrapper pins `xhigh` and those three samplers
over anything a client asks, and that is what separates this launcher from
`muse-glimmer-nvfp4-512k-reason-xhigh.cmd`: there a client's `temperature`, `top_p` or `top_k`
wins; here it is ignored.

The three values are the pack's own sampling, which the xhigh launcher's start line already prints
(`temp=1.0 top_p=0.95 top_k=64`). A request that leaves the fields out therefore draws from the
distribution it drew from there, and this is not a sampling change of the kind the sweep section
above weighs: it is the same policy, made the only one. The JSON keys repeat the values so that
`/props` and the web page, which report the server's defaults, name what is in effect.

Everything else is as in the xhigh launcher, `max-context 524288` included (its section has the
dry run of that window and what the window is and is not): the pack, the alias `muse-glimmer-1.5`,
`gpu 0,1` with `gpu-mode split`, `kv int8`, `spec 16`, `fit-max-tokens`, `vision dynamic`,
one slot, `ram-reserve-mib 4096`, `prompt-cache 6`, `prompt-cache-root 2048`, `stall-seconds 120`,
and no `route-tail-skip`, `route-prior` or `relaxed-drafting`.

Token totals go to `logs/basalt/muse-glimmer-512k-reason-xhigh-t100.totals.json`, apart from the
xhigh launcher's. The engine log is the pack-keyed `logs/basalt/fce2ba4b3a6d801c/engine.log`, shared
with it. One server at a time: port 8080 and both cards.

Checks that load no model, 2026-12-26, on engine 0.11.0 (`basalt --version` prints
`v0.11.0 (14a54d7236)`): `basalt config check` accepted the file silently and `basalt doctor`
reported `no problems found` (its one warning is the absent FFmpeg, so video is off). The
wrapper's own checks are in its section.

**Not started**: nothing in this section is a measurement on this stand. Add only real numbers
from a first start.
