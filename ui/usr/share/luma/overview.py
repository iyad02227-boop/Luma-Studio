"""Workspace maps show geometry and application icons without taking screenshots."""

from gi.repository import Gdk, Gtk, GLib, GdkPixbuf
from visuals import row, btn, glyph, label
from dock import rounded


def activate_window(s, w):
    stamp = Gtk.get_current_event_time() or Gdk.CURRENT_TIME
    s.close()
    if w not in s.dock.apps:
        return
    ws = w.get_workspace()
    if ws and ws != s.dock.wn.get_active_workspace():
        ws.activate(stamp)
    w.activate(stamp)


def scaled_rect(rect, screen, canvas):
    x, y, w, h = rect
    a, b = screen
    width, height = canvas
    left = max(0, x * width / a)
    top = max(0, y * height / b)
    return (
        left,
        top,
        max(0, min(width, (x + w) * width / a) - left),
        max(0, min(height, (y + h) * height / b) - top),
    )


def workspace_map(s, workspace, windows, width):
    height = round(width * s.H / s.W)
    wall = s.photo.scale_simple(width, height, GdkPixbuf.InterpType.BILINEAR)
    area = Gtk.DrawingArea()
    area.set_size_request(width, height)
    snapshots = []
    for w in windows:
        if not w.is_visible_on_workspace(workspace) or w.is_minimized():
            continue
        snapshots.append(
            (
                scaled_rect(w.get_geometry(), (s.W, s.H), (width, height)),
                w.get_mini_icon(),
            )
        )

    def draw(widget, c):
        c.save()
        c.translate((widget.get_allocated_width() - width) / 2, 0)
        rounded(c, 0, 0, width, height, 9)
        c.clip()
        Gdk.cairo_set_source_pixbuf(c, wall, 0, 0)
        c.paint()
        for (x, y, w, h), pix in snapshots:
            if min(w, h) < 7:
                continue
            rounded(c, x + 1, y + 1, w - 2, h - 2, 3)
            c.set_source_rgba(
                *((0.09, 0.11, 0.18) if s.dark else (0.98, 0.99, 1)), 0.89
            )
            c.fill_preserve()
            c.set_source_rgba(0.47, 0.56, 0.74, 0.75)
            c.set_line_width(1)
            c.stroke()
            if pix and min(w, h) > 19:
                Gdk.cairo_set_source_pixbuf(
                    c,
                    pix,
                    round(x + (w - pix.get_width()) / 2),
                    round(y + (h - pix.get_height()) / 2),
                )
                c.paint()
        c.restore()
        return False

    area.connect("draw", draw)
    return area


def overview(s, group=None, refresh=False):
    t = s.tr
    screen = s.dock.wn
    active = screen.get_active_workspace()
    desks = screen.get_workspaces()
    apps = [
        w
        for w in reversed(screen.get_windows_stacked())
        if w in s.dock.apps and (group is None or w in group)
    ]
    maps = row(gap=10)
    maps.set_homogeneous(True)
    width = min(165, max(106, (s.W - 170) // 4))

    def switch(desk):
        s.close()
        desk.activate(Gtk.get_current_event_time())

    for desk in desks[:4]:
        here = desk == active
        count = sum(w.is_on_workspace(desk) for w in s.dock.apps)
        title = row(label(t("Desk ", "مساحة ") + str(desk.get_number() + 1), "strong"))
        title.pack_end(label(str(count)), False, False, 0)
        view = workspace_map(
            s,
            desk,
            [w for w in screen.get_windows_stacked() if w in s.dock.apps],
            width,
        )
        maps.add(
            btn(
                row(view, title, vertical=True, gap=6),
                lambda d=desk: switch(d),
                "chosen" if here else "tile",
            )
        )

    def move(w, desk):
        if w not in s.dock.apps:
            return
        w.move_to_workspace(desk)
        current = s.popup

        def repaint():
            if s.popup == current:
                overview(s, group, True)
            return False

        GLib.timeout_add(130, repaint)

    listing = row(vertical=True, gap=6)
    for win in apps:
        desk = win.get_workspace()
        pic = win.get_icon()
        image = (
            Gtk.Image.new_from_pixbuf(pic.scale_simple(30, 30, 2))
            if pic
            else glyph("app-window", 24, s.accent)
        )
        description = win.get_class_group_name() or t("Application", "تطبيق")
        if win.is_minimized():
            description += "  ·  " + t("Minimized", "مصغّرة")
        face = row(
            image,
            row(
                label(win.get_name(), "strong", 36),
                label(description, "sub", 35),
                vertical=True,
                gap=1,
            ),
            gap=12,
        )
        line = row(gap=4)
        line.pack_start(
            btn(face, lambda w=win: activate_window(s, w), "", win.get_name()),
            True,
            True,
            0,
        )
        for d in desks[:4]:
            n = str(d.get_number() + 1)
            b = btn(
                n,
                lambda w=win, d=d: move(w, d),
                "chosen" if d == desk else "tile",
                t("Move to desk ", "نقل إلى المساحة ") + n,
            )
            b.set_sensitive(d != desk and not win.is_pinned())
            b.get_child().set_halign(Gtk.Align.CENTER)
            b.set_size_request(36, -1)
            b.set_valign(Gtk.Align.CENTER)
            line.add(b)
        listing.add(line)
    if not apps:
        listing.add(label(t("No windows open", "لا توجد نوافذ مفتوحة"), "sub"))
    sc = Gtk.ScrolledWindow()
    sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    sc.set_min_content_height(min(max(76, s.H - 465), max(52, 68 * len(apps)), 250))
    sc.add(listing)
    header = row(label(t("Open windows", "النوافذ المفتوحة"), "strong"))
    header.pack_end(label(t("Move to desk", "نقل إلى مساحة"), "sub"), False, False, 0)
    body = row(
        s.top(t("Workspaces", "مساحات العمل")),
        maps,
        header,
        sc,
        Gtk.Separator(),
        row(
            s.choice(
                "activity",
                t("Activity Monitor", "مدير المهام"),
                lambda: s.launch(11),
                "Ctrl Shift Esc",
            ),
            s.choice("laptop", t("About this computer", "حول هذا الجهاز"), s.about),
        ),
        vertical=True,
        gap=12,
    )
    s.sheet("windows", body, width * 4 + 150, "center", persistent=refresh)
