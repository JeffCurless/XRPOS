#!/usr/bin/env bash
# MIT License with Commons Clause
#
# Copyright (c) 2026 Jeff Curless
#
# Required Notice: Copyright (c) 2026 Jeff Curless.
#
# This software is licensed under the MIT License, subject to the Commons Clause
# License Condition v1.0. You may use, copy, modify, and distribute this software,
# but you may not sell the software itself, offer it as a paid service, or use it
# in a product or service whose value derives substantially from the software
# without prior written permission from the copyright holder.

# install.sh — install XRP Studio, the XRPOS firmware and the student book
# for this user only.  No sudo.  Run it again to upgrade.
#
#   ~/.local/share/xrpos/       Studio, firmware/, book/
#   ~/.local/bin/xrpstudio      starts Studio
#   menu entry and icon         ~/.local/share/applications, ~/.local/share/icons

set -e
cd "$(dirname "$0")"

DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
DEST="$DATA/xrpos"
BIN="$HOME/.local/bin"
VERSION="$(cat xrpstudio/VERSION)"

if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    echo "XRP Studio needs Python 3.10 or newer (python3)." >&2
    exit 1
fi
if ! python3 -c 'import tkinter' 2>/dev/null; then
    echo "XRP Studio needs Tkinter.  On Debian, Ubuntu or Raspberry Pi OS:" >&2
    echo "    sudo apt install python3-tk" >&2
    exit 1
fi

rm -rf "$DEST"
mkdir -p "$DEST" "$BIN" "$DATA/applications" "$DATA/icons/hicolor/256x256/apps"
cp -r xrpstudio firmware book uninstall.sh "$DEST/"

cat > "$BIN/xrpstudio" <<LAUNCH
#!/bin/sh
PYTHONPATH="$DEST\${PYTHONPATH:+:\$PYTHONPATH}" exec python3 -m xrpstudio "\$@"
LAUNCH
chmod +x "$BIN/xrpstudio"

sed "s|@EXEC@|$BIN/xrpstudio|" xrpstudio.desktop > "$DATA/applications/xrpstudio.desktop"
cp xrpstudio/icon.png "$DATA/icons/hicolor/256x256/apps/xrpstudio.png"
command -v update-desktop-database >/dev/null && update-desktop-database "$DATA/applications" 2>/dev/null || true

echo "XRP Studio $VERSION is installed."
echo "  Start it from the menu (Programming), or type: xrpstudio"
echo "  Firmware: $DEST/firmware"
echo "  Book:     $DEST/book"

# Things that stop the real robot from working, but not the simulator.
if ! python3 -c 'import serial' 2>/dev/null; then
    echo ""
    echo "To use a real robot over USB, install pyserial:"
    echo "    sudo apt install python3-serial      (or: pip install --user pyserial)"
fi
if [ "$(uname)" = Linux ] && ! id -nG | grep -qw dialout; then
    echo ""
    echo "To use the robot's USB port, join the dialout group, then log out and in:"
    echo "    sudo usermod -aG dialout $USER"
fi
case ":$PATH:" in
    *":$BIN:"*) ;;
    *) echo ""; echo "Note: $BIN is not on your PATH; use the menu entry." ;;
esac
