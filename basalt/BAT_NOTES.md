# Basalt — notes on the scripts

Basalt is its own local inference engine (a Strata fork, basalt.jgulfo.com), not llama.cpp,
vLLM or Strata. It is unpacked **outside this repo** at `C:\basalt-v0.6.0-windows-x64\`
(engine in `bin\`, Python frontend in `serve\`, docs in `docs\`, `.venv` at the archive top,
CUDA 13 runtime DLLs beside the exe). The model pack `models\Qwen3.8-FN-UD-IQ3_XXS.basalt`
(81.59 GB) is fully downloaded. Only the launch scripts and these notes live in the repo,
in this `basalt/` folder.

## basalt/start-basalt.bat

Qwen3.8-Flash-Next UD-IQ3_XXS on both RTX 5060 Ti in `peer` mode, `--kv int8`, web UI +
OpenAI/Anthropic API at http://127.0.0.1:8080 (opened automatically via `--open`). Stop by
closing the window or Ctrl+C.

The `cd /d` is an absolute path to the Basalt tree, not the repo-root `%~dp0..` the other
scripts in this repo use: the bat lives here but everything it runs lives at
`C:\basalt-v0.6.0-windows-x64\`, and a relative `cd ..` resolves to the repo root where
`bin\basalt.exe` does not exist. That was the original failure (error 9009, "not recognized
as an internal or external command"). `--python .venv\Scripts\python.exe` points the server
at the archive's own venv, which `bin/basalt serve` expects at the archive top directory
(`docs/platforms.md`).

Port 8080 collides with the Strata scripts, and both cards must be free — only one server
at a time, as everywhere in this repo. Engine log on failure: `~/.cache/basalt/<id>/engine.log`,
the path is printed at start as `[server] engine log: PATH`.
