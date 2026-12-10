# Локальная классификация TabPFN v2

Веб-прототип и TabPFN запускаются в отдельных Python-окружениях из-за разных зависимостей. Основной сайт работает с Python 3.12; TabPFN требует Python 3.11 и локальные веса. Модель не скачивает веса автоматически и не отправляет данные в сеть при расчёте.

## Установка на macOS и Linux

Команды выполняются в корне проекта. Учитывайте [лицензию весов](https://huggingface.co/Prior-Labs/TabPFN-v2-clf/blob/main/LICENSE.txt).

```sh
python3.11 -m venv .venv-tabpfn
.venv-tabpfn/bin/python -m pip install -r requirements-tabpfn.txt
mkdir -p "$HOME/.local/share/w-corrosive/models"
curl -L --fail -o "$HOME/.local/share/w-corrosive/models/tabpfn-v2-classifier.ckpt" \
  https://huggingface.co/Prior-Labs/TabPFN-v2-clf/resolve/main/tabpfn-v2-classifier-v2_default.ckpt
```

Запустите сайт по [инструкции в README](../README.md#запуск-сайта). После загрузки книги и выбора НКТ нажмите «Рассчитать классификацию» в разделе аналитики.

По умолчанию сервер ищет Python в `.venv-tabpfn/bin/python`, а веса — в `~/.local/share/w-corrosive/models/tabpfn-v2-classifier.ckpt`. Если файлы расположены иначе, перед запуском сервера укажите пути через `NKT_TABPFN_PYTHON` и `NKT_TABPFN_CHECKPOINT`. Контрольная сумма весов проверяется при запуске модели.

Первый расчёт подбирает порог на обучающих группах T03 и обучает модель; на CPU это может занять несколько минут. Результат сохраняется в памяти до перезапуска сервера. Загруженная пользователем книга не используется для обучения.

## Запуск в терминале

```sh
.venv-tabpfn/bin/python -X utf8 -m nkt_agent.predict \
  --model tabpfn \
  --checkpoint "$HOME/.local/share/w-corrosive/models/tabpfn-v2-classifier.ckpt" \
  --limit 2
```

`--limit 2` можно заменить на `--all`, чтобы оценить все записи совместимой книги. Выбор метрики порога задаётся через `--objective`. Подробнее — в [отчёте по классификации](classification.md#запуск-tabpfn-v2-в-прогнозе).

## Ограничения

- Классификатор оценивает класс записи, а не вероятность будущего отказа; скор не проверен на калибровку.
- Скорости, используемые на графике, подбираются по аналогам и не являются подтверждённым физическим прогнозом. Датированный срок отказа из данных не определяется.
