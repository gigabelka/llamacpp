# Basalt — notes on the scripts

Basalt is its own local inference engine (a Strata fork, basalt.jgulfo.com), not llama.cpp,
vLLM or Strata. It is unpacked **outside this repo** at `C:\basalt-v0.6.0-windows-x64\`
(engine in `bin\`, Python frontend in `serve\`, docs in `docs\`, `.venv` at the archive top,
CUDA 13 runtime DLLs beside the exe). Two model packs are fully downloaded under
`models\`: `Qwen3.8-FN-UD-IQ3_XXS.basalt` (81.59 GB) and `Qwen3.8-FN-UD-IQ4_XS.basalt`
(97,645,345,884 bytes, 90.94 GiB, SHA-256 verified). The launchers, server configurations
and notes live in this `basalt/` folder.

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

## basalt/start-basalt-iq4xs-200k-noreason.bat

Starts the Qwen3.8-Flash-Next UD-IQ4_XS pack with
`qwen38-flash-next-iq4xs-200k-noreason.json`. It is the IQ3_XXS launcher's
configuration with only the pack changed: the same 204800-token context, int8 KV,
GPU 1 as main with GPU 0 as peer, `vram-reserve-mib 1024`,
`resident-budget-gib 31`, `spec 6`, `route-tail-skip 9`, sampling defaults and
thinking forced off by `serve_noreason.py`. Token totals go to their own file,
`logs/basalt/coding-noreason-iq4xs.totals.json`. The engine log is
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
