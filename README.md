# Прогноз НКТ (`w-corrosive`)

Автономный веб-сервис для прогнозирования коррозии и остаточного ресурса насосно-компрессорных труб (НКТ). Принимает выгрузку Excel (`.xlsx`), автоматически строит рейтинг **Топ-15 труб в зоне риска**, интерактивный график утонения стенки до критического порога **−12%** (`0,88 × s₀`) и запускает локальный табличный трансформер **TabPFN v2**.

### Ключевые особенности текущей версии
- **Каузальный классификатор TabPFN v2 (без утечек из будущего):** обучен на 32 признаках (без `ННО текущ., сут` и без пост-осмотровых полей) с физически-ограниченной синтетикой строго внутри `train` (`851` реальных + `149` синтетических строк = `1 000`, `0` нарушений инвариантов).
- **Связка метрик:** главная метрика отбора модели — **`PR-AUC (AP) = 0,8529`**, рабочий порог `0 / 1` (`0,263`) откалиброван на групповых OOF по **`F1 = 75,61%`** (`Recall = 81,58%`, `Precision = 70,45%`, `Accuracy = 85,90%`).
- **Физико-аналоговая модель утонения:** k-NN поиск ближайших скважин-аналогов по 9 параметрам среды (исключая целевую скважину), расчёт на **90 / 180 / 365 суток** и срок до критического порога **−12%**.
- **Защита продакшена:** отключены source maps (`sourcemap: false`), убраны отладочные маршруты (`/docs`, `/api/search`, `/api/scenario`), включены Security Headers (`CSP`, `X-Frame-Options`, `HSTS`), проверка ZIP/Zip Slip, rate/concurrency limiting и скрипт харденинга VM (`deploy/harden-vm.sh`).
- **Кэш сессии:** загруженный каталог, выбранная НКТ, посчитанные метрики и `.xlsx` сохраняются в `sessionStorage + IndexedDB` с автоочисткой (закрытие вкладки / TTL 2 ч / кнопка «Сбросить кэш»).

> Сценарий толщины строится по скоростям похожих скважин и является инженерным ориентиром, а не подтверждённой датой отказа. Скор классификатора не трактуется как вероятность будущей аварии.

## Быстрый запуск в Docker (локально)

Нужны Docker Engine и Docker Compose. В корне проекта:

```sh
NKT_MODELS_DIR=./.local-models ./compose.sh -f compose.yaml -f compose.models.yaml up -d --build
```

Откройте [http://127.0.0.1:8765/](http://127.0.0.1:8765/). Без `compose.models.yaml` (`./compose.sh up -d --build`) работают загрузка и график, а классификация TabPFN требует локального файла весов `tabpfn-v2-classifier.ckpt`.

## Продакшен-деплой с HTTPS (Caddy + харденинг VM)

```sh
sudo bash deploy/harden-vm.sh
NKT_DOMAIN=w-nasos.duckdns.org NKT_MODELS_DIR=./.local-models \
  ./compose.sh -f compose.yaml -f compose.models.yaml -f compose.prod.yaml up -d --build
```

Подробности по весам, портам, лимитам и безопасности — в [docs/docker.md](docs/docker.md).

## Локальный запуск без Docker (macOS / Linux)

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm ci --prefix web
npm run build --prefix web
.venv/bin/python -m nkt_agent.web_server
```

Для запуска TabPFN без Docker создайте отдельное окружение Python 3.11: [docs/tabpfn-setup.md](docs/tabpfn-setup.md).

## Тесты и проверки

```sh
npm test --prefix web
.venv/bin/python -X utf8 -m unittest \
  tests/test_thinning.py tests/test_web_server.py tests/test_web_classifier.py \
  tests/test_anchor_and_synthetic.py tests/test_validation.py \
  tests/test_classification.py tests/test_analysis.py tests/test_facts.py tests/test_predict.py
```

## Документация

- [Команда](docs/TEAM.md) · [Прогресс](docs/progress.md) · [Тикеты](docs/tickets.md) · [Техническое задание](docs/technical-specification.md)
- [Docker, продакшен и безопасность](docs/docker.md) · [Установка TabPFN](docs/tabpfn-setup.md)
- [Модель утонения (порог −12%)](docs/well-thinning-model.md) · [Формулы и параметры](docs/corrosion-formulas-and-parameters.md)
- [Исследование данных](docs/data-research.md) · [Протокол валидации](docs/data-validation.md) · [Отчёт по классификации](docs/classification.md)
- [Материалы и сверка](docs/materials/README.md) · [Контент презентации](PRESENTATION_CONTENT.md)
