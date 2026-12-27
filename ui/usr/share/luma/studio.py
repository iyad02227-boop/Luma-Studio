"""Shared appearance and window controls for Luma desktop applications."""

from pathlib import Path
import os, datetime, gi, sys

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk, GLib, Gio, Pango
from system import load, COLORS
from visuals import row, btn, graphic, label


class Studio(Gtk.ApplicationWindow):
    def __init__(self, app, name, symbol, num):
        super().__init__(application=app, title=name)
        self.css = Gtk.CssProvider()
        self.restyle()
        timer = GLib.timeout_add_seconds(2, self.restyle)
        self.connect("destroy", lambda *_: GLib.source_remove(timer))
        self.set_icon_from_file(f"icons/{num}.svg")
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_default_size(
            min(890, self.get_screen().get_width() - 60),
            min(552, self.get_screen().get_height() - 145),
        )
        self.set_name("studio")
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), self.css, 805)
        self.root = row(vertical=True, gap=10)
        self.root.set_border_width(14)
        self.add(self.root)
        self.head = row(
            self.icon_image(symbol, 24, "accent"), label(name, "heading"), gap=9
        )
        self.root.add(self.head)
        self.foot = row()
        self.root.pack_end(self.foot, False, False, 0)
        self.actions = {}
        self.connect("key-press-event", self.on_key)

    def icon_image(self, key, size, role):
        icon = Gtk.Image.new_from_pixbuf(graphic(key, size, getattr(self, role)))
        icon.luma_spec = (key, size, role)
        return icon

    def recolor(self, child):
        if hasattr(child, "luma_spec"):
            key, size, role = child.luma_spec
            child.set_from_pixbuf(graphic(key, size, getattr(self, role)))
        if isinstance(child, Gtk.Container):
            for item in child.get_children():
                self.recolor(item)

    def restyle(self):
        cfg = load()
        old = (getattr(self, "dark", None), getattr(self, "accent", None))
        self.cfg = cfg
        self.accent = COLORS[cfg["accent"]]
        self.dark = cfg["mode"] == 1 or (
            cfg["mode"] == 2 and not 7 <= datetime.datetime.now().hour < 19
        )
        self.fg, self.bg, self.paper, self.dim, self.line = (
            ("#ecf1ff", "#171d2f", "#222a40", "#b8c1da", "#333e58")
            if self.dark
            else ("#17223c", "#eff3fb", "#ffffff", "#526383", "#dce3f0")
        )
        if old == (self.dark, self.accent):
            return True
        Gtk.Settings.get_default().set_property(
            "gtk-application-prefer-dark-theme", self.dark
        )
        css = self.css
        css.load_from_data(f"""
        #studio {{background:{self.bg};color:{self.fg};font:14px Inter,'Noto Sans Arabic',sans-serif;}}
        #studio #heading {{font-size:18px;font-weight:700;}}
        #studio #caption {{color:{self.dim};font-size:12px;}}
        #studio button {{background:transparent;color:{self.fg};box-shadow:none;text-shadow:none;border:none;padding:7px 10px;border-radius:9px;min-width:0;min-height:0;}}
        #studio button:hover {{background:alpha({self.accent},.13);}}
        #studio button#primary {{background:{self.accent};color:white;font-weight:600;}}
        #studio entry {{background:{self.paper};color:{self.fg};border:1px solid {self.line};border-radius:10px;box-shadow:none;caret-color:{self.fg};}}
        #studio #paper, #studio notebook, #studio grid, #studio textview, #studio textview text {{background:{self.paper};color:{self.fg};border:0;border-radius:13px;}}
        #studio textview text selection {{background:{self.accent};color:white;}}
        #studio notebook header {{background:{self.bg};border:none;box-shadow:none;padding:0 2px;}}
        #studio notebook tab {{background:transparent;box-shadow:none;color:{self.dim};padding:3px 12px;margin-right:4px;border-radius:10px 10px 0 0;}}
        #studio notebook tab:checked {{background:{self.paper};color:{self.fg};box-shadow:inset 0 2px {self.accent};}}
        #studio notebook tab button {{padding:4px;}}
        #studio #editor {{font:16px Inter,'Noto Sans Arabic',sans-serif;}}
        #studio #editor text {{caret-color:{self.fg};}}
        """.encode())
        if hasattr(self, "root"):
            self.recolor(self.root)
        if hasattr(self, "book"):
            for page in self.book.get_children():
                self.recolor(self.book.get_tab_label(page))
            for page in self.book.get_children():
                self.theme_term(page.term)
        return True

    def t(self, en, ar):
        return ar if self.cfg["arabic"] else en

    def action(self, key, tip, func, shortcut=None):
        b = btn(
            self.icon_image(key, 18, "fg"),
            func,
            "",
            tip + ("   " + shortcut if shortcut else ""),
        )
        if shortcut:
            self.actions[shortcut] = func
        return b

    def on_key(self, window, event):
        mods = event.state & Gtk.accelerator_get_default_mod_mask()
        key = Gdk.Keymap.get_default().translate_keyboard_state(
            event.hardware_keycode, Gdk.ModifierType(0), 0
        )
        if not key[0]:
            return False
        for shortcut, fn in self.actions.items():
            val, mask = Gtk.accelerator_parse(shortcut)
            if val == key[1] and mods == mask:
                fn()
                return True
        return False

    def dialog(self, message, action=None):
        d = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.CANCEL if action else Gtk.ButtonsType.CLOSE,
            text=message,
        )
        if action:
            d.add_button(action, Gtk.ResponseType.OK)
        d.set_default_response(
            Gtk.ResponseType.CANCEL if action else Gtk.ResponseType.CLOSE
        )
        ok = d.run() == Gtk.ResponseType.OK
        d.destroy()
        return ok


def run(appid, name, open_window):
    GLib.set_prgname(appid)
    Gdk.set_program_class(name)
    app = Gtk.Application(
        application_id="io.luma." + name.split()[-1],
        flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
    )

    def handle(app, cmd):
        os.chdir(Path(__file__).resolve().parent)
        open_window(app, cmd.get_arguments()[1:], cmd.get_cwd() or str(Path.home()))
        return 0

    app.connect("command-line", handle)
    app.run(sys.argv)
