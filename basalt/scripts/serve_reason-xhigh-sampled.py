from pathlib import Path
import sys

sys.path.insert(0, str(Path.cwd()))
from serve import server
from serve.engine import modelfile

PINNED = {"temperature": 1.0, "top_p": 0.95, "top_k": 64}


def cache_root():
    return Path(__file__).resolve().parents[2] / "logs" / "basalt"


class XHighSampledService(server.Service):
    def thinking_kwargs(self, kwargs):
        kwargs = dict(kwargs, enable_thinking=True, reasoning_effort="xhigh")
        return kwargs

    def with_defaults(self, sampling):
        return {**(super().with_defaults(sampling) or {}), **PINNED}


if __name__ == "__main__":
    modelfile.cache_root = cache_root
    server.Service = XHighSampledService
    raise SystemExit(server.main())
