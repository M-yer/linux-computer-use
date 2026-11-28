import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const BUS_NAME = 'org.mayer.ClaudeCursor';
const OBJECT_PATH = '/org/mayer/ClaudeCursor';
const IFACE = `<node><interface name="${BUS_NAME}">
  <method name="Ping"/>
  <method name="Hide"/>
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

    _follow() {
        const [x, y] = global.get_pointer();
        this._icon.set_position(x - HOTSPOT[0] * this._scale, y - HOTSPOT[1] * this._scale);
        global.stage.set_child_above_sibling(this._icon, null);
    }
}
