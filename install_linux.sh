#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$PROJECT_ROOT/.venv"
PYTHON="$VENV/bin/python"
ENABLE_AUTOSTART="${1:-}"

python3 -m venv "$VENV"
"$PYTHON" -m pip install --upgrade "$PROJECT_ROOT"

DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
APPLICATIONS="$DATA_HOME/applications"
mkdir -p "$APPLICATIONS"
cat > "$APPLICATIONS/lumitray.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=LumiTray
Comment=Privacy-preserving automatic laptop brightness
Exec=$PYTHON -m lumitray tray
Terminal=false
Categories=Utility;
EOF

if [[ "$ENABLE_AUTOSTART" == "--enable-autostart" ]]; then
    CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
    mkdir -p "$CONFIG_HOME/autostart"
    cp "$APPLICATIONS/lumitray.desktop" "$CONFIG_HOME/autostart/lumitray.desktop"
fi

printf 'LumiTray installed successfully.\n'
printf 'Start with: %s -m lumitray tray\n' "$PYTHON"
printf 'Install brightnessctl and ensure your user can control the backlight.\n'
