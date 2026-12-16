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

# uninstall.sh — remove what install.sh put in place.  Programs you saved
# elsewhere are not touched.

DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
rm -rf "$DATA/xrpos"
rm -f "$HOME/.local/bin/xrpstudio" \
      "$DATA/applications/xrpstudio.desktop" \
      "$DATA/icons/hicolor/256x256/apps/xrpstudio.png"
command -v update-desktop-database >/dev/null && update-desktop-database "$DATA/applications" 2>/dev/null
echo "XRP Studio is removed."
