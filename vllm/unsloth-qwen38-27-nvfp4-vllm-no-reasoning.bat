@echo off
title vLLM Server - Qwen3.8-27B NVFP4 no-reasoning CODE (Unsloth, 2x16GB, WSL2)

cd /d "%~dp0.."

wsl -d vllm -- env ^
  CUDA_DEVICE_ORDER=PCI_BUS_ID ^
  CUDA_VISIBLE_DEVICES=0,1 ^
  HF_HOME=/opt/vllm/hf ^
  HF_HUB_OFFLINE=1 ^
  CUDA_HOME=/usr/local/cuda-13.0 ^
  PATH=/opt/vllm/env/bin:/usr/local/cuda-13.0/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin ^
  LIBRARY_PATH=/usr/lib/wsl/lib ^
  MAX_JOBS=4 ^
  /opt/vllm/env/bin/vllm serve ^
  unsloth/Qwen3.8-27B-NVFP4 ^
  --served-model-name Qwen3.8-27B-NVFP4 Llamacpp ^
  --host 127.0.0.1 ^
  --port 1234 ^
  --tensor-parallel-size 2 ^
  --max-model-len 262144 ^
  --max-num-seqs 1 ^
  --max-num-batched-tokens 2048 ^
  --cudagraph-capture-sizes 1 2 3 4 ^
  --gpu-memory-utilization 0.905 ^
  --kv-cache-dtype int4_per_token_head ^
  --attention-backend TRITON_ATTN ^
  --cpu-offload-gb 0 ^
  --chat-template /mnt/c/MyProjecs/llamacpp/vllm/chat_template.jinja ^
  --reasoning-parser qwen3 ^
  --tool-call-parser qwen3_xml ^
  --enable-auto-tool-choice ^
  --speculative-config.method mtp ^
  --speculative-config.num_speculative_tokens 3 ^
  --default-chat-template-kwargs "{\"enable_thinking\":false}" ^
  --override-generation-config "{\"temperature\":0.7,\"top_p\":0.8,\"top_k\":20,\"min_p\":0.0,\"presence_penalty\":0.0,\"repetition_penalty\":1.0}" ^
  --language-model-only
pause
