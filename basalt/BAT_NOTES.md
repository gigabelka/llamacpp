# Basalt — notes on the scripts

Basalt is its own local inference engine (a Strata fork, basalt.jgulfo.com), not llama.cpp,
vLLM or Strata. It is unpacked **outside this repo** at `C:\basalt-v0.6.0-windows-x64\`
(engine in `bin\`, Python frontend in `serve\`, docs in `docs\`, `.venv` at the archive top,
CUDA 13 runtime DLLs beside the exe). The model pack `models\Qwen3.8-FN-UD-IQ3_XXS.basalt`
(81.59 GB) is fully downloaded. The launcher, server configuration and notes live in
this `basalt/` folder.

## basalt/start-basalt-200k-noreason.bat

Starts the installed Qwen3.8-Flash-Next UD-IQ3_XXS pack with
`qwen38-flash-next-200k-noreason.json`.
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

`serve_noreason.py` runs the Basalt 0.6.0 Python server from its installation directory
using the bundled venv. It forces `enable_thinking=False` at prompt preparation even
when a client asks for thinking. The JSON's `reasoning-effort` sets the server default.

The web UI and OpenAI/Anthropic APIs are on http://127.0.0.1:8080. Pass `--open` to
open the UI on launch. Stop with Ctrl+C in the launch console. The engine log is
`logs/basalt/<model-id>/engine.log` under the repository root. Basalt and Strata share
port 8080 and both GPUs. Token totals are stored in
`logs/basalt/coding-noreason.totals.json`.
