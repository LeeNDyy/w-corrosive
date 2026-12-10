# Сессия. Спуск до нефтяного пласта

- **Дата и участник** — 10 декабря 2026 года, Europe/Moscow. Codex.
- **Цель** — связать стартовую сцену, загрузку, график и бизнес-эффект одной трубой и убрать ручное заполнение параметров графика.
- **Интерфейс** — разделы находятся на одной странице. Нефть в форме W ведёт к загрузке, труба — к следующему разделу, навигация закреплена сверху.
- **Скорость** — для расчёта берётся медиана максимум семи ближайших скважин с доступной записанной скоростью. Из выборки исключаются все записи выбранной скважины. Для каждой скважины-аналога берётся одна ближайшая строка. Нужно минимум три общих параметра и три аналога. Расстояние основано на температуре, давлениях, дебите жидкости, обводнённости, CO₂, H₂S, pH и минерализации. Толщина, наработка и поля о повреждении не влияют на поиск аналогов.
- **Порог и дата** — порог принят за 90% исходной толщины для сравнения сценариев. Срок вычисляется по запасу толщины при постоянной скорости, начало сценария — день расчёта. Реальный допустимый минимум зависит от конкретного оборудования и условий эксплуатации. [Справочник NASA по расчёту остаточного срока](https://www.nasa.gov/wp-content/uploads/2023/06/nasa-rcmguide.pdf#page=119).
- **Проверка скорости** — при исключении целевой скважины у модели аналогов на 161 размеченной строке MAE 3,90 мм/год и R² 0,028. У общей медианы без выбранной скважины MAE 3,96 мм/год и R² −0,099. Измеряется совпадение с записанной скоростью. Для проверки календарной даты нужны датированные измерения.
- **Проверка интерфейса** — в Chrome проверены подсветка W, прокрутка по клику на трубу, переходы через верхнюю навигацию, две записи `C04_3126`, смена горизонта, общий выбор с бизнес-эффектом и прямое открытие разделов на экране шириной 320 пикселей. Сборка Vite и шесть тестов JavaScript прошли. В Python прошли 78 тестов, один пропущен без TabPFN.
- **Файлы** — [сцена](../../web/src/PipeScene.jsx), [стили](../../web/src/descent.css), [оценка скорости](../../nkt_agent/well_rate.py), [сервер](../../nkt_agent/web_server.py).
- **Дальнейшая работа** — оформление графика по [T06](../tickets/T06-modeling-and-graphs.md) и проверка сценарных порогов с владельцем оборудования.

## Фон нефтяного пласта

[Ресурс WebP](../../web/public/oil-reservoir.webp) создан встроенным ImageGen.

> Wide 3:2 photoreal cinematic environment matte for the midsection of an oil-well website. A dark underground chamber seen in an editorial geological cross-section stylization, filled in its lower two thirds by a broad pool of nearly black thick crude oil. The oil surface is convincingly heavy and viscous, smooth with low broad reflected warm-gray highlights and fine concentric dark ripples toward the edges. Horizontal stratified dark brown rock walls, thin sediment layers visible at the sides, continuing off both sides of frame. Dim diffuse amber shaft lighting, palette peat brown, warm graphite, black oil, desaturated silvery reflected highlights, no blue or purple. Smooth upper and lower edges in deep brown-black shadow to blend into adjacent strata on a site. Center of image kept quieter and darker for a web form overlay; visible oil and geology should frame it on both sides. Grounded cinematic production design, very subtle haze, premium and believable. The composition is independent of the UI; absolutely no text, objects, pipes, or logos.
