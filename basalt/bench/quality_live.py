#!/usr/bin/env python3
"""The live side of the quality A/B: an API client, the stand's preflight, a child process that cannot outlive the
runner, a server session and the snapshot of what was in effect. Standard library only.

Nothing here stops a process it did not start: the preflight refuses to run beside a busy port or a busy card, and
`Session.stop` ends the one child the runner launched (through its job, else by its own pid).
"""

import ctypes
import http.client
import json
import os
import platform
import re
import socket
import subprocess
import time
import winreg
from ctypes import wintypes
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
INSTALL = Path(r"C:\Basalt\basalt-v0.11.0-windows-x64")
CUDA_BIN = Path(r"C:\Basalt\cuda13\bin")
VENV_PY = INSTALL / ".venv" / "Scripts" / "python.exe"
ENGINE_BIN = INSTALL / "bin" / "basalt.exe"
BASE_CONFIG = ROOT / "basalt" / "qwen38-flash-next-nvfp4-dq6k-256k-reason-xhigh-opt.json"
BASE_WRAPPER = ROOT / "basalt" / "scripts" / "serve_reason-xhigh.py"
PACK = Path(r"C:\Basalt\models\Qwen3.8-FN-NVFP4-DQ6_K.basalt")
BASE = "http://127.0.0.1:8080"
MAX_CONTEXT = 262144
IDLE_GPU_MIB = 100
# Keys whose flag the engine refuses for a pack (its `--gpu-plan` answers `unknown argument: --suffix-draft`): for
# that pack they are left out of the snapshot instead of being left unverified. By the pack file's name.
REFUSED = {"Muse-Glimmer": ("suffix-draft", "prefill")}
NOT_APPLICABLE = ()

EFFORT_TEXT = {  # what a checkpoint's chat template writes for an effort: Flash-Next's, then Muse Glimmer's
    "xhigh": ("Reasoning effort is set to xhigh.", "Reasoning strength: 512."),
    "low": ("Reasoning effort is set to low.", "Reasoning strength: 8."),
}
WRAPPER_EFFORT = {"serve_reason-xhigh.py": "xhigh", "serve_reason-low.py": "low", "serve_reason-medium.py": "medium",
                  "serve_reason-no.py": "none"}


# ----------------------------------------------------------------------------- client

class HttpError(Exception):
    def __init__(self, status, body):
        super().__init__(f"HTTP {status}")
        self.status, self.body = status, body


class Stalled(Exception):
    """The server took the request and stopped answering before the deadline."""


class Unreachable(Exception):
    """Nothing answered on the port: no server of ours there, which is a harness fault, not the profile's."""


class Client:
    def __init__(self, base=BASE):
        parts = urlsplit(base)
        self.host, self.port = parts.hostname or "127.0.0.1", parts.port or 80
        self.prefix = parts.path.rstrip("/")
        self.deadline = None

    def _time_left(self, timeout):
        return timeout if self.deadline is None else max(0.001, min(timeout, self.deadline - time.monotonic()))

    def port_open(self):
        try:
            with socket.create_connection((self.host, self.port), timeout=1):
                return True
        except OSError:
            return False

    def call(self, method, path, body=None, timeout=30):
        """A JSON request and its parsed answer; `body` None sends no payload."""
        conn = http.client.HTTPConnection(self.host, self.port, timeout=self._time_left(timeout))
        try:
            conn.request(method, self.prefix + path, None if body is None else json.dumps(body).encode("utf-8"),
                         {"Content-Type": "application/json"})
            response = conn.getresponse()
            raw = response.read()
            if response.status >= 400:
                raise HttpError(response.status, _decode(raw))
            return _decode(raw)
        except (socket.timeout, TimeoutError):
            self._silent()
        except HttpError:
            raise
        except (ConnectionError, OSError, http.client.HTTPException) as e:
            raise Unreachable(f"{self.host}:{self.port}: {e.__class__.__name__}") from None
        finally:
            conn.close()

    def _silent(self):
        """Nothing came in time: a port nobody listens on is unreachable, a port that listens and stays quiet is a stall."""
        if self.port_open():
            raise Stalled("/v1/chat/completions")
        raise Unreachable(f"{self.host}:{self.port}: nothing listens")

    def get(self, path, timeout=30):
        return self.call("GET", path, None, timeout)

    def chat(self, body, timeout, sink=None):
        """One chat completion. A streaming body is read as it is made, so the first token and the first visible token
        are timed; `sink(line)` sees every raw event line when a run keeps them. The record holds the reply's text, its
        finish reason, usage, timings, the tokens logprobs name, and `wallMs` from sending to the end."""
        started = time.perf_counter()
        timeout = self._time_left(timeout)
        if not body.get("stream"):
            data = self.call("POST", "/v1/chat/completions", body, timeout)
            return _record(data, started, tokens=None)
        conn = http.client.HTTPConnection(self.host, self.port, timeout=min(timeout, 180))
        try:
            conn.request("POST", self.prefix + "/v1/chat/completions", json.dumps(body).encode("utf-8"),
                         {"Content-Type": "application/json", "Accept": "text/event-stream"})
            sock = conn.sock                     # the connection may be handed off to the response: keep the socket
            response = conn.getresponse()
            if response.status >= 400:
                raise HttpError(response.status, _decode(response.read()))
            if "application/json" in (response.getheader("Content-Type") or ""):
                return _record(_decode(response.read()), started, tokens=None)
            return _read_sse(response, sock, started, timeout, sink)
        except (socket.timeout, TimeoutError):
            self._silent()
        except HttpError:
            raise
        except (ConnectionError, OSError, http.client.HTTPException) as e:
            raise Unreachable(f"{self.host}:{self.port}: {e.__class__.__name__}") from None
        finally:
            conn.close()


def _decode(raw):
    text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else raw
    try:
        return json.loads(text) if text.strip() else None
    except ValueError:
        return text


def _blank():
    return {"content": "", "reasoning": "", "finish": None, "usage": None, "timings": None, "tokens": [],
            "ttftMs": None, "ttfaMs": None, "chunks": 0, "model": None}


def _read_sse(response, sock, started, timeout, sink):
    """Server-sent events until `[DONE]` or the end of the stream. A silent stream inherits the remaining deadline."""
    record = _blank()
    buffer, done = b"", False
    while not done:
        left = timeout - (time.perf_counter() - started)
        if left <= 0:
            raise Stalled("/v1/chat/completions")
        sock.settimeout(left)
        # A buffered socket reader cannot be read again after a timeout.
        try:
            chunk = response.read1(65536)
        except (socket.timeout, TimeoutError):
            raise Stalled("/v1/chat/completions") from None
        if not chunk:
            if record["finish"] is None:
                raise Unreachable("SSE closed before a finish reason")
            break
        buffer += chunk
        while b"\n" in buffer:
            line, buffer = buffer.split(b"\n", 1)
            line = line.decode("utf-8", errors="replace").rstrip("\r")
            if sink:
                sink(line)
            if line.startswith("data:"):
                done = _absorb(record, line[5:].strip(), started) or done
    record["wallMs"] = round((time.perf_counter() - started) * 1000, 1)
    return record


def _absorb(record, payload, started):
    now = round((time.perf_counter() - started) * 1000, 1)
    if payload == "[DONE]":
        return True
    try:
        event = json.loads(payload)
    except ValueError:
        return False
    if not isinstance(event, dict):
        return False
    record["chunks"] += 1
    for key in ("usage", "timings", "model"):
        if event.get(key):
            record[key] = event[key]
    for choice in event.get("choices") or []:
        delta = choice.get("delta") or choice.get("message") or {}
        piece = delta.get("content")
        piece = piece if isinstance(piece, str) and piece else ""
        thought = delta.get("reasoning_content")
        thought = thought if isinstance(thought, str) else (delta.get("reasoning") or "")
        spoke = bool(piece or thought or delta.get("tool_calls"))
        if piece and record["ttfaMs"] is None:
            record["ttfaMs"] = now
        if delta.get("tool_calls") and record["ttfaMs"] is None:
            record["ttfaMs"] = now
        if spoke and record["ttftMs"] is None:
            record["ttftMs"] = now
        record["content"] += piece
        record["reasoning"] += thought
        if choice.get("finish_reason"):
            record["finish"] = choice["finish_reason"]
        record["tokens"].extend(_tokens(choice.get("logprobs")))
    return False


def _tokens(logprobs):
    """The tokens an event's logprobs name, in order, from whichever list carries them."""
    out = []
    def visit(node):
        if isinstance(node, dict):
            if "token" in node:
                out.append(str(node["token"]))
            else:
                for value in node.values():
                    visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)
    visit(logprobs)
    return out


def _record(data, started, tokens):
    choice = (data.get("choices") or [{}])[0] if isinstance(data, dict) else {}
    message, usage = choice.get("message") or {}, (data or {}).get("usage") if isinstance(data, dict) else None
    wall = round((time.perf_counter() - started) * 1000, 1)
    content = message.get("content") or ""
    return {"content": content, "reasoning": message.get("reasoning_content") or "", "finish": choice.get("finish_reason"),
            "usage": usage, "timings": (data or {}).get("timings") if isinstance(data, dict) else None,
            "tokens": list(tokens or []), "ttftMs": wall, "ttfaMs": wall if content else None, "chunks": 1,
            "model": (data or {}).get("model") if isinstance(data, dict) else None, "wallMs": wall}


# ----------------------------------------------------------------------------- the stand

def gpus():
    out = subprocess.check_output(["nvidia-smi", "--query-gpu=index,name,memory.used,memory.total,utilization.gpu,driver_version",
                                   "--format=csv,noheader,nounits"], text=True)
    rows = []
    for line in out.strip().splitlines():
        index, name, used, total, util, driver = [v.strip() for v in line.split(",")]
        rows.append({"index": int(index), "name": name, "usedMiB": int(used), "totalMiB": int(total),
                     "utilPct": int(util), "driver": driver})
    return rows


def pcie_replays():
    """Some drivers do not accept `-d PCIE`; their full report still has the two counters."""
    try:
        report = subprocess.check_output(["nvidia-smi", "-q"], text=True, timeout=10, errors="replace")
    except (OSError, subprocess.SubprocessError):
        return []
    rows = []
    for group in re.split(r"(?m)^GPU ", report)[1:]:
        counters = re.findall(r"(?m)^\s*(Replays Since Reset|Replay Number Rollovers)\s*:\s*(\d+)\s*$", group)
        rows.append({"bus": group.splitlines()[0].strip(), **{key: int(count) for key, count in counters}})
    return rows


def memory_gib():
    class Status(ctypes.Structure):
        _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD), ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    status = Status()
    status.dwLength = ctypes.sizeof(Status)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    return {"ramGiB": round(status.ullTotalPhys / 2 ** 30, 1), "ramFreeGiB": round(status.ullAvailPhys / 2 ** 30, 1)}


def cpu_name():
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    except OSError:
        return platform.processor() or "unknown"


def stand():
    cards = gpus()
    return {"cpu": cpu_name(), **memory_gib(), "gpus": [{k: v for k, v in c.items() if k != "driver"} for c in cards],
            "driver": cards[0]["driver"] if cards else None, "os": f"Windows {platform.release()}",
            "engineInstall": str(INSTALL)}


def preflight(port=8080):
    """Why the stand is not idle, or None. It reads only: nothing is stopped, reset or reconfigured."""
    if not INSTALL.is_dir():
        return f"engine install missing: {INSTALL}"
    if not VENV_PY.is_file() or not ENGINE_BIN.is_file():
        return f"engine or its venv missing under {INSTALL}"
    if not PACK.is_file():
        return f"model pack missing: {PACK}"
    if port_open(port):
        return f"port {port} is in use"
    for card in gpus():
        if card["usedMiB"] >= IDLE_GPU_MIB or card["utilPct"] > 0:
            return f"GPU {card['index']} is busy: {card['usedMiB']} MiB used, {card['utilPct']}% load"
    return None


def port_open(port=8080):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def engine_version():
    env = os.environ.copy()
    env["PATH"] = str(CUDA_BIN) + os.pathsep + env.get("PATH", "")
    return subprocess.check_output([str(ENGINE_BIN), "--version"], text=True, env=env, cwd=INSTALL,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).strip()


# ----------------------------------------------------------------------------- a child that cannot outlive us

class Job:
    """A Windows job with KILL_ON_JOB_CLOSE: every process started inside it ends when the runner ends or the job is
    closed. Without one (another system, or the call refused) the child is still ended by its pid."""
    def __init__(self):
        self.handle, self._kernel, self._extended = None, None, None
        if os.name != "nt":
            return

        class Basic(ctypes.Structure):
            _fields_ = [("processTime", ctypes.c_longlong), ("jobTime", ctypes.c_longlong), ("flags", wintypes.DWORD),
                        ("minWorking", ctypes.c_size_t), ("maxWorking", ctypes.c_size_t), ("limit", wintypes.DWORD),
                        ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD), ("scheduling", wintypes.DWORD)]

        class Extended(ctypes.Structure):
            _fields_ = [("basic", Basic), ("io", ctypes.c_ulonglong * 6), ("processMemory", ctypes.c_size_t),
                        ("jobMemory", ctypes.c_size_t), ("peakProcess", ctypes.c_size_t), ("peakJob", ctypes.c_size_t)]

        self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        info = Extended()
        info.basic.flags = 0x2000                      # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        handle = self._kernel.CreateJobObjectW(None, None)
        if handle and self._kernel.SetInformationJobObject(handle, 9, ctypes.byref(info), ctypes.sizeof(info)):
            self.handle = handle

    def attach(self, process):
        if self.handle:
            self._kernel.AssignProcessToJobObject(self.handle, wintypes.HANDLE(int(process._handle)))

    def close(self):
        if self.handle:
            self._kernel.CloseHandle(self.handle)
            self.handle = None


# ----------------------------------------------------------------------------- configuration

def load_config(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def bind(config_path):
    """Point the harness at the configuration it will run: that file's pack and window replace the Flash-Next ones,
    and the keys the engine refuses for the pack are left out of what a snapshot reports."""
    global PACK, MAX_CONTEXT, NOT_APPLICABLE
    entry = load_config(config_path)["models"][0]
    PACK = Path(entry["model"])
    MAX_CONTEXT = int(entry.get("max-context") or 8192)
    NOT_APPLICABLE = next((keys for name, keys in REFUSED.items() if PACK.name.startswith(name)), ())
    return PACK


def essential():
    """The keys a snapshot must confirm for the bound pack: every observed one but `reproducible`, and the effort."""
    return [k for k in OBSERVED if k != "reproducible" and k not in NOT_APPLICABLE] + ["reasoning-effort"]


def block_of(config, where):
    """The block a key lives in, made when it is missing; `model` is the first model entry."""
    if where == "model":
        return config["models"][0]
    return config.setdefault(where, {})


def write_config(config, overrides, path):
    """The base configuration with `overrides` (`(where, key, value)`) applied and `expert-profile-save` removed, so a
    run never rewrites the learned placement and both arms start from the shipped profile. A value of None removes the
    key."""
    config = json.loads(json.dumps(config))
    for block in (config.get("engine", {}), config["models"][0]):
        block.pop("expert-profile-save", None)
    for where, key, value in overrides:
        block = block_of(config, where)
        if value is None:
            block.pop(key, None)
        else:
            block[key] = value
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    return config


def parse_set(text, config):
    """`[engine.|model.|server.]key=value` -> (where, key, value). Without a prefix the key goes where the base file has
    it, else to the engine block."""
    head, _, rest = text.partition(".")
    if head in ("engine", "model", "server") and "=" in rest:
        key, _, raw = rest.partition("=")
        return ("model" if head == "model" else head), key.strip(), _value(raw)
    key, _, raw = text.partition("=")
    return ("model" if key.strip() in config["models"][0] else "engine"), key.strip(), _value(raw)


def _value(raw):
    try:
        return json.loads(raw)
    except ValueError:
        return raw


class ServerDied(Exception):
    pass


class Session:
    """One server start of one arm: launch, wait for the load, keep what it logged, stop."""

    def __init__(self, client, config_path, wrapper, workdir, log_name):
        self.client, self.config_path, self.wrapper = client, Path(config_path).resolve(), Path(wrapper).resolve()
        self.workdir, self.log_path = Path(workdir), Path(workdir) / log_name
        self.process, self.job, self.log_before, self.load_s = None, None, {}, None
        self.model = None

    def launch(self):
        self.log_before = _log_sizes()
        env = os.environ.copy()
        env["PATH"] = str(CUDA_BIN) + os.pathsep + env.get("PATH", "")
        self.job = Job()
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("w", encoding="utf-8") as stream:
            self.process = subprocess.Popen(
                [str(VENV_PY), "-B", str(self.wrapper), "--engine-bin", r"bin\basalt.exe", "--config", str(self.config_path),
                 "--totals-file", "none"],
                cwd=INSTALL, env=env, stdout=stream, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.job.attach(self.process)
        return self

    def alive(self):
        return self.process is not None and self.process.poll() is None

    def wait_loaded(self, timeout=300):
        """Wait for `/health` to say the model is loaded. While it loads the server answers 503 with its progress
        (`health-loading`): that is not an error, only not ready yet."""
        started = time.monotonic()
        while time.monotonic() - started < timeout:
            if not self.alive():
                raise ServerDied(f"server stopped during load with code {self.process.poll()}, see {self.log_path}")
            try:
                health = self.client.get("/health", 8)
            except (Unreachable, Stalled):
                time.sleep(2)
                continue
            except HttpError as e:
                if e.status == 503:                  # loading: the body carries `loaded: false` and the progress
                    time.sleep(2)
                    continue
                raise
            if isinstance(health, dict) and health.get("service") == "basalt" and health.get("loaded"):
                if health.get("max_context") != MAX_CONTEXT:
                    raise ServerDied(f"unexpected max_context {health.get('max_context')}")
                self.load_s = round(time.monotonic() - started, 1)
                self.model = health.get("model")
                return health
            time.sleep(max(0, min(2, timeout - (time.monotonic() - started))))
        raise ServerDied(f"load timed out after {timeout}s, see {self.log_path}")

    def stop(self):
        """End this session's own server and wait until its port and its cards are free again (True when they are)."""
        if self.alive():
            subprocess.run(["taskkill", "/PID", str(self.process.pid), "/T", "/F"], capture_output=True)
            try:
                self.process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                pass
        if self.job:
            self.job.close()
        for _ in range(45):
            if not self.client.port_open() and all(card["usedMiB"] < IDLE_GPU_MIB for card in gpus()):
                return True
            time.sleep(1)
        return False

    def console(self):
        """The server's own console output so far: its configuration line and whatever it warned about."""
        try:
            return self.log_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def engine_log(self):
        grown = []
        for path, size in _log_sizes().items():
            if size > self.log_before.get(path, 0):
                with path.open("r", encoding="utf-8", errors="replace") as stream:
                    stream.seek(self.log_before.get(path, 0))
                    grown.append(stream.read())
        return "".join(grown)


def _log_sizes():
    base = ROOT / "logs" / "basalt"
    return {p: p.stat().st_size for p in base.glob("*/engine.log")} if base.is_dir() else {}


INTERESTING = re.compile(r"lossy|TIER|dropped|elastic KV|replay|warning|error|failed|out of memory|crash", re.IGNORECASE)


def interesting(text):
    return [line for line in (text or "").splitlines() if INTERESTING.search(line)]


# ----------------------------------------------------------------------------- what was in effect

# Essential key -> (the configuration block it lives in, the names it may take in the API's answers).
OBSERVED = {
    "max-context": ("model", ("max_context", "max-context", "n_ctx", "context_length")),
    "kv": ("model", ("kv",)),
    "max-running": ("model", ("max-running", "max_running", "total_slots")),
    "fit-max-tokens": ("model", ("fit-max-tokens",)),
    "vision": ("model", ("vision",)),
    "temperature": ("model", ("temperature",)),
    "top-p": ("model", ("top-p", "top_p")),
    "top-k": ("model", ("top-k", "top_k")),
    "min-p": ("model", ("min-p", "min_p")),
    "presence-penalty": ("model", ("presence-penalty", "presence_penalty")),
    "repetition-penalty": ("model", ("repetition-penalty", "repetition_penalty", "repeat_penalty")),
    "spec": ("engine", ("spec",)),
    "suffix-draft": ("engine", ("suffix-draft",)),
    "prefill": ("engine", ("prefill",)),
    "prompt-cache": ("engine", ("prompt-cache",)),
    "prompt-cache-root": ("engine", ("prompt-cache-root",)),
    "checkpoint-pool-mib": ("engine", ("checkpoint-pool-mib",)),
    "relaxed-drafting": ("engine", ("relaxed-drafting",)),
    "route-tail-skip": ("engine", ("route-tail-skip",)),
    "route-prior": ("engine", ("route-prior",)),
    "reproducible": ("engine", ("reproducible",)),
}
OFF_BY_DEFAULT = ("relaxed-drafting", "route-tail-skip", "route-prior", "reproducible")
LOSSY = ("relaxed-drafting", "route-tail-skip", "route-prior")
# The console's own line of what it runs with: `[server] <alias> reserve=1024MiB ... ctx=262144 kv=int8 max-running=1 spec=8 temp=0.6`
# (Muse Glimmer's line names the window `verify-window`).
CONSOLE = {"ctx": "max-context", "kv": "kv", "max-running": "max-running", "spec": "spec", "verify-window": "spec",
           "suffix-draft": "suffix-draft", "prefill": "prefill", "prompt-cache": "prompt-cache",
           "prompt-cache-root": "prompt-cache-root", "checkpoint-pool": "checkpoint-pool-mib", "temp": "temperature",
           "top_p": "top-p", "top_k": "top-k"}
ESSENTIAL = essential()


def _flatten(node, path=()):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _flatten(value, path + (str(key),))
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from _flatten(value, path + (str(i),))
    else:
        yield path, node


def console_values(text):
    """What the server's console said it runs with: its configuration line, and whether it named a lossy flag."""
    line = next((l for l in (text or "").splitlines() if l.startswith("[server]") and " kv=" in l and " ctx=" in l), "")
    values = {}
    for token in line.split():
        key, sep, value = token.partition("=")
        if sep:
            values[key] = _number(value)
    lossy = [l for l in (text or "").splitlines() if "lossy=" in l]
    return values, bool(lossy)


def _number(value):
    pure = re.sub(r"(MiB|GiB|KiB|MB|GB)$", "", value)
    try:
        return int(pure)
    except ValueError:
        try:
            return float(pure)
        except ValueError:
            return value


def effective(config, reported, wrapper_name, template_probe, console="", fit_probe=None):
    """The effective value of every essential key with its source. Three channels confirm a value: what the running
    server reports of itself (`props`), its console's own configuration line and lossy warning (`console`), and a
    request's behaviour (`behaviour`). A value none of them confirms keeps its configuration value and
    `verified: False`, so a reader sees it was not confirmed."""
    fields = {}
    flat = [item for source in reported for item in _flatten(source)]
    said, lossy = console_values(console)
    for key, (where, names) in OBSERVED.items():
        if key in NOT_APPLICABLE:
            continue
        block = config["models"][0] if where == "model" else config.get("engine", {})
        declared = block.get(key, False if key in OFF_BY_DEFAULT else None)
        if key == "max-context" and declared is None:
            declared = 8192
        hit = next((value for path, value in flat if path and path[-1] in names and value is not None
                    and not isinstance(value, (dict, list))), None)
        if key == "vision" and isinstance(hit, bool):
            hit = "dynamic" if hit else "off"
        if key in LOSSY:
            fields[key] = {"value": declared, "source": "config", "verified": not lossy}
        elif hit is not None:
            fields[key] = {"value": hit, "source": "props", "verified": True}
        elif key in (CONSOLE.get(k) for k in said):
            spoken = next(said[k] for k in said if CONSOLE.get(k) == key)
            fields[key] = {"value": spoken, "source": "console", "verified": True}
        else:
            fields[key] = {"value": declared, "source": "config", "verified": False}
    if fit_probe in (True, False):
        fields["fit-max-tokens"] = {"value": fit_probe, "source": "behaviour", "verified": True}
    effort = WRAPPER_EFFORT.get(Path(wrapper_name).name)
    rendered = next((level for level, texts in EFFORT_TEXT.items() if any(text in template_probe for text in texts)), None)
    if effort == "none" and rendered is None and "<think>" not in template_probe.rsplit("<|im_start|>assistant", 1)[-1]:
        rendered = "none"
    fields["reasoning-effort"] = {"value": effort, "source": "wrapper", "verified": rendered == effort}
    fields["template-effort"] = {"value": rendered, "source": "template", "verified": rendered is not None}
    return fields


def template_probe(client, model, effort):
    body = {"model": model, "messages": [{"role": "user", "content": "x"}]}
    if effort:
        body["reasoning_effort"] = effort
    try:
        answer = client.call("POST", "/apply-template", body, 30)
        return answer.get("prompt", "") if isinstance(answer, dict) else ""
    except (HttpError, Unreachable, Stalled):
        return ""
