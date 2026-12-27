"""Settings pages and quick controls are part of the shell process."""

import threading, subprocess
from pathlib import Path
from gi.repository import Gtk, GLib, GdkPixbuf, Gio
from integration import watcher
from visuals import row, btn, glyph, label
from system import (
    layout_pair,
    query,
    PAPERS,
    NAMES,
    LAYOUTS,
    COLORS,
    DEFAULTS,
    thumbnail,
    cover,
)
from dock import NAMES as APPS

PAGES = [
    ("appearance", "palette", "Appearance", "المظهر"),
    ("wall", "wallpaper", "Wallpaper", "الخلفيات"),
    ("dock", "dock", "Dock", "الشريط السفلي"),
    ("bar", "panels-top-left", "Menu Bar", "الشريط العلوي"),
    ("devices", "wifi", "Connections", "الاتصالات"),
    ("keys", "keyboard", "Keyboard", "لوحة المفاتيح"),
    ("daily", "sliders-horizontal", "General", "عام"),
    ("security", "shield-check", "Security", "الأمان"),
]


class Settings:
    def button_group(self, items, chosen, fn):
        box = row(gap=5)
        box.set_homogeneous(True)
        for i, item in enumerate(items):
            b = btn(item, lambda i=i: fn(i), "chosen" if i == chosen else "tile")
            b.get_child().set_halign(Gtk.Align.CENTER)
            box.add(b)
        return box

    def set_value(self, key, val, page=None):
        self.cfg[key] = val
        if key == "motion":
            Gtk.Settings.get_default().set_property("gtk-enable-animations", val)
        self.commit()
        if key == "arabic":
            self.integration.render()
        if key == "favorites":
            self.dock.reload_favorites()
        if key == "dnd" and val:
            self.notices.hide()
        if key in ("mode", "accent", "wall", "pair", "arabic"):
            self.theme()
        elif key in ("size", "magnify", "motion", "pins", "favorites", "dock_mode"):
            self.window_style()
            self.dock.refresh()
            self.dock.wake()
        else:
            self.build_bar()
        if page:
            self.settings(page)

    def toggle(self, key, title):
        line = row(label(title, "strong"))
        switch = Gtk.Switch()
        switch.set_active(self.cfg[key])
        switch.connect(
            "notify::active", lambda s, _: self.set_value(key, s.get_active())
        )
        line.pack_end(switch, False, False, 0)
        return line

    def slider(self, key, initial, lo, hi, fn):
        v = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, 1)
        v.set_draw_value(False)
        v.set_value(initial)
        v.connect("value-changed", lambda s: fn(round(s.get_value())))
        b = row(glyph(key, 19, self.accent))
        b.pack_start(v, True, True, 0)
        return b

    def card(self, *items):
        b = row(*items, gap=12, vertical=True)
        b.set_name("inset")
        return b

    def top(self, title):
        b = row(label(title, "head"))
        b.pack_end(btn(glyph("x", 16, self.fg), self.close, "round"), False, False, 0)
        return b

    def sound(self):
        t = self.tr
        volume = self.fact.get("level")
        if volume is None:
            return self.choice(
                "volume-2",
                t("Open sound settings", "فتح إعدادات الصوت"),
                lambda: self.external("pavucontrol"),
            )

        def change(value):
            self.controls.schedule("volume", value)

        def mute():
            self.controls.request("volume", "toggle")
            self.close()

        top = row(label(t("Sound", "الصوت"), "strong"))
        top.pack_end(
            btn(
                (
                    self.tr("Unmute", "إلغاء الكتم")
                    if self.fact.get("muted")
                    else self.tr("Mute", "كتم")
                ),
                mute,
                "small",
            ),
            False,
            False,
            0,
        )
        return self.card(top, self.slider("volume-2", volume, 0, 100, change))

    def poll_once(self):
        self.poll()
        return False

    def idle_time(self, minutes):
        if minutes not in (1, 5, 10, 15):
            return
        if subprocess.call(["xset", "s", str(minutes * 60), str(minutes * 60)]) == 0:
            self.cfg["idle"] = minutes
            self.display_timer()

    def display_timer(self):
        delay = self.cfg["blank"]
        if delay:
            subprocess.run(
                [
                    "xset",
                    "+dpms",
                    "dpms",
                    "0",
                    "0",
                    str(60 * (self.cfg["idle"] + delay)),
                ],
                stderr=subprocess.DEVNULL,
            )

    def change_blank(self, delay):
        self.cfg["blank"] = delay
        if not delay:
            subprocess.run(["xset", "dpms", "default"], stderr=subprocess.DEVNULL)
        self.display_timer()
        self.commit()
        self.settings("security")

    def brightness(self, keyboard=False):
        key = "keyboard" if keyboard else "screen"
        title = (
            self.tr("Keyboard light", "إضاءة لوحة المفاتيح")
            if keyboard
            else self.tr("Brightness", "السطوع")
        )
        level = self.fact.get("keylight" if keyboard else "brightness")
        if level is None:
            return label(title + self.tr(" unavailable", " غير متاح"), "sub")
        value = label(str(level) + "%", "sub")

        def adjust(n):
            value.set_text(str(n) + "%")
            self.controls.schedule(key, n)

        header = row(label(title, "strong"))
        header.pack_end(value, False, False, 0)
        return self.card(
            header,
            self.slider(
                "keyboard" if keyboard else "sun",
                level,
                0 if keyboard else 5,
                100,
                adjust,
            ),
        )

    def control(self):
        t = self.tr

        def tile(key, txt, sub, fn):
            icon = glyph(key, 18)
            icon.set_valign(Gtk.Align.CENTER)
            icon.set_name("dot")
            return btn(
                row(
                    icon,
                    row(
                        label(txt, "strong"),
                        label(sub, "sub", 13),
                        gap=2,
                        vertical=True,
                    ),
                ),
                fn,
                "tile",
            )

        def pair(*a):
            line = row(*a)
            line.set_homogeneous(True)
            return line

        def mode():
            self.close()
            self.set_value("mode", int(not self.dark))
            self.control()

        def motion():
            self.close()
            self.set_value("motion", not self.cfg["motion"])
            self.control()

        power = self.fact.get("power")
        b = row(
            self.top(t("Control Center", "مركز التحكم")),
            pair(
                tile(
                    self.fact.get("net", "wifi-off"),
                    t("Network", "الشبكة"),
                    self.fact.get("ssid") or t("Offline", "غير متصل"),
                    self.wifi,
                ),
                tile(
                    "moon" if self.dark else "sun",
                    t("Appearance", "المظهر"),
                    t("Dark", "داكن") if self.dark else t("Light", "فاتح"),
                    mode,
                ),
            ),
            pair(
                tile(
                    "monitor",
                    t("Display", "الشاشة"),
                    f"{self.W} × {self.H}",
                    lambda: self.external("arandr"),
                ),
                tile(
                    "sparkles",
                    t("Motion", "الحركة"),
                    t("On", "مفعلة") if self.cfg["motion"] else t("Reduced", "مخفّفة"),
                    motion,
                ),
            ),
            self.sound(),
            pair(
                self.choice(
                    "activity", t("Activity", "النشاط"), lambda: self.launch(11)
                ),
                self.choice(
                    "lock-keyhole",
                    t("Lock", "قفل"),
                    lambda: self.external("luma-lock"),
                ),
            ),
            Gtk.Separator(),
            self.choice(
                "settings",
                t("System Settings", "إعدادات النظام"),
                self.settings,
                f"{power}%" if power != None else "Super ,",
            ),
            vertical=True,
            gap=10,
        )
        if self.fact.get("brightness") is not None and self.H > 660:
            extra = self.brightness()
            b.add(extra)
            b.reorder_child(extra, 3)
        self.sheet("control", b, 394)

    def set_layout(self, layout, initial=False):
        # Native XKB switching works in all windows, including while the shell restarts.
        inherit = initial and not layout
        if inherit:
            fields = dict(
                line.split(":", 1)
                for line in query("setxkbmap", "-query").splitlines()
                if ":" in line
            )
            layout = fields.get("layout", "us").strip()
        elif not all(code in LAYOUTS for code in layout.split(",")):
            return
        layout = layout_pair(layout)
        args = ["setxkbmap", "-layout", layout]
        args += ["-variant", fields.get("variant", "").strip() if inherit else ""]
        args += ["-option", "grp:alt_shift_toggle", "-option", "grp:win_space_toggle"]
        if subprocess.call(args) == 0:
            if not initial:
                self.cfg["layout"] = layout
                self.commit()
            self.fact["layout"] = layout
            self.status_icons()

    def settings(self, page="appearance"):
        t = self.tr
        cfg = self.cfg
        nav = row(
            row(glyph("brand", 28, self.accent), label("Luma", "head")),
            vertical=True,
            gap=5,
        )
        nav.set_name("sidebar")
        nav.set_size_request(182, -1)
        for slug, icon, en, ar in PAGES:
            selected = slug == page
            if selected:
                title = t(en, ar)
            nav.add(
                btn(
                    row(
                        glyph(icon, 18, "#ffffff" if selected else self.accent),
                        label(t(en, ar), "strong"),
                    ),
                    lambda p=slug: self.settings(p),
                    "chosen" if selected else "",
                )
            )
        nav.pack_end(
            btn(
                "English" if cfg["arabic"] else "العربية",
                lambda: self.set_value("arabic", not cfg["arabic"], page),
                "tile",
            ),
            False,
            False,
            0,
        )
        main = row(vertical=True, gap=13)
        main.set_margin_start(5)
        main.set_margin_end(8)
        main.set_margin_top(4)
        main.set_margin_bottom(6)
        if page == "appearance":
            art = Gtk.Image.new_from_pixbuf(
                self.photo.scale_simple(160, 90, GdkPixbuf.InterpType.BILINEAR)
            )
            summary = row(
                label(
                    (
                        NAMES[self.index]
                        if self.index < len(NAMES)
                        else t("Custom", "خلفية خاصة")
                    ),
                    "head",
                ),
                btn(
                    t("Change wallpaper", "تغيير الخلفية"),
                    lambda: self.settings("wall"),
                    "tile",
                ),
                vertical=True,
            )
            main.add(row(art, summary, gap=20))
            main.add(
                self.button_group(
                    [t("Light", "فاتح"), t("Dark", "داكن"), t("Automatic", "تلقائي")],
                    cfg["mode"],
                    lambda i: self.set_value("mode", i, page),
                )
            )
            main.add(
                label(
                    t(
                        "Automatic switches to dark at 19:00 and light at 07:00.",
                        "التلقائي يفعّل المظهر الداكن من ٧ مساءً إلى ٧ صباحًا.",
                    ),
                    "sub",
                )
            )
            colors = row(gap=10)
            for i, col in enumerate(COLORS):
                mark = glyph(
                    "circle-check" if i == cfg["accent"] else "circle", 23, col
                )
                colors.add(
                    btn(
                        mark, lambda i=i: self.set_value("accent", i, page), "tile", col
                    )
                )
            main.add(
                self.card(label(t("Accent color", "لون التمييز"), "strong"), colors)
            )
            main.add(
                self.card(
                    self.toggle(
                        "pair",
                        t("Match wallpaper to appearance", "مزامنة الخلفية مع المظهر"),
                    ),
                    self.toggle("motion", t("Interface animations", "حركات الواجهة")),
                )
            )
        elif page == "wall":
            main.add(
                self.choice(
                    "folder-open",
                    t("Choose a picture…", "اختر صورة من جهازك…"),
                    self.choose_file,
                    "JPEG  PNG  WebP",
                )
            )
            grid = Gtk.Grid(column_spacing=9, row_spacing=12)
            main.add(grid)
            jobs = []
            for i, name in enumerate(NAMES):
                image = Gtk.Image()
                image.set_size_request(128, 70)
                b = btn(
                    image,
                    lambda i=i: self.choose_wall(i),
                    "selected" if i == self.index else "paper",
                    name,
                )
                caption = label(name, "sub")
                caption.set_halign(Gtk.Align.CENTER)
                grid.attach(row(b, caption, gap=4, vertical=True), i % 3, i // 3, 1, 1)
                jobs.append((i, image))

            def fill():
                for i, widget in jobs:
                    if not widget.get_parent():
                        break
                    try:
                        GLib.idle_add(widget.set_from_pixbuf, thumbnail(i, 128))
                    except Exception as e:
                        print(e)

            threading.Thread(target=fill, daemon=True).start()
        elif page == "dock":
            main.add(
                self.card(
                    label(t("Icon size", "حجم الأيقونات"), "strong"),
                    self.slider(
                        "dock", cfg["size"], 38, 64, lambda n: self.set_value("size", n)
                    ),
                    self.toggle("magnify", t("Magnify on hover", "تكبير عند المرور")),
                    label(t("Dock visibility", "ظهور الشريط"), "strong"),
                    self.button_group(
                        [
                            t("Always show", "ظاهر دائمًا"),
                            t("Hide in apps", "إخفاء مع البرامج"),
                            t("Auto-hide", "إخفاء تلقائي"),
                        ],
                        cfg["dock_mode"],
                        lambda n: self.set_value("dock_mode", n, page),
                    ),
                    label(
                        t(
                            "Move to the bottom edge to bring the Dock back.",
                            "حرّك المؤشر إلى أسفل الشاشة لإظهار الشريط.",
                        ),
                        "sub",
                    ),
                )
            )
            main.add(
                label(
                    t(
                        "Pinned apps  ·  Click to add or remove",
                        "التطبيقات المثبّتة  ·  انقر للإضافة أو الإزالة",
                    ),
                    "strong",
                )
            )
            grid = Gtk.Grid(column_spacing=7, row_spacing=7)

            def pin(i):
                values = list(cfg["pins"])
                if i in values and len(values) > 1:
                    values.remove(i)
                elif i not in values:
                    values.append(i)
                self.set_value("pins", values, page)

            for slot, i in enumerate([*range(9), 11, 12]):
                image = Gtk.Image.new_from_pixbuf(
                    self.dock.icons[i].scale_simple(46, 46, 2)
                )
                grid.attach(
                    btn(
                        image,
                        lambda j=i: pin(j),
                        "selected" if i in cfg["pins"] else "paper",
                        t(*APPS[i]),
                    ),
                    slot % 6,
                    slot // 6,
                    1,
                    1,
                )
            main.add(grid)
            main.add(
                self.choice(
                    "refresh-cw",
                    t("Restore default order", "استعادة الترتيب الأصلي"),
                    lambda: self.set_value("pins", list(DEFAULTS["pins"]), page),
                )
            )

            def reorder(key, index, step):
                values = list(cfg[key])
                dest = index + step
                if 0 <= dest < len(values):
                    values[index], values[dest] = values[dest], values[index]
                    self.set_value(key, values, page)

            for key in ("pins", "favorites"):
                if not cfg[key]:
                    continue
                listing = self.card(
                    label(
                        (
                            t("Dock order", "ترتيب الشريط")
                            if key == "pins"
                            else t("Pinned apps", "التطبيقات المثبتة")
                        ),
                        "strong",
                    )
                )
                for index, item in enumerate(cfg[key]):
                    line = row(label(self.dock.names.get(item, str(item)), limit=27))
                    for step, icon in [(1, "chevron-down"), (-1, "chevron-up")]:
                        arrow = btn(
                            glyph(icon, 18, self.accent),
                            lambda k=key, i=index, d=step: reorder(k, i, d),
                            "small",
                        )
                        arrow.set_sensitive(0 <= index + step < len(cfg[key]))
                        line.pack_end(arrow, False, False, 0)
                    listing.add(line)
                main.add(listing)
        elif page == "bar":
            main.add(
                self.card(
                    *[
                        self.toggle(k, t(en, ar))
                        for k, en, ar in [
                            ("net", "Network", "الشبكة"),
                            ("battery", "Battery when present", "البطارية عند توفرها"),
                            (
                                "low_battery",
                                "Low battery alerts",
                                "تنبيهات انخفاض البطارية",
                            ),
                            ("percent", "Battery percentage", "نسبة الشحن"),
                            ("audio", "Volume", "الصوت"),
                            ("keyboard", "Keyboard layout", "تخطيط لوحة المفاتيح"),
                            ("tray", "Tray icons (XEmbed)", "أيقونات الخلفية (XEmbed)"),
                            ("seconds", "Show seconds", "عرض الثواني"),
                            ("clock24", "24-hour time", "نظام ٢٤ ساعة"),
                        ]
                    ]
                )
            )
        elif page == "devices":
            main.add(
                self.card(
                    label(t("Network", "الشبكة"), "strong"),
                    label(
                        self.fact.get("ssid")
                        or t("No active connection", "لا يوجد اتصال نشط"),
                        "sub",
                        35,
                    ),
                    self.choice(
                        "wifi",
                        t("Join or switch a network", "اتصال بشبكة أو تبديلها"),
                        self.wifi,
                    ),
                    self.choice(
                        "network",
                        t("Manage connections", "إدارة الاتصالات"),
                        lambda: self.external("nm-connection-editor"),
                    ),
                    self.choice(
                        "bluetooth",
                        t("Bluetooth devices", "أجهزة بلوتوث"),
                        lambda: self.external("blueman-manager"),
                    ),
                )
            )

            def direction(key, index):
                self.cfg[key] = index
                self.commit()
                self.controls.scroll(key.split("_")[0])
                self.settings(page)

            for key, en, ar in [
                ("mouse_scroll", "Mouse scrolling", "تمرير الفأرة"),
                ("touchpad_scroll", "Touchpad scrolling", "تمرير لوحة اللمس"),
            ]:
                main.add(
                    self.card(
                        label(t(en, ar), "strong"),
                        self.button_group(
                            ["Ubuntu", t("Standard", "تقليدي"), t("Natural", "طبيعي")],
                            cfg[key],
                            lambda i, k=key: direction(k, i),
                        ),
                    )
                )
            main.add(self.brightness())
            if self.fact.get("keylight") is not None:
                main.add(self.brightness(True))
            main.add(
                self.choice(
                    "mic-off" if self.fact.get("mic_muted") else "mic",
                    t("Toggle microphone", "تبديل كتم الميكروفون"),
                    lambda: self.controls.request("mic", "toggle"),
                    "Super F4",
                )
            )
            main.add(self.sound())
            main.add(
                self.card(
                    self.choice(
                        "headphones",
                        t("Audio devices", "أجهزة الصوت"),
                        lambda: self.external("pavucontrol"),
                    ),
                    self.choice(
                        "monitor",
                        t("Display settings", "إعدادات الشاشة"),
                        lambda: self.external("arandr"),
                    ),
                )
            )
        elif page == "keys":

            def switch(i):
                self.kb.switch(i)
                self.status_icons()
                self.settings(page)

            if self.layouts:
                main.add(
                    label(t("Current input source", "مصدر الإدخال الحالي"), "strong")
                )
                main.add(
                    self.button_group(
                        [i.upper() for i in self.layouts],
                        self.group % len(self.layouts),
                        switch,
                    )
                )
            layouts = list(LAYOUTS)
            combos = []
            for j in range(2):
                cb = Gtk.ComboBoxText()
                for code in layouts:
                    cb.append(code, LAYOUTS[code])
                cb.set_active_id(
                    self.layouts[j]
                    if j < len(self.layouts) and self.layouts[j] in layouts
                    else ["us", "ara"][j]
                )
                combos.append(cb)

            def apply():
                self.set_layout(
                    ",".join(dict.fromkeys(c.get_active_id() for c in combos))
                )
                self.settings(page)

            main.add(
                self.card(
                    label(
                        t(
                            "Layouts  ·  Win + Space  /  Alt + Shift",
                            "اللغتان  ·  Win + Space  /  Alt + Shift",
                        ),
                        "strong",
                    ),
                    row(*combos),
                    btn(t("Apply to Luma", "تطبيق في Luma"), apply, "tile"),
                )
            )
            main.add(
                self.card(
                    *[
                        row(label(keys, "strong"), label(t(en, ar), "sub"))
                        for keys, en, ar in [
                            ("Super", "App search", "بحث التطبيقات"),
                            ("Super + A", "Wi-Fi networks", "شبكات واي فاي"),
                            ("Ctrl Alt T", "Luma Terminal", "الطرفية"),
                            (
                                "Super F1 / F2 / F3",
                                "Mute / volume − / +",
                                "الكتم والصوت",
                            ),
                            ("Super F4", "Microphone mute", "كتم الميكروفون"),
                            (
                                "Super F5 / F6 / F7",
                                "Keyboard light · cycle / − / +",
                                "إضاءة المفاتيح",
                            ),
                            ("Super F11 / F12", "Screen brightness", "سطوع الشاشة"),
                            ("Ctrl Shift Esc", "Activity monitor", "مدير المهام"),
                            (
                                "Super + ← ↑ → ↓",
                                "Tile or restore windows",
                                "ترتيب النوافذ",
                            ),
                            ("Super + 1 … 4", "Switch workspace", "تغيير مساحة العمل"),
                            (
                                "Super Ctrl Shift ← →",
                                "Move window to desk",
                                "نقل النافذة",
                            ),
                            ("Super + N", "Notifications", "الإشعارات"),
                            ("Super + E", "Files", "الملفات"),
                            ("Super + I", "Quick Look", "المعاينة"),
                            (
                                "Super + Space",
                                "Switch input language",
                                "تبديل لغة الكتابة",
                            ),
                            (
                                "Print / Super Shift S",
                                "Screen / Region",
                                "تصوير الشاشة أو جزء",
                            ),
                            (
                                "Ctrl + A C X V",
                                "Select, copy, cut, paste",
                                "تحديد ونسخ وقص ولصق",
                            ),
                            ("Ctrl Shift N", "New folder", "مجلد جديد"),
                            (
                                "Ctrl + Z",
                                "Undo icon placement",
                                "تراجع عن تحريك أيقونة",
                            ),
                            ("F2 / Delete", "Rename / Trash", "تسمية أو مهملات"),
                            ("Super + W", "All windows", "النوافذ المفتوحة"),
                            ("Super + L", "Lock screen", "قفل الشاشة"),
                            ("Super + D", "Show desktop", "سطح المكتب"),
                            ("Super + C", "Control Center", "مركز التحكم"),
                        ]
                    ]
                )
            )
        elif page == "daily":
            main.add(
                self.card(
                    self.toggle(
                        "snap",
                        t("Snap windows at screen edges", "محاذاة النوافذ عند الحواف"),
                    ),
                    self.toggle(
                        "auto_copy",
                        t(
                            "Copy selected Luma text automatically",
                            "نسخ النص المحدد في Luma تلقائيًا",
                        ),
                    ),
                    self.toggle(
                        "file_search",
                        t(
                            "Find local files in search",
                            "إظهار الملفات المحلية في البحث",
                        ),
                    ),
                    self.toggle("dnd", t("Do not disturb", "عدم الإزعاج")),
                    self.choice(
                        "sparkles",
                        t("Welcome tour", "جولة ترحيبية"),
                        self.integration.welcome,
                    ),
                )
            )
            apps = {
                a.get_id(): a
                for a in Gio.AppInfo.get_all()
                if a.should_show() and a.get_id()
            }

            def startup(ident):
                if not ident:
                    return
                values = list(cfg["startup"])
                if ident in values:
                    values.remove(ident)
                elif len(values) < 12:
                    values.append(ident)
                self.set_value("startup", values, page)

            group = self.card(
                label(t("Open at login", "فتح عند تسجيل الدخول"), "strong")
            )
            for ident in cfg["startup"]:
                title_app = apps[ident].get_display_name() if ident in apps else ident
                line = row(label(title_app, limit=29))
                line.pack_end(
                    btn(
                        glyph("minus", 18, self.accent),
                        lambda i=ident: startup(i),
                        "tile",
                    ),
                    False,
                    False,
                    0,
                )
                group.add(line)
            if len(cfg["startup"]) < 12:
                combo = Gtk.ComboBoxText()
                combo.append("", t("Choose an application", "اختر تطبيقًا"))
                for ident in sorted(
                    apps, key=lambda i: apps[i].get_display_name().casefold()
                ):
                    if ident not in cfg["startup"]:
                        combo.append(ident, apps[ident].get_display_name()[:31])
                combo.set_active(0)
                group.add(
                    row(
                        combo,
                        btn(
                            glyph("plus", 18, self.accent),
                            lambda: startup(combo.get_active_id()),
                            "tile",
                        ),
                    )
                )
            main.add(group)
            main.add(
                self.card(
                    label(t("Everyday tools", "أدوات يومية"), "strong"),
                    *[
                        self.choice(icon, t(en, ar), lambda c=cmd: self.external(c))
                        for icon, cmd, en, ar in [
                            (
                                "monitor-play",
                                "vlc",
                                "VLC media player",
                                "مشغل الفيديو VLC",
                            ),
                            ("audio-lines", "rhythmbox", "Music", "الموسيقى"),
                            ("files", "evince", "PDF reader", "قارئ PDF"),
                            ("image", "ristretto", "Photos", "الصور"),
                            ("app-window", "luma-notes", "Text editor", "محرر النصوص"),
                            (
                                "folder-open",
                                "file-roller",
                                "Archive manager",
                                "مدير الأرشيف",
                            ),
                            (
                                "layout-grid",
                                "gnome-calculator",
                                "Calculator",
                                "الآلة الحاسبة",
                            ),
                            (
                                "monitor",
                                "xfce4-screenshooter",
                                "Screenshot",
                                "لقطة شاشة",
                            ),
                            ("bluetooth", "blueman-manager", "Bluetooth", "بلوتوث"),
                        ]
                    ],
                )
            )
        elif page == "security":
            main.add(
                self.card(
                    label(t("Session lock", "قفل الجلسة"), "head"),
                    label(
                        (
                            t(
                                "Automatic lock watcher running",
                                "مراقب القفل التلقائي يعمل",
                            )
                            if watcher()
                            else t(
                                "Automatic lock not verified",
                                "لم يُتحقق من القفل التلقائي",
                            )
                        ),
                        "sub",
                    ),
                    label(t("Idle timeout in minutes", "مهلة الخمول بالدقائق"), "sub"),
                    self.button_group(
                        ["1", "5", "10", "15"],
                        [1, 5, 10, 15].index(cfg["idle"]),
                        lambda i: self.change_idle(i),
                    ),
                    self.choice(
                        "lock-keyhole",
                        t("Lock now", "قفل الآن"),
                        lambda: self.external("luma-lock"),
                        "Super L",
                    ),
                )
            )
            main.add(
                self.card(
                    self.toggle(
                        "lid",
                        t(
                            "Lock on lid close (UPower)",
                            "القفل عند إغلاق الغطاء (UPower)",
                        ),
                    ),
                    label(
                        t(
                            "Sleep locking requires xss-lock and logind.",
                            "يتطلب قفل السكون خدمتَي xss-lock وlogind.",
                        ),
                        "sub",
                    ),
                    label(
                        t(
                            "Turn off display after idle lock · minutes",
                            "إطفاء الشاشة بعد قفل الخمول بالدقائق",
                        ),
                        "strong",
                    ),
                    self.button_group(
                        [t("System", "النظام"), "1", "5", "10"],
                        [0, 1, 5, 10].index(cfg["blank"]),
                        lambda i: self.change_blank([0, 1, 5, 10][i]),
                    ),
                    self.choice(
                        "activity",
                        t("Running apps and processes", "التطبيقات والعمليات النشطة"),
                        lambda: self.launch(11),
                    ),
                    self.choice("log-out", t("Log out…", "تسجيل الخروج…"), self.logout),
                )
            )
            main.add(
                label(
                    t("Luma 0.7   ·   X11 / Openbox", "Luma 0.7   ·   X11 / Openbox"),
                    "sub",
                )
            )
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_min_content_height(min(428, max(290, self.H - 216)))
        sc.set_min_content_width(472)
        sc.set_size_request(472, -1)
        sc.add(main)
        body = row(self.top(title), sc, vertical=True, gap=12)
        self.sheet("settings", row(nav, body, gap=19), 704, "center", persistent=True)

    def change_idle(self, i):
        self.idle_time([1, 5, 10, 15][i])
        self.commit()
        self.settings("security")

    def choose_wall(self, i):
        self.cfg["pair"] = False
        self.cfg["wall"] = i
        self.commit()
        self.theme()
        self.close()

    def choose_file(self):
        d = Gtk.FileChooserDialog(
            title=self.tr("Wallpaper", "الخلفيات"),
            transient_for=self.popup,
            action=Gtk.FileChooserAction.OPEN,
        )
        d.add_buttons(
            Gtk.STOCK_CANCEL,
            Gtk.ResponseType.CANCEL,
            Gtk.STOCK_OPEN,
            Gtk.ResponseType.OK,
        )
        f = Gtk.FileFilter()
        for mime in ("image/jpeg", "image/png", "image/webp"):
            f.add_mime_type(mime)
        d.add_filter(f)
        chosen = d.get_filename() if d.run() == Gtk.ResponseType.OK else None
        d.destroy()
        if chosen:
            try:
                path = Path(chosen)
                if (
                    path.suffix.lower() not in (".jpg", ".jpeg", ".webp", ".png")
                    or not path.is_file()
                ):
                    raise ValueError()
                cover(path, 110, 60)
            except Exception:
                from subprocess import Popen

                Popen(
                    [
                        "zenity",
                        "--error",
                        "--text",
                        self.tr("Cannot open picture", "تعذر فتح الصورة"),
                    ]
                )
                return
            self.cfg["custom"] = chosen
            self.choose_wall(len(PAPERS))
