"""MCP server: Claude-style computer use for the real GNOME Wayland desktop."""
import io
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


def shot() -> Image:
    time.sleep(SETTLE)
    img = desk().screenshot()
    img = img.resize((SHOT_WIDTH, round(img.height / scale())))
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return Image(data=buf.getvalue(), format="png")


@mcp.tool()
def screenshot() -> Image:
    """Capture the current workspace of the primary monitor. Coordinates in every other tool use this image's pixel space."""
    return shot()


@mcp.tool()
def click(x: int, y: int, button: str = "left", count: int = 1) -> Image:
    """Click at (x, y) in screenshot space. button: left|right|middle. count=2 for double-click. Returns a screenshot."""
    desk().click(*real(x, y), button=button, count=count)
    return shot()


@mcp.tool()
def move_mouse(x: int, y: int) -> Image:
    """Move the pointer to (x, y) in screenshot space without clicking (hover). Returns a screenshot."""
    desk().move(*real(x, y))
    return shot()


@mcp.tool()
def drag(from_x: int, from_y: int, to_x: int, to_y: int, button: str = "left") -> Image:
    """Press at (from_x, from_y), drag to (to_x, to_y), release. Returns a screenshot."""
    desk().drag(*real(from_x, from_y), *real(to_x, to_y), button=button)
    return shot()


@mcp.tool()
def scroll(x: int, y: int, direction: str = "down", amount: int = 3) -> Image:
    """Scroll with the pointer at (x, y). direction: up|down|left|right; amount in wheel clicks. Returns a screenshot."""
    dx = {"left": -amount, "right": amount}.get(direction, 0)
    dy = {"up": -amount, "down": amount}.get(direction, 0)
    desk().scroll(*real(x, y), dx=dx, dy=dy)
    return shot()


@mcp.tool()
def type_text(text: str) -> Image:
    """Type text into whatever has keyboard focus. Returns a screenshot."""
    desk().type(text)
    return shot()


@mcp.tool()
def key(combo: str) -> Image:
    """Press a key or chord, xdotool style: 'Return', 'ctrl+c', 'ctrl+shift+t', 'super', 'alt+Tab', 'super+Page_Down' (next workspace). Returns a screenshot."""
    desk().key(combo)
    return shot()


@mcp.tool()
def switch_workspace(number: int) -> Image:
    """Go to GNOME workspace `number` (1-based) by stepping with super+Page_Up/Down from workspace 1. Returns a screenshot."""
    d = desk()
    # GNOME 50 doesn't bind super+N by default, so anchor at workspace 1 (super+Home) and step right.
    d.key("super+Home")
    time.sleep(0.3)
    for _ in range(number - 1):
        d.key("super+Page_Down")
        time.sleep(0.3)
    return shot()


if __name__ == "__main__":
    mcp.run()
