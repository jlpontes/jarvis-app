#!/bin/bash
# Compila o mini-app de avisos. Uso: build_notifier.sh DESTINO.app PORTA
#
# Só recompila se algo mudou: a permissão de notificações do macOS está ligada à assinatura do
# app, e uma assinatura nova pode fazer o sistema perguntar de novo.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
target="$1"
port="$2"
icon="$here/../../web/public/pwa-512.png"

stamp="$(cat "$0" "$here/avisos.applescript" "$icon" <(echo "$port") | shasum -a 256 | cut -d' ' -f1)"
if [ -d "$target" ] && [ "$(cat "$target.versao" 2>/dev/null)" = "$stamp" ]; then
  exit 0
fi

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
sed "s/__PORTA__/$port/" "$here/avisos.applescript" >"$work/avisos.applescript"
osacompile -o "$work/Jarvis.app" "$work/avisos.applescript"

mkdir "$work/icone.iconset"
for size in 16 32 128 256 512; do
  sips -z $size $size "$icon" --out "$work/icone.iconset/icon_${size}x${size}.png" >/dev/null
done
iconutil -c icns "$work/icone.iconset" -o "$work/Jarvis.app/Contents/Resources/applet.icns"
rm -f "$work/Jarvis.app/Contents/Resources/Assets.car" # tem o ícone padrão, que ganharia do nosso

plist="$work/Jarvis.app/Contents/Info.plist"
plutil -remove CFBundleIconName "$plist" 2>/dev/null || true
plutil -replace CFBundleIdentifier -string br.jarvis.avisos "$plist"
plutil -replace LSUIElement -bool true "$plist" # sem ícone no Dock
codesign --force --sign - "$work/Jarvis.app" 2>/dev/null

rm -rf "$target"
cp -R "$work/Jarvis.app" "$target"
echo "$stamp" >"$target.versao"
