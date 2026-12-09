# w-corrosive

Тестовый проект для анализа данных скважин и оценки коррозии насосно-компрессорных труб (НКТ). Цель — помочь заранее выявлять риск коррозии и оценивать её скорость на основе данных об оборудовании, условиях эксплуатации и составе среды.

Консольный прототип анализирует книгу Excel, классифицирует её записи, оценивает регрессию скорости и рассчитывает сценарии утонения. Веб-интерфейс с графиками для горизонтов 3, 6 и 12 месяцев запланирован.

**Стек:** Python для обработки данных и моделей; React для будущего веб-интерфейса.

Инструкции по режимам и проверкам доступны в [документации анализа](docs/console-analysis.md), [отчёте по классификации](docs/classification.md) и [тикете регрессии](docs/tickets/T05-regression.md). Состояние работы зафиксировано в [списке тикетов](docs/tickets.md) и [журнале прогресса](docs/progress.md).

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
