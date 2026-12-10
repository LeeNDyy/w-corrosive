# w-corrosive

Прототип для анализа коррозии насосно-компрессорных труб (НКТ). Веб-интерфейс принимает совместимый Excel, позволяет выбрать НКТ и показывает сценарий изменения толщины. Отдельно можно запустить классификацию записи моделью TabPFN v2.

Сценарий толщины строится по скоростям похожих скважин. Это **не подтверждённый прогноз даты отказа**: толщина может быть паспортной, а происхождение скоростей в исходной книге требует проверки. Скор классификатора не является вероятностью будущей аварии.

## Запуск сайта

Нужны macOS или Linux, Node.js с npm и Python 3.12. Команды выполняются в корне проекта.

**macOS и Linux:**

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm ci --prefix web
npm run build --prefix web
.venv/bin/python -m nkt_agent.web_server
```

Откройте [http://127.0.0.1:8765/](http://127.0.0.1:8765/), загрузите `input-data/NKT case.xlsx` и выберите НКТ. После изменения интерфейса повторите `npm run build --prefix web`; остановка сервера — Ctrl+C.

Для кнопки классификации нужны отдельное окружение Python 3.11 и локальные веса: [установка TabPFN](docs/tabpfn-setup.md).

## Проверки

```sh
npm test --prefix web
.venv/bin/python -X utf8 -m unittest discover -s tests  # macOS и Linux
```


Для полного набора Python-тестов дополнительно нужен `catboost==1.2.10`; без него тест исследовательского модуля завершается ошибкой импорта. Тесты, которым нужен TabPFN, в основном окружении пропускаются.

## Документация

- [Состояние и прогресс](docs/progress.md) · [тикеты](docs/tickets.md) · [техническое задание](docs/technical-specification.md)
- [Классификация и результаты исследований](docs/classification.md)
- [Как рассчитывается утонение](docs/well-thinning-model.md)
- [Консольный анализ](docs/console-analysis.md) · [установка TabPFN](docs/tabpfn-setup.md)
- [Материалы и формулы](docs/materials/README.md) · [бизнес-расчёт для презентации](docs/business-and-calculator-plan.md)
