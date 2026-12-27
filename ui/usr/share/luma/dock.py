"""Fish-eye dock with window grouping and a shaped X11 input region."""

import shutil, math, time, cairo
from gi.repository import Gdk, GdkPixbuf, Gtk, GLib, Wnck, Gio, Pango, PangoCairo
from visuals import label

NAMES = [
    ("Files", "الملفات"),
    ("Applications", "التطبيقات"),
    ("Browser", "المتصفح"),
    ("Mail", "البريد"),
    ("Photos", "الصور"),
    ("Notes", "الملاحظات"),
    ("Terminal", "الطرفية"),
    ("Settings", "الإعدادات"),
    ("Music", "الموسيقى"),
    ("Downloads", "التنزيلات"),
    ("Trash", "المهملات"),
    ("Activity", "النشاط"),
    ("VLC media player", "مشغّل الفيديو VLC"),
]
ALIASES = {
    0: ["thunar", "org.gnome.nautilus"],
    2: ["firefox", "firefox-esr", "chromium", "google-chrome", "google-chrome-stable", "brave-browser"],
    3: ["thunderbird", "evolution"],
    4: ["ristretto", "eog", "loupe"],
    5: ["luma notes", "luma-notes", "io.luma.notes"],
    6: ["luma terminal", "luma-terminal", "io.luma.terminal"],
    8: ["rhythmbox"],
    11: ["luma-activity", "io.luma.activity", "activity.py", "luma activity"],
    12: ["vlc"],
}


def rounded(c, x, y, w, h, r):
    c.new_sub_path()
    for i, (cx, cy) in enumerate(
        [(x + w - r, y + r), (x + w - r, y + h - r), (x + r, y + h - r), (x + r, y + r)]
    ):
        c.arc(cx, cy, r, (i - 1) * math.pi / 2, i * math.pi / 2)
    c.close_path()


class Dock:
    def __init__(self, shell):
        self.s = shell
        self.cfg = shell.cfg
        self.icons = {
            i: GdkPixbuf.Pixbuf.new_from_file_at_scale(f"icons/{i}.svg", 88, 88, True)
            for i in range(len(NAMES))
        }
        self.favorites = {}
        self.reload_favorites()
        self.wn = Wnck.Screen.get_default()
        self.wn.force_update()
        self.w = shell.window(Gdk.WindowTypeHint.DOCK, 0, shell.H - 142, shell.W, 142)
        self.w.add_events(
            Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.LEAVE_NOTIFY_MASK
            | Gdk.EventMask.ENTER_NOTIFY_MASK
        )
        self.w.connect("draw", self.draw)
        for sig in [
            "motion-notify-event",
            "leave-notify-event",
            "enter-notify-event",
            "button-press-event",
        ]:
            self.w.connect(sig, self.motion)
        self.hover = -1
        self.click = None
        self.start = 0
        self.timer = 0
        self.visible = 0 if self.cfg["dock_mode"] == 2 else 1
        self.watch = {}
        self.covered = False
        self.revealed = False
        self.slide_start = 0
        self.slide_from = self.target = self.visible
        self.hide_timer = 0
        self.inside = False
        self.offset = 0
        self.items = []
        self.refresh()
        self.w.show_all()
        self.w.set_keep_above(True)
        self.region()
        for sig in (
            "window-opened",
            "window-closed",
            "active-window-changed",
            "active-workspace-changed",
            "showing-desktop-changed",
        ):
            self.wn.connect(sig, self.refresh)

    def installed(self):
        self.available={1,5,6,7,11}
        self.native={}
        self.lookup_apps={}
        lookup=Gtk.IconTheme.get_default()
        apps={}
        for app in Gio.AppInfo.get_all():
            exe=(app.get_executable() or "").split("/")[-1]
            if not app.should_show() or not shutil.which(app.get_executable() or ""):continue
            for alias in [exe, app.get_startup_wm_class(), (app.get_id() or "").removesuffix(".desktop")]:
                if alias:self.lookup_apps[alias.lower()]=app
            apps[exe.lower()]=app
            apps[(app.get_id() or "").lower().removesuffix(".desktop")]=app
        for k,aliases in ALIASES.items():
            app=next((apps.get(x) for x in aliases if x in apps),None)
            if app:
                self.available.add(k)
                self.native[k]=app
                try:
                    icon=app.get_icon()
                    info=lookup.lookup_by_gicon(icon,80,Gtk.IconLookupFlags.FORCE_SIZE) if icon else None
                    if info:self.icons[k]=info.load_icon()
                except (GLib.Error,TypeError):pass
            elif k not in (2,3) and shutil.which(aliases[0]):self.available.add(k)
        if shutil.which("thunar"):self.available.add(0)

    def reload_favorites(self):
        self.installed()
        self.favorites.clear()
        icon_theme = Gtk.IconTheme.get_default()
        for ident in self.cfg["favorites"]:
            info = Gio.DesktopAppInfo.new(ident)
            if not info or not shutil.which(info.get_executable() or ""):
                continue
            self.favorites[ident] = info
            self.icons[ident] = self.icons[1]
            if info.get_icon():
                try:
                    source = icon_theme.lookup_by_gicon(
                        info.get_icon(), 112, Gtk.IconLookupFlags.FORCE_SIZE
                    )
                    if source:
                        self.icons[ident] = source.load_icon()
                except GLib.Error:
                    pass

    def refresh(self, *_):
        self.groups = {}
        self.names = {i: self.s.tr(*pair) for i, pair in enumerate(NAMES)}
        classes = {}
        for ident, info in self.favorites.items():
            self.names[ident] = info.get_display_name()
            for alias in [
                info.get_startup_wm_class(),
                info.get_executable().split("/")[-1],
                ident[:-8],
                ident[:-8].split(".")[-1],
            ]:
                if alias:
                    classes[alias.lower()] = ident
        self.apps = []
        for win in self.wn.get_windows():
            if win.is_skip_tasklist() or win.get_window_type() not in (
                Wnck.WindowType.NORMAL,
                Wnck.WindowType.DIALOG,
            ):
                continue
            cls = (
                win.get_class_group_name() or win.get_class_instance_name() or ""
            ).lower()
            if cls in ("luma", "shell.py"):
                continue
            self.apps.append(win)
            key = next(
                (k for k, v in ALIASES.items() if cls in v), cls or str(win.get_xid())
            )
            if cls in classes:
                key = classes[cls]
            if isinstance(key, str) and key not in self.favorites:
                self.icons[key] = win.get_icon() or self.icons[1]
                group=win.get_class_group()
                self.names[key]=(group and group.get_name()) or win.get_name() or "App"
                app=self.lookup_apps.get(cls)
                if app:
                    self.names[key]=app.get_display_name()
                    if app.get_icon():
                        try:
                            source=Gtk.IconTheme.get_default().lookup_by_gicon(app.get_icon(),96,Gtk.IconLookupFlags.FORCE_SIZE)
                            if source:self.icons[key]=source.load_icon()
                        except GLib.Error:pass
            self.groups.setdefault(key, []).append(win)
        pins = [i for i in self.cfg["pins"] if i in self.available] + list(self.favorites)
        for k,app in self.native.items():self.names[k]=app.get_display_name().removeprefix("Luma ")
        extra = [k for k in self.groups if k not in pins][
            : max(1, min(8, self.s.W // 48 - len(pins) - 3))
        ]
        self.items = pins + extra + [9, 10]
        # Short, readable captions. The full desktop entry stays in the application list.
        for i,caption in {0:"Files",1:"Apps",9:"Downloads",12:"VLC"}.items():
            if self.s.tr("en","ar")=="en":self.names[i]=caption
        for i,name in list(self.names.items()):
            self.names[i]={"Google Chrome":"Chrome","Chromium Web Browser":"Chromium",
              "Firefox ESR":"Firefox","Firefox Web Browser":"Firefox","Visual Studio Code":"VS Code",
              "Image Viewer":"Photos","GNU Image Manipulation Program":"GIMP"}.get(name,name)
        self.captions={}
        for win in set(self.watch) - set(self.apps):
            for h in self.watch.pop(win):
                win.disconnect(h)
        for win in self.apps:
            if win not in self.watch:
                self.watch[win] = [
                    win.connect(sig, self.visibility)
                    for sig in ("state-changed", "workspace-changed")
                ]
        self.visibility()
        self.base = min(self.cfg["size"], (self.s.W - 110) / len(self.items) - 3)
        self.sizes = [self.base] * len(self.items)
        self.hover = -1
        self.layout()
        self.region()
        self.w.queue_draw()
        self.s.update_active(self.wn.get_active_window())

    def layout(self):
        spacing=max(3,min(20,(self.s.W-55-sum(self.sizes))/max(1,len(self.items)-1)))
        self.caption_width=int(self.base+spacing-2)
        total = sum(self.sizes) + spacing * (len(self.items) - 1) + 21 + 18
        self.left = (self.s.W - total) / 2
        x = self.left + 9
        self.pos = []
        for i, v in enumerate(self.sizes):
            if i == len(self.items) - 2:
                self.sep = x + 9
                x += 21
            self.pos.append(x + v / 2)
            x += v + spacing
        self.top = 101 - self.base
        self.offset = (1 - self.visible) * (158 - self.top)

    def visibility(self, *_):
        workspace = self.wn.get_active_workspace()
        busy = bool(
            workspace
            and not self.wn.get_showing_desktop()
            and any(
                w.is_visible_on_workspace(workspace) and not w.is_minimized()
                for w in self.apps
            )
        )
        hide = self.cfg["dock_mode"] == 2 or (self.cfg["dock_mode"] == 1 and busy)
        if hide != self.covered:
            self.covered = hide
            self.revealed = False
            self.hover = -1
            self.inside = False
            self.wake()

    def conceal(self):
        self.hide_timer = 0
        if not self.inside:
            self.revealed = False
            self.wake()
        return False

    def region(self):
        if self.w.get_realized():
            # A two-pixel edge keeps the rest of a maximized client clickable.
            hit = cairo.Region()
            if self.covered:
                hit.union(cairo.RectangleInt(0, 140, self.s.W, 2))
            if not self.covered or self.revealed:
                y = int(self.top - (24 if self.inside else 0))
                hit.union(
                    cairo.RectangleInt(
                        int(self.left), y, int(self.s.W - 2 * self.left), 142 - y
                    )
                )
            self.w.input_shape_combine_region(hit)
            if not self.s.screen.is_composited():
                # X Shape controls pixels as well as hit-testing without a compositor.
                clip=cairo.Region()
                if self.covered:
                    clip.union(cairo.RectangleInt(0,141,self.s.W,1))
                y0=int(self.top+self.offset)
                width=int(self.s.W-2*self.left)
                height=int(132-self.top)
                if y0<142:
                    for dy in range(min(142-y0,height)):
                        r=min(18,height//2)
                        z=max(0,r-min(dy,height-1-dy))
                        pad=math.ceil(r-math.sqrt(max(0,r*r-z*z)))
                        clip.union(cairo.RectangleInt(int(self.left)+pad,y0+dy,width-2*pad,1))
                self.w.get_window().shape_combine_region(clip,0,0)
            else:
                self.w.get_window().shape_combine_region(None,0,0)

    def draw(self,w,c):
        c.set_operator(cairo.OPERATOR_SOURCE)
        c.set_source_rgba(0,0,0,0)
        c.paint()
        c.set_operator(cairo.OPERATOR_OVER)
        c.translate(0,self.offset)
        tw=self.s.W-2*self.left
        rounded(c,self.left,self.top,tw,132-self.top,18)
        if self.s.dark:c.set_source_rgb(.104,.132,.184)
        else:c.set_source_rgb(.935,.946,.969)
        c.fill_preserve()
        c.set_source_rgba(1,1,1,.2)
        c.set_line_width(1)
        c.stroke()
        c.move_to(self.sep, self.top + 12)
        c.line_to(self.sep, 123)
        c.set_source_rgba(1, 1, 1, 0.43)
        c.stroke()
        for i, (x, size, key) in enumerate(zip(self.pos, self.sizes, self.items)):
            bounce = 0
            if key == self.click and self.cfg["motion"]:
                age = min(1, (time.monotonic() - self.start) / 0.57)
                bounce = 24 * (1 - age) * abs(math.sin(age * math.pi * 2))
            p = self.icons[key]
            c.save()
            c.translate(x - size / 2, 104 - size - min(4,bounce))
            c.scale(size / p.get_width(), size / p.get_height())
            Gdk.cairo_set_source_pixbuf(c, p, 0, 0)
            c.paint()
            c.restore()
            if key in self.groups:
                c.arc(x, 106.5, 2.25, 0, 2 * math.pi)
                (
                    c.set_source_rgba(1, 1, 1, 0.95)
                    if self.s.dark
                    else c.set_source_rgba(0.03, 0.05, 0.12, 0.84)
                )
                c.fill()
            width=self.caption_width
            label_key=(key,width)
            layout=self.captions.get(label_key)
            if layout is None:
                layout=PangoCairo.create_layout(c)
                layout.set_font_description(Pango.FontDescription("Inter Medium 8"))
                layout.set_width(width*Pango.SCALE)
                layout.set_alignment(Pango.Alignment.CENTER)
                layout.set_ellipsize(Pango.EllipsizeMode.END)
                layout.set_text(self.names.get(key,"App").split(" (")[0],-1)
                self.captions[label_key]=layout
            if self.s.dark:c.set_source_rgb(.96,.98,1)
            else:c.set_source_rgb(.07,.10,.18)
            c.move_to(x-width/2,111)
            PangoCairo.show_layout(c,layout)

    def animate(self):
        now = time.monotonic()
        dt = min(0.035, now - getattr(self, "frame", now - 0.016))
        self.frame = now
        speed = 1 - math.exp(-dt * 19) if self.cfg["motion"] else 1
        target = int(not self.covered or self.revealed)
        if self.target != target:
            self.target = target
            self.slide_from = self.visible
            self.slide_start = now
        duration = 0.22 if target else 0.29
        t = min(1, (now - self.slide_start) / duration) if self.cfg["motion"] else 1
        eased = t * t * (3 - 2 * t)
        self.visible = self.slide_from + (target - self.slide_from) * eased
        more = t < 1 or (self.cfg["motion"] and time.monotonic() - self.start < 0.58)
        for i, size in enumerate(self.sizes):
            goal = self.base
            if self.cfg["magnify"] and self.hover >= 0:
                goal += 6 * math.exp(-0.7 * (i - self.hover) ** 2)
            self.sizes[i] += (goal - size) * speed
            more |= abs(goal - self.sizes[i]) > 0.1
        self.layout()
        self.region()
        self.w.queue_draw()
        if not more:
            self.timer = 0
        return more

    def wake(self):
        if not self.timer:
            self.timer = GLib.timeout_add(25, self.animate)

    def motion(self, w, e):
        leaving = e.type == Gdk.EventType.LEAVE_NOTIFY
        if self.hide_timer:
            GLib.source_remove(self.hide_timer)
            self.hide_timer = 0
        if self.covered:
            if not leaving and e.y >= 140:
                self.revealed = True
            if leaving and self.revealed:
                self.hide_timer = GLib.timeout_add(175, self.conceal)
        self.inside = (
            not leaving
            and (not self.covered or self.revealed)
            and self.left <= e.x <= self.s.W - self.left
            and e.y < 139
        )
        self.hover = (
            min(range(len(self.pos)), key=lambda i: abs(self.pos[i] - e.x))
            if self.inside
            else -1
        )
        if (
            e.type == Gdk.EventType.BUTTON_PRESS
            and self.hover >= 0
            and self.visible > 0.7
        ):
            key = self.items[self.hover]
            if e.button == 3:
                (
                    self.s.switcher(self.groups.get(key))
                    if key in self.groups
                    else self.s.settings("dock")
                )
            elif e.button in (1, 2):
                self.start = time.monotonic()
                self.click = key
                if self.covered:
                    self.inside = self.revealed = False
                    self.hover = -1
                if key in self.groups and (e.button == 1 or isinstance(key, str)):
                    group = self.groups[key]
                    active = self.wn.get_active_window()
                    if len(group) == 1 and active == group[0]:
                        active.minimize()
                    elif len(group) > 1 and active in group:
                        self.s.switcher(group)
                    else:
                        ws = group[-1].get_workspace()
                        if ws and ws != self.wn.get_active_workspace():
                            ws.activate(e.time)
                        group[-1].activate(e.time)
                elif key in self.favorites:
                    self.s.open_app(self.favorites[key])
                else:
                    self.s.launch(key)
        self.wake()
