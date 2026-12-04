{
  "version": 2,
  "models": [
    {
      "model": "C:/Basalt/models/Qwen3.8-FN-NVFP4-DQ6_K.basalt",
      "alias": "qwen3.8-fn-nvfp4",
      "gpu": "0,1",
      "gpu-mode": "peer",
      "max-context": 262144,
      "kv": "int8",
      "max-running": 4,
      "fit-max-tokens": true,
      "vision": "dynamic",
      "reasoning-effort": "low",
      "temperature": 1.0,
      "top-p": 0.95,
      "top-k": 20,
      "min-p": 0.0,
      "presence-penalty": 0.0,
      "repetition-penalty": 1.0
    }
  ],
  "engine": {
    "resident-experts": true,
    "vram-reserve-mib": 1024,
    "peer-reserve-mib": 800,
    "ram-reserve-mib": 4096,
    "prefill": "auto",
    "spec": 8,
    "suffix-draft": 3,
    "prompt-cache": 6,
    "prompt-cache-root": 2048,
    "checkpoint-pool-mib": 4096,
    "stall-seconds": 120,
    "expert-profile-save": "C:/Basalt/models/qwen38-nvfp4-learned.prof"
  },
  "server": {
    "host": "127.0.0.1",
    "port": 8080
  }
}