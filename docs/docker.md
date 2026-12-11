# Запуск в Docker, продакшен-деплой и безопасность

Нужны работающий Docker Engine с Compose (`docker compose` или `docker-compose`) и доступ к сети при первой сборке образа.

## 1. Локальный запуск (только loopback `127.0.0.1:8765`)

Без весов TabPFN (работают загрузка XLSX, рейтинг Топ-15 и график утонения −12%):

```sh
./compose.sh up -d --build
```

С локальными весами TabPFN v2 (полный режим с классификацией):

```sh
NKT_MODELS_DIR=./.local-models ./compose.sh -f compose.yaml -f compose.models.yaml up -d --build
```

При первом развёртывании скачайте [официальные веса TabPFN v2](https://huggingface.co/Prior-Labs/TabPFN-v2-clf) (учитывая [лицензию](https://huggingface.co/Prior-Labs/TabPFN-v2-clf/blob/main/LICENSE.txt)):

```sh
mkdir -p ./.local-models
curl -L --fail -o ./.local-models/tabpfn-v2-classifier.ckpt \
  https://huggingface.co/Prior-Labs/TabPFN-v2-clf/resolve/main/tabpfn-v2-classifier-v2_default.ckpt
```

Веса и `input-data/NKT case.xlsx` монтируются в режиме `read_only`, не копируются в образ и проверяются по SHA-256. Во время работы скачивание отключено (`HF_HUB_OFFLINE=1`). Первый запрос на классификацию прогревает модель в RAM (~3–4 мин на CPU), все последующие запросы отвечают за ~1 секунду.

## 2. Продакшен-деплой на VPS с HTTPS (Caddy)

Рекомендуемая конфигурация VM (Ubuntu 22.04 / 24.04 x86_64): **4 vCPU · 4–8 ГБ RAM · 25 ГБ NVMe** (минимум: 2 vCPU / 4 ГБ RAM).

1. Закройте лишние порты и включите защиту SSH/SYN-flood на виртуалке (скрипт автоматически определяет активный порт SSH, чтобы не разорвать сессию):

```sh
sudo bash deploy/harden-vm.sh
```

2. Поднимите продакшен-стек с автоматическим HTTPS через Caddy:

```sh
NKT_DOMAIN=w-nasos.duckdns.org NKT_MODELS_DIR=./.local-models \
  ./compose.sh -f compose.yaml -f compose.models.yaml -f compose.prod.yaml up -d --build
```

## 3. Архитектура контейнеров и встроенные меры защиты

- **Изоляция образа:** multi-stage сборка (`node:22-bookworm-slim` → `python:3.11-slim-bookworm`). Через строгий `.dockerignore` в контейнер попадают только 14 продакшен-модулей `nkt_agent/` и собранный `web/dist/` (без `.map`, тестов, доков и исследовательских скриптов).
- **Минимальные права:** non-root пользователь, `read_only: true` ФС, `tmpfs: /tmp`, `no-new-privileges:true`, `cap_drop: ALL`, лимиты `mem_limit: 3g` и `pids_limit: 128` для `web` (`256m` для `caddy`).
- **Сеть и порты:** бэкенд `web:8765` привязан к `127.0.0.1` и внутренней сети Docker; наружу в `compose.prod.yaml` смотрит только Caddy (`80/tcp`, `443/tcp`, `443/udp`).
- **Защита HTTP/API (`Caddyfile` + `web_server.py`):**
  - активны только `POST /api/catalog` и `POST /api/classify?row=N`; все служебные пути (`/docs`, `/redoc`, `/openapi.json`, `/.env`, `/.git`, `*.map`, directory listing) возвращают `404`;
  - скрыт заголовок `Server`, выставлены `HSTS`, `CSP`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`;
  - строгий контроль `Host` / `Origin` (`NKT_ALLOWED_ORIGINS`), валидация ZIP magic bytes, защита от Zip Slip и zip-бомб (`<= 20 МБ` сжатый / `<= 100 МБ` распакованный / `<= 200` файлов);
  - встроенный per-IP rate limiter (`300 req/мин` статика, `20 req/мин` `/api/catalog` и `/api/classify`) + семафоры одновременной обработки (`4` слота) + таймаут сокета `30с` от Slowloris.
