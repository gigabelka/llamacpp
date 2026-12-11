# Basalt — локальный инференс на двух RTX 5060 Ti

Ветка `basalt` репозитория `llamacpp`: конфигурации и скрипты запуска **Basalt 0.7.3** —
самостоятельного движка (форк Strata), а не llama.cpp и не vLLM. Остальные четыре проекта
(llama.cpp, vLLM, gittensor, Strata) остались в ветке `main`.

Движок установлен вне репозитория: `C:\Basalt\basalt-v0.7.3-windows-x64\`, паки моделей лежат в
`C:\Basalt\models\`. Стенд: Ryzen 9 9950X (16c/32t), 64 ГБ DDR5, 2× RTX 5060 Ti 16 ГБ
(без NVLink/P2P), Windows 11 x64.

## Дерево

```text
.
├── CLAUDE.md            # правила для Claude Code
├── README.md            # этот файл
├── basalt/              # 9 конфигов, 4 обёртки, bench и заметки
│   ├── BAT_NOTES.md     # заметки по каждому скрипту, замеры
│   ├── bench/           # A/B-стенд и результаты
│   └── qwen38-flash-next-config-calculator.html  # офлайн-калькулятор конфигурации
└── logs/                # логи движка и токен-тоталы, в .gitignore
```

## Конфигурации

| папка | движок | модели | порт | документация |
| --- | --- | --- | --- | --- |
| `basalt/` | Basalt 0.7.3 | 9 конфигов: Qwen3.8-Flash-Next IQ3_XXS 200k; IQ4_XS 200k/256k (reason-no) и 256k reason-low; NVFP4-DQ6_K 256k reason low/medium/xhigh и xhigh-opt на 1 слот; Qwen4-35B-A3B NVFP4 500k reason xhigh | 8080 | `basalt/BAT_NOTES.md` |

## Важно

- **Один сервер за раз.** Все конфиги хотят порт 8080 и обе карты; бенч-стенд поднимает свой
  движок, поэтому перед прогоном сервер нужно остановить.
- **Для замеров карты должны быть свободны.** Чужой сервер или LM Studio, занявший VRAM,
  оставляет движку меньше памяти, и цифры описывают уже другой конфиг.
- `basalt/start-basalt-nvfp4-dq6k-256k-reason-xhigh-opt.bat` — lossless-вариант:
  `route-tail-skip`, `route-prior` и `relaxed-drafting` выключены. Сам `route-tail-skip` —
  lossy.
- Движок и модели лежат вне репозитория, в `C:\Basalt\`. Логи, кэши и токен-тоталы пишутся в
  `logs/`; он в `.gitignore` и не коммитится.

## Быстрый старт

Общие DLL CUDA 13 находятся в `C:\Basalt\cuda13\bin`. Лаунчеры и A/B-стенд добавляют этот
каталог в `PATH` только для своих процессов. Для ручного запуска движка или
`basalt-bench.exe` выполните в окне `cmd.exe`:

```bat
set "PATH=C:\Basalt\cuda13\bin;%PATH%"
cd /d "C:\Basalt\basalt-v0.7.3-windows-x64"
```

С версии 0.7.2 без явного `max-running` открывается один слот. В конфигах с
явным значением число слотов не меняется.

```text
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

Подробности по каждому скрипту, замеры и оговорки — в `basalt/BAT_NOTES.md`.
