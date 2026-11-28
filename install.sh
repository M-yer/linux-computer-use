#!/usr/bin/env bash
# Installs the GNOME extension and registers the MCP server with Claude Code.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
uuid="claude-cursor@mayer"
dest="$HOME/.local/share/gnome-shell/extensions/$uuid"

pip install --user --quiet "mcp>=1.10" pillow
rm -rf "$dest" && cp -r "$here/gnome-extension/$uuid" "$dest"
python3 - "$uuid" <<'PY'
import ast, subprocess, sys
cur = ast.literal_eval(subprocess.check_output(["gsettings", "get", "org.gnome.shell", "enabled-extensions"], text=True).replace("@as ", ""))
if sys.argv[1] not in cur:
    subprocess.check_call(["gsettings", "set", "org.gnome.shell", "enabled-extensions", str(cur + [sys.argv[1]])])
PY
claude mcp add linux-desktop --scope user -- python3 "$here/server.py" || true
echo "Done. Log out and back in once so GNOME Shell loads the extension."
