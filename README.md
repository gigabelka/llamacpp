# Basalt — локальный инференс на двух RTX 5060 Ti

Ветка `basalt` репозитория `llamacpp`: конфигурации и скрипты запуска **Basalt 0.11.0** —
самостоятельного движка (форк Strata), а не llama.cpp и не vLLM. Остальные четыре проекта
(llama.cpp, vLLM, gittensor, Strata) остались в ветке `main`.

Движок установлен вне репозитория: `C:\Basalt\basalt-v0.11.0-windows-x64\`, паки моделей лежат в
`C:\Basalt\models\`. Стенд: Ryzen 9 9950X (16c/32t), 96 ГБ DDR5, 2× RTX 5060 Ti 16 ГБ
(без NVLink/P2P), Windows 11 x64.

## Дерево

```text
.
├── CLAUDE.md            # правила для Claude Code
├── README.md            # этот файл
├── basalt/              # 13 конфигов, bench и заметки
│   ├── BAT_NOTES.md     # заметки по каждому скрипту, замеры
│   ├── bench/           # A/B-стенд, стенд качества и результаты
│   ├── scripts/         # 4 обёртки serve_reason-*.py
│   └── qwen38-flash-next-quality-research.md          # каталог доказательств и замеры качества
├── calculator/          # офлайн-калькулятор Qwen3.8-Flash-Next: страницы, исходники V2, сборка и проверки
│   ├── qwen38-flash-next-config-calculator.html      # офлайн-калькулятор конфигурации (V1)
│   └── qwen38-flash-next-config-calculator-v2.html   # V2: качество ответа только из замеров
└── logs/                # логи движка и токен-тоталы, в .gitignore
```

## Калькуляторы

Оба — офлайн, один файл, без внешних запросов; открываются напрямую в браузере. Лежат в
`calculator/` вместе с исходниками V2 и скриптами сборки и проверки.

- **V1** — `calculator/qwen38-flash-next-config-calculator.html`: сценарии запроса, профили и зависимости
  настроек; «точность кода» в нём — эвристический индекс, якоря скорости сняты на Basalt 0.7.0.
- **V2** — `calculator/qwen38-flash-next-config-calculator-v2.html`: то же семейство сценариев и профилей,
  но раздел «Качество ответа» показывает десять критериев с определениями, а число появляется только из
  подтверждённого A/B-замера на Basalt 0.7.3, когда конфигурация совпадает с измеренным плечом. Ползунок
  ничего не считает: изменённая настройка снимает число и объясняет первое несовпадение. Методика,
  источники и уровни доказательности — в [исследовании](basalt/qwen38-flash-next-quality-research.md).
  В текущей сборке нет встроенного замера качества: B0 и A/A B1 завершены, но парный B2 остановлен после сбоя GPU.

## Конфигурации

| папка | движок | модели | порт | документация |
| --- | --- | --- | --- | --- |
| `basalt/` | Basalt 0.11.0 | 13 конфигов: Qwen3.8-Flash-Next (IQ4_XS, NVFP4-DQ6_K), Qwen4-35B-A3B NVFP4, Mistral 5 Nano Preview MXFP4 и Muse Glimmer 1.5 30B NVFP4 | 8080 | [BAT_NOTES.md](basalt/BAT_NOTES.md) |

## Важно

- **Один сервер за раз.** Все конфиги хотят порт 8080 и обе карты; бенч-стенд поднимает свой
  движок, поэтому перед прогоном сервер нужно остановить.
- **Для замеров карты должны быть свободны.** Чужой сервер или LM Studio, занявший VRAM,
  оставляет движку меньше памяти, и цифры описывают уже другой конфиг.
- `basalt/qwen38-flash-next-nvfp4-dq6k-256k-reason-xhigh-opt.cmd` — lossless-вариант:
  `route-tail-skip`, `route-prior` и `relaxed-drafting` выключены. Сам `route-tail-skip` —
  lossy.
- **На Basalt 0.11.0 загрузка моделей пока не проверена.** Для отката верните строку `cd /d`
  лаунчера на каталог 0.10.0; для бенчей верните `INSTALL` в обоих скриптах, указанных в
  [BAT_NOTES.md](basalt/BAT_NOTES.md). Не возобновляйте A/B-прогон на другой версии движка.
- Движок и модели лежат вне репозитория, в `C:\Basalt\`. Логи, кэши и токен-тоталы пишутся в
  `logs/`; он в `.gitignore` и не коммитится.

## Быстрый старт

Общие DLL CUDA 13 находятся в `C:\Basalt\cuda13\bin`.
Лаунчеры и A/B-стенд добавляют этот
каталог в `PATH` только для своих процессов. Для ручного запуска движка или
`basalt-bench.exe` выполните в окне `cmd.exe`:

```bat
set "PATH=C:\Basalt\cuda13\bin;%PATH%"
cd /d "C:\Basalt\basalt-v0.11.0-windows-x64"
```

Перед первым запуском создайте отдельную среду для 0.11.0: в указанном выше каталоге
выполните `uv sync --locked --python 3.13`.

С версии 0.7.2 без явного `max-running` открывается один слот. В конфигах с
явным значением число слотов не меняется.

```text
basalt\qwen38-flash-next-iq4xs-200k-reason-no.cmd              # Basalt, пак IQ4_XS, 127.0.0.1:8080
basalt\qwen38-flash-next-iq4xs-256k-reason-no.cmd              # Basalt, IQ4_XS с окном 256k
basalt\qwen38-flash-next-iq4xs-256k-reason-low.cmd             # Basalt, то же окно, reasoning low
basalt\qwen38-flash-next-nvfp4-dq6k-256k-reason-low.cmd        # Basalt, NVFP4-DQ6_K, 256k, 4 слота, vision
basalt\qwen38-flash-next-nvfp4-dq6k-256k-reason-low-opt.cmd    # Basalt, 256k, обёртка фиксирует xhigh
basalt\qwen38-flash-next-nvfp4-dq6k-256k-reason-medium.cmd     # Basalt, то же, reasoning medium
basalt\qwen38-flash-next-nvfp4-dq6k-256k-reason-xhigh.cmd      # Basalt, то же, reasoning xhigh
basalt\qwen38-flash-next-nvfp4-dq6k-256k-reason-xhigh-opt.cmd  # Basalt, то же, 1 слот, сэмплеры 0.6/0.8, lossless
basalt\qwen4-a3b-nvfp4-500k-reason-xhigh.cmd                   # Basalt, Qwen4-35B-A3B, 500k, peer 0,1
basalt\muse-glimmer-nvfp4-512k-reason-xhigh.cmd                # Basalt, Muse Glimmer 1.5 30B, 512k, split 0,1
basalt\muse-glimmer-nvfp4-512k-reason-xhigh-t100.cmd           # Basalt, Muse Glimmer 1.5 30B, 512k, split 0,1, сэмплеры 1.0/0.95/64 зафиксированы
basalt\mistral5-nano-mxfp4-512k-reason-high.cmd                # Basalt, Mistral 5 Nano Preview, 512k, peer 0,1
basalt\mistral5-nano-mxfp4-512k-reason-high-tensor.cmd         # Basalt, 512k High, tensor 0,1, без изображений
basalt\mistral5-nano-mxfp4-512k-reason-max.cmd                 # Basalt, тот же preset; обёртка тоже фиксирует high
```

Подробности по каждому скрипту, замеры и оговорки — в `basalt/BAT_NOTES.md`.
