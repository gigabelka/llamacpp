# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository. All answers must be in Russian.

## What this repo is

This is the **`basalt` branch** of the local-inference bench repository: Windows launch scripts,
configuration and notes for running **Basalt 0.10.0** locally. It is **not** a source tree for any
inference engine. Basalt is its own engine (a Strata fork, basalt.jgulfo.com), not llama.cpp,
vLLM or Strata; it is unpacked **outside this repository** at
`C:\Basalt\basalt-v0.10.0-windows-x64\` (engine in `bin\`, Python frontend in `serve\`, `.venv` at
the archive top), and the model packs live under `C:\Basalt\models\`. The parent repository's
other four projects (llama.cpp, vLLM, gittensor and Strata) are not on this branch; they remain on
`main`.

- `basalt/` — the ten `.bat` launchers, their ten JSON configurations, the four
  `serve_reason-*.py` wrappers, two offline single-file HTML calculators (V1 and the V2 that
  shows answer quality only from measured A/B runs), the bench harness with its results, the
  quality A/B runner (`bench/quality_ab.py`) with its case set and catalog, `download-progress.ps1`
  and `BAT_NOTES.md`.
- `logs/` — engine logs, conversation caches and token totals; `.gitignore` excludes it
  (`/logs/`, `*.log`). Never commit logs.

There is no application build and nothing runs on commit. "Running" the project means executing
one of the `.bat` files. The calculators have their own checks (`node basalt\bench\verify-calculator.mjs`
for V1, `verify-calculator-v2.mjs` for V2, both with a `-cdp` browser companion) and the quality
runner has a test file (`python -I basalt\bench\test_quality_ab.py`, no GPU).

Where the documentation lives:

| document | contents |
| --- | --- |
| `CLAUDE.md` (root) | this file: bench, ports, harness client setup, editing conventions |
| `basalt/BAT_NOTES.md` | per-launcher notes: every configuration and its knobs, the reasoning wrappers, all measurements, both calculators and the bench harnesses |
| `basalt/qwen38-flash-next-quality-research.md` | the evidence catalog: the ten quality criteria, what each setting changes, the sources and their level of proof, the stand's measurements (Russian) |
| `README.md` | project index and quick start (Russian) |

## Layout

All launches live in `basalt/`. A launcher `cd`s to the install
(`C:\Basalt\basalt-v0.10.0-windows-x64`), starts the bundled frontend with
`.venv\Scripts\python.exe -B "%~dp0<wrapper>.py"` and passes `--engine-bin bin\basalt.exe`,
`--config "%~dp0<name>.json"` and a totals file under `%~dp0..\logs\basalt\`.
Launchers and the A/B harness prepend `C:\Basalt\cuda13\bin` to the process `PATH`: the versioned
install has no CUDA DLLs, and since 0.8.0 the engine needs only the two cuBLAS DLLs it finds there
(the CUDA runtime is linked into the programs). That install's `.venv` is made with
`uv sync --locked` from the archive's `pyproject.toml` and `uv.lock`, not from a
`requirements.txt`. `basalt doctor` and `basalt config check FILE` look at the machine and at a
config without loading a model.
Model packs and profiles are named in the JSON under `C:/Basalt/models/`.

The four `serve_reason-*.py` wrappers import the installed `serve` package from the working
directory and set `modelfile.cache_root` to `<repo>\logs\basalt`. They exist only to force
reasoning: a client's `thinking` field wins over the JSON default, so the `no`, `low`, `medium`
and `xhigh` wrappers pin `enable_thinking` / `reasoning_effort` instead.

The target bench is Ryzen 9 9950X (16c/32t), 96 GB DDR5 (95.7 GiB as the system reports it), 2× RTX
5060 Ti 16 GB (no NVLink/P2P), Windows 11 x64. Basalt 0.10.0 is the only engine version the
launchers and the A/B harness target (it replaced 0.7.3 on 2026-12-21 after `basalt doctor` and
`basalt config check` alone; the Mistral 5 Nano launcher is the only configuration loaded on
it so far, on 2026-12-22, see `basalt/BAT_NOTES.md`);
`max-running` and `stall-seconds` are release features since 0.7.0. Since 0.7.2, omitting
`max-running` means one slot (see `basalt/BAT_NOTES.md`).

## Running

```bat
basalt\start-basalt-iq3xxs-200k-reason-no.bat
```

The server comes up at `http://127.0.0.1:8080` (Web UI, `/v1/chat/completions`, `/v1/status`,
`/health`). Only one server can run at a time: every launcher wants port 8080 and both cards, and
`bin\basalt-bench.exe` starts its own engine, so stop the launcher before a bench run. `Ctrl+C` in
the launch console stops the server; the launcher pauses only when it exits with a non-zero code.

Measure only with the cards free. A foreign server, or LM Studio parking VRAM at 0 % utilisation,
leaves the engine with less memory; it then fits a different configuration than the launcher
names, and the numbers describe that one instead.

`route-tail-skip` is lossy. `start-basalt-nvfp4-dq6k-256k-reason-xhigh-opt.bat` is the lossless
arm: `route-tail-skip`, `route-prior` and `relaxed-drafting` are off, the samplers are the project
coding profile (0.6/0.8) and one slot replaces four. The measurements for both arms are in
`basalt/BAT_NOTES.md`.

### Quality A/B

`python -I basalt\bench\quality_ab.py` runs the ten quality criteria against the stand's own server,
one arm at a time, and writes a run document; `basalt/BAT_NOTES.md` has the stages and the flags.
It refuses to start on a busy port or a busy card and stops only the server it started. Its time
budget is cumulative: a ledger under `logs/quality-ab/` holds the seconds already spent, and a block
that does not fit is left as `not_run(budget)`. While it runs, keep the cards and the CPU free, and
do not start another server. The harness starts the launchers' install (`INSTALL` in
`bench/quality_live.py` and `bench/route_tail_skip.py`). `--resume` compares the protocol, not the
engine version: a run document written on another engine version must not be resumed on it.

### Claude Code as the client

Configurations define their own window: 204800 tokens (IQ3_XXS and IQ4_XS 200k), 262144 (both
IQ4_XS 256k, the four NVFP4-DQ6_K and Mistral 5 Nano) and 512000 (Qwen4-35B-A3B). Only the
NVFP4-DQ6_K, Qwen4 and Mistral 5 Nano configs define an alias — `qwen3.8-fn-nvfp4`,
`qwen4-35b-a3b` and `mistral5-nano`; the IQ3_XXS and IQ4_XS configs have no `alias` key.

Claude Code silently assumes a 200k window for any model ID that does not start with `claude-`,
so `CLAUDE_CODE_MAX_CONTEXT_TOKENS` and `CLAUDE_CODE_MAX_OUTPUT_TOKENS` must both be set. The sum
must not exceed the configuration's window: the client sends
`max_tokens = CLAUDE_CODE_MAX_OUTPUT_TOKENS` on every request, and a request past the pool is
refused with a 400. `fit-max-tokens`, present only in the NVFP4, Qwen4 and Mistral 5 Nano configs, clamps instead.
The known-good pairs (output is 32768 in all of them):

| window | `CLAUDE_CODE_MAX_CONTEXT_TOKENS` | `CLAUDE_CODE_MAX_OUTPUT_TOKENS` |
| ---: | ---: | ---: |
| 204800 | 172032 | 32768 |
| 262144 | 229376 | 32768 |
| 512000 | 479232 | 32768 |

32768 is Claude Code's hard output ceiling, not a hint: a longer answer is cut off with
`Claude's response exceeded the N output token maximum`. 16384 is too small for these models.

CC Switch (`c:\Users\viktor\.cc-switch\cc-switch.db`, table `providers`) already has a
Claude-side `Basalt` provider pointing at `http://127.0.0.1:8080` with model ID
`Qwen3.8-Flash-Next UD-IQ3_XXS` and the 229376/32768 pair, and `dsh` providers `qwen3.8-fn-nvfp4`
and `qwen4-35b-a3b` targeting `http://127.0.0.1:8080/v1` with `maxTokens 32768`. Its 229376 pair
matches the 262144 configs; for the 200k launchers lower it to 172032, and for Qwen4 raise it to
479232. Editing `settings.json` by hand does not survive a provider switch — CC Switch rewrites
the whole `env` block. Verify with `/context`: it must show the configured window, not `200.0k`.

Reasoning is not controlled from the client side. Claude Code always sends
`thinking: {"type": "adaptive"}`, which bypasses the JSON default, so the launcher's wrapper is
what guarantees no / low / medium / xhigh. Details and measurements are in `basalt/BAT_NOTES.md`.

## Editing conventions

- **No comments inside `.bat` files.** Never write `REM` or `::` in a launch script (new or
  existing). Explanations of flags, reasons for decisions, measurements and "do not re-add" notes
  go to `basalt/BAT_NOTES.md` under a `## basalt/<path>` heading, verbatim-style, in English like
  the existing sections. Creating, copying, renaming or deleting a script means creating, copying,
  renaming or deleting its section in the same change.
- Launchers, wrappers and the bench write into the repo-root `logs/` (`%~dp0..\logs\basalt\...`,
  `parents[1]/logs`). It is gitignored and must stay that way; never commit logs and do not move
  the totals, caches or bench output into tracked paths.
- `route-tail-skip` and the other routing flags are lossy by design. Keep the lossless xhigh-opt
  launcher free of them unless a measurement justifies the change.
- Prose docs (`README.md`) are written in Russian; `CLAUDE.md` and `BAT_NOTES.md` are in English.
