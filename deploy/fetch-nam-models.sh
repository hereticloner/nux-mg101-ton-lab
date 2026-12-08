#!/bin/sh
# Tone3000 capture'larini sunucuya cek (dosyalar repoya girmez).
# Kullanim: sh deploy/fetch-nam-models.sh   (deploy/nam-urls.txt duzenlenir)
set -eu
cd "$(dirname "$0")/.."
DEST=${NAM_MODELS_DIR:-/DATA/AppData/nux-tone/nam-models}
mkdir -p "$DEST"
while read -r url file; do
  case "$url" in
    ""|\#*) continue ;;
  esac
  echo "indiriyor: $file"
  curl -L --fail -o "$DEST/$file" "$url"
done < deploy/nam-urls.txt
echo "tamam: $DEST"
