# w-corrosive

Тестовый проект для анализа данных скважин и оценки коррозии насосно-компрессорных труб (НКТ). Цель — помочь заранее выявлять риск коррозии и оценивать её скорость на основе данных об оборудовании, условиях эксплуатации и составе среды.

Консольный прототип анализирует книгу Excel, классифицирует её записи, оценивает регрессию скорости и рассчитывает сценарии утонения. Доступен демонстрационный макет веб-интерфейса с графиком для горизонтов 3, 6 и 12 месяцев.

**Стек:** Python для обработки данных и моделей; React для будущего веб-интерфейса.

Инструкции по режимам и проверкам доступны в [документации анализа](docs/console-analysis.md), [отчёте по классификации](docs/classification.md) и [тикете регрессии](docs/tickets/T05-regression.md). Состояние работы зафиксировано в [списке тикетов](docs/tickets.md) и [журнале прогресса](docs/progress.md).

## Локальный веб-прототип

Нужны Node.js, npm и Python с зависимостями из `requirements.txt`:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm install --prefix web
npm run build --prefix web
.venv/bin/python -m nkt_agent.web_server
```

Откройте `http://127.0.0.1:8765/`. Выберите XLSX, укажите точный код скважины (например, `C04_3126` в исходной книге) и, если найдено несколько, выберите запись. Книга обрабатывается локально, не сохраняется сервером и не отправляется во внешние сервисы. После изменений интерфейса повторите сборку. Остановить сервер можно сочетанием Ctrl+C.

Для сценарной линии введите собственные порог толщины и постоянную скорость; начальная дата необязательна. Толщина из таблицы может быть паспортной и не подтверждена как текущее измерение. Условное достижение порога не является установленной датой отказа. Начало коррозии и дата отказа по исходной книге неизвестны. Значения «комб.» и пропуски не преобразуются в численную толщину.

## Запуск на macOS

Откройте Terminal. Понадобятся Git и Python 3.12. Если репозиторий уже скачан, выполните в его папке `git switch feature/t04-classification` и `git pull --ff-only`, затем начните с создания окружения.

```sh
git clone --branch feature/t04-classification https://github.com/LeeNDyy/w-corrosive.git
cd w-corrosive
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Для следующих запусков достаточно открыть папку репозитория и снова выполнить `source .venv/bin/activate`. Исходная книга уже находится в `input-data`. Переменную `book` можно заменить путём к другой книге с совместимой схемой.

```sh
book="input-data/NKT case.xlsx"

# Статистика книги
python -X utf8 -m nkt_agent "$book"

# Фактическая метка первой записи и оценка классификатора для той же записи
python -X utf8 -m nkt_agent.facts "$book" --limit 1
python -X utf8 -m nkt_agent.predict "$book" --objective defense --limit 1

# Групповая проверка регрессии записанной скорости
python -X utf8 -m nkt_agent.regression evaluate "$book"
```

Чтобы классифицировать все строки, замените `--limit 1` на `--all`. Для конкретной записи используйте `--record-id N_3756`. Режим CatBoost устанавливается дополнительно и включается флагом `--model catboost`. [Версия CatBoost на PyPI](https://pypi.org/project/catboost/1.2.10/).

```sh
python -m pip install catboost==1.2.10
python -X utf8 -m nkt_agent.predict "$book" --model catboost --features core12 --objective defense --limit 1
```

### TabPFN v2: локальный прогноз

TabPFN v2 выбран для дальнейшего исследования как отдельный режим. Он работает локально, без отправки данных и без автоматического скачивания весов во время прогноза. Нужны Python 3.11, отдельное окружение и [официальные веса классификатора v2](https://huggingface.co/Prior-Labs/TabPFN-v2-clf) (учитывайте [лицензию весов](https://huggingface.co/Prior-Labs/TabPFN-v2-clf/blob/main/LICENSE.txt)). Это отдельная среда: версии scikit-learn в ней и в основном окружении отличаются.

```sh
python3.11 -m venv .venv-tabpfn
.venv-tabpfn/bin/python -m pip install -r requirements-tabpfn.txt
mkdir -p "$HOME/.local/share/w-corrosive/models"
curl -L --fail -o "$HOME/.local/share/w-corrosive/models/tabpfn-v2-classifier.ckpt" \
  https://huggingface.co/Prior-Labs/TabPFN-v2-clf/resolve/main/tabpfn-v2-classifier-v2_default.ckpt
```

Запуск для двух записей (веса проверяются по SHA-256):

```sh
.venv-tabpfn/bin/python -X utf8 -m nkt_agent.predict \
  --model tabpfn \
  --checkpoint "$HOME/.local/share/w-corrosive/models/tabpfn-v2-classifier.ckpt" \
  --limit 2
```

`--all` обрабатывает все записи совместимой книги, а `--objective` задаёт правило выбора порога. Первый запуск обучается на разрешённой части исходной книги и может занять несколько минут на CPU. Данные и настройки, участвовавшие в обучении, не являются независимой оценкой. Скор модели не проверен на калибровку. Предварительный эксперимент и ограничения — в [отчёте](docs/classification.md#исследование-tabpfn-v2-9-декабря-2026-года).

Сценарий ниже использует условную толщину 6,1 мм, порог 5,5 мм и скорость 1,5 мм/год. Показаны приближённые горизонты 3, 6 и 12 месяцев. Результат в JSON содержит толщину на горизонте и расчётный срок до порога. Поле вероятности остаётся пустым, поскольку в книге нет датированных исходов.

```sh
for days in 90 180 365; do
  python -X utf8 -m nkt_agent.regression scenario \
    --current-mm 6.1 --limit-mm 5.5 --rate-mm-per-year 1.5 --horizon-days "$days"
done
```

Тесты запускаются из корня репозитория.

```sh
python -X utf8 -m unittest discover -s tests
```
