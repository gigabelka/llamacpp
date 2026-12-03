# Strata — комментарии к .bat-скриптам

Комментарии из `.bat` вынесены сюда: в самих скриптах `REM` / `::` не пишем (см. «Editing conventions» в `../CLAUDE.md`).
Один раздел на скрипт, заголовок — `## <путь к файлу>`; новый скрипт — новый раздел;
переименовали или удалили скрипт — переименуйте или удалите раздел.
Общий отчёт по Strata — `README.md` этой папки; провайдер harness — `CC-Switch.md` этой папки.

## strata/run-iq3_s-coding-reason-no.bat

Starts Strata through its own launcher, `terminal\current\bin\strata.cmd launch --preset "IQ3_S 200K"`:
the preset starts the model and opens the terminal monitor (Overview, Serving, Requests, Engine,
Hardware, Logs, Connect) that `strata launch` shows. Qwen3.8-Flash-Next IQ3_S on both RTX 5060 Ti,
context 204800, kv int8, DFlash2 alone (--draft-conf 0.35, draft_vocab_en.bin), no reasoning,
sampling 0.6 / 0.8 / 20 / min_p 0 / penalties 0 / seed 1 (strata/README.md sections 3-5).

The parameters come from the installed run config `%LOCALAPPDATA%\Strata\install\strata-iq3_s.json`,
which every `strata launch` uses as its base; `strata/apply_final_config.py` keeps it in sync with
`strata/qwen3.8-flash-next-iq3_s.coding-reason-no.json`. That repository copy is documentation for this
launch file (it no longer reads the file itself).

Both paths in the script are absolute on purpose, as in the installer's run-iq3_s.bat. A launcher that
pipes the .bat into cmd.exe (some IDE "run" buttons) never expands `%~dp0`: it reaches the line as the
literal text `%~dp0`, and the call fails before Strata is reached. Moving the repository means editing
the `cd /d` path.

The server is an instance of `strata launch` / `strata runtime`: stop it from the monitor's `q`
("keep serving or stop") or with `strata launch --stop --preset "IQ3_S 200K"`; the second leaves the
monitor window open, close it by hand. Logs:
`...\Local\Strata\launch\iq3_s-200k.engine.log` and `...\Local\Strata\runtime\launch-iq3_s-200k.server.log`.

If the same choices already serve, `strata launch` prints the address and does not open the monitor:
use `strata monitor --url http://127.0.0.1:8080`. If other choices serve, it asks once; without a
screen (a piped launcher) that start refuses, and `--restart` stops the running session first.

No-reasoning needs `strata/patches/apply-no-reasoning.ps1` applied to the installed serve\ files
(strata/README.md section 4). Without the patch, `reasoning_effort: none` only covers requests that
do not ask for thinking; a client that sends `thinking` gets its own level back. Since the patch
became a gate on `STRATA_ALLOW_THINKING` (the reasoning .bat is the only thing that sets it), this
launch keeps the hard off: the variable is unset here. `strata update` does
not touch this .bat, the preset or the installed config, but it does replace serve\: re-run the patch
after an update.

Not benchmarked separately: the `final` run in strata/README.md section 5 is this exact configuration.

## strata/run-iq3_s-coding-reason.bat

The reasoning twin of the reason-no .bat: the same model, engine, context (204800), `kv int8`,
DFlash2 alone (`--draft-conf 0.35`, `draft_vocab_en.bin`), both cards, sampling defaults, but
thinking ON at the template's `xhigh` level and the model-card sampler set
`temperature 1.0 / top_p 0.95 / top_k 20 / min_p 0 / penalties 0 / repetition 1.0 / seed 1`
(strata/README.md section 9).

It does **not** use `strata launch --preset`. The preset (and `strata launch` itself) rebuilds the
engine config from the single installed model config `%LOCALAPPDATA%\Strata\install\strata-iq3_s.json`,
which holds `reasoning_effort: none` and the 0.6/0.8 samplers, so two presets on one model cannot
differ in thinking. Instead the script runs its own run config as a managed background instance and
shows the dashboard in the one console it opens — the same shape `strata launch` has for the preset:

- the saved profile `iq3_s-coding-reason` (`%APPDATA%\Strata\profiles\iq3_s-coding-reason.json`)
  only points at the repository config (`source_config`,
  `strata\qwen3.8-flash-next-iq3_s.coding-reason.json`); the bytes are not copied, so an edit to
  the config is used by the next start. The script creates the profile on the first run
  (`if not exist … profile create …`; `profile create` refuses an existing name, hence the guard).
  When the repository moves, repoint it with
  `strata profile use-config iq3_s-coding-reason --from-config <new path>`;
- `strata runtime start --profile iq3_s-coding-reason --wait 900` starts the owner host without a
  window (`CREATE_NO_WINDOW`) and the server under it; the host inherits the script's environment,
  so `STRATA_ALLOW_THINKING=1` reaches the server process, which is what the patch gate reads
  (strata_control/runtime.py:715-719, 1064). The script prints one "Starting the model..." line,
  then the command waits for the model to load and prints
  `<profile>: ready  instance …  http://127.0.0.1:8080`, or fails with exit 6 (`server_exited` —
  port 8080 taken, a broken engine — or `this profile already has a live managed runtime`) or exit
  8 (the 900 s wait expired, the load goes on; the start itself continues) plus the engine-log
  tail; a bad or missing config/profile is refused earlier as `strata: …` with exit 2 or 5; on any
  failure the script prints the path of the server log and pauses instead of opening a dashboard
  nobody serves. The precise reason for a failed start (for a taken port, `port 8080 is already in
  use - is Strata (or another server) already running?`) is written to that server log, not echoed
  — the console line is `…: failed  server_exited`, followed by the engine-log tail (stale when the
  engine never started, as for a taken port). `--wait` accepts 0..1800 (strata_control/runtime.py MAX_START_WAIT).
  A live instance keeps the environment it was started with, and the script attaches to it rather
  than restarting it (see below), so one started by hand without `STRATA_ALLOW_THINKING` keeps
  serving without thinking until it is stopped. Ctrl+C during the wait only abandons the wait: the
  owner host is detached and finishes starting the model in the background (a later run just opens
  the dashboard against it);
- `strata monitor --url http://127.0.0.1:8080` runs in the script's own console: the same seven
  screens `strata launch` opens (Overview / Serving / Requests / Engine / Hardware / Logs /
  Connect). `--url` is required — the monitor's default address is `http://127.0.0.1:8095`
  (strata_cli/connections.py) and `strata monitor` only discovers `strata launch` sessions.
  Telemetry needs no key here: a local bind is open when the config sets neither `api_key` nor a
  telemetry key (serve/server.py:7458-7466). The start command has already waited for readiness,
  so the monitor connects at once. `q` only detaches — the monitor did not start the server, so
  there is no "keep serving or stop" question (`ask_quit=False`,
  strata_cli/launch/monitor_ext.py:160-161); the server keeps serving and the script's window
  closes. Stop it with `strata runtime stop --profile iq3_s-coding-reason` (drains, then frees both
  cards); `strata runtime status --profile iq3_s-coding-reason` prints `ready`, `failed` or
  `stopped`.

A second run is cheap: before starting anything the script asks
`strata runtime status --profile iq3_s-coding-reason`, and a `ready` or `starting` line goes straight
to `strata monitor` — a double-click while the model is still loading opens the dashboard too, and
only the first run pays the load (`runtime start` would otherwise refuse with `this profile already
has a live managed runtime`). When the start fails and another Strata server already answers on 8080
(the reason-no launch, for one), the script adds `Another Strata server already serves
http://127.0.0.1:8080; stop it to start the reason instance.` before the pause.

A piped launcher (an IDE "run" button, no TTY) gets `interactive monitor needs a terminal` from the
monitor (exit 2) and the script pauses on it; start the file from a normal console.

Engine log: `logs\iq3_s-coding-reason.engine.log` — the config's `log` field now points into the
repository-root `logs\` folder, which `.gitignore` excludes (`/logs/`, `*.log`), so a run no longer
drops a tracked log into the tree. The line after `cd /d`
(`if not exist "C:\MyProjecs\llamacpp\logs" mkdir "C:\MyProjecs\llamacpp\logs"`) creates that folder
first, because git cannot carry an empty ignored directory into a fresh clone. The server's own output
(startup lines, request errors) goes to `%LOCALAPPDATA%\Strata\runtime\iq3_s-coding-reason.server.log`,
because the instance is backgrounded. Only one configuration runs at a time, as before: the reason instance and the
reason-no launch share port 8080 and both cards, so they cannot be up together; a server started
while 8080 is taken exits with `address already in use` in its server log, and the script fails at
`runtime start` instead of opening the dashboard against the other server.

The `set` line sets `STRATA_ALLOW_THINKING=1`. The reworked no-reasoning patch
(`strata/patches/apply-no-reasoning.ps1`) reads that variable in both request dialects and passes it
to the template as `strata_allow_thinking`; without it every request renders the closed empty
`<think>
</think>`, exactly as before this configuration existed. Nothing else sets the variable, so
`strata launch --preset "IQ3_S 200K"`, `install\run-iq3_s.bat` and the reason-no .bat keep the hard
no-reasoning behaviour, and the two configurations can be switched by starting one or the other
(they still share port 8080 and both cards, so only one runs at a time).

Run-config keys that matter, on top of the reason-no config:
- `reasoning_effort: "high"` - the default level for requests that name none. The config key takes
  `none|low|medium|high` only (`xhigh` is refused at startup by `clean_shared_defaults`); `high`
  maps to the template's `xhigh`, and a request's own `reasoning_effort` / `output_config.effort`
  wins over it.
- `effort_position: "end"` - a request's non-default level is rendered as a short system turn right
  before the answer (`--tail-role-token`), so switching level in a harness does not invalidate the
  cached conversation prefix. The startup log says `effort_position end: ...`.
- `anthropic_thinking` is left at its default. `"on_request"` was tried and removed: with a config
  `reasoning_effort` set, `Service.with_shared` fills `output_config` for every Anthropic request
  that names no thinking, so an unasked request thinks at the config level whatever the key says.
  A client disables thinking per request with `thinking: {"type": "disabled"}` (Anthropic) or
  `reasoning_effort: "off"` (OpenAI).
- The same `args`/`user_args` as the reason-no config, so the engine command line is the reason-no
  one plus `--tail-role-token`: DFlash2 normalizes `--spec 4 --spec-min-p 0.5` to `--spec 6`, drops
  the MTP layer and the min-p flag, and picks the converted `-selq4` drafter pack when the installed
  engine reads it.

Verified live: `strata serve --plan` reports the same engine argv as the reason-no baseline; the
startup log prints `sampling defaults from the config: temperature=1.0, top_p=0.95, ..., seed=1`,
`effort_position end`, `drafting: DFlash2 alone (--draft dflash2, --draft-conf 0.35)` and
`drafting: draft vocabulary: draft_vocab_en.bin`. Run without `STRATA_ALLOW_THINKING` (the same
config, requests asking `reasoning_effort: low` and `xhigh`) it returned `reasoning_tokens: 0`, so
the gate overrides the config level and the request alike. Measurements and the harness provider:
strata/README.md section 9 and strata/CC-Switch.md.
