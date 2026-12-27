#!/usr/bin/python3
"""Luma desktop. Run inside a standalone Openbox X11 session."""

import gi, shutil, os, datetime, subprocess, sys, time, threading
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)
gi.require_version("Gtk", "3.0")
gi.require_version("Wnck", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, Gdk, GdkPixbuf, GLib, Gio, Wnck
from visuals import label, row, btn, glyph, style
from system import (
    PAPERS,
    dock_margin,
    NAMES,
    COLORS,
    LAYOUTS,
    load,
    save,
    cover,
    read_stats,
    Keyboard,
    thumbnail,
)
from dock import Dock
import energy
from hardware import Controls
from integration import Integration, selectable
from notices import Notices
from settings import Settings
from tray import Tray
from desktop import Desktop, desktop_path, valid_name


def run(*args):
    try:
        subprocess.Popen(args, cwd=Path.home(), start_new_session=True)
    except OSError as e:
        print(e, file=sys.stderr)


def launch_info(info):
    try:
        info.launch([], None)
    except GLib.Error as e:
        run("zenity", "--error", "--no-markup", "--text", str(e))


def clear(box):
    for child in box.get_children():
        child.destroy()


def scroll(items, height):
    sc = Gtk.ScrolledWindow()
    sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    sc.set_min_content_height(height)
    sc.add(items)
    return sc


class Shell(Settings):
    def __init__(self, app):
        self.cfg = load()
        self.screen = Gdk.Screen.get_default()
        self.W, self.H = self.screen.get_width(), self.screen.get_height()
        self.screen.connect("size-changed", self.resize)
        self.screen.connect("composited-changed", lambda *_: self.theme())
        self.popup = None
        self.kind = ""
        self.photo = None
        self.previous = None
        self.stage = 0
        self.fact = {}
        self.polling = False
        self.kb = Keyboard()
        self.provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(self.screen, self.provider, 810)
        self.desk = self.window(Gdk.WindowTypeHint.DESKTOP, 0, 0, self.W, self.H)
        self.desk.set_keep_below(True)
        self.desk.set_accept_focus(True)
        self.desk.set_focus_on_map(False)
        self.desk.connect("draw", self.paint)
        self.desk.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.desk.connect("button-press-event", self.desktop_press)
        self.bar = self.window(Gdk.WindowTypeHint.DOCK, 0, 0, self.W, 34)
        self.bar.set_keep_above(True)
        self.bar.set_name("bar")
        self.bar.connect("draw", self.draw_bar)
        self.container = row(gap=0)
        self.container.set_margin_start(10)
        self.container.set_margin_end(10)
        self.container.set_direction(Gtk.TextDirection.LTR)
        self.left = row(gap=0)
        self.right = row(gap=0)
        self.traybox = row(gap=0)
        self.container.pack_start(self.left, False, False, 0)
        self.container.pack_end(self.right, False, False, 0)
        self.container.pack_end(self.traybox, False, False, 4)
        self.bar.add(self.container)
        self.notices = Notices(self)
        self.desktop = Desktop(self)
        self.theme()
        self.desk.show_all()
        self.bar.show_all()
        self.traybox.set_visible(self.cfg["tray"])
        self.dock = Dock(self)
        self.controls = Controls(self)
        self.integration = Integration(self)
        GLib.timeout_add(550, self.desk.queue_draw)
        GLib.timeout_add(550, self.bar.queue_draw)
        try:
            self.tray = Tray(self.traybox)
        except Exception as ex:
            print("Tray:", ex, file=sys.stderr)
        self.set_layout(self.cfg["layout"], initial=True)
        Gdk.Keymap.get_default().connect(
            "state-changed",
            lambda *_: self.status_icons() if self.group != self.kb.current() else None,
        )
        for name, fn in [
            ("search", self.search),
            ("notifications", self.notices.panel),
            ("settings", self.settings),
            ("wifi", self.wifi),
            *[
                (key, lambda key=key: self.controls.request(*key.split("-", 1)))
                for key in [
                    "volume-up",
                    "volume-down",
                    "volume-toggle",
                    "mic-toggle",
                    "screen-up",
                    "screen-down",
                    "keyboard-up",
                    "keyboard-down",
                    "keyboard-toggle",
                    "media-play-pause",
                    "media-next",
                    "media-previous",
                    "media-stop",
                ]
            ],
            ("windows", self.switcher),
            ("about", self.about),
            ("control", self.control),
            ("desktop-options", self.desktop.view),
            ("preview", self.preview_selected),
        ]:
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda *_, func=fn: func())
            app.add_action(action)
        self.idle_time(self.cfg["idle"])
        self.poll()
        GLib.timeout_add_seconds(10, self.poll)
        GLib.timeout_add(700, self.tick)

    def tr(self, en, ar):
        return ar if self.cfg["arabic"] else en

    def window(self, kind, x, y, w, h):
        a = Gtk.Window()
        a.set_type_hint(kind)
        if kind in (Gdk.WindowTypeHint.DESKTOP, Gdk.WindowTypeHint.DOCK):
            a.stick()
        a.set_title("Luma")
        a.set_decorated(False)
        a.set_skip_taskbar_hint(True)
        a.set_skip_pager_hint(True)
        a.set_accept_focus(False)
        a.set_visual(self.screen.get_rgba_visual() or self.screen.get_system_visual())
        a.set_app_paintable(True)
        a.set_size_request(w, h)
        a.move(x, y)
        return a

    def resize(self, *_):
        self.W, self.H = self.screen.get_width(), self.screen.get_height()
        for w, h, y in [
            (self.desk, self.H, 0),
            (self.bar, 34, 0),
            (self.dock.w, 142, self.H - 142),
        ]:
            w.set_size_request(self.W, h)
            w.resize(self.W, h)
            w.move(0, y)
        self.close()
        self.integration.render()
        self.desktop.arrange()
        self.theme()

    def preview_selected(self):
        if self.kind == "preview":
            self.close()
        elif self.desktop.selected and self.cfg["show_items"]:
            self.desktop.preview(self.desktop.selected)
        else:
            self.open_desktop()

    def desktop_press(self, w, e):
        self.close()
        if self.desktop.click(e):
            return True
        if e.button != 3:
            return
        t = self.tr
        menu = row(
            self.choice("folder", t("New Folder…", "مجلد جديد…"), self.new_folder),
            self.choice(
                "files",
                t("New Text File…", "ملف نصي جديد…"),
                lambda: self.new_folder(text_file=True),
            ),
            self.choice("plus", t("Paste Files", "لصق الملفات"), self.desktop.paste),
            self.choice(
                "folder-open",
                t("Open Desktop Folder", "فتح مجلد سطح المكتب"),
                self.open_desktop,
            ),
            self.choice(
                "app-window",
                t("Open in Terminal", "فتح في الطرفية"),
                lambda: self.open_desktop(True),
            ),
            Gtk.Separator(),
            self.choice(
                "layout-grid",
                t("Desktop Icons…", "أيقونات سطح المكتب…"),
                self.desktop.view,
            ),
            self.choice(
                "wallpaper",
                t("Change Wallpaper…", "تغيير الخلفية…"),
                lambda: self.settings("wall"),
            ),
            self.choice(
                "dock",
                t("Customize Dock…", "تخصيص الشريط السفلي…"),
                lambda: self.settings("dock"),
            ),
            self.choice(
                "settings", t("Desktop Settings…", "إعدادات سطح المكتب…"), self.settings
            ),
            Gtk.Separator(),
            self.choice("layout-grid", t("All Apps", "كل التطبيقات"), self.library),
            self.choice(
                "lock-keyhole",
                t("Lock Screen", "قفل الشاشة"),
                lambda: self.external("luma-lock"),
                "Super L",
            ),
            vertical=True,
            gap=3,
        )
        self.sheet("desktop", menu, 278, anchor=(int(e.x_root), int(e.y_root)))

    def desktop_dir(self):
        directory = desktop_path()
        directory.mkdir(exist_ok=True)
        return directory

    def open_desktop(self, terminal=False):
        self.close()
        try:
            directory = str(self.desktop_dir())
            if terminal:
                run("luma-terminal", "--working-directory=" + directory)
            else:
                run("thunar", directory)
        except OSError as err:
            run("zenity", "--error", "--no-markup", "--text", str(err))

    def new_folder(self, original=None, text_file=False):
        self.close()
        t = self.tr
        dialog = Gtk.Dialog(
            title=(
                t("Rename", "إعادة التسمية")
                if original
                else t("New Folder", "مجلد جديد")
            )
        )
        if text_file:
            dialog.set_title(t("New Text File", "ملف نصي جديد"))
        dialog.set_position(Gtk.WindowPosition.CENTER)
        dialog.set_keep_above(True)
        dialog.add_buttons(
            t("Cancel", "إلغاء"),
            Gtk.ResponseType.CANCEL,
            t("Rename", "إعادة التسمية") if original else t("Create", "إنشاء"),
            Gtk.ResponseType.OK,
        )
        dialog.set_default_response(Gtk.ResponseType.OK)
        entry = Gtk.Entry(width_chars=34, activates_default=True)
        entry.set_text(original or t("Untitled Folder", "مجلد بلا اسم"))
        if text_file:
            entry.set_text(t("Notes.txt", "ملاحظات.txt"))
        entry.select_region(0, -1)
        selectable(entry, self)
        error = Gtk.Label(wrap=True, max_width_chars=38)
        box = dialog.get_content_area()
        box.set_border_width(16)
        box.add(entry)
        box.add(error)
        dialog.show_all()
        try:
            while dialog.run() == Gtk.ResponseType.OK:
                name = entry.get_text().strip()
                if text_file and name and not name.lower().endswith(".txt"):
                    name += ".txt"
                if not valid_name(name):
                    error.set_text(
                        t(
                            "Enter a visible name without slashes.",
                            "اختر اسمًا ظاهرًا دون شرطة مائلة.",
                        )
                    )
                    continue
                try:
                    directory = self.desktop_dir()
                    if original:
                        if original == name:
                            break
                        src = Gio.File.new_for_path(str(directory / original))
                        dest = Gio.File.new_for_path(str(directory / name))
                        src.move(
                            dest,
                            Gio.FileCopyFlags.NOFOLLOW_SYMLINKS
                            | Gio.FileCopyFlags.NO_FALLBACK_FOR_MOVE,
                            None,
                            None,
                            None,
                        )
                        if original in self.desktop.layout:
                            self.desktop.layout[name] = self.desktop.layout.pop(
                                original
                            )
                            self.desktop.persist()
                    elif text_file:
                        (directory / name).touch(exist_ok=False)
                    else:
                        (directory / name).mkdir()
                except GLib.Error as err:
                    error.set_text(err.message)
                except FileExistsError:
                    error.set_text(t("Name already in use.", "الاسم مستخدم بالفعل."))
                except OSError as err:
                    error.set_text(str(err))
                else:
                    self.desktop.select({name}, name)
                    self.desktop.changed()
                    if not self.cfg["show_items"]:
                        run("thunar", str(directory))
                    break
        finally:
            dialog.destroy()

    def commit(self):
        try:
            save(self.cfg)
        except OSError as e:
            print(e, file=sys.stderr)

    def dark_now(self):
        mode = self.cfg["mode"]
        return (
            datetime.datetime.now().hour not in range(7, 19)
            if mode == 2
            else bool(mode)
        )

    def window_style(self):
        folder = os.environ.get("LUMA_SESSION_DIR")
        if not folder:
            return
        try:
            path = Path(folder) / "rc.xml"
            rc = Path("rc.xml").read_text()
            if self.dark:
                rc = rc.replace("<name>Luma</name>", "<name>LumaNight</name>")
            margin = dock_margin(self.cfg)
            rc = rc.replace("<bottom>0</bottom>", f"<bottom>{margin}</bottom>")
            if path.read_text() != rc:
                target = path.with_suffix(".tmp")
                target.write_text(rc)
                target.replace(path)
                if getattr(self, "reconfig", 0):
                    GLib.source_remove(self.reconfig)

                def apply():
                    self.reconfig = 0
                    run("openbox", "--reconfigure")
                    return False

                self.reconfig = GLib.timeout_add(300, apply)
        except OSError as e:
            print(e, file=sys.stderr)

    def theme(self):
        self.dark = self.dark_now()
        self.window_style()
        self.accent = COLORS[self.cfg["accent"]]
        self.fg = "#ecf3ff" if self.dark else "#232c40"
        index = self.cfg["wall"]
        if self.cfg["pair"] and index < len(PAPERS):
            index = index // 2 * 2 + int(self.dark)
        self.index = index
        path = (
            Path("wallpapers", PAPERS[index])
            if index < len(PAPERS)
            else Path(self.cfg["custom"])
        )
        if (path, self.W, self.H) != getattr(self, "last", None):
            try:
                if index == len(PAPERS) and (
                    not path.is_file()
                    or path.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp")
                ):
                    raise ValueError()
                image = cover(path, self.W, self.H)
            except Exception as ex:
                print("Wallpaper error:", ex, file=sys.stderr)
                self.index = 0
                image = cover(Path("wallpapers/coast.png"), self.W, self.H)
            self.last = (path, self.W, self.H)
            self.previous = self.photo if self.cfg["motion"] else None
            self.photo = image
            small = image.scale_simple(
                max(1, self.W // 34),
                max(1, self.H // 34),
                GdkPixbuf.InterpType.BILINEAR,
            )
            self.blur = self.photo
            p = small.get_pixels()[: small.get_rowstride()]
            self.ink = "#151728" if sum(p) / len(p) > 169 else "#ffffff"
            self.stage = time.monotonic()
            if self.previous:
                GLib.timeout_add(24, self.fade)
            self.desk.queue_draw()
        Gtk.Settings.get_default().set_property(
            "gtk-enable-animations", self.cfg["motion"]
        )
        style(
            self.provider, self.dark, self.screen.is_composited(), self.ink, self.accent
        )
        Gtk.Settings.get_default().set_property(
            "gtk-application-prefer-dark-theme", self.dark
        )
        os.environ["GTK_THEME"] = "Adwaita:dark" if self.dark else "Adwaita"
        self.build_bar()
        if hasattr(self, "dock"):
            self.dock.refresh()
            self.dock.wake()

    def fade(self):
        if time.monotonic() - self.stage > 0.37:
            self.previous = None
        self.desk.queue_draw()
        return self.previous is not None

    def paint(self, w, c):
        if self.previous:
            Gdk.cairo_set_source_pixbuf(c, self.previous, 0, 0)
            c.paint()
        Gdk.cairo_set_source_pixbuf(c, self.photo, 0, 0)
        c.paint_with_alpha(
            min(1, (time.monotonic() - self.stage) / 0.36) if self.previous else 1
        )

        self.desktop.draw(c)

    def draw_bar(self, w, c):
        c.save()
        c.set_operator(1)
        if self.screen.is_composited():
            c.set_source_rgba(0, 0, 0, 0)
        else:
            Gdk.cairo_set_source_pixbuf(c, self.photo, 0, 0)
        c.paint()
        c.restore()
        return False

    def update_active(self, win):
        self.active = win
        if self.W < 700 or not self.active_slot:
            return
        clear(self.active_slot)
        if (
            win
            and not win.is_skip_tasklist()
            and win.get_class_group_name()
            and win.get_class_group_name() != "Luma"
        ):
            name = win.get_class_group_name()
            if name.lower().endswith(".py") or name.lower() in ("python", "python3", "java", "electron"):
                name = win.get_name() or name
            else:
                entry=getattr(getattr(self,"dock",None),"lookup_apps",{}).get(name.lower())
                if entry:name=entry.get_display_name()
            self.active_slot.add(btn(label(name, "strong", 18 if self.W>=1150 else 12), self.active_menu))
            self.active_slot.show_all()

    def active_menu(self):
        win = self.active
        if not win:
            return
        t = self.tr

        def do(fn):
            self.close()
            fn()

        self.sheet(
            "active",
            row(
                self.choice("minus", t("Minimize", "تصغير"), lambda: do(win.minimize)),
                self.choice(
                    "app-window",
                    (
                        t("Restore", "استعادة")
                        if win.is_maximized()
                        else t("Maximize", "تكبير")
                    ),
                    lambda: do(win.unmaximize if win.is_maximized() else win.maximize),
                ),
                self.choice(
                    "x",
                    t("Close window", "إغلاق النافذة"),
                    lambda: do(lambda: win.close(Gtk.get_current_event_time())),
                ),
                vertical=True,
            ),
            240,
            "files",
        )

    def build_bar(self):
        clear(self.left)
        clear(self.right)
        t = self.tr
        self.left.add(
            btn(
                row(glyph("brand", 25, self.ink), label("Luma", "brand")),
                self.main_menu,
            )
        )
        self.active_slot = row(gap=0)
        self.left.add(self.active_slot)
        if hasattr(self, "dock"):
            self.update_active(self.dock.wn.get_active_window())
        for en, ar, fn in [
            ("Files", "ملفاتي", self.files),
            ("Applications", "التطبيقات", self.library),
            ("Window", "النوافذ", self.switcher),
            ("Settings", "الإعدادات", self.settings),
        ]:
            if self.W < 1180 and en == "Settings" or self.W < 1090 and en == "Window":
                continue
            self.left.add(btn(t(en, ar), fn))
        self.status = row(gap=0)
        self.right.add(self.status)
        self.right.add(
            btn(glyph("search", 18, self.ink), self.search, "status", "Super")
        )
        self.right.add(
            btn(
                glyph("sliders-horizontal", 18, self.ink),
                self.control,
                "status",
                t("Control Center", "مركز التحكم"),
            )
        )
        self.right.add(
            btn(
                glyph("bell-off" if self.cfg["dnd"] else "bell", 18, self.ink),
                self.notices.panel,
                "status",
                t("Notifications", "الإشعارات") + " · Super N",
            )
        )
        self.clock = label("")
        self.right.add(btn(self.clock, self.calendar))
        self.bar.show_all()
        self.traybox.set_visible(self.cfg["tray"])
        self.bar.queue_draw()
        self.status_icons()
        self.tick()

    def poll(self):
        if self.polling:
            return True
        self.polling = True

        def worker():
            try:
                GLib.idle_add(self.update, read_stats())
            except Exception as e:
                self.polling = False
                print(e, file=sys.stderr)

        threading.Thread(target=worker, daemon=True).start()
        return True

    def update(self, stats):
        self.polling = False
        if self.fact != stats:
            energy.notify(self, stats)
            self.fact = stats
            self.status_icons()
        return False

    def status_icons(self):
        clear(self.status)
        a = self.fact
        t = self.tr

        def add(icon, fn, tip, text=""):
            parts = [glyph(icon, 19, self.ink)]
            if text:
                parts.append(label(text))
            self.status.add(btn(row(*parts, gap=4), fn, "status", tip))

        self.layouts = a.get("layout", "").split(",") if a.get("layout") else []
        self.group = self.kb.current()
        if self.cfg["keyboard"] and self.layouts:
            add(
                "keyboard",
                lambda: self.settings("keys"),
                t("Input source", "لغة الإدخال"),
                self.layouts[self.group % len(self.layouts)].upper(),
            )
        if self.cfg["audio"]:
            lv = a.get("level")
            add(
                (
                    "volume-x"
                    if lv is None or a.get("muted") or not lv
                    else ("volume-2" if lv > 50 else "volume-1")
                ),
                self.control,
                t("Sound", "الصوت") + (f" · {lv}%" if lv is not None else ""),
            )
        if self.cfg["net"]:
            add(
                a.get("net", "wifi-off"),
                self.wifi,
                a.get("ssid") or t("Network", "الشبكة"),
            )
        if a.get("mic_muted"):
            add(
                "mic-off",
                lambda: self.controls.request("mic", "toggle"),
                t("Microphone muted", "الميكروفون مكتوم"),
            )
        power = a.get("power")
        if self.cfg["battery"] and power is not None:
            icon = (
                "charging"
                if a.get("charging")
                else (
                    "full"
                    if power > 75
                    else "medium" if power > 40 else "low" if power > 15 else "warning"
                )
            )
            add(
                "battery-" + icon,
                lambda: energy.battery(self),
                t("Battery", "البطارية") + f" · {power}%",
                str(power) + "%" if self.cfg["percent"] else "",
            )
        self.status.show_all()

    def tick(self):
        if self.dark != self.dark_now():
            self.theme()
        if self.group != self.kb.current():
            self.status_icons()
        now = datetime.datetime.now()
        fmt = (
            ("%H" if self.cfg["clock24"] else "%I")
            + ":%M"
            + (":%S" if self.cfg["seconds"] else "")
            + ("" if self.cfg["clock24"] else " %p")
        )
        day = now.strftime("%a %d %b") if self.W >= 950 else ""
        if self.cfg["arabic"] and day:
            day = (
                [
                    "الإثنين",
                    "الثلاثاء",
                    "الأربعاء",
                    "الخميس",
                    "الجمعة",
                    "السبت",
                    "الأحد",
                ][now.weekday()]
                + " "
                + str(now.day)
                + " "
                + "يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر نوفمبر ديسمبر".split()[
                    now.month - 1
                ]
            )
        self.clock.set_text(day + "   " + now.strftime(fmt))
        if (
            hasattr(self, "desktop")
            and self.desktop.widget
            and getattr(self, "shown_time", None) != now.strftime("%Y%m%d%H%M")
        ):
            self.shown_time = now.strftime("%Y%m%d%H%M")
            self.desk.queue_draw_area(16, 46, 360, 192)
        return True

    def close(self):
        a, self.popup = self.popup, None
        self.kind = ""
        if a:
            a.destroy()

    def sheet(
        self,
        kind,
        content,
        width,
        place="right",
        focus=None,
        persistent=False,
        anchor=None,
    ):
        if self.kind == kind and not persistent:
            self.close()
            return
        same = self.kind == kind
        self.close()
        self.kind = kind
        a = self.window(Gdk.WindowTypeHint.DIALOG, 0, 0, width, 1)
        a.set_name("sheet")
        a.set_app_paintable(False)
        a.set_accept_focus(True)
        a.set_keep_above(True)
        a.set_resizable(False)
        a.set_role("luma-panel")
        content.set_name("surface")
        if anchor is not None:
            content.get_style_context().add_class("context-list")
        if self.cfg["arabic"]:

            def rtl(node):
                if isinstance(node, (Gtk.Scale, Gtk.Switch, Gtk.Calendar)):
                    return
                node.set_direction(Gtk.TextDirection.RTL)
                if isinstance(node, Gtk.Container):
                    for child in node.get_children():
                        rtl(child)

            rtl(content)
        a.add(content)
        self.popup = a
        a.connect(
            "key-press-event",
            lambda w, e: self.close() if e.keyval == Gdk.KEY_Escape else False,
        )
        a.connect("delete-event", lambda *_: self.close())
        if not persistent:

            def lost(w, e):
                GLib.timeout_add(
                    95,
                    lambda: (
                        self.close() if self.popup == w and not w.is_active() else False
                    ),
                )

            a.connect("focus-out-event", lost)
        content.show_all()
        req = content.get_preferred_size()[1]
        w, h = req.width, req.height
        w = max(width, w)
        x = {
            "right": self.W - w - 12,
            "left": 12,
            "center": (self.W - w) // 2,
            "files": 92,
        }[place]
        y = max(36, (self.H - h) // 2 - 14) if place == "center" else 41
        if anchor is not None:
            px, py = anchor
            x = max(6, min(px, self.W - w - 6))
            y = max(38, min(py, self.H - h - 90))
        a.move(max(0, x), y)
        a.show_all()
        a.move(max(0, x), y)
        if self.cfg["motion"] and not same:
            started = time.monotonic()

            def slide():
                if a != self.popup:
                    return False
                progress = min(1, (time.monotonic() - started) / 0.18)
                distance = 16 if place == "center" else -10
                a.move(max(0, x), y + round(distance * (1 - progress) ** 3))
                return progress < 1

            slide()
            GLib.timeout_add(16, slide)
        a.present_with_time(Gtk.get_current_event_time() or Gdk.CURRENT_TIME)
        if focus:
            focus.grab_focus()

    def reveal(self, path):
        """Show the selection without opening or executing the file itself."""
        self.close()

        def ready(bus, result, *_):
            try:
                bus.call_finish(result)
            except GLib.Error:
                run("thunar", str(path.parent))

        self.notices.bus.call(
            "org.freedesktop.FileManager1",
            "/org/freedesktop/FileManager1",
            "org.freedesktop.FileManager1",
            "ShowItems",
            GLib.Variant("(ass)", ([path.as_uri()], "")),
            None,
            Gio.DBusCallFlags.NONE,
            5000,
            None,
            ready,
        )

    def external(self, *cmd):
        self.close()
        run(*cmd)

    def open_app(self, info):
        self.close()
        launch_info(info)

    def launch(self, key):
        if key == 1:
            return self.library()
        if key == 7:
            return self.settings()
        self.close()
        if key in self.dock.native and key not in (5,6,11):return launch_info(self.dock.native[key])
        if key in (2, 3):
            app = Gio.AppInfo.get_default_for_uri_scheme(
                "https" if key == 2 else "mailto"
            )
            if app:
                return launch_info(app)
            return run("firefox" if key == 2 else "thunderbird")
        cmds = {
            0: ["thunar"],
            4: ["ristretto"],
            5: ["luma-notes"],
            6: ["luma-terminal"],
            8: ["rhythmbox"],
            9: [
                "thunar",
                GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
                or str(Path.home()),
            ],
            10: ["thunar", "trash:///"],
            11: ["luma-activity"],
            12: ["vlc"],
        }
        run(*cmds[key])

    def choice(self, key, txt, fn, shortcut=""):
        b = row(glyph(key, 17, self.accent), label(txt), gap=12)
        if shortcut:
            b.pack_end(label(shortcut, "sub"), False, False, 0)
        return btn(b, fn)

    def main_menu(self):
        t = self.tr
        self.sheet(
            "main",
            row(
                label("Luma", "head"),
                self.choice(
                    "laptop", t("About this computer", "حول هذا الجهاز"), self.about
                ),
                self.choice(
                    "settings",
                    t("System Settings", "إعدادات النظام"),
                    self.settings,
                    "Super ,",
                ),
                self.choice(
                    "activity",
                    t("Activity Monitor", "مراقب النشاط"),
                    lambda: self.launch(11),
                ),
                self.choice(
                    "wallpaper",
                    t("Wallpaper", "الخلفيات"),
                    lambda: self.settings("wall"),
                ),
                Gtk.Separator(),
                self.choice(
                    "lock-keyhole",
                    t("Lock Screen", "قفل الشاشة"),
                    lambda: self.external("luma-lock"),
                    "Super L",
                ),
                self.choice("log-out", t("Log Out…", "تسجيل الخروج…"), self.logout),
                vertical=True,
                gap=3,
            ),
            288,
            "left",
        )

    def logout(self):
        self.close()
        if (
            subprocess.call(
                [
                    "zenity",
                    "--question",
                    "--text",
                    self.tr(
                        "Save your work first. Log out of Luma?",
                        "احفظ عملك أولًا. هل تريد تسجيل الخروج؟",
                    ),
                ]
            )
            == 0
        ):
            run("openbox", "--exit")

    def files(self):
        t = self.tr
        b = row(
            self.choice("house", t("Home", "المنزل"), lambda: self.launch(0)),
            vertical=True,
            gap=3,
        )
        for key, en, ar in [
            ("files", "Documents", "المستندات"),
            ("download", "Downloads", "التنزيلات"),
            ("image", "Pictures", "الصور"),
        ]:
            path = GLib.get_user_special_dir(
                getattr(
                    GLib.UserDirectory,
                    (
                        "DIRECTORY_" + en.upper().rstrip("S")
                        if en == "Downloads"
                        else "DIRECTORY_" + en.upper()
                    ),
                )
            )
            if path:
                b.add(
                    self.choice(
                        key, t(en, ar), lambda p=path: self.external("thunar", p)
                    )
                )
        self.sheet("files", b, 220, "files")

    def calendar(self):
        self.sheet("calendar", row(Gtk.Calendar(), vertical=True), 290)

    def switcher(self, group=None):
        from overview import overview

        overview(self, group)

    def wifi(self):
        if self.kind == "wifi":
            self.close()
        else:
            from wireless import Wifi

            Wifi(self)

    def about(self):
        from computer import about

        about(self)

    def library(self):
        self.dock.reload_favorites()
        self.dock.refresh()
        t = self.tr
        query = Gtk.SearchEntry(placeholder_text=t("Filter apps", "تصفية التطبيقات"))
        selectable(query, self)
        query.set_width_chars(17)
        query.set_name("filter")
        grid = Gtk.FlowBox()
        grid.set_selection_mode(Gtk.SelectionMode.NONE)
        grid.set_min_children_per_line(5)
        grid.set_max_children_per_line(5)
        grid.set_homogeneous(True)
        grid.set_row_spacing(7)

        def tile(name, img, fn, ident=None):
            img.set_halign(Gtk.Align.CENTER)
            title = label(name, "appname", 16)
            title.set_halign(Gtk.Align.CENTER)
            face = btn(row(img, title, vertical=True, gap=7), fn, "iconface", name)
            overlay = Gtk.Overlay()
            overlay.add(face)
            if ident:

                def pin():
                    fav = self.cfg["favorites"]
                    if ident in fav:
                        fav.remove(ident)
                    elif len(fav) < 6:
                        fav.append(ident)
                    else:
                        run(
                            "zenity",
                            "--info",
                            "--text",
                            t(
                                "Unpin one of your six shortcuts first.",
                                "أزل أحد اختصاراتك الستة أولًا.",
                            ),
                        )
                        return
                    self.commit()
                    self.dock.reload_favorites()
                    self.dock.refresh()
                    toggle.get_child().set_text("−" if ident in fav else "+")

                toggle = btn(
                    "−" if ident in self.cfg["favorites"] else "+",
                    pin,
                    "pin",
                    t("Pin / unpin", "تثبيت أو إزالة"),
                )
                toggle.set_halign(Gtk.Align.END)
                toggle.set_valign(Gtk.Align.START)
                overlay.add_overlay(toggle)
            child = Gtk.FlowBoxChild()
            child.add(overlay)
            child.key = (name + " " + (ident or "")).casefold()
            grid.add(child)

        tile(
            t("Settings", "الإعدادات"),
            Gtk.Image.new_from_pixbuf(self.dock.icons[7].scale_simple(56, 56, 2)),
            self.settings,
        )
        for app in sorted(
            Gio.AppInfo.get_all(), key=lambda a: a.get_display_name().casefold()
        ):
            if not app.should_show() or not shutil.which(app.get_executable() or ""):
                continue
            icon = Gtk.Image.new_from_gicon(
                app.get_icon() or Gio.ThemedIcon.new("application-x-executable"),
                Gtk.IconSize.DIALOG,
            )
            icon.set_pixel_size(50)
            tile(
                app.get_display_name(),
                icon,
                lambda a=app: self.open_app(a),
                app.get_id(),
            )
        grid.set_filter_func(lambda c: query.get_text().casefold().strip() in c.key)
        query.connect("search-changed", lambda *_: grid.invalidate_filter())
        top = row(
            label(t("All Apps", "كل التطبيقات"), "head"),
            query,
            btn(t("Add app", "إضافة تطبيق"), self.add_program, "tile"),
            btn(t("Get apps", "تنزيل تطبيقات"), self.store_apps, "tile"),
        )
        top.pack_end(btn(glyph("x", 16, self.fg), self.close, "round"), False, False, 0)
        if self.cfg["motion"]:
            cells = grid.get_children()[:20]
            for cell in cells:
                cell.set_opacity(0)
            start = time.monotonic()

            def ripple(widget, clock):
                elapsed = time.monotonic() - start
                for i, cell in enumerate(cells):
                    phase = min(1, max(0, (elapsed - 0.022 * (i // 5 + i % 5)) / 0.19))
                    cell.set_opacity(1 - (1 - phase) ** 3)
                return elapsed < 0.4

            grid.add_tick_callback(ripple)
        self.sheet(
            "library",
            row(
                top,
                Gtk.Separator(),
                scroll(grid, min(418, self.H - 230)),
                vertical=True,
            ),
            790,
            "center",
            query,
        )

    def store_apps(self):
        import shutil

        t = self.tr
        b = row(self.top(t("Get apps", "تنزيل تطبيقات")), vertical=True)
        for tool in ["snap-store", "gnome-software", "plasma-discover"]:
            if shutil.which(tool):
                b.add(
                    self.choice(
                        "layout-grid",
                        t("Software catalog", "متجر البرامج"),
                        lambda cmd=tool: self.external(cmd),
                    )
                )
                break
        for name, url in [
            ("Google Chrome", "https://www.google.com/chrome/"),
            ("OpenCode", "https://opencode.ai/download"),
            ("Snap Store", "https://snapcraft.io/store"),
        ]:
            b.add(
                self.choice(
                    "globe", name, lambda link=url: self.external("xdg-open", link)
                )
            )
        self.sheet("getapps", b, 370, "center")

    def add_program(self):
        import re, uuid

        t = self.tr
        d = Gtk.FileChooserDialog(
            title=t(
                "Select an executable or AppImage", "اختر ملفًا تنفيذيًا أو AppImage"
            ),
            transient_for=self.popup,
            action=Gtk.FileChooserAction.OPEN,
        )
        d.add_buttons(
            Gtk.STOCK_CANCEL,
            Gtk.ResponseType.CANCEL,
            Gtk.STOCK_OPEN,
            Gtk.ResponseType.OK,
        )
        terminal = Gtk.CheckButton(label=t("Run in Terminal (CLI)", "تشغيل في الطرفية"))
        terminal.show()
        d.set_extra_widget(terminal)
        file = d.get_filename() if d.run() == Gtk.ResponseType.OK else None
        cli = terminal.get_active()
        d.destroy()
        if not file:
            return
        if (
            not os.path.isfile(file)
            or not os.access(file, os.X_OK)
            or not re.fullmatch(r"[/\w .+@-]+", file)
            or file.endswith(".desktop")
        ):
            run(
                "zenity",
                "--warning",
                "--text",
                t(
                    "Choose a trusted executable with a simple file path.",
                    "اختر ملفًا موثوقًا قابلًا للتنفيذ بمسار بسيط.",
                ),
            )
            return
        location = Path(GLib.get_user_data_dir()) / "applications"
        location.mkdir(parents=True, exist_ok=True)
        target = location / ("luma-" + uuid.uuid4().hex + ".desktop")
        cmd = '"/usr/bin/luma-terminal" --execute ' if cli else ""
        with target.open("x") as stream:
            stream.write(
                "[Desktop Entry]\nType=Application\nName="
                + Path(file).name
                + "\nIcon=application-x-executable\nExec="
                + cmd
                + '"'
                + file
                + '"\nTerminal=false\n'
            )
        self.close()
        GLib.timeout_add(600, self.library)

    def search(self):
        t = self.tr
        entry = Gtk.Entry(
            placeholder_text=t(
                "Apps, windows, files or calculations…",
                "تطبيقات، نوافذ، ملفات أو حسابات…",
            )
        )
        selectable(entry, self)
        entry.set_hexpand(True)
        entry.set_width_chars(26)
        results = Gtk.ListBox()
        results.set_activate_on_single_click(True)
        data = [
            (
                t("System Settings", "إعدادات النظام"),
                "settings إعدادات luma",
                Gtk.Image.new_from_pixbuf(self.dock.icons[7].scale_simple(36, 36, 2)),
                self.settings,
            ),
            (
                t("Control Center", "مركز التحكم"),
                "control center تحكم",
                glyph("sliders-horizontal", 29, self.accent),
                self.control,
            ),
        ]
        for en, ar, keywords, icon, action in [
            (
                "Wi-Fi networks",
                "شبكات واي فاي",
                "wifi internet join الشبكة انترنت",
                "wifi",
                self.wifi,
            ),
            (
                "Mouse and touchpad",
                "الفأرة ولوحة اللمس",
                "scroll اتجاه التمرير",
                "settings",
                lambda: self.settings("devices"),
            ),
            (
                "About this computer",
                "حول هذا الجهاز",
                "cpu ram disk memory storage عتاد ذاكرة",
                "laptop",
                self.about,
            ),
            (
                "Workspaces",
                "مساحات العمل",
                "windows switcher نوافذ",
                "columns-2",
                self.switcher,
            ),
            (
                "Keyboard",
                "لوحة المفاتيح",
                "layout language input لغة",
                "keyboard",
                lambda: self.settings("keys"),
            ),
            (
                "Notifications",
                "الإشعارات",
                "alerts history تنبيهات",
                "bell",
                self.notices.panel,
            ),
            (
                "Security",
                "الأمان",
                "security privacy lock قفل",
                "shield-check",
                lambda: self.settings("security"),
            ),
            (
                "Wallpaper",
                "الخلفيات",
                "background desktop خلفية",
                "wallpaper",
                lambda: self.settings("wall"),
            ),
            (
                "Dock",
                "الشريط السفلي",
                "dock icons إخفاء",
                "dock",
                lambda: self.settings("dock"),
            ),
        ]:
            data.append(
                (
                    t(en, ar),
                    en + " " + ar + " " + keywords,
                    glyph(icon, 27, self.accent),
                    action,
                )
            )
        apps = {}
        for item in sorted(
            Gio.AppInfo.get_all(), key=lambda a: a.get_display_name().casefold()
        ):
            if item.should_show() and shutil.which(item.get_executable() or ""):
                img = Gtk.Image.new_from_gicon(
                    item.get_icon() or Gio.ThemedIcon.new("application-x-executable"),
                    Gtk.IconSize.DIALOG,
                )
                img.set_pixel_size(34)
                if item.get_id():
                    apps[id(img)] = item.get_id()
                data.append(
                    (
                        item.get_display_name(),
                        (item.get_executable() or "")
                        + " "
                        + item.get_name()
                        + (
                            " Task Manager System Monitor مدير المهام"
                            if item.get_id() == "io.luma.Activity.desktop"
                            else ""
                        ),
                        img,
                        lambda a=item: launch_info(a),
                    )
                )
        for name, keywords, icon, fn in data:
            line = Gtk.ListBoxRow()
            content = row(icon, label(name, "strong", 34), gap=12)
            ident = apps.get(id(icon))
            if ident:

                def favorite(ident=ident):
                    fav = self.cfg["favorites"]
                    if ident in fav:
                        fav.remove(ident)
                    elif len(fav) < 6:
                        fav.append(ident)
                    else:
                        run(
                            "zenity",
                            "--info",
                            "--text",
                            t(
                                "Remove one of your six shortcuts first.",
                                "أزل أحد اختصاراتك الستة أولًا.",
                            ),
                        )
                        return
                    self.commit()
                    self.dock.reload_favorites()
                    self.dock.refresh()
                    self.close()

                pinned = ident in self.cfg["favorites"]
                tip = (
                    t("Unpin from Dock", "إزالة من الشريط")
                    if pinned
                    else t("Pin to Dock", "تثبيت في الشريط")
                )
                toggle = btn(
                    glyph("minus" if pinned else "plus", 16, self.fg),
                    favorite,
                    "small",
                    tip,
                )
                content.pack_end(toggle, False, False, 0)
            line.add(content)
            line.key = (name + " " + keywords).casefold()
            line.fn = fn
            results.add(line)

        def activate(_, line):
            if line:
                self.close()
                line.fn()

        entry.connect("activate", lambda _: activate(None, results.get_selected_row()))

        def down(_, e):
            if e.keyval == Gdk.KEY_Down and results.get_selected_row():
                results.get_selected_row().grab_focus()
                return True
            return False

        entry.connect("key-press-event", down)
        results.connect("row-activated", activate)
        from finder import Finder

        sc = scroll(results, min(335, self.H - 225))
        finder = Finder(self, entry, results, sc)
        entry.set_alignment(1 if self.cfg["arabic"] else 0)
        top = row(glyph("search", 25, self.accent), entry)
        top.pack_end(btn(glyph("x", 16, self.fg), self.close, "round"), False, False, 0)
        self.sheet(
            "search", row(top, Gtk.Separator(), sc, vertical=True), 550, "center", entry
        )
        if self.popup:
            finder.update()


def start(app):
    if not hasattr(app, "shell"):
        app.hold()
        app.shell = Shell(app)
    else:
        app.shell.search()


if __name__ == "__main__":
    Gdk.set_program_class("Luma")
    app = Gtk.Application(application_id="io.luma.Shell")
    app.connect("activate", start)
    sys.exit(app.run(sys.argv))
