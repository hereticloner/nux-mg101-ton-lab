#!/bin/sh
# Run on the server, from ~/nux-tone-app.
set -eu
APP_DIR=${APP_DIR:-~/nux-tone-app}
cd "$APP_DIR"

if [ ! -f .env ]; then
  echo ".env yok; once deploy/setup-env.sh calistir" >&2
  exit 1
fi

docker build -t nux-tone-app:latest .
docker compose up -d
sleep 3
docker compose ps

docker run --rm -v /var/lib/casaos:/casaos -v "$APP_DIR":/src:ro alpine sh -c \
  'mkdir -p /casaos/apps/nux-tone && cp /src/docker-compose.yml /casaos/apps/nux-tone/docker-compose.yml'

curl -s -o /dev/null -w "health=%{http_code}\n" http://127.0.0.1:8102/api/health
