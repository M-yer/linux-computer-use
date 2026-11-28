"""MCP server: Claude-style computer use for the real GNOME Wayland desktop."""
import io
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from mcp.server.fastmcp import FastMCP, Image  # noqa: E402

from desktop import Desktop  # noqa: E402

# Screenshots are downscaled to this width; Claude reads and clicks in that space.
SHOT_WIDTH = 1280
SETTLE = 0.45

mcp = FastMCP("linux-desktop")
_desk: Desktop | None = None


def desk() -> Desktop:
    # Opened lazily so GNOME's "screen is being shared" indicator only shows once control is used.
    global _desk
    if _desk is None:
        _desk = Desktop()
    return _desk


def scale() -> float:
    return desk().width / SHOT_WIDTH


def real(x: float, y: float) -> tuple[float, float]:
    s = scale()
    return x * s, y * s


def png(img) -> Image:
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return Image(data=buf.getvalue(), format="png")


def shot() -> Image:
    time.sleep(SETTLE)
    img = desk().screenshot()
    return png(img.resize((SHOT_WIDTH, round(img.height / scale()))))


def after(screenshot: bool) -> Image | str:
    """Actions return a screenshot by default; screenshot=False saves ~1.2k tokens per step."""
    return shot() if screenshot else "ok"


@mcp.tool(structured_output=False)
def screenshot() -> Image:
    """Capture the current workspace of the primary monitor. Coordinates in every other tool use this image's pixel space."""
    return shot()


@mcp.tool(structured_output=False)
def zoom(x: int, y: int, width: int, height: int) -> Image:
    """Full-resolution crop of a region (in screenshot space) for reading small text. Coordinates in the result are NOT clickable space."""
    s = scale()
    return png(desk().screenshot().crop((round(x * s), round(y * s), round((x + width) * s), round((y + height) * s))))


@mcp.tool(structured_output=False)
def click(x: int, y: int, button: str = "left", count: int = 1, screenshot: bool = True) -> Image | str:
    """Click at (x, y) in screenshot space. button: left|right|middle. count=2 for double-click."""
    desk().click(*real(x, y), button=button, count=count)
    return after(screenshot)


@mcp.tool(structured_output=False)
def move_mouse(x: int, y: int, screenshot: bool = True) -> Image | str:
    """Move the pointer to (x, y) in screenshot space without clicking (hover)."""
    desk().move(*real(x, y))
    return after(screenshot)


@mcp.tool(structured_output=False)
def mouse_button(action: str, button: str = "left", screenshot: bool = False) -> Image | str:
    """Press or release a mouse button where the pointer is. action: down|up. For custom drags, painting, or games."""
    desk().button(button, action == "down")
    return after(screenshot)


@mcp.tool(structured_output=False)
def drag(from_x: int, from_y: int, to_x: int, to_y: int, button: str = "left", screenshot: bool = True) -> Image | str:
    """Press at (from_x, from_y), drag to (to_x, to_y), release."""
    desk().drag(*real(from_x, from_y), *real(to_x, to_y), button=button)
    return after(screenshot)


@mcp.tool(structured_output=False)
def scroll(x: int, y: int, direction: str = "down", amount: int = 3, screenshot: bool = True) -> Image | str:
    """Scroll with the pointer at (x, y). direction: up|down|left|right; amount in wheel clicks."""
    dx = {"left": -amount, "right": amount}.get(direction, 0)
    dy = {"up": -amount, "down": amount}.get(direction, 0)
    desk().scroll(*real(x, y), dx=dx, dy=dy)
    return after(screenshot)


@mcp.tool(structured_output=False)
def type_text(text: str, screenshot: bool = True) -> Image | str:
    """Type text into whatever has keyboard focus. For long text, set_clipboard + key('ctrl+v') is faster."""
    desk().type(text)
    return after(screenshot)


@mcp.tool(structured_output=False)
def key(combo: str, screenshot: bool = True) -> Image | str:
    """Press a key or chord, xdotool style: 'Return', 'ctrl+c', 'ctrl+shift+t', 'super', 'alt+Tab', 'F5'."""
    desk().key(combo)
    return after(screenshot)


@mcp.tool(structured_output=False)
def hold_key(combo: str, seconds: float, screenshot: bool = True) -> Image | str:
    """Hold a key or chord down for `seconds` (e.g. 'w' to walk in a game, 'shift' while clicking elsewhere)."""
    from desktop import keysym
    syms = [keysym(k) for k in combo.split("+") if k]
    d = desk()
    for s in syms:
        d.key_state(s, True)
    time.sleep(seconds)
    for s in reversed(syms):
        d.key_state(s, False)
    return after(screenshot)


@mcp.tool(structured_output=False)
def list_windows() -> str:
    """Every open window on every workspace: id, title, app, workspace number, focused, geometry. Needs the claude-cursor@mayer extension."""
    return desk().shell("ListWindows")[0]


@mcp.tool(structured_output=False)
def focus_window(window_id: int, screenshot: bool = True) -> Image | str:
    """Bring a window (id from list_windows) to the front, switching to its workspace."""
    if not desk().shell("FocusWindow", "(t)", window_id)[0]:
        return f"no window with id {window_id}"
    return after(screenshot)


@mcp.tool(structured_output=False)
def switch_workspace(number: int, screenshot: bool = True) -> Image | str:
    """Go to GNOME workspace `number` (1-based)."""
    d = desk()
    try:
        if not d.shell("SwitchWorkspace", "(i)", number)[0]:
            return f"workspace {number} does not exist"
    except RuntimeError:
        # Without the extension, anchor at workspace 1 and step right.
        d.key("super+Home")
        for _ in range(number - 1):
            time.sleep(0.3)
            d.key("super+Page_Down")
    return after(screenshot)


@mcp.tool(structured_output=False)
def get_clipboard() -> str:
    """Read the clipboard text."""
    return desk().shell("GetClipboard")[0]


@mcp.tool(structured_output=False)
def set_clipboard(text: str) -> str:
    """Put text on the clipboard (then key('ctrl+v') to paste it anywhere)."""
    desk().shell("SetClipboard", "(s)", text)
    return json.dumps({"ok": True, "chars": len(text)})


if __name__ == "__main__":
    mcp.run()
