import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const BUS_NAME = 'org.mayer.ClaudeCursor';
const OBJECT_PATH = '/org/mayer/ClaudeCursor';
const IFACE = `<node><interface name="${BUS_NAME}">
  <method name="Ping"/>
  <method name="Hide"/>
  <method name="ListWindows"><arg type="s" direction="out"/></method>
  <method name="FocusWindow"><arg type="t" direction="in"/><arg type="b" direction="out"/></method>
  <method name="SwitchWorkspace"><arg type="i" direction="in"/><arg type="b" direction="out"/></method>
  <method name="GetClipboard"><arg type="s" direction="out"/></method>
  <method name="SetClipboard"><arg type="s" direction="in"/></method>
</interface></node>`;
// The orange pointer stays up this long after Claude's last action.
const IDLE_MS = 3000;
// Arrow tip inside the 24x24 SVG.
const HOTSPOT = [3, 2];

export default class ClaudeCursorExtension extends Extension {
    enable() {
        const size = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'}).get_int('cursor-size');
        this._scale = size / 24;
        this._icon = new St.Icon({
            gicon: Gio.FileIcon.new(this.dir.get_child('cursor.svg')),
            icon_size: size,
            style: 'icon-shadow: 0 1px 3px rgba(0,0,0,0.45);',
            reactive: false,
            visible: false,
        });
        global.stage.add_child(this._icon);

        this._tracker = global.backend.get_cursor_tracker();
        this._active = false;
        this._timeoutId = 0;
        this._moveId = 0;

        this._dbus = Gio.DBusExportedObject.wrapJSObject(IFACE, this);
        this._dbus.export(Gio.DBus.session, OBJECT_PATH);
        this._nameId = Gio.bus_own_name(Gio.BusType.SESSION, BUS_NAME,
            Gio.BusNameOwnerFlags.NONE, null, null, null);
    }

    disable() {
        this.Hide();
        Gio.bus_unown_name(this._nameId);
        this._dbus.unexport();
        this._icon.destroy();
        this._icon = null;
        this._dbus = null;
        this._tracker = null;
    }

    Ping() {
        if (!this._active) {
            this._active = true;
            this._tracker.inhibit_cursor_visibility();
            this._moveId = this._tracker.connect('position-invalidated', () => this._follow());
            this._icon.show();
            this._follow();
        }
        if (this._timeoutId)
            GLib.source_remove(this._timeoutId);
        this._timeoutId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, IDLE_MS, () => {
            this._timeoutId = 0;
            this.Hide();
            return GLib.SOURCE_REMOVE;
        });
    }

    Hide() {
        if (this._timeoutId) {
            GLib.source_remove(this._timeoutId);
            this._timeoutId = 0;
        }
        if (!this._active)
            return;
        this._active = false;
        this._tracker.disconnect(this._moveId);
        this._moveId = 0;
        this._tracker.uninhibit_cursor_visibility();
        this._icon.hide();
    }

    // Wayland gives ordinary clients no view of other apps' windows; the shell has all of them.
    ListWindows() {
        const wm = global.workspace_manager;
        const tracker = Shell.WindowTracker.get_default();
        const focused = global.display.focus_window;
        const windows = global.display.list_all_windows()
            .filter(w => !w.is_skip_taskbar() && w.get_window_type() === 0)
            .map(w => {
                const r = w.get_frame_rect();
                return {
                    id: w.get_id(),
                    title: w.get_title(),
                    app: tracker.get_window_app(w)?.get_name() ?? w.get_wm_class(),
                    workspace: (w.get_workspace()?.index() ?? -1) + 1,
                    on_all_workspaces: w.is_on_all_workspaces(),
                    focused: w === focused,
                    minimized: w.minimized,
                    x: r.x, y: r.y, width: r.width, height: r.height,
                };
            });
        return JSON.stringify({
            active_workspace: wm.get_active_workspace_index() + 1,
            workspaces: wm.get_n_workspaces(),
            windows,
        });
    }

    FocusWindow(id) {
        const win = global.display.list_all_windows().find(w => w.get_id() === id);
        if (!win)
            return false;
        Main.activateWindow(win);
        return true;
    }

    SwitchWorkspace(n) {
        const ws = global.workspace_manager.get_workspace_by_index(n - 1);
        if (!ws)
            return false;
        ws.activate(global.get_current_time());
        return true;
    }

    GetClipboardAsync(_params, invocation) {
        St.Clipboard.get_default().get_text(St.ClipboardType.CLIPBOARD,
            (_c, text) => invocation.return_value(new GLib.Variant('(s)', [text ?? ''])));
    }

    SetClipboard(text) {
        St.Clipboard.get_default().set_text(St.ClipboardType.CLIPBOARD, text);
    }

    _follow() {
        const [x, y] = global.get_pointer();
        this._icon.set_position(x - HOTSPOT[0] * this._scale, y - HOTSPOT[1] * this._scale);
        global.stage.set_child_above_sibling(this._icon, null);
    }
}
