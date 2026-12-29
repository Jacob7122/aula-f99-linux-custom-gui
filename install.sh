#!/bin/sh
# Installs F99 Control for the current user. Uninstall: ./install.sh --remove (keeps profiles and backups)
set -eu
cd "$(dirname "$0")"
LIB="$HOME/.local/lib/aula-f99"; BIN="$HOME/.local/bin/aula-f99"
APP="$HOME/.local/share/applications/aula-f99.desktop"; ICON="$HOME/.local/share/icons/hicolor/scalable/apps/aula-f99.svg"
[ "${1:-}" = --remove ] || python3 -c 'import PySide6, numpy' || { echo "Needs: sudo pacman -S pyside6 python-numpy"; exit 1; }
rm -rf "$LIB/aulaf99" "$LIB/packaging"; rm -f "$BIN" "$APP" "$ICON"
[ "${1:-}" = --remove ] && { rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/aula-f99.desktop"; echo "Removed."; exit 0; }
mkdir -p "$LIB" "$(dirname "$BIN")" "$(dirname "$APP")" "$(dirname "$ICON")"
cp -r aulaf99 packaging "$LIB/"
find "$LIB" -name __pycache__ -type d -prune -exec rm -rf {} +
python3 -B - "$LIB" "$BIN" "$APP" <<'PY'
import shlex, sys
sys.path.insert(0, ".")
from aulaf99.ui.page_more import desktop_quote
lib, bin_, app = sys.argv[1:]
open(bin_, "w").write(f'#!/bin/sh\nPYTHONPATH={shlex.quote(lib)} exec python3 -m aulaf99 "$@"\n')
open(app, "w").write(open("packaging/aula-f99.desktop").read().replace("@BIN@", desktop_quote(bin_)))
PY
chmod 755 "$BIN"; cp packaging/aula-f99.svg "$ICON"
ls /etc/udev/rules.d/70-aula-f99.rules >/dev/null 2>&1 || echo "Also run: sudo install -m644 '$LIB/packaging/70-aula-f99.rules' /etc/udev/rules.d/ and replug the keyboard"
echo "Installed. Start 'F99 Control' from the menu or run $BIN"
