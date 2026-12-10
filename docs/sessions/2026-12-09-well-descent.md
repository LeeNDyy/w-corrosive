# Сессия. Главный экран и пласт

- **Дата и участник** — 9 декабря 2026 года, Europe/Moscow. Codex.
- **Цель** — собрать макет перед реализацией и уточнить визуализацию трубы, переход к загрузке и прокрутку в подземный разрез.
- **Действия** — подготовили и показали статические макеты главной, загрузки, аналитики и подземного разреза. На первом экране оставили трубу со стадиями коррозии и автоматически формирующийся поток из открытого торца. Форма W рисуется отдельной функцией Canvas. Реагируют пиксели нефти и ближайшая к ним область клика. При прокрутке открывается условный разрез с НКТ, обсадной колонной и притоком, по сторонам размещены цель и возможности проекта.
- **Результат** — загрузка и аналитика используют нейтральные тёмные панели и голубой акцент в духе референса. На главной нет меню. Выход в загрузку доступен через поток и ссылку под разрезом.
- **Проверки** — собран Vite. В Chromium проверены появление и геометрия трубы, автоматическая струя, прокрутка до разреза, нажатие по потоку мышью и касанием, Enter, загрузка XLSX и сценарий на 146 суток. Из 76 Python-тестов 75 прошли, один пропущен из-за отсутствия TabPFN.
- **Файлы** — [главная](../../web/src/PipeScene.jsx), [нефть](../../web/src/OilBurst.jsx), [разрез](../../web/src/WellCutaway.jsx), [запуск и проверка](../../README.md#локальный-веб-прототип). Слой фактуры коррозии позже удалён по [уточнению](2026-12-09-cinematic-oil.md).
- **Дальнейшая работа** — проверка сценарной визуализации с командой и развитие веб-интерфейса по [T08](../tickets/T08-web-interface.md).

## Фактура пород

Фактура создана встроенным ImageGen и сохранена как [formation.webp](../../web/public/formation.webp). Геометрия скважины, подписи и направление потока добавлены в интерфейсе.

> Use case: scientific-educational, photoreal texture for an engineering application. Generate a portrait vertical cross-section of consolidated rock layers, as if a flat freshly cut geological core wall seen straight on. Four broad near-horizontal strata: dark slate and shale with fine gray bedding above, coarse cool gray split limestone in the middle, compact dark brown sandstone below, finally a gently porous dark amber oil-bearing sandstone at the lower quarter. Real rock grain, faultless no huge stones, geological scale implied by layers. Correlated natural textures, muted low-key cool steel-blue shadows with a little warm light across the porous lower layer. Full bleed texture fills the entire portrait image. This is purely a geological background atlas onto which an engineered wellbore will be drawn in the web app. No pipes, no hole, no equipment, no people, no flowing oil drawn, no text or labels, no border.
