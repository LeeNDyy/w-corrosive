# Сессия. Интерактивный веб-прототип

- **Дата и участник** — 9 декабря 2026 года, Europe/Moscow. Codex.
- **Цель** — добавить интерактивную трубу на главную, связать её с загрузкой XLSX и доработать график сценарного утонения.
- **Действия** — добавили пять стадий удара, анимацию коррозии и брызг, переход по букве «В», навигацию между экранами и перетаскивание XLSX. График показывает время от начала в сутках, остаточную толщину и порог. До загрузки доступен явно обозначенный пример, после загрузки используется запись из выбранной книги и введённые параметры.
- **Проверки** — сборка Vite прошла. В Chromium проверили пятый удар, переход по брызгам, навигацию с клавиатуры, обработку неверного файла и кода, реальную загрузку, расчёт на три горизонта и мобильный экран. Для `C04_3126`, записи `N_3756`, начальная толщина 5,5 мм. При пороге 4,9 мм и скорости 1,5 мм/год срок около 146 суток. Из 76 Python-тестов 75 прошли и один пропущен.
- **Дальнейшая работа** — интерфейс общения с агентом и проверка более общих сценариев моделирования. При отсутствии датированных исходов график описывает заданную траекторию утонения.
- **Файлы** — [запуск и проверка](../../README.md#проверка-работы), [компонент трубы](../../web/src/PipeScene.jsx), [график](../../web/src/ThicknessChart.jsx), [изображение трубы](../../web/public/nkt-steel.webp).

## Изображение трубы

Использован встроенный ImageGen. Прозрачный ресурс оптимизирован в WebP.

> Use case: product-mockup. Generate a photorealistic studio cutout for an industrial oilfield web interface. Show exactly one long, pristine oil-well steel tubing segment (NKT), standing perfectly vertical, isolated on genuinely transparent background. Portrait composition 2:3. Single straight narrow cylindrical pipe, center axis at exactly 50% image width, occupying 31–38% of image width and 88–95% of height. View almost front-on with a slightly elevated camera so the dark hollow circular top reads as a modest ellipse. Squared threaded steel coupling collars at top and bottom, large uninterrupted convex main body, clean silhouette. Elegant dark gunmetal and brushed olive-gray steel with sharp specular steel strips, faint cold teal rim light on right, faint soft warm reflection from upper left, subtle machining grooves and scuffs only. High-end realistic industrial catalog hero render, strong dimensional form under raking cinematic light. Entire tube visible, no background, no floor, no shadow outside object, no rust, no oil, no paint, no text, no marks, no extra objects. This asset is composited over a nearly black olive grid later.
