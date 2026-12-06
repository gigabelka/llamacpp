# Локальный инференс на двух RTX 5060 Ti

Репозиторий с конфигурациями запуска локальных LLM — **не** исходники движков. Пять
независимых проектов, у каждого свои `.bat`-скрипты, заметки и, где нужно, шаблон чата. Всё
рассчитано на один стенд: Ryzen 9 9950X (16c/32t), 64 ГБ DDR5, 2× RTX 5060 Ti 16 ГБ (без
NVLink/P2P), Windows 11 x64.

## Дерево

```text
.
├── CLAUDE.md            # глобальные правила, стенд, порты, настройка Claude Code
├── README.md            # этот файл
├── cuda13/              # llama.cpp: 16 конфигов + шаблоны
│   ├── BAT_NOTES.md     # заметки по каждому скрипту, замеры
│   ├── CALCULATE.md     # методика расчёта VRAM (рус.)
│   ├── qwen-general.jinja
│   └── xing4-general.jinja
├── vllm/                # vLLM 0.30 в WSL2: 4 конфига + шаблон
│   ├── BAT_NOTES.md
│   └── chat_template.jinja
├── gittensor/           # vLLM на локальном NVFP4-чекпоинте: 3 конфига
│   ├── BAT_NOTES.md
│   ├── CC-Switch.md
│   └── chat_template-gittensor.jinja
├── strata/              # Strata Terminal 0.1.69: 2 конфига IQ3_S
│   ├── README.md        # полный отчёт (рус.)
│   ├── BAT_NOTES.md
│   └── CC-Switch.md
├── basalt/              # Basalt (форк Strata): 9 конфигов, IQ3_XXS, IQ4_XS (200k/256k, reason low), NVFP4-DQ6_K 256k (reason low/medium/xhigh, xhigh-opt на 1 слот), Qwen4-35B-A3B NVFP4 500k (reason xhigh)
│   ├── BAT_NOTES.md
│   └── qwen38-flash-next-config-calculator.html  # офлайн-калькулятор конфигурации
└── logs/                # логи движков, в .gitignore
```

## Проекты

| папка | движок | модели | порт | документация |
| --- | --- | --- | --- | --- |
| `cuda13/` | llama.cpp (CUDA 13.x) | 16 GGUF-конфигов: Qwen3.8-27B (lmstudio, unsloth, DASLab, DavidAU, bytkim), Ornith-1.5-35B, AgentWorld-35B, Xing4.0-29B | 1234 | `cuda13/BAT_NOTES.md`, `cuda13/CALCULATE.md` |
| `vllm/` | vLLM 0.30 в WSL2 | 4 конфига NVFP4: unsloth Qwen3.8-27B, ukisai Swift 1.5 | 1234 | `vllm/BAT_NOTES.md` |
| `gittensor/` | vLLM 0.30 в WSL2 | 3 конфига на локальном `Qwen3.8-27B-NVFP4-RTX5090` | 1234 | `gittensor/BAT_NOTES.md`, `gittensor/CC-Switch.md` |
| `strata/` | Strata Terminal 0.1.69 | 2 конфига Qwen3.8-Flash-Next IQ3_S | 8080 | `strata/README.md`, `strata/BAT_NOTES.md`, `strata/CC-Switch.md` |
| `basalt/` | Basalt 0.7.0 | 9 конфигов: Qwen3.8-Flash-Next IQ3_XXS, IQ4_XS 200k/256k, IQ4_XS 256k reason low, NVFP4-DQ6_K 256k reason low, medium, xhigh и xhigh-opt (1 слот, сэмплеры 0.6/0.8); Qwen4-35B-A3B NVFP4 500k reason xhigh (peer 0,1); плюс офлайн-калькулятор конфигурации | 8080 | `basalt/BAT_NOTES.md` |

## Важно

- **Один сервер за раз.** Все llama.cpp- и vLLM-скрипты хотят порт 1234 и обе карты; Strata и
  Basalt — порт 8080. Сервер LM Studio тоже держит 1234, его нужно выключать перед запуском.
- **Для замеров карты должны быть свободны.** `--fit` в llama.cpp включён по умолчанию и молча
  подгоняет незаданные параметры под занятую память, так что цифры описывают уже другой конфиг.
- Четыре конфига остались с прежнего трёхкарточного стенда и на двух картах не запускаются:
  `qwen-qwen38-27-6k.bat`, `ornith-ornith15-35-8k.bat`, `davidau-qwen38-27-turbo-6k.bat`,
  `venastine-xing4-29-a4b-5km.bat`. Их замеры в заметках — исторические.

## Быстрый старт

```text
cuda13\qwen-qwen38-27-4km.bat                          # llama.cpp, 127.0.0.1:1234
vllm\unsloth-qwen38-27-nvfp4-vllm.bat                  # vLLM в WSL2, тот же порт
gittensor\gittensor-qwen38-27-nvfp4-vllm-rtx5060-mtp-no-reasoning.bat
strata\run-iq3_s-coding-reason-no.bat                   # Strata, 127.0.0.1:8080
basalt\start-basalt-iq3xxs-200k-reason-no.bat            # Basalt, IQ3_XXS, 127.0.0.1:8080
basalt\start-basalt-iq4xs-200k-reason-no.bat             # Basalt, пак IQ4_XS, тот же порт
basalt\start-basalt-iq4xs-256k-reason-no.bat             # Basalt, IQ4_XS с окном 256k
basalt\start-basalt-iq4xs-256k-reason-low.bat           # Basalt, то же окно, reasoning low
basalt\start-basalt-nvfp4-dq6k-256k-reason-low.bat      # Basalt, NVFP4-DQ6_K, 256k, 4 слота, vision
basalt\start-basalt-nvfp4-dq6k-256k-reason-medium.bat   # Basalt, то же, reasoning medium
basalt\start-basalt-nvfp4-dq6k-256k-reason-xhigh.bat    # Basalt, то же, reasoning xhigh
basalt\start-basalt-nvfp4-dq6k-256k-reason-xhigh-opt.bat  # Basalt, то же, 1 слот, сэмплеры 0.6/0.8, lossless
basalt\start-basalt-qwen4-a3b-nvfp4-500k-reason-xhigh.bat  # Basalt, Qwen4-35B-A3B, 500k, peer 0,1
```

Бинарники и модели лежат вне репозитория: `c:\Llamacpp\cuda13\` и кэш LM Studio
`c:\Users\viktor\.lmstudio\models\`. Подробности по каждому скрипту — в `BAT_NOTES.md`
соответствующей папки; бюджет VRAM и порядок ужимания — в `cuda13/CALCULATE.md`.
