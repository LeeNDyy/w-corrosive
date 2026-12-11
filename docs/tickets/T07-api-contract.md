# T07. Контракт данных и API

**Статус:** в работе  
**Зависимости:** [T04](T04-classification.md), [T05](T05-regression.md), [T06](T06-modeling-and-graphs.md)  
**Ответственный:** backend-разработчик

Согласовать и защитить контракт входных/выходных данных и HTTP API веб-приложения.

**Критерии приёмки:** контракт API, ограничения безопасности и Docker-развёртывание описаны, проверены тестами и согласованы командой.

## Актуальный контракт API (11 декабря 2026)

В продакшене оставлены строго **два** POST-маршрута (неиспользуемые `/api/search` и `/api/scenario` удалены):

1. **`POST /api/catalog`** (`Content-Type: application/octet-stream`, тело — `.xlsx` до 20 МБ)
   - Возвращает `{ "records": [...] }` — список всех записей книги с параметрами, флагом `corrosionObserved` и объектом `forecast` (`current`, `rate`, `limit`, `criticalThinningPercent: 12`, `daysToLimit`, `referenceRates`, сценарии на `90 / 180 / 365` сут).
2. **`POST /api/classify?row=N`** (`Content-Type: application/octet-stream`, тело — `.xlsx`, `2 <= N <= 10000`)
   - Извлекает только признаки одной строки (без целевых полей и без обучения на пользовательском файле) и вызывает изолированный процесс `TabPFN v2` (`causal_t03_physics_synth`: без `ННО`, `851` реал. + `149` физ.-синт. строк).
   - Возвращает `model`, `training_mode`, `score`, `class`, `threshold`, `primary_metric: "PR-AUC (AP)"`, `threshold_metric: "F1"`, `oof_pr_auc`, `oof_f1`, `oof_precision`, `oof_recall`, `oof_roc_auc`, `critical_thinning_percent: 12`, `training_well_group`.

## Защита и развёртывание

- Валидация ZIP magic bytes (`PK\x03\x04`), защита от Zip Slip, zip-бомб (`<= 100 МБ`, `<= 200` файлов) и oversized XML-листов (`<= 10 000 × 200`).
- Строгая проверка `Host` / `Origin` (`NKT_ALLOWED_ORIGINS`), скрытие заголовка `Server`, Security Headers (`CSP`, `HSTS`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`), блокировка `/docs`, `/redoc`, `/openapi.json`, `/.env`, `/.git`, `*.map` и directory listing (`404`), запрет `PUT/DELETE/PATCH/OPTIONS/TRACE` (`405`).
- Per-IP rate limiting (`300 req/мин` статика, `20 req/мин` на `/api/catalog` и `/api/classify`), семафоры одновременной обработки (`4` слота) и таймаут сокета `30с`.
- Контейнеризация: `compose.yaml` + `compose.models.yaml` + `compose.prod.yaml` (`Caddyfile`, `mem_limit`, `pids_limit`, non-root, `read_only` ФС) и [deploy/harden-vm.sh](../../deploy/harden-vm.sh). Подробности: [docker.md](../docker.md).
