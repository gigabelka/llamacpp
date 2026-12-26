# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository. All answers must be in Russian.

## What this repo is

This is the **`basalt` branch** of the local-inference bench repository: Windows launch scripts,
configuration and notes for running **Basalt 0.11.0** locally. It is **not** a source tree for any
inference engine. Basalt is its own engine (a Strata fork, basalt.jgulfo.com), not llama.cpp,
vLLM or Strata; it is unpacked **outside this repository** at
`C:\Basalt\basalt-v0.11.0-windows-x64\` (engine in `bin\`, Python frontend in `serve\`, `.venv` at
the archive top), and the model packs live under `C:\Basalt\models\`. The parent repository's
other four projects (llama.cpp, vLLM, gittensor and Strata) are not on this branch; they remain on
`main`.

- `basalt/` — the `.cmd` launchers and their JSON configurations, the bench harness with its
  results, the
  quality A/B runner (`bench/quality_ab.py`) with its case set and catalog, `download-progress.ps1`
  and `BAT_NOTES.md`.
- `basalt/scripts/` — the four `serve_reason-*.py` wrappers the launchers start.
- `calculator/` — the two offline single-file HTML calculators (V1 and the V2 that
  shows answer quality only from measured A/B runs), V2's sources in `calculator-v2/`, and the
  build and check scripts.
- `logs/` — engine logs, conversation caches and token totals; `.gitignore` excludes it
  (`/logs/`, `*.log`). Never commit logs.

There is no application build, linter or CI, and nothing runs on commit. "Running" the project
means executing one of the `.cmd` files. `AGENTS.md` holds only the word `CLAUDE.md`: it points
other agents here.

## Commands

What can be checked without a model, a GPU or the engine. All of them use only the standard
library.

| command | what it does |
| --- | --- |
| `python -I basalt\bench\test_quality_ab.py` | the quality harness tests (46, about 17 s) |
| `python -I basalt\bench\test_quality_ab.py Scoring` | one test class |
| `python -I basalt\bench\test_quality_ab.py Checkers.test_answer_line_and_spellings` | one test |
| `python -I basalt\bench\test_speed_sweep.py` | the speed sweep's own tests (17, about 4 s) |
| `python -I basalt\bench\quality_cases\check_cases.py [FILE]` | checks a case set against the checkers: every key passes its own case, a wrong key fails |
| `node calculator\verify-calculator.mjs` | V1 calculator model checks |
| `node calculator\verify-calculator.mjs --v2` | V2 calculator model checks |
| `node calculator\build-calculator-v2.mjs` | rebuilds the V2 page from its sources |
| `node calculator\build-calculator-v2.mjs --check` | fails when the V2 page differs from its sources |
| `node calculator\verify-calculator-cdp.mjs` (`--v2`) | the browser checks of V1 (V2) over CDP |
| `powershell -ExecutionPolicy Bypass -File calculator\verify-calculator.ps1` | all four calculator checks |
| `python -I basalt\bench\quality_ab.py --dry-run --stage B2` | prints the A/B plan and its time estimate; starts nothing |

Test names are `unittest` names (`Class.test_method`), listed by the `class` and `def test_`
lines of `basalt/bench/test_quality_ab.py`. The CDP checks need Node 24 and Edge or Chrome, and
write their screenshots to `logs\calc-verify`.

The V2 page is generated, not edited: `build-calculator-v2.mjs` assembles it from V1's style and
model block, `calculator/calculator-v2/`, the catalog in `basalt/bench/catalog/` and the
verified-run index `basalt/bench/results/quality-ab-index.json`. Change one of those, then
rebuild. The catalog, the fixtures and the run documents are the quality harness's and stay in
`basalt/bench/`; the calculator scripts read them from there.

The live commands — the launchers, `quality_ab.py` without `--dry-run`, `basalt/bench/speed_sweep.py` without
`--dry-run` (the speed sweep of a launcher's configurations; usage is in its docstring), and
`basalt/bench/route_tail_skip.py` (the speed/accuracy A/B of `route-tail-skip`; usage is in its
docstring) — each need port 8080 and both cards free.

Where the documentation lives:

| document | contents |
| --- | --- |
| `CLAUDE.md` (root) | this file: commands, bench, ports, harness client setup, editing conventions |
| `basalt/BAT_NOTES.md` | per-launcher notes: every configuration and its knobs, the reasoning wrappers, all measurements, both calculators and the bench harnesses |
| `basalt/qwen38-flash-next-quality-research.md` | the evidence catalog: the ten quality criteria, what each setting changes, the sources and their level of proof, the stand's measurements (Russian) |
| `PLAN-CALC.md` (root) | the plan the quality harness and the V2 calculator were built from: the criteria, the measurement contract, the benchmark matrix (Russian) |
| `README.md` | project index and quick start (Russian) |

## Layout

All launches live in `basalt/`. A launcher `cd`s to the install
(`C:\Basalt\basalt-v0.11.0-windows-x64`), starts the bundled frontend with
`.venv\Scripts\python.exe -B "%~dp0scripts\<wrapper>.py"` and passes `--engine-bin bin\basalt.exe`,
`--config "%~dp0<name>.json"` and a totals file under `%~dp0..\logs\basalt\`.
Launchers and the A/B harness prepend `C:\Basalt\cuda13\bin` to the process `PATH`: the versioned
install has no CUDA DLLs, and since 0.8.0 the engine needs only the two cuBLAS DLLs it finds there
(the CUDA runtime is linked into the programs). That install's `.venv` is made with
`uv sync --locked --python 3.13` from the archive's `pyproject.toml` and `uv.lock`, not from a
`requirements.txt`. `basalt doctor` and `basalt config check FILE` look at the machine and at a
config without loading a model.
Model packs and profiles are named in the JSON under `C:/Basalt/models/`.

The five `basalt/scripts/serve_reason-*.py` wrappers import the installed `serve` package from
the working directory and set `modelfile.cache_root` to `<repo>\logs\basalt`. Four of them exist to force
reasoning: a client's `thinking` field wins over the JSON default, so the `no`, `low`, `medium`
and `xhigh` wrappers pin `enable_thinking` / `reasoning_effort` instead. The wrapper a launcher
starts therefore decides the effort, ahead of both the client and the JSON's `reasoning-effort`:
`qwen38-flash-next-nvfp4-dq6k-256k-reason-low-opt.cmd` reads `low` in its JSON but starts
`serve_reason-xhigh.py`, so it pins `xhigh`. The Mistral 5 Nano launchers, including the text-only
`reason-high-tensor` variant, start `serve_reason-medium.py`, which Mistral's template maps to
`high`. The `reason-max` launcher therefore does not run `max`. The Muse Glimmer 1.5 launcher starts
`serve_reason-xhigh.py`, which pins `xhigh`. Its 512k `reason-xhigh-t100` variant starts
`serve_reason-xhigh-sampled.py`, which pins `xhigh` and also the samplers (`temperature 1.0`,
`top-p 0.95`, `top-k 64`) over a request's own fields, so a greedy request is sampled there and the
bench harnesses, which send `temperature 0`, must not be pointed at it.

The target bench is Ryzen 9 9950X (16c/32t), 96 GB DDR5 (95.7 GiB as the system reports it), 2× RTX
5060 Ti 16 GB (no NVLink/P2P), Windows 11 x64. The launchers and A/B harness target Basalt 0.11.0.
Setup and rollback (the 0.10.0 install is kept for it) are in `basalt/BAT_NOTES.md`.
`max-running` and `stall-seconds` are release features since 0.7.0. Since 0.7.2, omitting
`max-running` means one slot (see `basalt/BAT_NOTES.md`).

## Running

```bat
basalt\qwen38-flash-next-iq4xs-200k-reason-no.cmd
```

The server comes up at `http://127.0.0.1:8080` (Web UI, `/v1/chat/completions`, `/v1/status`,
`/health`). Only one server can run at a time: every launcher wants port 8080 and both cards, and
`bin\basalt-bench.exe` starts its own engine, so stop the launcher before a bench run. `Ctrl+C` in
the launch console stops the server; the launcher pauses only when it exits with a non-zero code.

Measure only with the cards free. A foreign server, or LM Studio parking VRAM at 0 % utilisation,
leaves the engine with less memory; it then fits a different configuration than the launcher
names, and the numbers describe that one instead.

`route-tail-skip` is lossy. `qwen38-flash-next-nvfp4-dq6k-256k-reason-xhigh-opt.cmd` is the lossless
arm: `route-tail-skip`, `route-prior` and `relaxed-drafting` are off, the samplers are the project
coding profile (0.6/0.8) and one slot replaces four. The measurements for both arms are in
`basalt/BAT_NOTES.md`. `route-tail-skip` is set only by the three IQ4_XS configs and the NVFP4
reason-low and reason-medium ones; the other configs carry no lossy routing flag.

### Quality A/B

`python -I basalt\bench\quality_ab.py` runs the ten quality criteria against the stand's own server,
one arm at a time, and writes a run document; `basalt/BAT_NOTES.md` has the stages and the flags.
It refuses to start on a busy port or a busy card and stops only the server it started. Its time
budget is cumulative: a ledger under `logs/quality-ab/` holds the seconds already spent, and a block
that does not fit is left as `not_run(budget)`. While it runs, keep the cards and the CPU free, and
do not start another server. The harness starts the launchers' install (`INSTALL` in
`bench/quality_live.py` and `bench/route_tail_skip.py`). `--resume` compares the protocol, not the
engine version: a run document written on another engine version must not be resumed on it.

How the modules split the work in `basalt/bench/`:

- `quality_ab.py` is the command line, the budget ledger and the run document.
- `quality_plan.py` builds the request order and the time estimate without the engine, and
  names the stages in `STAGES`: B0 smoke, B1 A/A repeatability, B2 paired quality, the
  single-factor B3-thinking / B3-drafting / B3-sampling, and B4–B6.
- `quality_live.py` owns the HTTP/SSE client, the Windows Job Object and the GPU telemetry,
  and names the install. The baseline arm is the xhigh-opt config with `serve_reason-xhigh.py`
  (`BASE_CONFIG`, `BASE_WRAPPER`); the candidate starts from the same files, changed with
  `--candidate`, `--candidate-wrapper` and `--set`.
- `quality_core.py` holds the deterministic checkers: no generated code is executed and no
  model judges. `quality_stats.py` scores the rows and validates the document; its bootstrap
  resamples by task, not by seed.
- `speed_sweep.py` is the speed sweep of one launcher's configurations: it reuses the quality
  harness's client, preflight and session classes, and binds itself to whichever pack the
  `--config` names (the harness's `PACK`, `MAX_CONTEXT` and `essential()` follow that binding),
  so both this pack and Flash-Next run through the same code.

The case sets under `bench/quality_cases/` are generated, not edited: `gen_pilot.py` (with
`gen_pilot_tasks.py`) writes `pilot-v1.json` from its seed and every computable key, and
`gen_long_context.py` writes `long-context-v1.json`, whose cases store parameters rather than
text; `quality_long.py` builds the actual prompt and sizes it with the server's own tokenizer.
A test regenerates a set and rejects an edited copy, so change the generator.
A run reaches the V2 calculator only through `--publish` into
`basalt/bench/results/quality-ab-index.json`, as aggregates without prompts or replies. That
index is empty: B0, B1 and two attempts at B2 are all that have run, and they establish no
quality effect.

### Claude Code as the client

Configurations define their own window: 204800 tokens (IQ4_XS 200k), 262144 (both IQ4_XS 256k
and the five NVFP4-DQ6_K), 512000 (Qwen4-35B-A3B) and 524288 (Mistral 5 Nano and both Muse Glimmer 1.5
launchers, since 2026-12-26; the Muse Glimmer measurements in `basalt/BAT_NOTES.md` were taken at 262144). Only the
NVFP4-DQ6_K, Qwen4, Mistral 5 Nano and Muse Glimmer 1.5 configs define an alias — `qwen3.8-fn-nvfp4`,
`qwen4-35b-a3b`, `mistral5-nano` and `muse-glimmer-1.5`; the IQ4_XS configs have no `alias` key.

Claude Code silently assumes a 200k window for any model ID that does not start with `claude-`,
so `CLAUDE_CODE_MAX_CONTEXT_TOKENS` and `CLAUDE_CODE_MAX_OUTPUT_TOKENS` must both be set. The sum
must not exceed the configuration's window: the client sends
`max_tokens = CLAUDE_CODE_MAX_OUTPUT_TOKENS` on every request, and a request past the pool is
refused with a 400. `fit-max-tokens`, present only in the NVFP4, Qwen4, Mistral 5 Nano and Muse Glimmer 1.5 configs, clamps instead.
The known-good pairs (output is 32768 in all of them):

| window | `CLAUDE_CODE_MAX_CONTEXT_TOKENS` | `CLAUDE_CODE_MAX_OUTPUT_TOKENS` |
| ---: | ---: | ---: |
| 204800 | 172032 | 32768 |
| 262144 | 229376 | 32768 |
| 512000 | 479232 | 32768 |

No pair is recorded for the 524288 windows (Mistral 5 Nano, both Muse Glimmer 1.5 launchers); the 229376 one is still below them.

32768 is Claude Code's hard output ceiling, not a hint: a longer answer is cut off with
`Claude's response exceeded the N output token maximum`. 16384 is too small for these models.

CC Switch (`c:\Users\viktor\.cc-switch\cc-switch.db`, table `providers`) has one Claude-side
provider at `http://127.0.0.1:8080`, named `mistral5-nano`, with model ID `mistral5-nano` and
the 229376/32768 pair, and three `dsh` providers targeting `http://127.0.0.1:8080/v1` with
`maxTokens 32768`: `mistral5-nano` (`contextWindow` 524288), `qwen3.8-fn-nvfp4` (262144) and
`qwen4-35b-a3b` (262144, although its window is 512000: raise it to 479232). The Claude-side
229376 pair matches the 262144 and the 524288 configs; for the 200k launchers lower it to
172032. Editing `settings.json` by hand does not survive a provider switch — CC Switch rewrites
the whole `env` block. Verify with `/context`: it must show the configured window, not `200.0k`.

Reasoning is not controlled from the client side. Claude Code always sends
`thinking: {"type": "adaptive"}`, which bypasses the JSON default, so the launcher's wrapper is
what guarantees no / low / medium / xhigh. Mistral 5 Nano always reasons: it has no `no` level,
and its template maps `medium` to `high` and `xhigh` to `max`. Muse Glimmer 1.5 always reasons
too: its template has no `no` level (`serve_reason-no.py` renders as `low`) and maps `max` to
`xhigh`. Details and measurements are in `basalt/BAT_NOTES.md`.

## Editing conventions

- **No comments inside `.cmd` files.** Never write `REM` or `::` in a launch script (new or
  existing). Explanations of flags, reasons for decisions, measurements and "do not re-add" notes
  go to `basalt/BAT_NOTES.md` under a `## basalt/<path>` heading, verbatim-style, in English like
  the existing sections. Creating, copying, renaming or deleting a script means creating, copying,
  renaming or deleting its section in the same change.
- Launchers, wrappers and the bench write into the repo-root `logs/` (`%~dp0..\logs\basalt\...`,
  `parents[2]/logs`). It is gitignored and must stay that way; never commit logs and do not move
  the totals, caches or bench output into tracked paths.
- `route-tail-skip` and the other routing flags are lossy by design. Keep the lossless xhigh-opt
  launcher free of them unless a measurement justifies the change.
- Prose docs (`README.md`) are written in Russian; `CLAUDE.md` and `BAT_NOTES.md` are in English.
