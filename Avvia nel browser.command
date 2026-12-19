#!/bin/zsh
# Avvio di riserva: apre Advanced Metronome nel browser invece che nella sua finestra.
# Per chiudere l'app basta chiudere questa finestra del Terminale.
APP_DIR="$(cd "$(dirname "$0")" && pwd)"
URL="http://127.0.0.1:8520"
cd "$APP_DIR" || exit 1
export PATH="$HOME/.local/bin:$PATH"
mkdir -p logs

if curl -s -o /dev/null "$URL/api/stato"; then
  echo "Advanced Metronome è già aperta: apro il browser."
  open "$URL"
  exit 0
fi

echo "Avvio di Advanced Metronome… (non chiudere questa finestra finché usi l'app)"
uv run --quiet --no-dev python app/server.py >> logs/app.log 2>&1 &
SERVER=$!
for i in {1..60}; do
  if curl -s -o /dev/null "$URL/api/stato"; then break; fi
  sleep 1
done
open "$URL"
echo "Advanced Metronome è aperta su $URL"
wait $SERVER
