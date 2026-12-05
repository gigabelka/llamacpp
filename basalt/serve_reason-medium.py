from pathlib import Path
import sys

sys.path.insert(0, str(Path.cwd()))
from serve import server
from serve.engine import modelfile


def cache_root():
    return Path(__file__).resolve().parents[1] / "logs" / "basalt"


class MediumReasoningService(server.Service):
    def thinking_kwargs(self, kwargs):
        kwargs = dict(kwargs, enable_thinking=True, reasoning_effort="medium")
        return kwargs


if __name__ == "__main__":
    modelfile.cache_root = cache_root
    server.Service = MediumReasoningService
    raise SystemExit(server.main())
