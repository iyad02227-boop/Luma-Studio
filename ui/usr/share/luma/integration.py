"""Login, lid, power and X11 window management for the Luma session."""

import os, subprocess
from pathlib import Path
from system import dock_margin
from gi.repository import Gio, GLib, Gdk, Gtk, Wnck
from visuals import row, btn, label, glyph


def runtime_pid(file, expected):
    try:
        pid = (Path(os.environ["LUMA_SESSION_DIR"]) / file).read_text().strip()
        return (
            pid.isdecimal()
            and Path("/proc", pid, "comm").read_text().strip() == expected
        )
    except (KeyError, OSError):
        return False


def watcher():
    return (
        runtime_pid("watcher.pid", "xss-lock")
        and not (Path(os.environ["LUMA_SESSION_DIR"]) / "unverified").exists()
    )


def locked():
    return runtime_pid("lock.pid", "i3lock")


class Integration:
    def __init__(self, s):
        self.s = s
        self.upower = None
        self.drag = None
        self.sampler = 0
        self.tracked = {}
        self.wn = s.dock.wn
        for w in self.wn.get_windows():
            self.track(self.wn, w)
        self.wn.connect("window-opened", self.track)
        self.wn.connect("window-closed", self.untrack)
        Gio.DBusProxy.new_for_bus(
            Gio.BusType.SYSTEM,
            Gio.DBusProxyFlags.NONE,
            None,
            "org.freedesktop.UPower",
            "/org/freedesktop/UPower",
            "org.freedesktop.UPower",
            None,
            self.power_ready,
        )
        GLib.timeout_add(600, self.login)

    def login(self):
        if "LUMA_SESSION_DIR" not in os.environ:
            return False
        try:
            (Path(os.environ["LUMA_SESSION_DIR"]) / "launched").touch(exist_ok=False)
        except OSError:
            return False
        for ident in self.s.cfg["startup"]:
            try:
                info = Gio.DesktopAppInfo.new(ident)
                if info and info.should_show():
                    info.launch([], None)
            except (TypeError, GLib.Error) as ex:
                print(ex)
        if not self.s.cfg["welcomed"] and not self.s.popup:
            self.welcome()
        return False

    def welcome(self):
        s = self.s
        t = s.tr

        def finish(fn=None):
            s.cfg["welcomed"] = True
            s.commit()
            s.close()
            if fn:
                fn()

        title = row(
            glyph("brand", 36, s.accent),
            label(t("Welcome to Luma", "أهلًا بك في Luma"), "head"),
        )
        title.pack_end(
            btn(
                "العربية" if not s.cfg["arabic"] else "English", self.translate, "tile"
            ),
            False,
            False,
            0,
        )
        box = row(
            title,
            label(
                t("Your desktop, ready to personalize.", "خصّص سطح المكتب بما يناسبك."),
                "sub",
            ),
            s.card(
                *[
                    s.choice(icon, t(en, ar), lambda f=fn: finish(f), keys)
                    for icon, en, ar, keys, fn in [
                        ("search", "Find an app", "ابحث عن تطبيق", "Super", s.search),
                        (
                            "columns-2",
                            "Explore four workspaces",
                            "اكتشف مساحات العمل",
                            "Super W",
                            s.switcher,
                        ),
                        (
                            "monitor-play",
                            "Open VLC media player",
                            "شغّل الفيديو",
                            "VLC",
                            lambda: s.launch(12),
                        ),
                        (
                            "activity",
                            "Check system activity",
                            "راقب موارد الجهاز",
                            "Ctrl Shift Esc",
                            lambda: s.launch(11),
                        ),
                        (
                            "lock-keyhole",
                            "Review lock settings",
                            "راجع إعدادات القفل",
                            "Super L",
                            lambda: s.settings("security"),
                        ),
                    ]
                ]
            ),
            row(
                btn(t("Personalize", "تخصيص"), lambda: finish(s.settings), "tile"),
                btn(
                    t("Keyboard shortcuts", "الاختصارات"),
                    lambda: finish(lambda: s.settings("keys")),
                    "tile",
                ),
                btn(t("Get started", "ابدأ"), finish, "chosen"),
                gap=12,
            ),
            vertical=True,
            gap=16,
        )
        s.sheet("welcome", box, 490, "center", persistent=True)

    def translate(self):
        self.s.set_value("arabic", not self.s.cfg["arabic"])
        self.welcome()

    def power_ready(self, obj, res, *args):
        try:
            self.upower = Gio.DBusProxy.new_for_bus_finish(res)
            self.upower.connect("g-properties-changed", self.lid_change)
        except GLib.Error:
            pass

    def lid_change(self, proxy, values, invalid):
        if self.s.cfg["lid"] and values.unpack().get("LidIsClosed") and not locked():
            self.s.close()
            subprocess.Popen(["luma-lock"], start_new_session=True)

    def render(self):
        if os.environ.get("LUMA_SESSION_DIR"):
            subprocess.Popen(["/usr/bin/python3", "-B", "lockscreen.py"])

    def track(self, screen, w):
        if w.get_window_type() == Wnck.WindowType.NORMAL and w not in self.tracked:
            self.tracked[w] = (
                w.connect("geometry-changed", self.changed),
                tuple(w.get_geometry()),
            )

    def untrack(self, screen, w):
        if w in self.tracked:
            handle, _ = self.tracked.pop(w)
            w.disconnect(handle)
        if self.drag is w:
            self.drag = None

    def pointer(self):
        root = self.s.screen.get_root_window()
        _, x, y, state = root.get_device_position(
            Gdk.Display.get_default().get_default_seat().get_pointer()
        )
        return x, y, bool(state & Gdk.ModifierType.BUTTON1_MASK)

    def changed(self, w):
        handle, old = self.tracked[w]
        geom = tuple(w.get_geometry())
        self.tracked[w] = (handle, geom)
        if (
            not self.s.cfg["snap"]
            or w.is_maximized()
            or w.is_fullscreen()
            or old[2:] != geom[2:]
        ):
            return
        x, y, down = self.pointer()
        # Some Openbox versions only notify us after the button is released.
        edge = x <= 4 or x >= self.s.W - 5 or y <= 3
        on_title = (
            geom[0] <= x < geom[0] + geom[2] and geom[1] - 12 <= y <= geom[1] + 48
        )
        if (down or edge) and geom[:2] != old[:2] and on_title:
            self.drag = w
            if not self.sampler:
                self.sampler = GLib.timeout_add(65, self.check_edge)

    def check_edge(self):
        x, y, down = self.pointer()
        if down and self.drag:
            return True
        w = self.drag
        self.drag = None
        self.sampler = 0
        if not w or not self.s.cfg["snap"]:
            return False
        if y <= 3:
            w.maximize()
        elif x <= 4 or x >= self.s.W - 5:
            width = self.s.W // 2
            bottom = dock_margin(self.s.cfg)
            flags = Wnck.WindowMoveResizeMask
            w.set_geometry(
                Wnck.WindowGravity.STATIC,
                flags.X | flags.Y | flags.WIDTH | flags.HEIGHT,
                0 if x <= 4 else self.s.W - width,
                34,
                width,
                self.s.H - bottom - 34,
            )
        return False


def selectable(widget, s):
    """Auto-copy is opt-in and limited to visible Luma text."""
    if isinstance(widget, Gtk.Label):
        widget.set_selectable(True)
        target = widget

        def selected():
            bounds = widget.get_selection_bounds()
            return widget.get_text()[bounds[0] : bounds[1]] if bounds else ""

        signal = "notify::selection-bound"
    elif isinstance(widget, Gtk.TextView):
        target = widget.get_buffer()

        def selected():
            bounds = target.get_selection_bounds()
            return target.get_text(*bounds, False) if bounds else ""

        signal = "mark-set"
    elif isinstance(widget, Gtk.Entry) and widget.get_visibility():
        add_undo(widget)
        target = widget

        def selected():
            bounds = widget.get_selection_bounds()
            return (
                widget.get_text()[bounds[0] : bounds[1]]
                if bounds and widget.get_visibility()
                else ""
            )

        signal = "notify::selection-bound"
    else:
        return widget
    timer = 0

    def copy():
        nonlocal timer
        timer = 0
        if s.cfg["auto_copy"] and widget.get_mapped() and not locked():
            text = selected()
            if text:
                Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(text, -1)
        return False

    def change(*_):
        nonlocal timer
        if not s.cfg["auto_copy"]:
            return
        if timer:
            GLib.source_remove(timer)
        timer = GLib.timeout_add(270, copy)

    target.connect(signal, change)
    if target is widget:
        target.connect("notify::cursor-position", change)
    return widget


def add_undo(entry):
    """Local history for GTK3 single-line fields. Discard with the widget."""
    undo = []
    redo = []
    current = entry.get_text()
    changing = False

    def changed(w):
        nonlocal current
        if not w.get_visibility():
            undo.clear()
            redo.clear()
            current = ""
        elif not changing and current != w.get_text():
            undo.append(current)
            del undo[:-60]
            redo.clear()
            current = w.get_text()

    def key(w, event):
        nonlocal changing, current
        mods = event.state & Gtk.accelerator_get_default_mod_mask()
        ctrl = Gdk.ModifierType.CONTROL_MASK
        shift = Gdk.ModifierType.SHIFT_MASK
        if (
            not w.get_visibility()
            or not w.get_editable()
            or mods not in (ctrl, ctrl | shift)
        ):
            return False
        code = Gdk.Keymap.get_default().translate_keyboard_state(
            event.hardware_keycode, Gdk.ModifierType(0), 0
        )
        if not code[0] or code[1] != Gdk.KEY_z:
            return False
        source, dest = (redo, undo) if mods & shift else (undo, redo)
        if source:
            changing = True
            dest.append(current)
            current = source.pop()
            w.set_text(current)
            w.set_position(-1)
            changing = False
        return True

    entry.connect("changed", changed)
    entry.connect("key-press-event", key)
