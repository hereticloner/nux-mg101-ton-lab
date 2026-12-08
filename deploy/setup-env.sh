#!/bin/sh
# Run on the server, from ~/nux-tone-app. Writes .env without printing the key.
set -eu
APP_DIR=${APP_DIR:-~/nux-tone-app}
HOST_DATA=${HOST_DATA:-/DATA/AppData/hermes}

KEY=$(docker run --rm -v "$HOST_DATA":/h:ro alpine sh -c "grep -m1 '^OPENCODE_GO_API_KEY=' /h/.env | cut -d= -f2- | tr -d '\"'")
if [ -z "$KEY" ]; then
  echo "OpenCode Go anahtari bulunamadi: $HOST_DATA/.env" >&2
  exit 1
fi

PASS=${1:-$(openssl rand -hex 8)}
cat > "$APP_DIR/.env" <<EOF
APP_USERNAME=your-username
APP_PASSWORD=$PASS
LLM_BASE_URL=https://opencode.ai/inference/go/openai/v1
LLM_API_KEY=$KEY
LLM_MODEL=beam-contributor
TZ=Europe/Istanbul
EOF
chmod 600 "$APP_DIR/.env"
echo "password=$PASS"
