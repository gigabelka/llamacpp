# cuda13 — notes on the llama.cpp launch scripts

This folder holds the 16 llama.cpp configurations. Every script starts the pre-built
`cuda13` build at `c:\Llamacpp\cuda13\llama-server.exe` (CUDA 13.x DLLs beside it), reads
its GGUF from LM Studio's cache under `c:\Users\viktor\.lmstudio\models\...`, and writes one
shared log to `c:\Llamacpp\cuda13\llama-server.log` (the file only ever holds the last run).
The old CUDA 12 set is gone.

Each script does `cd /d "%~dp0"`, so the working directory is this folder and
`--chat-template-file ".\qwen-general.jinja"` (or `".\xing4-general.jinja"`) resolves to the
template stored next to the script. That `cd` exists only for the template — the binaries,
models and log are absolute paths. The scripts themselves carry no comments; everything
below is their documentation.

The `.bat` files never contain `REM` or `::`. When a script is created, copied, renamed or
deleted, its section here changes in the same edit.

## The bench is two cards, not three

`nvidia-smi` and `Win32_VideoController` list only `01:00.0` and `03:00.0`. Four scripts still
set `CUDA_VISIBLE_DEVICES=0,1,2` and pass a three-field `-ts`:

- `qwen-qwen38-27-6k.bat`
- `ornith-ornith15-35-8k.bat`
- `davidau-qwen38-27-turbo-6k.bat`
- `venastine-xing4-29-a4b-5km.bat`

They cannot run as written on this box (the third device does not exist), and nothing has been
retuned for two cards. Every three-card measurement quoted below is **historical** — it
describes a machine that is gone. The remaining twelve scripts are two-card configs.

## Knob table

| script | model (GGUF) | GPUs | `-c` | `-ts` | `-ctk`/`-ctv` | `-b`/`-ub` |
| --- | --- | --- | --- | --- | --- | --- |
| `daslab-qwen38-27-iq3_s.bat` | ISTA-DASLab GSQ-RCO IQ3_S (MTP) | 0,1 | 262144 | 17,13 | q8_0 / q8_0 | 1024 / 256 |
| `ukisai-swift15-qwen38-27-iq3_s.bat` | ukisai Swift-1.5 GSQ-RCO IQ3_S (MTP) | 0,1 | 262144 | 17,13 | q8_0 / q8_0 | 1024 / 256 |
| `qwen-qwen38-27-4km.bat` | lmstudio-community Q4_K_M (main code config) | 0,1 | 262144 | 17,13 | q8_0 / q8_0 | 1024 / 256 |
| `qwen-qwen38-27-6k.bat` | lmstudio-community Q6_K | 0,1,2 † | 262144 | 11,10,9 † | q8_0 / q8_0 | 2048 / 512 |
| `unsloth-qwen38-27-3kxl.bat` | unsloth UD-Q3_K_XL | 0,1 | 229376 | 17,13 | f16 / f16 | 1024 / 256 |
| `unsloth-qwen38-27-4km.bat` | unsloth UD-Q4_K_M | 0,1 | 180224 | 17,13 | f16 / f16 | 1024 / 256 |
| `unsloth-qwen38-27-5km.bat` | unsloth UD-Q5_K_M | 0,1 | 262144 | 16,14 | q8_0 / q4_0 | 1024 / 256 |
| `unsloth-qwen38-27-6km.bat` | unsloth UD-Q6_K_M | 0,1 | 65336 | 17,13 | f16 / f16 | 1024 / 256 |
| `ornith-ornith15-35-8k.bat` | ornith-ai Ornith-1.5-35B Q8_0 | 0,1,2 † | 262144 | 14,13,13 † | q8_0 / q8_0 | 2048 / 256 |
| `ornith-ornith15-35-6k.bat` | ornith-ai Ornith-1.5-35B Q6_K | 0,1 | 98304 | 14,13 | q8_0 / q4_0 | 2048 / 256 |
| `ornith-ornith15-35-5km.bat` | ornith-ai Ornith-1.5-35B Q5_K_M | 0,1 | 262144 | 14,13 | q8_0 / q8_0 | 2048 / 256 |
| `davidau-qwen38-27-turbo-6k.bat` | DavidAU TurboFCF NEO-CODER-MAX-MTP Q6_K | 0,1,2 † | 262144 | 12,11,7 † | q8_0 / q8_0 | 2048 / 256 |
| `davidau-qwen38-27-turbo-4k_m.bat` | DavidAU TurboFCF NEO-CODER-MAX-MTP Q4_K_M | 0,1 | 262144 | 17,13 | q8_0 / q8_0 | 2048 / 128 |
| `bytkim-qwen38-27-pi-4km.bat` | bytkim Qwen3.8-27B-pi Q4_K_M (MTP head in a separate `-md` file) | 0,1 | 262144 | 17,13 | q8_0 / q8_0 | 2048 / 128 |
| `unsloth-agentworld-35-5km.bat` | unsloth Qwen-AgentWorld-35B-A3B UD-Q5_K_M (no MTP head) | 0,1 | 262144 | 1,1 | q8_0 / q8_0 | 2048 / 128 |
| `venastine-xing4-29-a4b-5km.bat` | Venastine Xing4.0-29B-A4B Q5_K_M (MLA + mHC MoE; own template; **arch not supported by this build**) | 0,1,2 † | 262144 | 16,15,10 † | q8_0 / q8_0 | 2048 / 256 |

† Three-card script; stale on the current two-card bench.

`-c 65336` on `unsloth-qwen38-27-6km.bat` is what the script contains; `65536` is almost
certainly meant, but the value is left as-is here and in the table.

## Common flags, and the prompt cache

`-ngl 99`, `-sm layer`, `-fa on`, `-kvu`, `-np 1`, `-n -1`, `--no-mmproj`,
`--spec-type draft-mtp`, `-t 16`, `--threads-batch 16`, port 1234 — identical across the
scripts, with two exceptions. `bytkim-qwen38-27-pi-4km.bat` takes its MTP head from a separate
file (`-md`, `-ngld 99`) instead of from the main GGUF. `unsloth-agentworld-35-5km.bat` has no
MTP head at all, so it passes no `--spec-*` flags.

Card count is set per script via `CUDA_VISIBLE_DEVICES` (with `CUDA_DEVICE_ORDER=PCI_BUS_ID`),
so the number of `-ts` fields must match it.

The prompt-cache flag splits the set in half. Eight scripts pass `-cram 24576`:
`qwen-qwen38-27-4km.bat`, `daslab-qwen38-27-iq3_s.bat`, `ukisai-swift15-qwen38-27-iq3_s.bat`,
`bytkim-qwen38-27-pi-4km.bat`, both `davidau-*`, `unsloth-agentworld-35-5km.bat` and
`venastine-xing4-29-a4b-5km.bat`. The other eight pass `--cache-reuse 256`, which this build
logs as `cache_reuse is not supported by this context, it will be disabled` on a hybrid
recurrent context — it is dead weight everywhere in this repo.

Why 24 GiB: the default 8 GiB prompt cache cannot hold even two entries for this context
type (one is 2.6–7.3 GiB), so the log fills with `making room for prompt cache entry,
removing oldest entry` and every turn re-prefills the whole prompt (133k tokens ≈ 225 s at
~595 t/s on the heavier three-card config). 24 GiB of the box's 61.6 GiB keeps 4–8 branches
hot; the model is fully on GPU, so losing its mmap pages to the cache is harmless.

At the default verbosity this build prints no `load_tensors` / `llama_kv_cache` /
`compute buffer size` lines at all — add `--verbose` when you need the `CALCULATE.md` §4
breakdown, and read card occupancy from `nvidia-smi` otherwise.

`--reasoning-preserve` stays at its default (**on**). This is a cache decision, not a quality
one: with `--no-reasoning-preserve` the template drops `<think>` from every assistant turn
before the last user query, so the prefix is rewritten on each turn and the prompt cache
stops hitting.

## Two sampling/template profiles

The scripts fall into two groups. This is the main thing to keep straight when copying one to
make another.

**Current profile** (`qwen-*`, `davidau-*`, `daslab-*`, `ukisai-*`, `ornith-*`, `bytkim-*`,
`unsloth-agentworld-*`): `--jinja` + `--chat-template-file`, model-author sampling defaults
(`--temp 1.0 --top-k 20 --top-p 0.95 --min-p 0.0`), no repeat/DRY penalties,
`--spec-draft-n-max 2–3`. No script passes `--reasoning-effort` any more: the flag was a
complete no-op (the template never read it) and was removed from all twelve scripts that
carried it on 2026-10-07. Do not re-add it as documentation — the effort level is stated
once, in the preamble text inside `qwen-general.jinja`, and cannot be changed from outside.
`--reasoning off` remains the one working lever if a no-thinking fast lane is ever wanted.

`qwen-qwen38-27-4km.bat` is **the main config for hard coding work** (algorithms, debugging,
state tracing, multi-file refactoring, type inference, edge cases), and it is the one script
running the card's *thinking-mode* samplers instead of this repo's `0.6` code profile:
`--temp 1.0 --top-k 20 --top-p 0.95 --min-p 0.0`. It sat at `0.6` until 2026-10-07 and was
moved on purpose — the official Qwen3.8-27B card gives `1.0` for thinking mode and warns that
lowering the temperature *in that mode* sends the model into loops inside `<think>`, which is
exactly the failure this config must not have. Do not “normalise” it back to `0.6`. That change
is scoped to this script: `davidau-*` and `ornith-ornith15-35-6k.bat` keep their `0.6`. It also
spells out `--reasoning-budget -1` (“think without a limit” — already the default) and uses
`-cram 24576` in place of the no-op `--cache-reuse 256`. The earlier effort-flag and
no-reasoning variants were deleted on 2026-10-07 and collapsed into this single script; the
effort-flag suffix went away with `--reasoning-effort`.

`davidau-*` is the current profile tuned for code and deviates on purpose: `--temp 0.6` (the
model card's “Thinking Mode (Precise Coding)” set), with
`--repeat-penalty 1.0 --presence-penalty 0.0 --frequency-penalty 0.0` spelled out because the
author insists penalties stay off on MTP builds. Do not “normalise” it back to `--temp 1.0`.
`ornith-ornith15-35-{5km,6k}.bat` are tuned for code the same way and deviate too:
`--temp 0.6`. Only `ornith-ornith15-35-8k.bat` keeps `--temp 1.0`.
`unsloth-agentworld-35-5km.bat` is `--temp 0.6` as well: that is the card's own sampler set
(`temp 0.6 / top_p 0.95 / top_k 20`, also baked into the GGUF metadata), and there is no
thinking-mode instruction to contradict. It passes no `--spec-*` flags (no MTP head).

**Older unsloth profile** (`unsloth-qwen38-27-{3kxl,4km,5km,6km}.bat`): low temperature
(0.15–0.6), `--min-p 0.05`, DRY penalties (`--dry-multiplier`, `--dry-base 1.75`,
`--dry-allowed-length`, `--dry-penalty-last-n`), `--spec-draft-n-max 4–6`, and no explicit
`--jinja`. That omission does **not** disable the template: in this build `--jinja` defaults to
*enabled* (`--help`: “whether to use jinja template engine for chat (default: enabled)”), so
`--chat-template-file` applies to these four exactly as it does everywhere else — verified by
starting a config with the flag stripped and getting our template's output, not the GGUF's.
Only `--no-jinja` would turn it off.

Deep speculation (`--spec-draft-n-max 6`) in the older profile only pays off on trivial
prompts; the current profile deliberately keeps it at 2–3.

## KV quantisation and tightening order

The model family is a **hybrid Transformer + SSM**: only every 4th layer has a KV cache; SSM
layers hold a fixed-size state that does not grow with context. Native context limit is
262144. Before raising `-c` or loosening KV quant, work through `CALCULATE.md` §3 and verify
against `llama-server.log` — the failure signatures (`retrying without pipeline parallelism`,
`cudaMalloc failed`, `CPU model buffer` on `blk.*`) and the tightening order
(`-c` ↓ → `-ctv` coarser → `-ctk` coarser → `-ub` ↓ → `-ngl` ↓ last) are in §4.

**KV quant pairs are not free-form — only the pairs with an FA kernel work.** `-ctk` must stay
`q8_0`: `f16` K has no CUDA kernel and dumps the graph onto the CPU (35 graph splits, all 16
cores pegged, prefill down to ~219 t/s instead of ~898) — measured on three cards, and the
missing kernel is not card-count dependent, so the four `unsloth-*` scripts still carrying
`-ctk f16` are suspect, not a counter-example. `-ctv q4_0` is worse than useless: there is no
FA vector kernel for the `q8_0`/`q4_0` pair either, so **both** K and V silently convert to
`f16` and the cache gets bigger, not smaller. That is why `ornith-ornith15-35-6k.bat` OOMs on
its first request even though its budget says it fits, and why `-ctv q4_0` in a tightening
list (`unsloth-*-5km`, the `davidau-*` / `daslab-*` fallback orders) cannot be trusted as a
lever without re-measuring. Prefer `-c` — or `-ub` — instead.

`unsloth-qwen38-27-5km.bat` carries **two** settings the rest of the repo calls broken:
`-ts 16,14` (known to OOM on this family — the MTP draft KV, the draft compute buffer and
`output.weight` all land on the last card) and `-ctv q4_0`. It has not been re-measured since
those findings; treat it as untested rather than as precedent.

`-ts` is deliberately skewed — `17,13` on two cards because KV / SSM / pipeline compute
buffers land on the higher card under `-sm layer`, and away from GPU2 on three cards because
it sat on a Gen4 x4 link while the others were Gen5 x8 (historical). Re-check card occupancy in
`nvidia-smi` after any `-ts`/`-c` change.

Target bench: AMD Ryzen 9 9950X (16c/32t), 64 GB DDR5, 2× RTX 5060 Ti 16 GB, no NVLink/P2P,
Windows 11 x64. `-t 16` / `--threads-batch 16` and the split values assume this box.

## cuda13/qwen-qwen38-27-4km.bat

`Qwen3.8-27B-Q4_K_M.gguf` from lmstudio-community — the main code config and the one the
VRAM calibration in `CALCULATE.md` §6 is built on. `-c 262144 -ts 17,13 -b 1024 -ub 256`,
`q8_0/q8_0`, `-cram 24576`, two cards. Sampling and history are in “Two sampling/template
profiles” above: thinking-mode `1.0`, `--reasoning-budget -1`, and the effort/no-reasoning
variants were merged into this file on 2026-10-07. The measured occupancy at this geometry is
the `CALCULATE.md` §6 example. Vision is off (`--no-mmproj`) even though an mmproj sits next
to the model.

## cuda13/qwen-qwen38-27-6k.bat

`Qwen3.8-27B-Q6_K.gguf` from lmstudio-community, `-c 262144 -ts 11,10,9 -b 2048 -ub 512`,
`q8_0/q8_0`, three cards — **stale on the two-card bench**; the three-field `-ts` cannot be
used as written. Current profile (`--temp 1.0`); it once passed `--reasoning-effort medium`,
which injected nothing at all, and that flag is gone from every script. There are no separate
measurements for this config; the Q6_K weight figure quoted in the `davidau-qwen38-27-turbo-6k`
section (21 392 MiB) belongs to this file and is the only concrete number.

## cuda13/unsloth-qwen38-27-3kxl.bat

unsloth `UD-Q3_K_XL`, `-c 229376 -ts 17,13 -b 1024 -ub 256`, older profile (`temp 0.15`,
`min-p 0.05`, DRY, `--spec-draft-n-max 4–6`). `-ctk f16` has no CUDA kernel, so the KV pair
is **suspect** and must not be copied as a working example; `-c 229376` is this script's
budget, not a measured optimum. No explicit `--jinja`, which is fine — the build enables it by
default.

## cuda13/unsloth-qwen38-27-4km.bat

unsloth `UD-Q4_K_M`, `-c 180224 -ts 17,13 -b 1024 -ub 256`, same older profile and the same
`f16/f16` KV caveat as the 3kxl script. The smaller context is the headroom for this quant;
raise it only through `CALCULATE.md`.

## cuda13/unsloth-qwen38-27-5km.bat

unsloth `UD-Q5_K_M`, `-c 262144 -ts 16,14 -b 1024 -ub 256`, older profile. **Untested and
contradictory**: `-ts 16,14` is known to OOM on this model family (the MTP draft KV, draft
compute buffer and `output.weight` land on the last card), and `q8_0/q4_0` has no FA kernel,
so both K and V silently become `f16`. Treat the script as an experiment, not as precedent;
the safe two-card shape is `17,13` + `q8_0/q8_0`, with `-c` or `-ub` lowered as needed.

## cuda13/unsloth-qwen38-27-6km.bat

unsloth `UD-Q6_K_M`, `-c 65336 -ts 17,13 -b 1024 -ub 256`, older profile, `f16/f16` KV
(suspect). `65336` is almost certainly a typo for `65536`; the script keeps it as written.
A three-card experimental variant of this config with `-ot "token_embd.weight=CUDA0"` and a
skewed `-ts 12,11,7` was deleted from the tree; its rationale still explains the three-card
skew used elsewhere — GPU2 sat on a Gen4 x4 link.

## cuda13/ornith-ornith15-35-8k.bat

`Ornith-1.5-35B-Q8_0.gguf` (`c:\Users\viktor\.lmstudio\models\ornith-ai\Ornith-1.5-35B-A3B-GGUF\`),
arch `qwen35moe`. MoE (256 experts, 8 active, `expert_ff 512` + a shared expert), `d = 2048`,
40 blocks + `blk.40.nextn.*` (one MTP head, `nextn_predict_layers = 1`), so
`--spec-type draft-mtp` applies just like on Qwen3.8-27B. Hybrid as well:
`full_attention_interval = 4` → 10 attention layers, 30 SSM layers (`d_inner 4096`,
`d_state 128`, `n_group 16`); native context 262144. `n_head_kv = 2` (vs 4 on Qwen3.8-27B)
makes KV ~3.2× cheaper — `q8_0/q8_0` costs 10 880 B/token → 2720 MiB at `-c 262144`. The
weights are the tight part instead (35.2 GB of the 48 GB across three cards — historical),
which is why `-ts` is almost even (`14,13,13`) rather than skewed like the Qwen3.8 configs,
and why `-ub` stays at 256. Tighten in the §4 order but start with `-ub` / `-ts`, not `-c` —
lowering context barely frees anything here.

Vision is off (`--no-mmproj`) even though `mmproj-Ornith-1.5-35B-BF16.gguf` sits next to the
model and `qwen-general.jinja` renders image/video blocks — add `--mmproj` to enable it
(~0.9 GB VRAM). `Ornith-1.5-35B-Q6_K.gguf` (27.2 GB) is in the same directory if more
headroom is needed.

**Measured on the three-card bench (historical)**, `-c 262144 -ts 14,13,13 -ub 256`:
`nvidia-smi` 14898 / 15214 / 13914 MiB of 16311, nothing on CPU, ~84 t/s generation with MTP
accepting ~78 % of drafts. CUDA1 was the tightest card — shift to `14,12,14` if it ever OOMs.
`--cache-reuse 256` is accepted but logged as unsupported for this context type. The script
cannot run on the current two-card bench as written.

## cuda13/ornith-ornith15-35-6k.bat

The same model at `Ornith-1.5-35B-Q6_K.gguf` (29.2 GB on disk = 27.2 GiB) on **two** cards,
tuned for code. Three Ornith GGUFs are in the folder — Q5_K_M (25.3 GB), Q6_K and Q8_0;
Q4_K_M is not. It cannot run the native `-c 262144`: parsing the Q6_K header gives 27 447 MiB
of GPU-resident weights (`token_embd` is CPU-mapped and costs nothing in VRAM, but
`output.weight` is untied and adds 398 MiB to the last card), leaving only ~2.0 GiB of the two
cards' ~32.1 GiB for KV + compute + MTP draft. At `-c 262144` the budget model — calibrated
against the (historical) three-card Q8_0 measurement above and accurate to ~270 MiB — puts
CUDA1 at ~1142 MiB over.

The script's `-c 98304` with `-ctv q4_0` is **known broken**: `q8_0/q4_0` has no FA kernel, so
both K and V silently convert to `f16` and the cache grows; that is why this script OOMs on
its first request even though the budget says it fits. `-ts 14,13` copies the first two fields
of the three-card script: the split lands the boundary after `blk.20` → 21 blocks on CUDA0,
20 on CUDA1; an even `13,13` would give only 20 on CUDA0 and push another ~660 MiB block onto
CUDA1, which already carries `blk.40` (the MTP head), `output.weight` and the whole draft KV +
compute buffer, so it is always the tight card. Blocks cannot be split, so `14,13` is the
smallest imbalance reachable. The fix for the OOM is to lower `-c` (81920 → 65536) or `-ub`,
not to lean on `-ctv`. Code profile: `--temp 0.6` (the card lists 0.6 for general work and
1.0 only for benchmark reproduction). Historically this script was the reason the Ornith
template gained a `reasoning_effort` block; nothing is left of that — the level is hard-coded
in `qwen-general.jinja` and the script passes no effort flag.

## cuda13/ornith-ornith15-35-5km.bat

`Ornith-1.5-35B-Q5_K_M.gguf` (25.3 GB), two cards, `-c 262144 -ts 14,13 -b 2048 -ub 256`,
`q8_0/q8_0`, `--temp 0.6` (code profile). **Not measured.** The budget model said Q5_K_M fits
the native context on two cards with ~700–1000 MiB to spare; this script is exactly that
config. If it OOMs, lower `-c` or `-ub` — do not reach for `-ctv q4_0`.

## cuda13/davidau-qwen38-27-turbo-6k.bat

A DavidAU remix of the same Qwen3.8-27B —
`Qwen3.8-27B-TurboFCFusion-735-882-Here-Uncen-NEO-CODER-MAX-MTP-Q6_K.gguf`
(`c:\Users\viktor\.lmstudio\models\DavidAU\Qwen3.8-27B-TURBO-Fable-Cold-Fusion-735-882-Heretic-Uncensored-NEO-CODER-MAX-MTP-GGUF\`).
It started as a copy of `qwen-qwen38-27-6k.bat` but has since been retuned for code; it now
differs in `-m`, template, `-ts`, `-ub`, sampling and prompt cache.

Arch `qwen35`, 65 blocks (64 + one MTP head, `nextn_predict_layers = 1`) and the exact
geometry of Qwen3.8-27B (`d 5120`, `n_head 24`, `n_head_kv 4`, `n_ff 17408`,
`full_attention_interval 4`, native context 262144) — `--spec-type draft-mtp` applies
unchanged. It passes `cuda13/qwen-general.jinja`, like every script; that template hard-codes
the effort level, prepending the `xhigh` coding instruction to the system block — which is
what this coding config wants anyway. The script passes no effort flag; there is no way to
pass one that would do anything.

The weights are 22 920 MiB — ~1 530 MiB heavier than lmstudio's Q6_K (21 392 MiB), so it runs
at `-c 262144 -ts 12,11,7 -b 2048 -ub 256`: `12,11,7` + `-ub 256` is the geometry measured
fastest on this bench (32.2 vs 30.1 t/s for `11,10,9` + `-ub 512`), and `-ub 256` halves the
compute buffer (≈ 1.6 GiB per card, `CALCULATE.md` §6.4) — that is the headroom the heavier
weights need. **Measured on the three-card bench (historical)**: `nvidia-smi`
13 304 / 14 069 / 12 382 MiB of 16 311 (GPU1 included ~1 600 MiB of desktop usage), nothing on
CPU, 32.1 t/s generation with MTP accepting 83 % of drafts at `mean len 3.24`. The script is
three-card and cannot run as written on two cards; if retuned, go `-ts 11,11,8`, then lower
`-c`, and only then consider KV changes.

It is one of the eight scripts with `-cram 24576` (the reason is above); `--cache-reuse` is
**not** passed. Vision is off (`--no-mmproj`) even though `mmproj-F32.gguf` (1.76 GiB) sits
next to the model. `--reasoning-preserve` stays at its default (**on**) — a cache decision:
with `--no-reasoning-preserve` the template drops `<think>` from every assistant turn before
the last user query, so the prefix is rewritten on each turn and the prompt cache stops
hitting. The author's own defaults are baked into the GGUF (`temp 1.0 / top-k 20 /
top-p 0.95`); the script overrides `temp` to `0.6` on purpose, because the model card lists
1.0 for general tasks and 0.6 for “precise coding”.

## cuda13/davidau-qwen38-27-turbo-4k_m.bat

The same model at the Q4_K_M file (`…-MTP-Q4_K_M.gguf`), pulled back onto **two** cards:
`-ts 17,13 -c 262144` with `-b 2048 -ub 128`. It runs the same code profile as the three-card
script (`--temp 0.6`, penalties spelled out) and the same `cuda13/qwen-general.jinja`. It has
**not** been measured yet — `-ub 128` halves the compute buffer relative to `-ub 256`, which is
presumably the headroom the heavier Q4_K_M weights need, but that is inference, not a logged
run.

## cuda13/bytkim-qwen38-27-pi-4km.bat

`Qwen3.8-27B-pi-Q4_K_M.gguf` (`c:\Users\viktor\.lmstudio\models\bytkim\Qwen3.8-27B-pi-GGUF\`),
bytkim's "pi" fine-tune of Qwen3.8-27B (SFT on successful coding-agent sessions, then GRPO
with a reasoning-efficiency reward). Unlike the other Qwen3.8 configs, the main GGUF has
**no** MTP head — no `blk.64.*`, no `nextn_predict_layers` — so it is 64 blocks, not 65. The
head ships as a separate file, `mtp/mtp-Qwen3.8-27B-pi-Q4_0.gguf` (2 008 054 464 B =
1.87 GiB), passed with `-md` and `--spec-type draft-mtp`. `-ngld 99` keeps the draft fully on
GPU: `-ngld` defaults to `auto`, and `--fit` is on by default, so the head could otherwise
fall to CPU without a loud failure.

Geometry is the Qwen3.8-27B one (`qwen35`, `d 5120`, `n_head_kv 4`, `key/value_length 256`,
`full_attention_interval 4`, native context 262144), so the body's KV/RS figures in
`CALCULATE.md` §6 apply. The head adds its own draft KV and compute buffer, as on the other
MTP configs. Sampling is the card's thinking-mode set
`--temp 1.0 --top-k 20 --top-p 0.95 --min-p 0.0`, the same as `qwen-qwen38-27-4km.bat`. Do
not lower the temperature to 0.6 here either (loops inside `<think>`). No penalties: the card
sets none for thinking mode. `--spec-draft-n-max 2`, not the card's 3: on the DASLab file
`n-max 3` lowered MTP acceptance from ~76 % to ~71 % and added ~1 GiB of draft compute buffer.

Two cards, `-ts 17,13 -c 262144`, `q8_0/q8_0`, `-b 2048 -ub 128` (the `davidau-*-4k_m`
batch/ubatch pair, to halve the compute buffer). **Not measured.** The VRAM budget is an
estimate only; CUDA1 is expected to be the tight card, as on every Qwen3.8 config here.
Vision is off (`--no-mmproj`); `mmproj-Qwen3.8-27B-pi-BF16.gguf` (931 MB) sits next to the
model. If it OOMs, in this order: `-ctkd q8_0 -ctvd q8_0` (draft KV f16 → q8_0, −480 MiB
measured on the DASLab file) → `-devd CUDA0` (move the head off the tight card) → `-c 229376`
→ `-ngl` last. Do not use `-ctv q4_0`: there is no FA kernel for that pair.

## cuda13/unsloth-agentworld-35-5km.bat

`Qwen-AgentWorld-35B-A3B-UD-Q5_K_M.gguf`
(`c:\Users\viktor\.lmstudio\models\unsloth\Qwen-AgentWorld-35B-A3B-GGUF\`), Qwen's AgentWorld
35B-A3B in Unsloth's Q5_K_M quant. The model card frames it as a *world model*: it thinks,
then predicts the environment's observation for an agent action. It is not a coding-tuned
release, so the code profile here (`--temp 0.6`) is this repo's choice rather than the card's.
Arch `qwen35moe`, the same MoE and hybrid geometry as the Ornith scripts (40 blocks, 256
experts / 8 active + shared, `n_head_kv 2`, `full_attention_interval 4`, native context
262144; `q8_0/q8_0` is 10 880 B/token). Differences from the Ornith script it was copied
from:

**No MTP head.** 40 blocks and no `blk.40.nextn.*` (the Ornith GGUF has 41 with the head), so
the script has no `--spec-*` flags at all. GPU-resident weights ≈ 24 704 MiB: `blk.*`
24 189 MiB plus `output.weight` 515 MiB (Q8_0, untied); `token_embd` 515 MiB stays
host-mapped. The file is 24.64 GiB.

`-ts 1,1 -ub 128 -c 262144`, from a dry run of `llama-fit-params.exe` with the cards free and
`--fit-target 0`. Margin is free VRAM after projected use, against the fitter's per-card
budget (15 138 MiB CUDA0 / 15 142 MiB CUDA1):

| config | CUDA0 margin | CUDA1 margin |
| --- | --- | --- |
| `-ts 14,13 -ub 256` (the Ornith split) | −542 (OOM) | +1189 |
| `-ts 12,13 -ub 256` | +669 | −22 (OOM) |
| `-ts 1,1 -ub 256` | +64 | +586 |
| `-ts 1,1 -ub 160` | +275 | +793 |
| **`-ts 1,1 -ub 128`** (in the script) | **+346** | **+862** |
| `-ts 1,1 -ub 128 -c 229376` | +612 | +1128 |

Blocks are ~600–660 MiB each and cannot be split, so `1,1` is the most even split available.
These are projections; the one real reading is below.

`-ot "output.weight=CUDA0"` would add ~600 MiB of margin on the tight card, but it changes the
graph layout (compute buffers shrink, CUDA0 795 → 590 MiB), so it needs a server-log check for
pipeline parallelism before it is trusted. It is not used. `-cram 24576` is kept for
consistency with the other hybrid configs. KV per token here is about a third of Qwen3.8's, so
the default 8 GiB may well be enough. Not tested either way. `--reasoning-budget -1` is
spelled out (unlimited thinking, already the default). Vision is off (`--no-mmproj`); no
mmproj is in the model directory. If it OOMs: `-c 229376`, then `-c 196608`, then `-ngl` last.
`-ctv q4_0` is not an option (no FA kernel for that pair).

**Measured once.** Cards free, `-c 262144 -ts 1,1 -ub 128 -cram 24576`, after load and one
request of ~2 130 generated tokens (`finish_reason stop`, reasoning in `reasoning_content`,
valid code in `content`): `nvidia-smi` read **15 028 / 14 512 MiB** of 16 311 (about
1 020 / 1 540 MiB free against the 16 050 MiB base used elsewhere). Generation was ~102 t/s on
that one short prompt; this config has no MTP head, so there is no draft-acceptance figure.
One sample is not an A/B. At start the log prints
`failed to fit params … n_gpu_layers already set by user to 99, abort`; that is a warning, and
the server still comes up.

## cuda13/daslab-qwen38-27-iq3_s.bat

`Qwen3.8-27B-GSQ-RCO-IQ3_S-mtp.gguf`
(`c:\Users\viktor\.lmstudio\models\ISTA-DASLab\Qwen3.8-27B-GSQ-RCO-GGUF\`) — an ISTA DASLab
non-uniform per-tensor quantisation (GSQ-RCO picks a separate quant type per tensor under a
size budget). Geometry is `qwen35`, identical to the other Qwen3.8-27B configs: 65 blocks
(64 + the MTP head at `blk.64.nextn.*`, `nextn_predict_layers = 1`), `d 5120`, `n_head_kv 4`,
`key_length = value_length = 256`, `full_attention_interval 4` → 16 attention layers of 64,
native context 262144 — hence `--spec-type draft-mtp` applies unchanged. It is the
**lightest** Qwen3.8 config here and the only one with room to spare.

12 109 021 184 B = 11.28 GiB total, of which `blk.*` is 10 477.6 MiB and `output.weight`
682.0 MiB (untied, lands on the last card); `token_embd.weight` is 388.4 MiB and stays
host-mapped (`CPU_Mapped`), which is normal. GPU-resident weights are therefore ~11 160 MiB —
**3.8 GiB lighter than the Q4_K_M of `qwen-qwen38-27-4km.bat`**, the config it was copied
from. Measured with `--verbose` at `-c 262144 -ts 17,13 -q8_0/q8_0 -ub 256`: weights divide
almost evenly (`CUDA0 5587.70` + `CUDA1 5571.99`), main KV 8704 MiB (`CUDA0 4896.00` /
`CUDA1 3808.00`, 16 layers, 34 816 B/token), RS 271.20 + 177.68 MiB, compute buffers
`CUDA0 1642.10` / `CUDA1 1597.09` plus the 613.03 MiB draft graph. `nvidia-smi` lands at
**12 532 / 12 928 MiB** of 16 311 nominal (~3.5 / ~3.1 GiB free against the real 16 050
base), with `pipeline parallelism enabled`, `offloaded 66/66 layers to GPU`,
`CPU_Mapped 388.38 MiB` (the embedding — normal) and no `CPU model buffer size` for `blk.*`.
See `CALCULATE.md` §6.9.

`-ts 17,13` is kept verbatim from the Q4_K_M config and is **not** rebalanced despite the
lighter weights. It skews the *KV/RS/compute* buffers, not the weights: CUDA1 is always the
tight card because the MTP draft KV (1024 MiB, **f16**, 1 layer), the draft compute buffer
(+613 MiB) and `output.weight` (682 MiB) all land on it, and `-ts 16,14` is known to OOM on
this family. That ~3 GiB of slack is **not** spent: a bigger `-ub`, deeper MTP speculation and
a coarser draft KV were tried by measurement on 2026-10-06 and reverted — each change is free
of benefit or actively worse, see below. Free VRAM is not scarce on this config.

**Measured 2026-10-06** (cards free, `--verbose`, one ~2 885-token code prompt, several
repeats per setting):

- `-ub 384` instead of 256 buys **nothing** on prefill: 1 091–1 095 t/s versus 1 083–1 089 t/s
  (+0.7 %, two bands that barely separate) while costing +308 MiB of main compute buffer on
  CUDA0 and +286 on CUDA1. Reverted;
- `--spec-draft-n-max 3` instead of 2 **lowers** MTP acceptance from ~76 % to ~71 % (five
  samples each, both at `-ub 256`) with generation inside the noise band (means 37.6 vs
  38.0 t/s). It also costs +1 004 MiB of draft compute buffer (613.03 → 1 617.09 MiB) **and**
  +150 MiB of RS, because `rs_seq` tracks `n-max + 1` (RS 448.88 → 598.50 MiB). Reverted;
- `-ctkd q8_0 -ctvd q8_0` **does work as intended** — the draft KV drops from 1 024.00 MiB
  (K/V `f16`, 512 each) to 544.00 MiB (K/V `q8_0`, 272 each), against the main context's
  `q8_0/q8_0` pair whose kernel is known to exist. It is **not** applied: its only purpose was
  to fund the two changes above. Keep it in reserve if margin is ever actually needed.

Prefill here is highly reproducible once warm: the first request after load reads ~15 % low
and must be discarded, after which six repeats spread less than 1 % and land at **~1 085 t/s**
on `-ub 256`. (The `~595 t/s` quoted elsewhere belongs to the heavier DavidAU Q6_K three-card
config, not this one.) Generation on that prompt ranges **35–42 t/s** run to run for
*identical* settings — the spread is stochastic draft acceptance at `temp 0.6`, not the
config. Never read a single generation sample as an A/B; the earlier "44.6 t/s / 78.5 %"
figure came from a different code prompt and predates this work. Thinking is on and unlimited,
so a short `max_tokens` is consumed entirely by `reasoning_content` — budget accordingly.

When measuring, the cards must be **free**: this build has `-fit/--fit` **on by default**
("adjust unset arguments to fit in device memory", target 1024 MiB/device), so a run on cards
that are merely *idle* rather than *empty* — LM Studio holds ~15 GiB per card without using it
— can silently down-adjust unset arguments instead of failing loudly, and the numbers would
then describe a different config than the script names.

A client-supplied `reasoning_effort` is ignored: `qwen-general.jinja` hard-codes the level, and
`high` or `max` no longer produce a template error either, they simply change nothing.
`--reasoning-budget -1` (a different flag — the token budget for thinking, **not** a no-op) is
the unrestricted default, spelled out here and in `qwen-qwen38-27-4km.bat`. The GSQ-RCO
model's own sampling defaults are baked into the GGUF as
`temp 1.0 / top-k 20 / top-p 0.95 / min-p 0.0`; the script overrides `temp` to `0.6` for the
repo's code profile (the model card recommends no sampling values at all) and spells out the
zero penalties, as on the other MTP configs. Vision is off (`--no-mmproj`) even though
`mmproj-Qwen3.8-27B-BF16.gguf` (931 MB) sits next to the model — add `--mmproj` to enable it,
the ~910 MiB still fits in the slack. If it ever OOMs: `-ctkd q8_0 -ctvd q8_0` first
(measured lever, −480 MiB on the tight card) → `-ub 128` → `-ctv q4_0` →
`-ot "output.weight=CUDA0"` → `-c 229376` → `-ngl` last.

## cuda13/ukisai-swift15-qwen38-27-iq3_s.bat

`Swift-1.5-Qwen3.8-27B-GSQ-RCO-IQ3_S-mtp.gguf`
(`c:\Users\viktor\.lmstudio\models\ukisai\Swift-1.5-Qwen3.8-27B-GSQ-RCO-GGUF\`) — a
post-trained (agentic / long-horizon / coding) derivative of Qwen3.8-27B, quantised with the
same GSQ-RCO recipe as the DASLab file. The GGUF header has the same geometry (`qwen35`,
65 blocks, `nextn_predict_layers 1`, `n_head_kv 4`, `key/value_length 256`,
`full_attention_interval 4`, 866 tensors), so the `daslab-*` section above applies unchanged:
`-ts 17,13`, `-c 262144`, `q8_0/q8_0`, `-ub 256`, `-cram 24576`, `--spec-type draft-mtp`.
The file is 12 120 016 896 B, +10.5 MiB over the DASLab one, so the VRAM budget is the same in
practice — but the config is **not measured**; every number in the `daslab-*` section belongs
to the DASLab file.

What differs from the DASLab config: `--temp 1.0` instead of `0.6`. The GGUF and the Swift 1.5
card both carry `temp 1.0 / top-k 20 / top-p 0.95 / min-p 0.0`, and this is the thinking-mode
sampler set the `qwen-qwen38-27-4km.bat` profile keeps for the same reason: lowering the
temperature inside `<think>` is the loop failure to avoid. If generation loops or the MTP
acceptance is poor, `--temp 0.6` is the one-line switch back to the DASLab profile. Vision is
off (`--no-mmproj`): no mmproj is published for this release.

## cuda13/venastine-xing4-29-a4b-5km.bat

`Xing4.0-29B-A4B-Q5_K_M.gguf`
(`c:\Users\viktor\.lmstudio\models\Venastine-Research\Xing4.0-29B-A4B-GGUF\`) — China Telecom
AI's Xing4.0-29B-A4B (Apache-2.0; the XingChen/TeleChat line), an agentic MoE, quantised by
Venastine-Research. The folder holds that one file and a `config.json` — no `mmproj`, no
separate MTP file, no template file. **This model does not run on this bench**, and the script
exists so the config is ready the day it does. The agreed route is to **wait for the upstream
merge** and update `c:\Llamacpp\cuda13\` in place — not to build the `xing4_0-port` fork
locally (no cmake, CUDA Toolkit or Visual Studio on this box anyway). Do not propose building a
fork again; when a build with `xing4` in it lands, the script runs unchanged.

**`general.architecture` is `xing4_0`, which stock llama.cpp does not implement.** The local
build in `c:\Llamacpp\cuda13\` (15.10.2026 — it has `deepseek4.cpp`, `qwen35.cpp`,
`glm5-next.cpp`, `hy-v4.cpp`) has no `xing4` string in any DLL, and neither do the LM Studio
runtimes up to `llama.cpp-win-x86_64-nvidia-cuda-2.58.1`. Loading it fails in 0.24 s with
`llama_model_load: error loading model: unknown model architecture: 'xing4_0'`, before any
VRAM is touched. Support lives only in the unmerged upstream PRs **#29012** and **#29141**
(branch `xing4_0-port`), which also add the GGML ops the architecture needs
(`XING4_0_HC_PRE` / `HC_COMB` / `HC_POST`, or the DeepSeek-V4 mHC ops it was rebased onto).
Check those two PRs for merge status rather than re-diagnosing the failure.

The architecture is a **pure transformer**, not a hybrid: MLA attention (DeepSeek-V3 style) +
MoE + Multi-headed Hyper-Connections. 41 blocks, of which `blk.40` is the built-in MTP head
(`nextn_predict_layers = 1`, tensors `blk.40.nextn.*`), so `--spec-type draft-mtp` applies with
no `-md` file. Geometry: `d 3584`, 32 heads, `head_count_kv` **1** (MLA compresses KV),
`q_lora_rank 768`, `kv_lora_rank 512`, `attention.key_length` **576**,
`attention.value_length` **512**; MoE with 64 experts / 4 active + 1 shared, `expert_ff 1024`;
first 2 blocks dense (`leading_dense_block_count 2`); native context 262144 with YaRN
(factor 64 from 4096); vocab 131072, SPM tokenizer; `tie_word_embeddings` false.

**Its own chat template, not ChatML.** The GGUF carries a Xing template built on `<_system>` /
`<_user>` / `<_bot>` / `<_end>`, `<tools>` for function signatures and
`<tool_call>{name}<param_key>…</param_key><param_value>…</param_value></tool_call>` for calls.
`qwen-general.jinja` is useless here; this script passes `cuda13/xing4-general.jinja`.

**Why three cards.** GPU-resident weights are 20 869.1 MiB (`blk.*` 20 501.597 +
`output.weight` 367.500 + `output_norm`; `token_embd.weight` 308.0 MiB stays host-mapped) and
the MLA KV cache costs (576 + 512) elements per token per layer — 46 240 B/token at `q8_0`,
i.e. **11 560 MiB** at `-c 262144`, plus 289 MiB for the draft layer. 20 869 + 11 560 =
32 429 MiB is already over the two cards' 32 100 MiB before any compute buffer, so two cards
cannot run the native context. Full budget ≈ 33 000–34 000 MiB of 48 150 (historical
three-card bench).

`-ts 16,15,10` is the three-card ratio of `davidau-qwen38-27-turbo-6k.bat` (`12,11,7` on
65 blocks) scaled to 41 blocks — a skew away from GPU2 on its Gen4 x4 link. Because layers are
indivisible and alternate between 490.191 and 520.406 MiB (`ffn_down_exps` is Q6_K in 19 of the
39 MoE blocks), it lands as **17 / 16 / 8 blocks** → 8 233.1 / 7 503.9 / 4 764.6 MiB of
weights plus 4 913 / 4 624 / 2 312 MiB of KV. CUDA0 is the loaded card (~14 750 of 16 050 with
a ~1 600 MiB compute buffer). The MTP head `blk.40` (1 151.978 MiB) is the last block, so it and
its draft KV + draft graph sit on GPU2 — use `-devd CUDA0` if that turns out to cost
throughput, as in `bytkim-qwen38-27-pi-4km.bat`. **Nothing here is measured**; the tensor sizes
are exact (from the GGUF tensor table), the KV and compute figures are estimates.

Sampling is the model's own thinking-mode set —
`--temp 1.0 --top-k 20 --top-p 0.95 --min-p 0.0` plus `--repeat-penalty 1.05`, which is what
the GGUF carries as `general.sampling.*`. That is the `qwen-qwen38-27-4km.bat` / `bytkim-*`
choice, not the repo's `0.6` code profile, and for the same reason: this model thinks by
default and the template's `enable_thinking` is the only lever. If it OOMs, in this order:
`-devd CUDA0` → `-ts 15,15,11` → `-ub 128` → `-c 229376` → `-ngl` last. Do **not** reach for
`-ctv q4_0`: besides this repo's findings about the `q8_0`/`q4_0` pair, ports of this
architecture report that quantised KV is silently ignored on it.

## cuda13/qwen-general.jinja

The single merged template, used by every llama.cpp script here except
`venastine-xing4-29-a4b-5km.bat`. It replaced four near-duplicate files that were just
different stages of patching the same Qwen ChatML template — turbo and gsq-rco were already
byte-identical, and the other two differed by two or three hunks each. It serves both arch
families (`qwen35` for the Qwen3.8-27B configs, `qwen35moe` for Ornith): the token set, the
tool-call format and the effort block were identical across all four.

What it contains:

- **merged system block** — every leading `system`/`developer` message is folded into one
  system turn, and later `system`/`developer` messages render as system turns. The old Ornith
  template merged only the first two and silently dropped a third; this is the one rendering
  change on `ornith-*` scripts;
- **no agent-tripping guards** — `System message must be at the beginning.` and
  `No user query found in messages.` are both gone, so clients that send a `developer` role,
  several system messages, or a history whose every `user` turn looks like a `<tool_response>`
  all work;
- **backward scan for the last real user turn** — skips `<tool_response>`-shaped turns;
  without a match it leaves the index at the last message, which merely keeps `<think>` in
  every assistant turn. Only matters together with `--no-reasoning-preserve`, which no script
  passes;
- **`preserve_thinking` is honoured** (the default is on and no script passes
  `--no-reasoning-preserve`, so the rendering is the same);
- **tool-call validation** — raises on a missing function name, and on `arguments` passed as a
  JSON string or a non-object. The old templates fed a string straight into `|items` and died
  with a cryptic error instead;
- **inline `</think>` fallback** — if an assistant message has no `reasoning_content` but its
  `content` holds `<think>…</think>`, the reasoning is lifted into the `<think>` block instead
  of being wrapped in a second empty one; this fixes a real double-`<think>` bug;
- **a hard-coded effort level**. The template does **not** read `reasoning_effort`: it always
  prepends the `xhigh` instruction to the system block. Since 2026-10-07 that instruction is
  code-oriented — besides “validate assumptions / weigh alternatives / prioritize correctness”
  it tells the model to trace execution with concrete values, derive types and signatures from
  the code given rather than guess them, enumerate every call site a multi-file change touches,
  walk the edge cases explicitly (empty, single element, boundary and overflow, negatives,
  null/missing, concurrency), and re-check its conclusion against the source before answering.
  It is written for `qwen-qwen38-27-4km.bat`, but it is in the shared template, so it reaches
  all fifteen scripts that use it — including `ornith-*`, `ukisai-*` and the unsloth ones.
  (`venastine-xing4-29-a4b-5km.bat` gets the same text through `xing4-general.jinja` instead.)
  Keep it short: it sits at position 0 of the prompt, so editing it invalidates every `-cram`
  prompt-cache prefix and the next run of each script re-prefills. **This is the only place the
  level is stated.** The scripts used to spell out `--reasoning-effort xhigh` as a readable
  declaration of intent; that line was removed from all twelve of them on 2026-10-07, because a
  flag whose value never reaches the prompt is a lie in the config rather than documentation. Do
  not re-add it. The reason the template ignores the variable: the server merges the CLI flag
  and the request body's `reasoning_effort` into one template variable, so a client could
  silently change the prompt — or kill the request, since the flag accepts
  `minimal/low/medium/high/xhigh/max` while the old block knew only `xhigh/medium/low` and
  raised on the rest, and an agent sending `reasoning_effort: "high"` got a 500;
- **`enable_thinking` is the only remaining lever** (`--reasoning on|off|auto`, or
  `chat_template_kwargs` in the request). It gates the instruction off entirely, and it does
  double duty: with `enable_thinking` false the generation prompt gets a closed empty
  `<think></think>` instead of an open tag, so the model skips thinking altogether;
- `render_content` with image/video branches (and a `raise_exception` if either appears in a
  system message), though every script runs `--no-mmproj`.

Caveats:

- `unsloth-qwen38-27-{3kxl,4km,5km,6km}.bat` do not spell out `--jinja`, but it is on by
  default in this build, so they render through this template like every other script —
  measured, not assumed. Their GGUF carries a stock Qwen3.8 template of its own (which maps
  `high` → `xhigh` and still raises on `max`/`minimal`), but it is not what gets used;
- the effort instruction is a prompt-level string, not a runtime dial: none of these models has
  effort tiers (the Ornith card says thinking is simply on by default). The flag is gone from
  every script now, so the whole question is historical.

## cuda13/xing4-general.jinja

Used by one script only (`venastine-xing4-29-a4b-5km.bat`). It is the template **embedded in
the Xing4.0 GGUF, copied over verbatim**, with exactly one change: a
`{%- set coding_instructions = … %}` line was added next to `default_system` and that constant
is prepended to the system block. The instruction text is the same string
`qwen-general.jinja` uses (the `xhigh` coding preamble), so both templates state one and the
same level. Everything else — markers, tool format, thinking gate — is the model author's.

- it is **not ChatML**: turns are `<_system>` / `<_user>` / `<_bot>` finished with `<_end>`,
  tools arrive as JSON inside `<tools>`, calls render as
  `<tool_call>{name}<param_key>k</param_key><param_value>v</param_value>…</tool_call>`, and
  tool results come back as `<_observation>` + `<tool_response>`. `qwen-general.jinja` would
  render garbage here, and vice versa;
- it does not reference `reasoning_effort` **at all**, so the failure mode documented above (a
  client sending `high` and getting a 500) cannot happen. `enable_thinking` is the only lever,
  same as everywhere else: false renders a closed empty `<think></think>` in the generation
  prompt, so the model skips thinking;
- the default system prompt is a Chinese persona line for 中国电信星辰语义大模型 / "Xing",
  emitted before our instruction and before any client-supplied system message;
- **it drops `<think>` by itself.** For every assistant turn *before* the last user turn the
  template emits a bare `</think>` regardless of `--reasoning-preserve`, so when a new user
  turn arrives the previous assistant turn is rewritten and the prompt cache breaks from that
  point (the tail, not the prefix — `-cram` still pays off). This is the model author's design,
  not a flag.
