# Gittensor — комментарии к .bat-скриптам

Комментарии из `.bat` вынесены сюда: в самих скриптах `REM` / `::` не пишем (см. «Editing conventions» в `../CLAUDE.md`).
Один раздел на скрипт, заголовок — `## <путь к файлу>`; новый скрипт — новый раздел;
переименовали или удалили скрипт — переименуйте или удалите раздел.
Провайдеры harness — `CC-Switch.md` этой папки.

Историческая справка: этот набор скриптов вырос из более широкой линейки
`gittensor-…-rtx5060…` — с no-reasoning, тестовыми и DSpark-редакциями; все они полностью
удалены из дерева. Их измерения не потеряны: всё, что относится к живой конфигурации, слито
в первую секцию ниже; сами файлы и старые редакции заметок — в истории git.

## gittensor/gittensor-qwen38-27-nvfp4-vllm-rtx5060-mtp-no-reasoning.bat

```text
The base no-reasoning coding config: vLLM 0.30 in WSL2 (distro `vllm`), local checkpoint
  /mnt/c/Qwen3.8-27B-NVFP4-RTX5090 (Windows c:\Qwen3.8-27B-NVFP4-RTX5090\) with the MTP head grafted
  back, fp8 KV + FlashInfer, --max-model-len 262144, MTP k=4, thinking off.
Recipe reference: https://github.com/skrodahl/qwen38-27B-dual-rtx5060 (fp8 KV + FlashInfer + MTP k=4).
Differences from the recipe, on purpose:
  --gpu-memory-utilization 0.905, not 0.94: under WSL GPU-PV and the desktop take ~1.4 GiB
    before vLLM starts, 0.95 fails immediately.
  --kv-cache-dtype fp8, not nvfp4: the recipe's nvfp4 numbers come from vLLM 0.32.0rc1.dev100,
    this distro has 0.30.0 where nvfp4 KV is closed on SM120.
  no PYTORCH_CUDA_ALLOC_CONF=expandable_segments (breaks startup inside WSL), no --load-format
    ipc_cache / --api-key (Docker).
--chat-template gittensor/chat_template-gittensor.jinja = the revision's own template with the reasoning-effort
  check patched: the stock one raises on "high"/"max" and Claude Code (high) got HTTP 400.
Model path /mnt/c/Qwen3.8-27B-NVFP4-RTX5090, not the HF id, so no --revision. That folder holds a LATER
  build of the repo (2 shards, 17.9 GB) whose MTP head was removed upstream; the head was grafted back
  on 2026-11-08 from revision 0cc2795:
  - model-mtp.safetensors = the 15 mtp.* tensors (bf16, 849,398,784 B of data) cut by HTTP Range out of
    0cc2795's model-00002/00003-of-00003.safetensors; byte spot-checks against HF matched;
  - config.json and hf_quant_config.json replaced by 0cc2795's own files - against the folder's
    originals they differ ONLY in mtp_num_hidden_layers 1, mtp_use_dedicated_embeddings false and the
    "mtp*" / "mtp.layers.0*" quantization excludes;
  - model.safetensors.index.json: 15 mtp.* -> model-mtp.safetensors entries, total_size and
    total_parameters raised accordingly. The untouched originals sit next to them as *.orig.
  Without the head --speculative-config.method mtp cannot start and decode falls to ~42 t/s.
  Measured once, 2026-11-08, on the rebuilt `vllm` distro, cards free: weights 40.8 s + MTP head
  10.3 s from /mnt/c, init engine 380 s cold (40.6 s compile; first flashinfer JIT), KV 4.88 GiB/card,
  pool 269,385 tokens (1.03x of 262144). One ~605-token code reply: 70 t/s wall, MTP mean acceptance
  length 4.16, draft acceptance 79.1 %, per-position 0.943 / 0.830 / 0.730 / 0.660 - the grafted head
  fits the later body. One sample, not an A/B. If acceptance ever drops to ~0 %, restore the *.orig
  files and drop the two --speculative-config lines.
NO --mamba-cache-dtype / --mamba-ssm-cache-dtype bfloat16 -> the checkpoint's own mamba_ssm_dtype
  float32. This is the one accuracy lever that costs no context: nothing here or in the reference has
  quality data for bf16, and NVIDIA report accuracy loss from quantising the mamba cache.
  Pool 283,722 (bf16) -> 269,385 tokens (fp32), so a full 262144-token request still fits.
  A/B 2026-11-08 (below) shows fp32 costs no speed.
NO VLLM_ALLOW_LONG_MAX_MODEL_LEN: max_position_embeddings is 262144, so it allows nothing and
  only silences a real check.
--compilation-config cudagraph_mode=PIECEWISE STAYS, and this is the main finding. A deleted variant
  (-fast) dropped it for FULL_AND_PIECEWISE (+10 % decode, ~84 vs ~75 t/s). Re-measured, FULL graphs
  CORRUPT THE ENGINE:
    - "CUDA error: unspecified launch failure" on Worker_TP1 (surfacing in
      sampler.apply_staged_writes -> temperature.copy_to_uva, i.e. reported asynchronously), on
      the 1st request of one start and the ~20th of another;
    - a hung worker mid-decode at 187k context ("No available shared memory broadcast block" x4,
      then "RPC call to sample_tokens timed out", EngineDeadError);
    - a degenerate reply on the 187k stress prompt: 8192 tokens of "ductductduct...",
      finish_reason length, zlib ratio 0.002, at the base sampler.
  The same prompts on PIECEWISE builds (with bf16 AND with fp32 mamba) gave 0 faults, and the 187k
  stress prompt answered normally (finish stop, 541-989 tokens, code present) in 12 of 12 runs. So
  FULL graphs are the cause, not mamba fp32, not the sampler and not the request's seed. This very
  likely also explains the 2026-10-28 la2 collapse on -fast (endless "00000000", max_tokens replies,
  no tool calls), which was blamed on temperature 0.3: -fast ran FULL_AND_PIECEWISE too.
  Do NOT drop PIECEWISE again.
--default-chat-template-kwargs {"enable_thinking":false} is the lever, not an edit to the template:
  the same merged dict also feeds the reasoning parser, so with enable_thinking=false the template
  emits a closed empty <think><|fim_suffix|> (gittensor/chat_template-gittensor.jinja:300) AND the parser
  starts in CONTENT state. Without it the whole answer would land in "reasoning" with an empty
  "content". The request wins the merge, so a client sending chat_template_kwargs
  {"enable_thinking": true} gets thinking back - which is why --reasoning-parser qwen3 stays.
  Side effect: the reasoning-effort block is skipped entirely, so neither the xhigh preamble nor
  an HTTP 400 on "high"/"max" is reachable here.
--override-generation-config: temperature 0.7 / top_p 0.80 / top_k 20 / min_p 0.0 /
  presence_penalty 0.0 / repetition_penalty 1.0 - the card's non-thinking set minus its
  presence_penalty 1.5: in code the repeated tokens that penalty attacks (indentation,
  identifiers, boilerplate) are normal. Chosen by measurement, 2026-11-07, on the deleted -test
  variant (same engine flags: PIECEWISE, fp32 mamba). Code suite: 12 Python tasks with unit tests
  (expression evaluator, LRU, topo sort, min window, wildcard, roman, duration parser, RLE with
  escapes, spiral, k-th largest, binary search ...), 3 seeds each, system prompt "reply with one
  python block". Stress: one 187,012-token prompt (48 KB hexdump, 55 % zero rows, the la2 failure
  shape) asking for a TypeScript packet splitter, max_tokens 8192, 2 runs. Samplers were passed
  per request, so all rows share one engine start.
    config (only penalties vary)  pass   decode t/s  MTP accept  stress (2 runs)
    presence 0.0 / rep 1.00       28/36    75.7        0.820      2x stop, code ok   <- script
    rep 1.05 (Qwen3-Coder card)   29/36    74.5        0.794      2x stop, code ok
    rep 1.10 (r/LocalLLaMA tip)   30/36    72.5        0.777      2x stop, code ok
    presence 0.5                  29/36    75.4        0.815      2x stop, code ok
    presence 1.5 (Qwen3.8 card)   26/36    75.1        0.793      2x stop, code ok
  Pass rates 26-30/36 are inside noise (sd ~2.4 at n=36); no penalty prevents a loop, because on
  a healthy engine none happened. What penalties do measurably is cost MTP acceptance (rep 1.10:
  -4.3 pp, -4 % decode). presence 1.5 was the worst on correctness (eval_expr 0/3, roman 1/3),
  matching the card's own warning about it. Hence the base set; rep 1.05 / 1.10 and presence
  0.5 / 1.5 are measured and REJECTED - do not re-add without a longer agentic run that shows a
  loop on this (PIECEWISE) engine. Claude Code sends no samplers, so this set is what the model
  actually runs on. (presence_penalty in --override-generation-config is silently dropped by vLLM
  anyway - only repetition_penalty/temperature/top_k/top_p/min_p/max_new_tokens are kept,
  vllm/config/model.py:1750; see the repro section.)
Measured and REJECTED earlier on the deleted -fast variant (still valid, do not re-add):
  --max-num-seqs 1 (decode 66.9-69.4 vs 78.7-83.9 t/s), --max-num-batched-tokens 8192 (engine
  refuses: "estimated maximum model length is 256096"), MTP k=3 (slower), flashinfer autotune on
  (no gain, +80 s startup).
Closed by the build / the checkpoint: fp8 KV runs on unit scales (no k_scale/v_scale in the
  checkpoint, no --calculate-kv-scales in 0.30.0; fp8_per_token_head exists only on TRITON_ATTN,
  3.7x slower prefill; bf16 KV halves the pool and breaks 262144). Weight precision is not a flag
  either: attention and lm_head are FP8, MLP is NVFP4 in this checkpoint.
min_p is CLOSED by vLLM 0.30, not by measurement: any request with min_p != 0 is rejected with
  HTTP 400 "The min_p and logit_bias sampling parameters are not yet supported with speculative
  decoding". Putting min_p > 0 into --override-generation-config would break every request.
  Keep it 0.0 while MTP is on. top_k 0 (disabled) is accepted.
Temperature/tail sweep (a deleted variant of this config, measured 2026-11-07 on free cards, one engine
  start, samplers passed per request, seeds fixed per request - outputs are reproducible: the base
  config re-run gave byte-identical answers). Code: 25 Python tasks with unit tests (the 12 above
  + CSV line parser, Dijkstra with path, LIS O(n log n), LCS, signed bigint add, add_months with
  clamping, Trie with delete/count, bracket balance with string literals, in-place rotate,
  tokenizer, meeting rooms, dict flatten, text justification), 5 seeds. Tool: 10 agentic
  tool-call cases x 5 seeds (right tool, valid JSON args, a multi-turn fix after a tool result,
  a no-tool question, shell quoting, two calls). Long: 120-row checkable table, 300+ line Python
  module, 1500-word prose, max_tokens 8192.
  Stage A, temperature (top_p 0.8, top_k 20), seeds 1000-1004:
    temp   code pass  d vs 0.7 [95% CI]  decode t/s  MTP accept code/long  tool   loops/cuts
    0.20   102/125    +2 [-2,+7]          75.4        0.836 / 0.791        50/50  module 8192 cut once (996 lines, not a loop)
    0.40   101/125    +1 [-6,+7]          75.9        0.829 / 0.790        50/50  0
    0.55   100/125    +0 [-5,+5]          75.9        0.828 / 0.780        50/50  0
    0.70   100/125    base                75.1 (*)    0.812 / 0.782        50/50  0
    0.85   100/125    +0 [-5,+6]          75.2        0.820 / 0.765        50/50  flatten ran away to 4096 tokens
    (*) 73.1 on its first pass (warm-up); 75.1 is the stage-B re-run.
  Stage B, tail cut at temperature 0.7:
    top_p 0.95 / top_k 20   100/125   accept long 0.756   flatten runaway (4096 tokens)
    top_p 0.90 / top_k 20    99/125   accept long 0.775   flatten runaway
    top_p 0.95 / top_k 0     99/125   accept long 0.755   flatten runaway
    top_p 0.80 / top_k 40   100/125   byte-identical to top_k 20 (top_p 0.8 already cuts deeper)
    -> widening the tail buys nothing, costs MTP acceptance and is the only thing besides
       temp 0.85 that produced a runaway reply. top_k is not a lever at top_p 0.8.
  Stage C, new seeds 2000-2004, pooled with stage A (n=250):
    0.70   198/250   accept 0.818   74.3 t/s
    0.40   202/250   accept 0.829   76.0 t/s   +4 [-9,+17]
    0.20   201/250   accept 0.831   75.9 t/s   +3 [-7,+12]
  Stress, the 187,012-token hexdump prompt (DUMP_BYTES 48000), 3 runs each at 0.2, 0.4 and 0.7:
    9/9 finish stop, 447-777 tokens, splitPackets present, no zero runs, 0 engine errors.
    Low temperature did not loop on this (PIECEWISE) engine.
  Verdict: nothing is significantly better than 0.7; 0.4 leans better on pass, MTP acceptance and
    decode (none significantly), with no loop or cut anywhere. 0.2 is as good on code but cut a
    long module at 8192 once. This script keeps 0.7; the repro variant runs 0.6, measured in its
    own section below.
  Not covered: a long multi-turn Claude Code session. The harness is single-turn plus one tool
    round; the sweep shows no regression there, not proof for hour-long agent loops.
A/B fp32-vs-bf16 mamba state, 2026-11-08, cards free, one start each, same prompts and seeds,
  server-default samplers, wall clock via streaming (TTFT = prefill, rest = decode). The bf16 side
  was the deleted -no-reasoning.bat on the pinned HF revision; the fp32 side is this config on the
  local /mnt/c checkpoint:
                                         bf16 mamba (deleted)  fp32 mamba (this script)
    GPU KV cache size / concurrency      283,722 / 1.08x       269,385 / 1.03x
    Available KV, init engine            4.89 GiB, 16.6 s      4.89 GiB, 15.6 s
    code 12x3, 1 stream: per-req decode  78.9 t/s              78.7 t/s
                         MTP accept      0.800                 0.799
                         pass            28/36                 27/36
    code 12x3, 2 streams: aggregate      138.1 t/s             143.7 t/s
                          per-req decode 76.8 t/s              78.1 t/s
                          MTP accept     0.824                 0.839
    prefill 33k (2 runs)                 3044 / 3036 t/s       3029 / 2996 t/s
    prefill 111k (2 runs)                1760 / 1757 t/s       1764 / 1762 t/s
    decode at 99k depth, 512 tok         48.2 / 49.7 t/s       48.8 / 48.9 t/s
    2 x 120k at once: wall               148.7 s               148.2 s
    2 x 138k at once: wall               189.8 s               191.2 s
    preemptions, errors in server log    0, 0                  0, 0
  Conclusion: fp32 mamba state costs nothing measurable in speed; every row is inside run-to-run
  noise. The only real difference is the 14,337-token smaller pool.
  Concurrency is bounded by the scheduler, not by the pool. Two long prompts are not prefilled in
  parallel: at 2 x 120k the second prefill runs after the first, and the first request decodes at
  ~3.4 t/s while it does (prefill chunks starve the other stream's decode). At 2 x 138k
  (276k > fp32 pool, < bf16 pool) the second request waits for the first to finish entirely on
  BOTH configs, so the larger pool did not buy concurrency there either. On short code requests
  2 streams give ~1.9x aggregate throughput at almost no per-stream cost.
For maximum accuracy use the thinking script instead:
  gittensor-qwen38-27-nvfp4-vllm-rtx5060-mtp-reasoning.bat (next section).
Historical, DSpark: a deleted variant replaced the grafted MTP head with the DSpark v2 drafter
  (gittensor-model-hub/Qwen3.8-27B-DSpark-NVFP4 @ eba1ac5, block_size 7, num_speculative_tokens 7).
  It was not kept: the drafter's own weights + 5-layer KV cut the available pool to 4.07 GiB/card,
  so 262144 no longer fit (vLLM estimated 140080 max) and the window had to drop to 139264, while
  decode was never measured faster than MTP k=4 here. The drafter itself still sits in
  /opt/vllm/models/Qwen3.8-27B-DSpark-NVFP4 (its config patched for the modelopt ignore-list bug);
  details are in git history.
```

## gittensor/gittensor-qwen38-27-nvfp4-vllm-rtx5060-mtp-reasoning.bat

```text
Copy of gittensor-qwen38-27-nvfp4-vllm-rtx5060-mtp-no-reasoning.bat with thinking ON (local
  /mnt/c/Qwen3.8-27B-NVFP4-RTX5090 with the grafted MTP head, fp8 KV, FlashInfer, PIECEWISE, fp32 mamba,
  MTP k=4, 262144). Its CC Switch provider config is in gittensor/CC-Switch.md (reasoning true,
  reasoningEfforts ["low","medium","high"]). Three lines differ: the title and the two below.
--default-chat-template-kwargs {"enable_thinking":true,"preserve_thinking":true}. Both are the
  template's own defaults (gittensor/chat_template-gittensor.jinja:16-17); spelled out so the intent is
  visible. The model card's kwargs table calls preserve_thinking=false "prefix-cache safe"; this repo
  keeps true (old turns keep <think>, the rendered prefix is not rewritten). Not verified either way.
  The level is the request's reasoning_effort, normalised by gittensor/chat_template-gittensor.jinja:103-120:
    xhigh (also high, max, unknown, absent)  -> "think carefully ... prioritize correctness" preamble
    medium                                   -> no instruction (the model's native thinking)
    low (also minimal)                       -> "keep your thinking brief" preamble
  "none" does NOT turn thinking off - it becomes xhigh. The only off switch is chat_template_kwargs
  {"enable_thinking": false} in the request (the request wins the merge; the parser follows the same dict).
--override-generation-config temperature 1.0 / top_p 0.95 / top_k 20 = the model's own generation_config.json
  (the card gives no separate sampler recommendation; its thinking-on smoke test ran at temperature 1.0).
  NOT the no-reasoning 0.7 / 0.8: that set was chosen with thinking off, and lowering the temperature in
  thinking mode is what sends the model into loops inside <think>. min_p 0.0 is mandatory (vLLM 0.30
  rejects min_p != 0 with MTP on); presence_penalty 0.0 / repetition_penalty 1.0 are neutral (penalties
  cost MTP acceptance, see the sweeps in the -mtp-no-reasoning section).
Not measured. MTP k=4 acceptance at temp 1.0 was ~49 % on the old pinned-revision script; expect decode
  well below the ~70-75 t/s of the no-reasoning configs.
```

## gittensor/gittensor-qwen38-27-nvfp4-vllm-rtx5060-mtp-no-reasoning-repro.bat

```text
Copy of gittensor-qwen38-27-nvfp4-vllm-rtx5060-mtp-no-reasoning.bat for byte-identical replies to an
  identical request. Three lines differ: the title, --max-num-seqs 1 (was 2) and temperature 0.6
  (was 0.7, see the 0.7->0.6 measurement at the end of this section; the wider temperature sweep is in
  the -mtp-no-reasoning section). KV, backend, MTP k=4, 262144 are unchanged.
Repeatability needs BOTH halves:
  - the client sends "seed" in every request. The server cannot set it: --override-generation-config
    keeps only repetition_penalty/temperature/top_k/top_p/min_p/max_new_tokens (vllm/config/model.py:1750),
    and the global --seed does not make separate requests repeat. Claude Code sends no seed (and its
    prompt changes every turn), so through Claude Code replies are never repeatable on any config;
  - --max-num-seqs 1, so a second request never shares a batch. On the base script a seeded request
    run alongside another request gave a different reply (stable only because the overlap was).
    Cost: a second request (Claude Code's background calls) waits in the queue.
VLLM_BATCH_INVARIANT=1 (vLLM's "deterministic under any batch" mode) is NOT an option on this model:
  vllm/v1/attention/selector.py:235 raises for a mamba backend without batch-invariance support, and
  GDNAttentionBackend (v1/attention/backends/gdn_attn.py) does not declare it - 48 of 64 layers are GDN.
  It would also cost speed: it disables FlashInfer (Triton attention only, 3.7x slower prefill here),
  forces NCCL to one channel and swaps GEMMs for persistent kernels.
Measured 2026-11-08, cards free, PCIe replays 0, short code prompt, max_tokens 600:
  base script, no seed            5 runs -> 5 different replies
  base script, seed 1234          5 runs -> 1 reply (also at temperature 0)
  base script, seed + concurrent  5 runs -> 1 reply, but different from the solo one
  this script, seed 1234          11 runs (5 solo, 3 with a request queued before, 3 after) -> 1 reply
  A reply repeats only within one config: this script's seeded reply differs from the base script's.
  Decode, 1000 tokens, ignore_eos, 3 runs: 20.1-20.3 s here vs 20.4-20.6 s on the base (~49 t/s both).
  Pool 270 833 tokens (base 269 385). (These rows were taken at temperature 0.7.)
temperature 0.7 -> 0.6, measured 2026-11-08 on this script, cards free, PCIe replays 0 throughout.
  Samplers came from --override-generation-config (requests carried no sampler fields), harness =
  bench3 of the temperature/tail sweep (25 code tasks x 5 seeds (1000-1004), 10 tool cases x 5,
  long x 2; full tables in the -mtp-no-reasoning section).
    temp  code pass  d vs 0.7 [95% CI]  code t/s  MTP accept code/tool/long  tool   cuts / runaways
    0.70   97/125    base                77.0      0.828 / 0.960 / 0.849      50/50  module 8192 once
    0.60  102/125    +5 [-3,+14]         74.1      0.821 / 0.968 / 0.850      50/50  module 8192 once,
                                                                                     flatten ran to 4096 once
  Repeatability at 0.6: no seed 5/5 different; seed 1234 11/11 identical (5 solo, 3+3 with a concurrent
  request), and that reply differs from the 0.7 one - the seeded reply is a function of the samplers.
  Decode, 1000 tokens ignore_eos: 20.9-21.7 s (0.7: 20.1-20.3 s).
  Verdict: no significant difference in either direction. Pass leans to 0.6, speed leans to 0.7
  (-4 % code t/s, acceptance inside noise), and 0.6 produced the only runaway code reply. 0.6 is kept
  as asked; 0.7 is the one-line way back.
presence_penalty in --override-generation-config is a NO-OP: vLLM keeps only repetition_penalty /
  temperature / top_k / top_p / min_p / max_new_tokens (vllm/config/model.py:1750). The startup line
  "Default vLLM sampling parameters have been overridden ... {'repetition_penalty': 1.0, 'temperature':
  0.6, 'top_k': 20, 'top_p': 0.8, 'min_p': 0.0}" shows it missing. 0.0 is vLLM's default anyway, so
  nothing changes here; a non-zero value would have to be sent per request.
```
