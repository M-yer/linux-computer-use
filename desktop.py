"""Drive the real GNOME Wayland desktop through Mutter's RemoteDesktop + ScreenCast D-Bus APIs.

Mutter ends the session when this process's D-Bus connection closes, so one Desktop
object must live for as long as control is needed.
"""
import os
import threading
import time

# MCP hosts may launch us with a scrubbed environment; D-Bus and PipeWire need these.
os.environ.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
os.environ.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path={os.environ['XDG_RUNTIME_DIR']}/bus")

import gi  # noqa: E402

gi.require_version("Gst", "1.0")
gi.require_version("GstApp", "1.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gst, GstApp  # noqa: E402,F401  GstApp adds appsink methods
from PIL import Image  # noqa: E402

Gst.init(None)

RD = "org.gnome.Mutter.RemoteDesktop"
SC = "org.gnome.Mutter.ScreenCast"

BTN = {"left": 0x110, "right": 0x111, "middle": 0x112}  # linux/input-event-codes.h

ALIASES = {
    "ctrl": "Control_L", "control": "Control_L", "shift": "Shift_L", "alt": "Alt_L",
    "super": "Super_L", "meta": "Super_L", "win": "Super_L", "cmd": "Super_L",
    "enter": "Return", "return": "Return", "esc": "Escape", "escape": "Escape",
    "tab": "Tab", "space": "space", "backspace": "BackSpace", "delete": "Delete", "del": "Delete",
    "up": "Up", "down": "Down", "left": "Left", "right": "Right",
    "home": "Home", "end": "End", "pageup": "Page_Up", "page_up": "Page_Up",
    "pagedown": "Page_Down", "page_down": "Page_Down", "insert": "Insert",
}


def keysym(name: str) -> int:
    sym = Gdk.keyval_from_name(ALIASES.get(name.lower(), name))
    if not sym and len(name) == 1:
        sym = Gdk.unicode_to_keyval(ord(name))
    if not sym:
        raise ValueError(f"unknown key: {name}")
    return sym


def primary_connector(bus) -> str:
    state = bus.call_sync("org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig",
                          "org.gnome.Mutter.DisplayConfig", "GetCurrentState", None, None,
                          Gio.DBusCallFlags.NONE, -1, None).unpack()
    logical = state[2]
    for _x, _y, _scale, _transform, is_primary, monitors, _props in logical:
        if is_primary:
            return monitors[0][0]
    return logical[0][5][0][0]


class Desktop:
    def __init__(self, connector: str | None = None):
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.connector = connector or primary_connector(self.bus)

        self.rd = self._call(RD, "/org/gnome/Mutter/RemoteDesktop", RD, "CreateSession")[0]
        rd_id = self._prop(RD, self.rd, RD + ".Session", "SessionId")
        sc = self._call(SC, "/org/gnome/Mutter/ScreenCast", SC, "CreateSession",
                        GLib.Variant("(a{sv})", ({"remote-desktop-session-id": GLib.Variant("s", rd_id)},)))[0]
        # cursor-mode 1 = embedded, so screenshots show where the pointer is
        self.stream = self._call(SC, sc, SC + ".Session", "RecordMonitor",
                                 GLib.Variant("(sa{sv})", (self.connector, {"cursor-mode": GLib.Variant("u", 1)})))[0]

        node = {}
        loop = GLib.MainLoop()

        def on_added(*args):
            node["id"] = args[5][0]
            loop.quit()

        sub = self.bus.signal_subscribe(SC, SC + ".Stream", "PipeWireStreamAdded", self.stream,
                                        None, Gio.DBusSignalFlags.NONE, on_added)
        self._call(RD, self.rd, RD + ".Session", "Start")
        GLib.timeout_add_seconds(10, loop.quit)
        loop.run()
        self.bus.signal_unsubscribe(sub)
        if "id" not in node:
            raise RuntimeError("Mutter never announced the PipeWire stream")
        self.node = node["id"]

        self.pipeline = Gst.parse_launch(
            f"pipewiresrc path={node['id']} always-copy=true ! videoconvert ! "
            "video/x-raw,format=RGB ! appsink name=sink max-buffers=1 drop=true sync=false")
        self.sink = self.pipeline.get_by_name("sink")
        self.pipeline.set_state(Gst.State.PLAYING)
        self._lock = threading.Lock()
        self._last = None
        img = self.screenshot(timeout=5)
        self.width, self.height = img.size

    def _call(self, dest, path, iface, method, params=None):
        return self.bus.call_sync(dest, path, iface, method, params, None,
                                  Gio.DBusCallFlags.NONE, -1, None).unpack()

    def _prop(self, dest, path, iface, name):
        return self._call(dest, path, "org.freedesktop.DBus.Properties", "Get",
                          GLib.Variant("(ss)", (iface, name)))[0]

    def _rd(self, method, fmt, *args):
        # Fire-and-forget: turns the pointer orange via the claude-cursor@mayer shell extension;
        # silently does nothing when the extension isn't loaded.
        self.bus.call("org.mayer.ClaudeCursor", "/org/mayer/ClaudeCursor", "org.mayer.ClaudeCursor",
                      "Ping", None, None, Gio.DBusCallFlags.NO_AUTO_START, -1, None, None)
        self._call(RD, self.rd, RD + ".Session", method, GLib.Variant(fmt, args))

    def shell(self, method, fmt=None, *args):
        """Call the claude-cursor@mayer extension (windows, workspaces, clipboard)."""
        try:
            return self._call("org.mayer.ClaudeCursor", "/org/mayer/ClaudeCursor", "org.mayer.ClaudeCursor",
                              method, GLib.Variant(fmt, args) if fmt else None)
        except GLib.Error as e:
            raise RuntimeError("claude-cursor@mayer GNOME extension is not loaded; log out and back in once") from e

    def screenshot(self, timeout: float = 1.0) -> Image.Image:
        """Latest frame. Mutter only sends frames on damage, so a quiet screen keeps the last one."""
        with self._lock:
            sample = self.sink.try_pull_sample(int(timeout * Gst.SECOND))
            if sample is not None:
                s = sample.get_caps().get_structure(0)
                w, h = s.get_value("width"), s.get_value("height")
                buf = sample.get_buffer()
                ok, info = buf.map(Gst.MapFlags.READ)
                stride = len(info.data) // h
                self._last = Image.frombuffer("RGB", (w, h), bytes(info.data), "raw", "RGB", stride, 1)
                buf.unmap(info)
            if self._last is None:
                raise RuntimeError("no frame from screencast")
            return self._last.copy()

    def move(self, x: float, y: float):
        self._rd("NotifyPointerMotionAbsolute", "(sdd)", self.stream, float(x), float(y))

    def button(self, name: str, pressed: bool):
        self._rd("NotifyPointerButton", "(ib)", BTN[name], pressed)

    def click(self, x, y, button="left", count=1):
        self.move(x, y)
        time.sleep(0.03)
        for _ in range(count):
            self.button(button, True)
            self.button(button, False)
            time.sleep(0.06)

    def drag(self, x1, y1, x2, y2, button="left", steps=20):
        self.move(x1, y1)
        time.sleep(0.05)
        self.button(button, True)
        for i in range(1, steps + 1):
            self.move(x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps)
            time.sleep(0.015)
        self.button(button, False)

    def scroll(self, x, y, dx=0, dy=0):
        """dx/dy in wheel clicks; positive dy scrolls down."""
        self.move(x, y)
        if dy:
            self._rd("NotifyPointerAxisDiscrete", "(ui)", 0, int(dy))
        if dx:
            self._rd("NotifyPointerAxisDiscrete", "(ui)", 1, int(dx))

    def key_state(self, sym: int, pressed: bool):
        self._rd("NotifyKeyboardKeysym", "(ub)", sym, pressed)

    def key(self, combo: str):
        """xdotool-style chord such as 'ctrl+shift+t' or 'Return'."""
        syms = [keysym(k) for k in combo.split("+") if k]
        for s in syms:
            self.key_state(s, True)
        for s in reversed(syms):
            self.key_state(s, False)

    def type(self, text: str):
        for ch in text:
            sym = 0xFF0D if ch == "\n" else 0xFF09 if ch == "\t" else Gdk.unicode_to_keyval(ord(ch))
            self.key_state(sym, True)
            self.key_state(sym, False)
            time.sleep(0.008)

    def close(self):
        self.pipeline.set_state(Gst.State.NULL)
        try:
            self._call(RD, self.rd, RD + ".Session", "Stop")
        except GLib.Error:
            pass
