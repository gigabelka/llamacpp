# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository. All answers must be in Russian.

## What this repo is

This is **not** a source tree for any inference engine. It is a collection of Windows launch
scripts and configuration for running pre-built engines locally, split into five self-contained
projects:

- `cuda13/` — llama.cpp `llama-server.exe` (CUDA 13.x build at `c:\Llamacpp\cuda13\`), 16 `.bat`
  configs plus the `qwen-general.jinja` / `xing4-general.jinja` chat templates.
- `vllm/` — vLLM 0.30 inside WSL2, safetensors checkpoints, 4 `.bat` configs plus
  `chat_template.jinja`.
- `gittensor/` — vLLM on the local `Qwen3.8-27B-NVFP4-RTX5090` checkout, 3 `.bat` configs plus
  `chat_template-gittensor.jinja`.
- `strata/` — Strata Terminal 0.1.69 (a separate product, not llama.cpp or vLLM), 2 IQ3_S
  configs, bench scripts and a long Russian report.
- `basalt/` — Basalt (a Strata fork), 9 `.bat` launchers: IQ3_XXS at 204800 tokens, IQ4_XS at 204800 and 262144 (reason-no), IQ4_XS at 262144 with reasoning low, NVFP4-DQ6_K at 262144 with reasoning low, medium or xhigh, 4 parallel slots and vision dynamic (plus a 1-slot xhigh-opt variant with 0.6/0.8 samplers and no lossy routing flags), and Qwen4-35B-A3B NVFP4 at 512000 with reasoning xhigh on two cards (`gpu-mode peer`, listed unmeasured upstream but verified working here on 2026-12-06). The folder also holds an offline single-file HTML configuration calculator, `qwen38-flash-next-config-calculator.html`. Basalt 0.7.0 is installed in `C:\Basalt\basalt-v0.7.0-windows-x64` on 2026-12-06; `max-running` and `stall-seconds` are release features since 0.7.0, see `basalt/BAT_NOTES.md`.
- `logs/` — engine logs; `.gitignore` excludes it (`/logs/`, `*.log`). Never commit logs.

There is no build, no test suite, no linter. "Running" the project means executing one of the
`.bat` files.

Where the documentation lives:

| document | contents |
| --- | --- |
| `CLAUDE.md` (root) | this file: global rules, bench, ports, harness client setup, editing conventions |
| `cuda13/BAT_NOTES.md` | per-script notes for the 16 llama.cpp configs: knob table, sampling profiles, KV rules, all measurements |
| `cuda13/CALCULATE.md` | VRAM-budget methodology (Russian): weights / KV / recurrent state / compute buffer, reverse problems, the calibrated `Qwen3.8-27B` example. Authoritative for any `-c`, `-ts`, `-ub`, `-ctk`, `-ctv` value |
| `vllm/BAT_NOTES.md` | vLLM scripts: WSL distro, the four environment variables, the context ceiling, no-reasoning mechanics |
| `gittensor/BAT_NOTES.md` | gittensor scripts: local checkpoint, grafted MTP head, samplers, PIECEWISE |
| `strata/README.md` | full Strata report (Russian) |
| `strata/BAT_NOTES.md` | the two Strata launchers |
| `basalt/BAT_NOTES.md` | the nine Basalt launchers and the HTML configuration calculator |
| `<project>/CC-Switch.md` | CC Switch provider configs for the DeepSeek Harness (`gittensor/`, `strata/`) |
| `README.md` | project index and quick start (Russian) |

## Layout

All llama.cpp scripts live in `cuda13/` and point at the CUDA 13.x build
(`c:\Llamacpp\cuda13\llama-server.exe`). Each does `cd /d "%~dp0"`, so the templates stored next
to them resolve via `--chat-template-file ".\qwen-general.jinja"`. The vLLM scripts live in
`vllm/` and `gittensor/`; they run inside WSL2, keep `cd /d "%~dp0.."`, and pass absolute
`/mnt/c/MyProjecs/llamacpp/<project>/...` template paths. The old CUDA 12 set is gone.

The bench now has **two** RTX 5060 Ti (`01:00.0` and `03:00.0`), not three. Four scripts
(`qwen-qwen38-27-6k.bat`, `ornith-ornith15-35-8k.bat`, `davidau-qwen38-27-turbo-6k.bat`,
`venastine-xing4-29-a4b-5km.bat`) still set `CUDA_VISIBLE_DEVICES=0,1,2` and pass a three-field
`-ts`; they cannot run as written, and nothing has been retuned for two cards. Every three-card
measurement in the project notes is historical. The knob table, per-model details and the two
sampling profiles are in `cuda13/BAT_NOTES.md`.

The vLLM scripts are **not** llama.cpp: `-c` / `-ts` / `-ctk` / `-ub` / `-ngl` and everything in
`cuda13/CALCULATE.md` do not apply to them. Their notes are in `vllm/BAT_NOTES.md` and
`gittensor/BAT_NOTES.md`.

The target bench is Ryzen 9 9950X (16c/32t), 64 GB DDR5, 2× RTX 5060 Ti 16 GB (no NVLink/P2P),
Windows 11 x64. `-t 16` / `--threads-batch 16` and the split values assume this box.

## Running

```bat
cuda13\unsloth-qwen38-27-4km.bat
```

llama.cpp and vLLM servers come up at `http://127.0.0.1:1234` (Web UI,
`/v1/chat/completions`, `/health`); Strata and Basalt use port 8080. Only one server can run at
a time — every llama.cpp/vLLM script wants port 1234 and both cards, and Strata/Basalt collide
on 8080. `pause` at the end keeps the window open on exit.

Two failure modes look like success and waste a lot of time:

- **LM Studio's own server binds 1234 too.** The script then fails to bind while `nvidia-smi`
  shows the cards idle, so it reads as a VRAM problem. Don't kill by process name — re-run on a
  spare port (`--port 1235`) to confirm, then shut LM Studio's server down.
- **`-fit/--fit` is ON by default** in this build ("adjust unset arguments to fit in device
  memory", target 1024 MiB/device), so a run on cards that are merely *idle* rather than *empty*
  (LM Studio parks ~15 GiB per card at 0 % util) silently down-adjusts unset arguments instead
  of failing loudly — and the numbers then describe a different config than the script names.
  Measure only with the cards free.

### Claude Code как клиент этих серверов

Claude Code не знает ID модели `Llamacpp` (его отдают `--served-model-name` у vLLM-скриптов)
и для любого ID, не начинающегося с `claude-`, **молча подставляет окно 200k**, хотя все
vLLM-скрипты здесь служат `--max-model-len 262144`, а llama.cpp-конфиги задают окно через `-c`
и у большинства оно тоже 262144.
Автокомпакт тогда срабатывает на ~184k, и четверть окна теряется без единого сообщения об
ошибке. Лекарство — переменная окружения `CLAUDE_CODE_MAX_CONTEXT_TOKENS` в среде,
из которой запускается Claude Code (для нераспознанного ID без суффикса `[1m]` она действует
сама по себе; см. `model-config#correct-the-window-for-a-gateway-or-custom-model-id`).

**Две переменные связаны, и ставить их порознь нельзя.** Claude Code шлёт
`max_tokens = CLAUDE_CODE_MAX_OUTPUT_TOKENS` в каждом запросе, а vLLM отклоняет запрос, если
`prompt + max_tokens > --max-model-len`. Значит сумма двух переменных не должна превышать
262144. Здесь стоит **229376 + 32768 = 262144**:

- `CLAUDE_CODE_MAX_CONTEXT_TOKENS=229376` — автокомпакт около 92 %, то есть ~211k;
- `CLAUDE_CODE_MAX_OUTPUT_TOKENS=32768` — это **жёсткий потолок Claude Code**, а не подсказка:
  ответ длиннее обрывается ошибкой `Claude's response exceeded the N output token maximum`.
  16384 для этих моделей мало (проверено — сессия падала), 32768 хватает.

Историческая ремарка: удалённый DSpark-вариант служил `--max-model-len 139264` и требовал
отдельного провайдера (например 106496 + 32768). Все живые скрипты здесь служат 262144, так
что связка 229376 + 32768 — единственная действующая.

Соблазн выставить контекст в полные 262144 ведёт к мёртвой зоне: запросы с промптом от 229k до
точки автокомпакта (~241k) будут гарантированно отбиваться vLLM по сумме с `max_tokens`.

Здесь переменные прописаны не в `~/.claude/settings.json`, а в env провайдеров `Llamacpp` и
`Unsloth` в CC Switch (`c:\Users\viktor\.cc-switch\cc-switch.db`, таблица `providers`):
при переключении провайдера CC Switch переписывает блок `env` в `settings.json` целиком, так
что правка самого `settings.json` не переживёт первое же переключение. Проверка — `/context`
в новой сессии должен показывать `229.4k`, а не `200.0k`.

**Проверять это перед каждым бенчмарком, а не один раз.** Прогон 2026-10-28 на одном из
прежних gittensor-конфигов (с тех пор удалён) шёл с `max_tokens: 16384` во всех 52 запросах —
то есть env провайдера был не тот, что здесь описан. Само по себе это не ломает сессию, но
когда модель сваливается в цикл повторений, каждый ответ обрезается по лимиту, авто-резюм
запускает его заново, и два ответа умирают с
`Claude's response exceeded the 16384 output token maximum`. Транскрипт прогона лежит в
`c:\Users\viktor\.claude\projects\c--MyProjecs-la2-hf-headless-client-llm-testing\*.jsonl`;
фактический `max_tokens`, `stop_reason` и набор сэмплеров каждого запроса видны в записях
`api-request` / `assistant`.

**Claude Code не шлёт сэмплеров вообще.** В `params` запроса — только `model`, `betas`,
`max_tokens`, `thinking`, `context_management`, `output_config` (версия 2.1.312, `querySource: sdk`).
Значит `--override-generation-config` у vLLM-скриптов действует целиком, и ошибка в нём напрямую
определяет поведение модели — см. `gittensor/BAT_NOTES.md`.

**`thinking` клиента перебивает серверный `enable_thinking: false`.** Claude Code шлёт
`thinking: {"type":"adaptive"}`, и в том же прогоне на прежнем gittensor-конфиге все 50 ответов
модели содержали `thinking`-блоки, хотя сервер поднят с
`--default-chat-template-kwargs "{\"enable_thinking\":false}"`. Это согласуется с «запрос побеждает
мердж» из описания этих скриптов, но по исходникам vLLM 0.30 ещё не подтверждено — то есть
«no-reasoning» под Claude Code рассуждения не выключает.

## Chat templates

| file | used by |
| --- | --- |
| `cuda13/qwen-general.jinja` | every `cuda13/*.bat` except `venastine-xing4-29-a4b-5km.bat` |
| `cuda13/xing4-general.jinja` | only `cuda13/venastine-xing4-29-a4b-5km.bat` |
| `vllm/chat_template.jinja` | every `vllm/*.bat` |
| `gittensor/chat_template-gittensor.jinja` | every `gittensor/*.bat` |

`qwen-general.jinja` does **not** read `reasoning_effort`: it hard-codes the `xhigh` coding
preamble, which sits at position 0 of the prompt. `--reasoning-effort` is a complete no-op and
no script passes it; editing the preamble invalidates every `-cram` prompt-cache prefix. The
only remaining lever is `enable_thinking` (`--reasoning on|off|auto` or
`chat_template_kwargs`), which also renders a closed empty `<think></think>` when false.
Details, including the merged-template history and the inline-`</think>` fallback, are in
`cuda13/BAT_NOTES.md`.

`vllm/chat_template.jinja` is the checkpoint's own template copied verbatim; unlike
`qwen-general.jinja` it *does* read `reasoning_effort` (default `xhigh`, `high` → `xhigh`) and
raises on `max`/`minimal`/`none`, which surfaces as an HTTP 500. The no-reasoning script
passes `--default-chat-template-kwargs "{\"enable_thinking\":false}"`, which skips that block.
`gittensor/chat_template-gittensor.jinja` is the pinned revision's template with the effort
check patched (`high`/`max` → `xhigh`, `minimal` → `low`, unknown → `xhigh`).
`xing4-general.jinja` speaks the Xing `<_system>` / `<_bot>` protocol, not ChatML; the full
template behaviour is in `cuda13/BAT_NOTES.md`.

## Strata (Qwen3.8-Flash-Next, not llama.cpp)

`strata/` is a separate product: **Strata Terminal 0.1.69** at
`C:\Users\viktor\AppData\Local\Strata\` (`terminal\current\bin\strata.cmd`, engine under
`components\engine\0.1.69-windows-x86_64-cuda-cuda13\`, models under `Strata-data\`). Nothing
there uses `llama-server.exe`, vLLM, the `-c`/`-ts`/`-ctk` knobs or `cuda13/CALCULATE.md`.

Two IQ3_S configurations run on port 8080, one server at a time:
`strata/run-iq3_s-coding-reason-no.bat` (`strata launch --preset "IQ3_S 200K"`, thinking hard
off) and `strata/run-iq3_s-coding-reason.bat` (`STRATA_ALLOW_THINKING=1`, profile
`iq3_s-coding-reason`, then the monitor). Thinking is off unless the **server process** sees
`STRATA_ALLOW_THINKING=1`; our patch `strata/patches/apply-no-reasoning.ps1` must be re-run
after every `strata update` (it is idempotent; `-Revert` restores).

Engine logs go to the repo-root `logs/` (gitignored); bench results in
`strata/bench/results/*.json` stay tracked. Full details: `strata/README.md` (Russian) and
`strata/BAT_NOTES.md`.

The NVFP4-GPTQ pack (`Maximilian228--Qwen3.8-Flash-Next-NVFP4-GPTQ-Strata`) was served by two
launchers and two repo config copies that were **removed deliberately** in commit `5d4e441`
(2026-11-29). The external install config
`%LOCALAPPDATA%\Strata\install\strata-nvfp4-nvfp4.json`, the `nvfp4-256k` preset and the bench
artifacts remain; the model is documented as historical / external in `strata/README.md` §10.
Harness provider: `strata/CC-Switch.md`.

## Editing conventions

- **No comments inside `.bat` files.** Never write `REM` or `::` in a launch script (new or
  existing). Explanations of flags, reasons for decisions, measurements and "do not re-add" notes
  go to the project's `BAT_NOTES.md` (`cuda13/`, `vllm/`, `gittensor/`, `strata/`, `basalt/`)
  under a `## <path to the script>` heading (e.g. `## vllm/foo.bat`), verbatim-style, in English
  like the existing sections. Creating, copying, renaming or deleting a script means creating,
  copying, renaming or deleting its section in the same change.
- The llama.cpp model family is a **hybrid Transformer + SSM**: only every 4th layer has a KV
  cache; SSM layers hold a fixed-size state that does not grow with context. Native context limit
  is 262144. Before raising `-c` or loosening KV quant, work through `cuda13/CALCULATE.md` §3 and
  verify against `llama-server.log` — the failure signatures and the tightening order are in §4.
- **KV quant pairs are not free-form — only the pairs with an FA kernel work.** `-ctk` must stay
  `q8_0`: `f16` K has no CUDA kernel and dumps the graph onto the CPU. `-ctv q4_0` is worse than
  useless: the `q8_0`/`q4_0` pair has no FA vector kernel either, so both K and V silently
  convert to `f16` and the cache grows. Prefer `-c` or `-ub` instead. The full evidence and the
  list of suspect scripts are in `cuda13/BAT_NOTES.md`.
- `-ts` is deliberately skewed (`17,13` on two cards): KV / SSM / pipeline compute buffers land
  on the higher card under `-sm layer`. Re-check card occupancy in `nvidia-smi` after any
  `-ts`/`-c` change.
- Prose docs (`README.md`, `strata/README.md`, `cuda13/CALCULATE.md`) are written in Russian;
  keep new content in the same language as the file you are editing. `BAT_NOTES.md` files,
  `CC-Switch.md` files and this file are in English, except the Claude Code client section above.
