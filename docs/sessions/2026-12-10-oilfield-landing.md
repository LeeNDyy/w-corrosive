# Сессия. Промысел и подсветка потока

- **Дата и участник** — 10 декабря 2026 года, Europe/Moscow. Codex.
- **Цель** — доработать анимацию, визуальный переход к подземному разрезу и указать, что по потоку можно открыть загрузку.
- **Действия** — фон промысла в сумерках свели со слоями породы через плавную маску. Поток раскрывается от горловины, отдельные капли движутся по дугам. Янтарный отблеск включается по непрозрачным участкам изображения или при фокусе с клавиатуры. На сенсорном экране доступна подсказка перехода. В разрезе пояснены запас толщины и шаги сценарного расчёта.
- **Файлы** — [главная](../../web/src/PipeScene.jsx), [анимация и интерактивность](../../web/src/OilBurst.jsx), [разрез](../../web/src/WellCutaway.jsx), [проверка работы](../../README.md#проверка-работы).
- **Проверки** — сборка Vite прошла. В Chromium проверили янтарную подсветку на силуэте W и её выключение в прозрачной области, переход через нефть и сенсорную подсказку, непрерывную геометрию трубы, клавиатуру и расчёт из исходного XLSX.
- **Дальнейшая работа** — развитие веб-интерфейса по [T08](../tickets/T08-web-interface.md).

## Фоновый ресурс

Для [панорамы промысла](../../web/public/oilfield-dusk.webp) использован встроенный ImageGen. Результат сохранён в WebP.

> Use case: photorealistic natural editorial landscape, a restrained background plate for a petroleum engineering website. Wide landscape 3:2, low camera looking toward a simple level dry oilfield at late civil twilight, calm quiet western Siberian plains, dusk with subtle warm smoky gray and muted ochre, absolutely no saturated blue. In the central 65% of the frame keep clean low-detail open hazy sky from the top to 72% of the frame, with smooth soft gradients and a few thin high clouds; this central sky is a charcoal-taupe luminance around RGB 65–85 to provide contrast behind a separate large black oil silhouette. Place small distant industrial pumpjack silhouettes with restrained amber work lights very far to the left edge and a small set of pumpjack silhouettes and work lights near the right edge, as background landscape context only, no prominent structure in center. Ground starts around the lower 23% of the composition and gently darkens toward the foreground, fine realistic stone and dry soil texture but no bright features. Filmic photographic realism, authentic restrained documentary cinematography, desaturated sepia, realistic scales and depth haze, no dramatic sun, no neon. No people, no faces, no lettering, no logo, no actual foreground tube. Horizontal full-bleed edge-to-edge atmospheric header background.
