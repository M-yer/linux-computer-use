# linux-computer-use

Claude-style computer use for the **real GNOME Wayland desktop**: screenshots, mouse, keyboard, every window on every workspace, and the clipboard, exposed to Claude Code (or any MCP client) as an MCP server.

No X11, no `xdotool`/`ydotool`, no root, no portal popups. It talks to Mutter's own `org.gnome.Mutter.RemoteDesktop` and `org.gnome.Mutter.ScreenCast` D-Bus APIs (the ones GNOME Remote Desktop uses) and reads frames from the PipeWire stream with GStreamer.

While Claude is acting, the pointer turns **orange**, and it switches back 3 s after the last action.

## Tools

| Tool | What it does |
|---|---|
| `screenshot` | Current workspace, scaled to 1280 px wide. All coordinates use this space. |
| `zoom` | Full-resolution crop of a region, for small text |
| `click` | Left/right/middle, single or double |
| `move_mouse` | Hover |
| `mouse_button` | Raw button down/up |
| `drag` | Press, move, release |
| `scroll` | Up/down/left/right |
| `type_text` | Any Unicode text |
| `key` | Chords, xdotool style: `ctrl+shift+t`, `super`, `alt+Tab` |
| `hold_key` | Hold a key for N seconds |
| `list_windows` | All windows on all workspaces (id, title, app, workspace, geometry)\* |
| `focus_window` | Raise a window and jump to its workspace\* |
| `switch_workspace` | Go to workspace N |
| `get_clipboard` / `set_clipboard` | Clipboard text\* |

Action tools return a screenshot by default; pass `screenshot: false` to save tokens when chaining actions.

\* Needs the bundled GNOME Shell extension.

## Requirements

- GNOME Shell 50 on Wayland (Fedora 44 tested). Older GNOME probably works after bumping `shell-version` in `metadata.json`.
- Python 3.11+ with PyGObject, GStreamer 1.x + `pipewiresrc` (preinstalled on Fedora Workstation)
- `pip install mcp pillow`

## Install

```bash
git clone https://github.com/M-yer/linux-computer-use
cd linux-computer-use
./install.sh
```

Then **log out and back in once**: GNOME Shell on Wayland only discovers new extensions at login. Mouse, keyboard and screenshots work even before that.

Optional: auto-approve the tools in Claude Code by adding `"mcp__linux-desktop"` to `permissions.allow` in `~/.claude/settings.json`.

## Notes

- Controls the primary monitor's current workspace. Claude switches workspaces to act on other ones.
- GNOME shows its screen-sharing indicator while a session is open. That's Mutter telling you the desktop is being controlled.
- `python3 demo.py` runs a scripted demo on your desktop and records it to `demo.mp4`.
- This is real control of your real session: anything you can do, the agent can do. Interrupt Claude (Esc) to stop it.

## License

MIT
