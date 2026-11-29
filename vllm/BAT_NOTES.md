# vLLM — комментарии к .bat-скриптам

Комментарии из `.bat` вынесены сюда: в самих скриптах `REM` / `::` не пишем (см. «Editing conventions» в `../CLAUDE.md`).
Один раздел на скрипт, заголовок — `## <путь к файлу>`; новый скрипт — новый раздел;
переименовали или удалили скрипт — переименуйте или удалите раздел.
Соседняя папка `../gittensor/` — те же vLLM-скрипты на другом чекоинте, со своим BAT_NOTES.md.

## Общая инфраструктура (все скрипты этой папки)

Эти скрипты — **не** llama.cpp: они поднимают vLLM 0.30.0 внутри WSL2 против safetensors-моделей,
поэтому `-c` / `-ts` / `-ctk` / `-ub` / `-ngl` и `cuda13/CALCULATE.md` к ним неприменимы.

```text
Everything lives inside the WSL distro `vllm` (Ubuntu 24.04), built by hand on 2026-11-08. It
  replaced `Unsloth-Engines-6133eb79`, the distro Unsloth Desktop had set up: Unsloth Desktop was
  uninstalled together with its ext4.vhdx, and the dead registration was removed with
  `wsl --unregister`. Every older note naming `Unsloth-Engines-…`, `/opt/unsloth/…` or `env-<hash>`
  describes that gone install. There is no Python, pip, nvcc or docker on the Windows side at all.
How the `vllm` distro was built (as root, `wsl -d vllm -u root`):
  wsl --install Ubuntu-24.04 --name vllm --no-launch
  -> apt-get install build-essential curl git wget python3.12-dev (uv picks the system
     /usr/bin/python3.12, and Triton compiles a C helper at start that needs Python.h - without the
     -dev package the server dies in model inspection with "fatal error: Python.h: No such file or
     directory")
  -> NVIDIA's wsl-ubuntu repo (cuda-keyring) + cuda-toolkit-13-0 (toolkit only, the driver comes
     from Windows)
  -> uv in /usr/local/bin
  -> uv venv /opt/vllm/env --python 3.12
  -> uv pip install vllm==0.30.0 ninja huggingface_hub (pulls torch 2.13.0+cu130 and
     flashinfer-python 0.6.18.post1; `hf` comes with huggingface_hub 2.x, there is no [cli] extra
     any more).
vLLM is at /opt/vllm/env/bin/vllm, the toolkit at /usr/local/cuda-13.0, the HF cache at
  HF_HOME=/opt/vllm/hf on ext4. That cache is EMPTY: the unsloth and ukisai checkpoints went with
  the old distro and were not re-downloaded, so these scripts fail offline until `hf download`
  (from the venv, with HF_HOME=/opt/vllm/hf) puts them back. The only model on disk is the local
  gittensor folder c:\Qwen3.8-27B-NVFP4-RTX5090\ (see ../gittensor/); /mnt/c goes through drvfs
  and is slower to load from than ext4.

THE FOUR ENVIRONMENT VARIABLES ARE THE WHOLE TRICK. Without them the server dies two to three
  minutes in, AFTER loading the weights, with a different error each time - this cost four runs to
  work out, do not strip them:
  - CUDA_HOME=/usr/local/cuda-13.0 - flashinfer JIT-compiles the prefill kernel and
    flashinfer/jit/cpp_ext.py:get_cuda_path() reads this var. Otherwise "RuntimeError: Could not
    find nvcc and default cuda_home='/usr/local/cuda' doesn't exist";
  - PATH=/opt/vllm/env/bin:/usr/local/cuda-13.0/bin:… - ninja is in the venv's bin, and because
    vllm is invoked by absolute path the venv PATH is never activated. Otherwise
    "FileNotFoundError: 'ninja'";
  - LIBRARY_PATH=/usr/lib/wsl/lib - all ten nvcc compiles succeed and only the final link fails
    with "/usr/bin/ld: cannot find -lcuda". libcuda.so is the driver library; in WSL it is in
    /usr/lib/wsl/lib/ (both .so and .so.1) but ldconfig registers only libcuda.so.1 and that
    directory is in no linker search path. No symlink needed;
  - MAX_JOBS=4 - ninja otherwise runs all 11 nvcc jobs at once, and BOTH TP workers do it
    simultaneously: 22 cicc processes at ~2 GB each. That OOM-killed a worker ("died unexpectedly
    (exit code: -9)") and wedged the whole WSL VM into swap. flashinfer honours MAX_JOBS and passes
    it to ninja as -j. Related: C:\Users\viktor\.wslconfig was created with memory=48GB /
    swap=16GB, because WSL defaults to half of host RAM (30 GB) and the log then read "Available
    RAM: 24.28 GiB" against a 21.81 GiB checkpoint.

Binding: all four scripts bind --host 127.0.0.1 and are measured working from Windows through WSL2
  localhost forwarding. (An older note here insisted on "--host 0.0.0.0, never 127.0.0.1" because
  WSL2 is behind NAT; in practice 127.0.0.1 forwards fine for a Windows-local client. Keep
  0.0.0.0 in mind only if a client on ANOTHER machine ever needs the server.)
CUDA_DEVICE_ORDER / CUDA_VISIBLE_DEVICES go INSIDE the `env` block, not through `set` as in the
  llama.cpp scripts: the process runs in Linux and never sees Windows variables.
-tp 2 is forced, not chosen: tensor parallelism must divide num_key_value_heads = 4, so a third
  card would be useless (3 does not divide 4) - it would take a fourth card, or pipeline
  parallelism.
Nothing can quietly land on the CPU: vLLM has no -ngl equivalent, --cpu-offload-gb 0 is spelled
  out, and --swap-space no longer exists in 0.30 (V1 preempts by recompute, so there is no CPU KV
  swap at all). The log says device_config=cuda and that is the only placement.
vLLM checks the request's `model` field; llama-server does not. Clients configured for the
  llama.cpp scripts send "model": "Llamacpp" and got 404, so --served-model-name lists `Llamacpp`
  as an alias after the real name (the first name is what /v1/models and responses report). Add any
  other name a client sends to the same list. The `HEAD /api/hello 404` lines in the log are a
  client's Ollama probe and are harmless.
The OpenAI field is `reasoning`, not `reasoning_content` in vLLM 0.30, and
  usage.completion_tokens_details.reasoning_tokens counts it. Do not conclude the reasoning parser
  is broken from an empty reasoning_content.
Thinking is on by default, so a short max_tokens is spent entirely inside <think> and the reply
  comes back with BOTH reasoning and content empty at finish_reason: length. 1200 tokens was not
  enough for a one-line Rust question; budget four figures at minimum.
Vision is off through --language-model-only, which is the same as setting every
  --limit-mm-per-prompt to 0 but also keeps the ViT out of memory profiling.
Two harmless warnings worth not re-diagnosing: "Add 3 padding layers, may waste at most 6.25% KV
  cache memory" - the hybrid allocator sizes its groups by the smallest bucket (17 layers: 16
  full-attention + the MTP one) and pads the 48 GDN layers up to 51, so the 6.25% is 3/48 of the
  MAMBA STATE, not a surcharge on the KV cache (v1/core/kv_cache_utils.py:1538-1560). And
  "Speculative decoding (method=mtp) is enabled but no KV cache group could be identified as the
  draft model's". The flashinfer autotuner also logs "OOM detected, falling back to default tactic"
  while probing tactics for fp4_gemm - that is by design.
Only one server at a time, as with the llama.cpp scripts: they bind the same port 1234 and want
  both cards. Orphaned TP workers hold ~11 GiB each after a crash:
  `wsl -d vllm -- pkill -9 -f vllm`; `pkill -f 'vllm serve'` alone is not always enough.
The unsloth checkpoint (unsloth/Qwen3.8-27B-NVFP4, 21.8 GB): quant `compressed-tensors`
  MIXED-PRECISION - MLP in NVFP4 (W4A4, group 16), attention + lm_head in FP8 W8A8, a static FP8
  kv_cache_scheme, ViT left in bf16. NVFP4 needs Blackwell; on sm120 vLLM picks real cutlass paths
  (FlashInferCutlassNvFp4LinearKernel, CutlassFP8ScaledMMLinearKernel, FLASHINFER attention with
  kv_cache_dtype=torch.float8_e4m3fn, decode via xqa, FlashInfer GDN prefill kernel for the DeltaNet
  layers). Geometry is the Qwen3.8-27B one: 64 blocks, full_attention_interval 4 -> 16 attention +
  48 Gated-DeltaNet layers, n_head_kv 4, head_dim 256, native context 262144. The MTP head ships as
  a separate model_mtp.safetensors (bf16, 810 MB) listed in model.safetensors.index.json, so
  --speculative-config.method mtp finds it with no -md equivalent.
```

## vllm/unsloth-qwen38-27-nvfp4-vllm.bat

```text
The LONG-CONTEXT script for the unsloth checkpoint: --kv-cache-dtype int4_per_token_head
  --attention-backend TRITON_ATTN, --max-model-len 262144, --max-num-batched-tokens 2048,
  --cudagraph-capture-sizes 1 2 3 4, MTP n=3. int4 is declared only by the Triton backend
  (triton_attn.py), 264 B/slot against 512 for fp8 - that is what buys the full 262144 window.
Measured: pool 301 465 tokens at 262144, decode 44-54 t/s (9 smoke runs, mean 47 against 44 at
  n=2, noisy), needle 120000 3/3, but PREFILL ONLY ~476 t/s (119 940 tokens in 252 s). n=3 costs
  ~15k pool tokens (316 194 at n=2) and lowers the acceptance rate (53 % against 61 % in the same
  kind of log) while still being faster in t/s. The chunk size is not the lever (1024 -> 2048 ->
  4096 changed nothing on Triton): the backend is. The log's "Avg prompt throughput" lies on long
  requests (the logger stays silent for minutes and then books the whole prefill into one
  10-second window) - time prefill by the wall clock.
History: this profile replaced the interactive 139264 fp8 profile measured 2026-10-20 (available
  KV 2.67 GiB/card, pool 142 049 tokens, ~42 t/s decode, draft acceptance 72-79 %, prefill
  ~1 600 t/s, nvidia-smi 15 721 / 15 833 MiB under load; --max-model-len 139264 --max-num-seqs 1
  --max-num-batched-tokens 1024 --cudagraph-capture-sizes 1 2 4 --gpu-memory-utilization 0.905).
  How that old ceiling was found (probe = start with --max-model-len 262144 and read either
  "GPU KV cache size" or "… estimated maximum model length is N"; all runs on free cards):
    flags                                                              available KV/card  est. max len
    the old 139264 config                                              2.34 GiB           124 800
    + --language-model-only --skip-mm-profiling --max-num-seqs 1
      --cudagraph-capture-sizes 1 2 4                                  2.52 GiB           134 400
    + --max-num-batched-tokens 1024 --gpu-memory-utilization 0.905     2.67 GiB           142 400
    + --mamba-ssm-cache-dtype bfloat16                          2.67 GiB, need 4.57->4.42  ~158 000 (derived)
  --skip-mm-profiling turned out to be redundant once --language-model-only is passed (same
  2.67 GiB with and without), so the scripts do not carry it. --prefix-cache-retention-interval 0
  is the DEFAULT (config/cache.py:148) - passing it changes nothing. --max-num-batched-tokens 512
  buys only 1 600 tokens over 1024 and halves the prefill chunk again. --max-num-seqs 1 costs
  nothing real: concurrency was already ~1.0x.
TWO TRAPS THAT LOOK LIKE FREE MEMORY AND ARE NOT:
  VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS=0 (the log suggests it) raises the REPORTED available
  KV (3.43 GiB, estimate 190 400) but the pool then does not fit: the allocation of 3.22 GiB dies
  with "CUDA out of memory … 2.35 GiB is free". The accounting is right and the estimate is the
  mirage. PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True adds ~0.14 GiB on paper and breaks
  startup inside WSL with "RuntimeError: CUDA driver error: device not ready" while allocating the
  KV buffer.
The KV-quant route is closed by choice: fp8 is calibrated in this checkpoint (kv_cache_scheme),
  and this build also accepts nvfp4 / nvfp4_4over6 (FlashInfer supports them,
  v1/attention/backends/flashinfer.py:411-422) at ~0.56x the size - enough for 262144 at the old
  fp8 profile - plus fp8_per_token_head, int8/int4_per_token_head and the TurboQuant set on a
  separate Triton backend. NVFP4 KV has no published long-context accuracy data and open bugs on
  exactly this hardware (vLLM #43562: crash on the first request on SM120, workaround fp8; #61225:
  incoherent output on 0.30.0 with the token-major layout; split-KV corruption when a short query
  attends a long cached prefix). Do not switch without a needle-in-a-haystack run. nvfp4 KV on
  SM120 is also closed by a GATE (is_device_capability_family(100), flashinfer.py:496 /
  interface.py:493). On the weight side there is nothing left either: MLP is NVFP4 W4A4,
  attention / linear_attn / lm_head / layers 56-63 MLP are FP8 W8A8, and the only bf16 masses (the
  27-block ViT and the 810 MB MTP head) are in the quantizer's ignore list - the ViT is removed
  instead (--language-model-only).
--mamba-ssm-cache-dtype bfloat16 is the one untaken lever: the GDN state is float32
  (mamba_ssm_dtype in config.json, 48 v-heads x 128 x 128 ~ 3 MiB per layer per sequence) and bf16
  drops the per-request need from 4.57 to 4.42 GiB, worth about +10 000 tokens. Left off until
  someone A/Bs output quality - NVIDIA's Nemotron 3 paper reports accuracy loss from quantizing the
  mamba cache.
Sampling is NOT passed on the command line: the model's generation_config.json already carries the
  card's thinking-mode set (temperature 1.0, top_p 0.95, top_k 20) and vLLM uses it as the server
  default.
--chat-template vllm/chat_template.jinja (the former repo-root template) = the Qwen3.8-27B template copied verbatim out of the
  NVFP4 snapshot (byte-identical, re-checked 2026-10-28), on purpose: unlike cuda13/qwen-general.jinja
  it READS reasoning_effort (default xhigh, high mapped to xhigh) and RAISES on anything else, so a
  client sending max, minimal or none gets a 500. --default-chat-template-kwargs is the lever if a
  fixed effort level is ever wanted (vllm/entrypoints/launchers/cli_args.py:174).
If it fails to start: --gpu-memory-utilization down (0.905 is near the ceiling - 0.95 fails
  immediately with "Free memory on device cuda:0 (14.51/15.9 GiB) … less than desired") ->
  --max-model-len down -> drop the two --speculative-config.* lines -> --enforce-eager last.
  --attention-backend TRITON_ATTN sidesteps the flashinfer JIT entirely if it ever breaks again.
  init engine takes ~145 s cold (44 s of torch.compile) and ~50 s once the compile and flashinfer
  caches are warm - the first start after any change to the launch flags is the slow one.
```

## vllm/unsloth-qwen38-27-nvfp4-vllm-rtx5060.bat

```text
= the long-context script (unsloth-qwen38-27-nvfp4-vllm.bat) + two flags from
  https://github.com/skrodahl/qwen38-27B-dual-rtx5060, and nothing else of that recipe fits.
Added: NCCL_P2P_DISABLE=1 and --disable-custom-all-reduce. In WSL2 the P2P probe fails and custom
  all-reduce is already off (custom_all_reduce.py:252 warns about exactly that), so the flags only
  silence the warning - NOT a speedup. The reference's 3-4k t/s prefill and 78-125 t/s decode
  (greedy, k=4) come from another checkpoint (gittensor-model-hub/Qwen3.8-27B-NVFP4-RTX5090
  @ 0cc2795: 18.8 GB, attention and lm_head in NVFP4 against FP8 here, MTP head only on that pinned
  commit - now served from ../gittensor/), fp8 KV + FlashInfer, -batched-tokens 4096,
  --gpu-memory-utilization 0.95 on headless Linux. On the 21.8 GB unsloth checkpoint fp8 KV tops
  out at ~150k, so 262144 means int4/Triton and the prefill is capped by the backend, not by flags.
Measured 2026-10-21 (cards free, greedy, 600 tokens, 3 runs per prompt; decode t/s, code / prose):
    variant                                  code    prose   notes
    the script before this change            50.8    40.0    pool 304 087 tokens
    + the two flags (in the script)          51.6    40.9    inside noise
    + --no-enable-flashinfer-autotune        50.0    39.6    flag works, nothing to gain
    n=4, capture sizes 1 2 3 4 5             45.2    40.8    pool 290 139; code -11 %,
                                                             4th-position acceptance 5-14 %
A ~75k-token prompt: prefill 810-837 t/s (the 476 t/s quoted for the base script is the 120k
  prompt), decode only 20-24 t/s at that depth. needle 120000 was NOT re-run for this change.
Left out on purpose: cudagraph_mode=PIECEWISE (already FULL_AND_PIECEWISE here, the reference
  measured +2 % steps/s for it - and FULL graphs are known-broken on the gittensor checkpoint, see
  ../gittensor/BAT_NOTES.md), --mamba-*-cache-dtype bfloat16 (capacity, not speed; no quality data
  either), -batched-tokens 4096 (Triton prefill is not chunk-bound), 0.95 (WSL ceiling ~ 0.9125),
  expandable_segments (breaks WSL), preserve_thinking (chat_template.jinja:119 already treats it as
  on). The one move that would close the gap is that checkpoint - it is what ../gittensor/ serves.
Historical: this file was `unsloth-qwen38-27-nvfp4-vllm-fast.bat` (the interactive fp8/139264
  profile, ~1 350 t/s prefill, 2.8x faster than int4/Triton) until commit 993641e turned it into
  the long-context flags; the original is in f920e8f.
```

## vllm/unsloth-qwen38-27-nvfp4-vllm-no-reasoning.bat

```text
= the long-context script with thinking off and the card's non-thinking samplers. It was a byte
  copy of unsloth-qwen38-27-nvfp4-vllm-rtx5060.bat minus NCCL_P2P_DISABLE=1 /
  --disable-custom-all-reduce - i.e. the name promised no reasoning while the config still thought
  at temp 1.0. Fixed 2026-10-28. The KV/backend half is UNCHANGED on purpose (int4_per_token_head +
  TRITON_ATTN, --max-model-len 262144, -batched-tokens 2048, capture sizes 1 2 3 4, 0.905, MTP
  n=3), so every number of the long-context script still applies: pool ~301k tokens, decode
  44-54 t/s, prefill ~476 t/s at 120k. There is a second, FAST-PREFILL no-reasoning config:
  ../gittensor/gittensor-qwen38-27-nvfp4-vllm-rtx5060-mtp-no-reasoning.bat serves the same 262144
  at fp8 + FlashInfer and prefills 3.7x faster - prefer it unless the unsloth checkpoint itself is
  the point. Two lines differ:
--default-chat-template-kwargs "{\"enable_thinking\":false}" is the whole lever, and it has to be
  this flag rather than an edit to the template, because the SAME MERGED DICT FEEDS THE PARSER.
  chat_template.jinja:178-181 emits a closed empty <think>\n\n</think> in the generation prompt, so
  the model never thinks; vllm/parser/qwen3.py:231-233 reads
  chat_template_kwargs["enable_thinking"] and starts the engine in ParserState.CONTENT instead of
  REASONING (and extract_reasoning returns (None, output) outright). Without it the parser would
  still be waiting for a </think> that never comes and the whole answer would land in reasoning
  with an empty content. The CLI default does reach the parser: chat_completion/serving.py:266
  builds _effective_chat_template_kwargs() (renderers/params.py:111-141, merge_kwargs(defaults,
  request)) and passes that same dict as reasoning_parser_kwargs at serving.py:378-380;
  AnthropicServingMessages (entrypoints/anthropic/serving.py:98-133) subclasses OpenAIServingChat,
  so /v1/messages behaves identically. The request wins the merge, so a client sending
  chat_template_kwargs: {"enable_thinking": true} gets thinking back - which is why
  --reasoning-parser qwen3 stays. Side effect: with the block at chat_template.jinja:58-70 skipped,
  the xhigh preamble is not injected AND the "Unexpected reasoning effort" raise cannot fire, so
  the 500 on max/minimal documented above is not reachable on this script.
--override-generation-config carries the card's non-thinking set - temperature 0.7, top_p 0.80,
  top_k 20, min_p 0.0, repetition_penalty 1.0 - with presence_penalty 0.0, NOT the card's 1.5: in
  code the repeated tokens the penalty attacks (indentation, identifiers, boilerplate) are normal,
  and 0.7/0.80 already suppress looping. Do not "restore" 1.5 as documentation. This is only a
  default: /v1/messages does forward a client's temperature / top_p / top_k
  (entrypoints/anthropic/serving.py:477-491), but Claude Code sends none of them, so this set is
  what the model actually runs on (a session transcript shows params carrying only model, betas,
  max_tokens, thinking, context_management and output_config - Claude Code 2.1.312). NOT MEASURED
  beyond the inherited figures.

```

## vllm/ukisai-swift15-qwen38-27-nvfp4-vllm.bat

```text
= the long-context unsloth script on the Swift 1.5 checkpoint. Serves
  ukisai/Swift-1.5-Qwen3.8-27b-NVFP4 pinned to --revision 25482027debd5485e8108897ba9fed8d3ba16595
  (5 shards, 21.9 GB - the same weight mass as the unsloth checkpoint; the snapshot was copied from
  the Windows HF cache into the distro's HF cache at /opt/vllm/hf/hub, the script runs with
  HF_HUB_OFFLINE=1). Same geometry as Qwen3.8-27B and an MTP head in the index (15 mtp.* keys), so
  the flags are the long-context script's, with --dtype bfloat16 from the model card added.
Differences from the unsloth checkpoint that matter: the quant is ModelOpt MIXED_PRECISION
  (NVFP4 + FP8), not compressed-tensors, and it declares NO KV-cache scheme and no KV scales
  (kv_cache_quant_algo: null) - the card warns that fp8/nvfp4 KV without calibrated scales runs on
  unit scales, so int4 per-token-head (dynamic scales) + TRITON_ATTN stays and fp8 is not an option.
The template is vllm/chat_template.jinja (maps high -> xhigh); the model's own template is the stock
  one that raises on high. The card itself says full NVFP4 generation from this export was not
  independently tested.
FIRST START DIED in profile_run with "Engine core initialization failed … Failed core proc(s): {}"
  (the real error is ~700 lines above that): for ModelOpt FP8 layers vLLM selects
  FlashInferFP8ScaledMMLinearKernel (the unsloth compressed-tensors checkpoint gets
  CutlassFP8ScaledMMLinearKernel), whose flashinfer JIT gemm module links -lcublas -lcublasLt, and
  the venv has only nvidia/cu13/lib/libcublas.so.13 with no unversioned .so -> "/usr/bin/ld: cannot
  find -lcublas". The script therefore sets VLLM_DISABLED_KERNELS=FlashInferFP8ScaledMMLinearKernel
  (comma-separated class names, read in kernels/linear/__init__.py), which falls back to Cutlass.
  The alternative - symlinking libcublas.so/libcublasLt.so into the venv's cuda/lib64 - edits the
  environment by hand and was not taken.
KV stays int4_per_token_head + TRITON_ATTN: the checkpoint has no kv_cache_scheme and no KV scales,
  and the model card forbids fp8/nvfp4 KV without them. int4 here uses dynamic per-token-head scales.
--dtype bfloat16 is from the model card. mamba SSM state stays at the checkpoint's float32 (the default).
The model card says full NVFP4 generation was not tested by the authors: not measured on this bench.
Measured 2026-10-21, cards free, once: "Available KV cache memory 3.66 GiB", "GPU KV cache size:
  369,623 tokens, Maximum concurrency for 262,144 tokens per request: 1.41x" (vs ~301k on the
  unsloth checkpoint - lm_head here is NVFP4, not FP8), nvidia-smi 14 849 / 14 830 MiB, one short
  code prompt: 265 tokens (200 reasoning) in ~5 s wall, MTP mean acceptance length 2.90, valid code
  in content. One sample; prefill and long-context (needle) not measured.
```
