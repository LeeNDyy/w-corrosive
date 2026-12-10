#!/bin/sh
set -eu

# Запускаем контейнер с правами текущего пользователя, чтобы читать закрытые
# каталоги исходной книги и весов без расширения доступа к ним.
NKT_UID=$(id -u)
NKT_GID=$(id -g)
if [ "$NKT_UID" = 0 ]; then
    echo 'Запустите compose.sh от обычного пользователя, не от root.' >&2
    exit 1
fi
export NKT_UID NKT_GID

if docker compose version >/dev/null 2>&1; then
    exec docker compose "$@"
fi
exec docker-compose "$@"
