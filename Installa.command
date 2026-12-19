#!/bin/zsh
# Installa Advanced Metronome su questo Mac: prepara Python, crea l'app in questa cartella
# e un collegamento sulla Scrivania. Si può rilanciare quando si vuole (per esempio dopo un aggiornamento).
set -e
APP_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$APP_DIR"
export PATH="$HOME/.local/bin:$PATH"

if ! command -v uv >/dev/null 2>&1; then
  echo "Installo uv, il programma che gestisce Python per l'app…"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
UV="$(command -v uv)"

echo "Preparo le librerie Python (la prima volta ci vuole qualche minuto)…"
"$UV" sync --no-dev --quiet
mkdir -p Libreria/Pad Libreria/Set Libreria/Rudimenti logs

NOME="Advanced Metronome"
APP="$APP_DIR/$NOME.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

cat > "$APP/Contents/MacOS/$NOME" <<EOS
#!/bin/zsh
# Avvia $NOME in una finestra nativa (server locale + interfaccia).
APP_DIR="$APP_DIR"
export PATH="\$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
mkdir -p "\$APP_DIR/logs"
cd "\$APP_DIR" || exit 1
exec "$UV" run --quiet --no-dev python app/finestra.py >> "\$APP_DIR/logs/app.log" 2>&1
EOS
chmod +x "$APP/Contents/MacOS/$NOME"

cat > "$APP/Contents/Info.plist" <<EOS
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>$NOME</string>
  <key>CFBundleDisplayName</key><string>$NOME</string>
  <key>CFBundleIdentifier</key><string>local.advanced-metronome</string>
  <key>CFBundleExecutable</key><string>$NOME</string>
  <key>CFBundleIconFile</key><string>icona</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>0.1</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSMicrophoneUsageDescription</key><string>Il microfono serve a sentire i colpi sul pad e misurarne la precisione.</string>
</dict></plist>
EOS

# Icona: dal PNG a 1024 px al formato .icns del Mac
SET="$(mktemp -d)/icona.iconset"
mkdir -p "$SET"
for n in 16 32 128 256 512; do
  sips -z $n $n app/static/icona_1024.png --out "$SET/icon_${n}x${n}.png" >/dev/null
  sips -z $((n*2)) $((n*2)) app/static/icona_1024.png --out "$SET/icon_${n}x${n}@2x.png" >/dev/null
done
iconutil -c icns "$SET" -o "$APP/Contents/Resources/icona.icns"
touch "$APP"

ln -sfn "$APP" "$HOME/Desktop/$NOME.app"
echo ""
echo "Fatto. Apri «$NOME» dalla Scrivania (o da questa cartella)."
echo "Se il Mac chiede se accettare connessioni in entrata, rispondi Consenti: serve per aprire l'app dall'iPad."
open "$APP"
