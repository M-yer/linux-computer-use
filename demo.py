"""Live demo on the real desktop, recorded to demo.mp4 from the same screencast stream."""
import math
import sys
import time
from pathlib import Path

from desktop import Desktop
from gi.repository import Gst  # version pinned by desktop.py

out = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "demo.mp4")

d = Desktop()
# keepalive-time resends the last frame on a quiet screen so the video doesn't stall
rec = Gst.parse_launch(
    f"pipewiresrc path={d.node} keepalive-time=100 do-timestamp=true ! videoconvert ! videorate ! "
    "videoscale ! video/x-raw,width=1280,height=720,framerate=30/1,format=I420 ! "
    f"openh264enc bitrate=6000000 ! h264parse ! mp4mux ! filesink location=\"{out}\"")
rec.set_state(Gst.State.PLAYING)
time.sleep(1)

W, H = d.width, d.height


def glide(x1, y1, x2, y2, secs=0.6):
    steps = int(secs * 60)
    for i in range(1, steps + 1):
        t = i / steps
        t = t * t * (3 - 2 * t)
        d.move(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
        time.sleep(secs / steps)


# 1. mouse: two circles, then a figure-eight
cx, cy, r = W / 2, H / 2, H / 4
for i in range(121):
    a = 2 * math.pi * i / 60
    d.move(cx + r * math.cos(a), cy + r * math.sin(a))
    time.sleep(0.015)
for i in range(121):
    a = 2 * math.pi * i / 120
    d.move(cx + r * 1.4 * math.sin(a), cy + r * 0.7 * math.sin(2 * a))
    time.sleep(0.015)
time.sleep(0.4)

# 2. keyboard: open the launcher, search, launch Text Editor
d.key("super")
time.sleep(1.0)
d.type("text editor")
time.sleep(1.0)
d.key("Return")
time.sleep(2.5)
# fresh tab, so an already-open editor window doesn't get typed into
d.key("ctrl+n")
time.sleep(0.8)

# 3. type into it
d.type("Hello from Claude, running on Linux.\n\n")
d.type("I can move the mouse, click, drag, scroll, type,\nuse shortcuts and switch workspaces on GNOME Wayland.\n")
time.sleep(1.0)
d.key("ctrl+a")
time.sleep(0.8)
d.click(W / 2, H / 2)
time.sleep(0.8)

# 4. workspaces: to 2 and back
d.key("super+Page_Down")
time.sleep(1.2)
glide(W / 2, H / 2, W * 0.8, H * 0.3)
glide(W * 0.8, H * 0.3, W * 0.2, H * 0.7)
time.sleep(0.6)
d.key("super+Page_Up")
time.sleep(1.5)

rec.send_event(Gst.Event.new_eos())
rec.get_bus().timed_pop_filtered(10 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
rec.set_state(Gst.State.NULL)
d.close()
print(out)
