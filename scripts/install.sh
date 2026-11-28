#!/usr/bin/env bash
# Install the Cursor Usage plugin into the local xbar plugins folder (macOS).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PLUGINS_DIR="${XBAR_PLUGINS_DIR:-$HOME/Library/Application Support/xbar/plugins}"
TARGET="$PLUGINS_DIR/cursor-usage"

mkdir -p "$PLUGINS_DIR"
rm -rf "$TARGET"
mkdir -p "$TARGET"

cp -R "$ROOT/cursor_usage" "$TARGET/cursor_usage"
cp "$ROOT/plugins/cursor-usage.5m.py" "$TARGET/cursor-usage.5m.py"
chmod +x "$TARGET/cursor-usage.5m.py"

# xbar discovers plugins as executables directly under the plugins folder.
# Symlink the entry script so refresh interval stays in the filename.
ln -sfn "$TARGET/cursor-usage.5m.py" "$PLUGINS_DIR/cursor-usage.5m.py"

echo "Installed Cursor Usage xbar plugin:"
echo "  $PLUGINS_DIR/cursor-usage.5m.py"
echo "  package → $TARGET/cursor_usage"
echo
echo "Open xbar → Preferences → Refresh all (or wait up to 5 minutes)."
echo "Requires Cursor signed in on this Mac. Preview with:"
echo "  python3 \"$PLUGINS_DIR/cursor-usage.5m.py\" --demo"
