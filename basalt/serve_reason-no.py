from pathlib import Path
import sys

sys.path.insert(0, str(Path.cwd()))
from serve import server
from serve.engine import modelfile


def cache_root():
    return Path(__file__).resolve().parents[1] / "logs" / "basalt"


class NoReasoningService(server.Service):
    def thinking_kwargs(self, kwargs):
        kwargs = dict(kwargs, enable_thinking=False)
        kwargs.pop("reasoning_effort", None)
        return kwargs


if __name__ == "__main__":
    modelfile.cache_root = cache_root
    server.Service = NoReasoningService
    raise SystemExit(server.main())
