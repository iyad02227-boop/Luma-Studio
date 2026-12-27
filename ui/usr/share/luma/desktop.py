"""Desktop items use the local XDG desktop. Layout never changes file contents."""

import math
import os
from pathlib import Path
import threading
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageOps
from functools import lru_cache
from gi.repository import Gtk, Gdk, GdkPixbuf, GLib, Gio, Pango, PangoCairo
from dock import rounded
from dayview import draw_day
from integration import selectable
from visuals import label, row


def desktop_path():
    configured = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DESKTOP)
    directory = Path(configured) if configured else Path.home() / "Desktop"
    # A disabled XDG desktop often points at the whole home directory.
    if directory == Path.home():
        directory = Path.home() / "Desktop"
    return directory


def valid_name(text):
    return bool(
        text
        and text not in (".", "..")
        and "/" not in text
        and "\x00" not in text
        and not text.startswith(".")
    )


def slots(names, stored, capacity):
    """Preserve valid slots first, then fill holes in display order."""
    used = set()
    result = {}
    for name in names:
        n = stored.get(name)
        if type(n) is int and 0 <= n < capacity and n not in used:
            result[name] = n
            used.add(n)
    available = iter(n for n in range(capacity) if n not in used)
    for name in names:
        if name not in result:
            index = next(available, None)
            if index is None:
                break
            result[name] = index
    return result


def preview_image(path, width, height):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 32000000:
        raise ValueError()
    with Image.open(path, formats=["JPEG", "PNG", "WEBP", "GIF", "BMP"]) as source:
        if source.width * source.height > 30000000:
            raise ValueError()
        source.draft("RGB", (width, height))
        source.thumbnail((width, height))
        im = ImageOps.exif_transpose(source).convert("RGBA")
        im.thumbnail((width, height))
        return GdkPixbuf.Pixbuf.new_from_bytes(
            GLib.Bytes.new(im.tobytes()),
            GdkPixbuf.Colorspace.RGB,
            True,
            8,
            im.width,
            im.height,
            4 * im.width,
        )


def file_type(entry):
    if entry.is_dir(follow_symlinks=False):
        return "folder"
    ext = Path(entry.name).suffix.lower()
    for key, extensions in [
        ("image-x-generic", ".png .jpg .jpeg .webp .heic .svg .gif .bmp"),
        ("application-pdf", ".pdf"),
        ("audio-x-generic", ".mp3 .flac .wav .ogg .m4a"),
        ("video-x-generic", ".mp4 .mkv .webm .mov"),
        ("application-x-zip", ".zip .gz .tar .xz .7z .rar .bz2"),
    ]:
        if ext in extensions.split():
            return key
    return "text-x-generic"


@lru_cache(maxsize=30)
def icon(kind, size):
    return GdkPixbuf.Pixbuf.new_from_file_at_scale(
        "fileicons/" + kind + ".svg", size, size, True
    )


def copy_local(uri, folder):
    source = Gio.File.new_for_uri(uri)
    path = source.get_path()
    if not path or os.path.islink(path) or not os.path.isfile(path):
        raise ValueError()
    target = folder / Path(path).name
    source.copy(Gio.File.new_for_path(str(target)), Gio.FileCopyFlags.NOFOLLOW_SYMLINKS)


class Desktop:
    def __init__(self, shell):
        self.s = shell
        self.cfg = shell.cfg
        self.folder = desktop_path()
        self.area = shell.desk
        self.selected = self.press = self.drag = None
        self.selection = set()
        self.undo_layout = self.marquee = self.anchor = None
        self.owner = Gtk.Invisible()
        self.owner.realize()
        self.target = Gdk.Atom.intern("x-special/gnome-copied-files", False)
        for i, target in enumerate(
            (
                self.target,
                Gdk.Atom.intern("text/uri-list", False),
                Gdk.Atom.intern("UTF8_STRING", False),
            )
        ):
            Gtk.selection_add_target(self.owner, Gdk.SELECTION_CLIPBOARD, target, i)
        self.owner.connect("selection-get", self.send)
        self.area.connect("key-press-event", self.key)
        self.items = {}
        self.images = {}
        self.pending = set()
        self.workers = ThreadPoolExecutor(max_workers=1)
        self.layout = {}
        self.debounce = 0
        self.hover = None
        self.area.add_events(
            Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.LEAVE_NOTIFY_MASK
        )
        self.area.connect("motion-notify-event", self.motion)
        self.area.connect("button-release-event", self.release)
        self.area.connect("leave-notify-event", self.leave)
        self.area.drag_dest_set(Gtk.DestDefaults.ALL, [], Gdk.DragAction.COPY)
        self.area.drag_dest_add_uri_targets()
        self.area.connect("drag-data-received", self.receive)
        try:
            self.folder.mkdir(exist_ok=True)
            self.monitor = Gio.File.new_for_path(str(self.folder)).monitor_directory(
                Gio.FileMonitorFlags.WATCH_MOVES, None
            )
            self.monitor.connect("changed", self.changed)
        except (OSError, GLib.Error) as err:
            print("Desktop monitor:", err)
        self.reload()

    def changed(self, *_):
        if self.debounce:
            GLib.source_remove(self.debounce)
        self.debounce = GLib.timeout_add(140, self.reload)

    def reload(self):
        self.debounce = 0
        try:
            with os.scandir(self.folder) as it:
                files = {
                    f.name: file_type(f)
                    for f in it
                    if not f.name.startswith(".")
                    and not any(0xD800 <= ord(c) <= 0xDFFF for c in f.name)
                }
        except OSError:
            files = {}
        self.items = files
        if self.selected not in files:
            self.selected = self.press = self.drag = None
        self.arrange()
        return False

    def arrange(self, sort=None):
        size = self.size = [44, 60, 76][self.cfg["icon_size"]]
        self.dx = size + 56
        self.dy = size + 42
        self.rows = max(1, (self.s.H - 144) // self.dy)
        self.cols = max(1, (self.s.W - 28) // self.dx)
        self.widget = self.cfg["widget"] and self.s.W >= 800
        if self.widget:
            self.cols = max(1, (self.s.W - 392) // self.dx)
        key = lambda n: (
            self.items[n] != "folder",
            self.items[n] if sort == "type" else "",
            n.casefold(),
        )
        self.layout = slots(
            sorted(self.items, key=key),
            {} if sort else self.cfg["positions"],
            self.rows * self.cols,
        )
        self.select(
            (
                self.selection.intersection(self.layout)
                if self.cfg["show_items"]
                else set()
            ),
            self.selected,
        )
        if self.cfg["show_items"]:
            seen = set()
            for name in self.layout:
                if self.items[name] != "image-x-generic":
                    continue
                path = self.folder / name
                try:
                    key = (name, path.lstat().st_mtime_ns, size)
                except OSError:
                    continue
                seen.add(key)
                if key not in self.pending and key not in self.images:
                    self.pending.add(key)
                    self.workers.submit(self.thumb, key)
            self.seen = seen
            self.images = {k: v for k, v in self.images.items() if k in seen}
        else:
            self.seen = set()
            self.images.clear()
        if sort:
            self.persist()
        self.area.queue_draw()

    def thumb(self, key):
        name, _, size = key
        try:
            image = preview_image(self.folder / name, size - 5, size - 5)
        except Exception:
            image = None

        def apply():
            self.pending.discard(key)
            if key in self.seen:
                self.images[key] = image
                self.area.queue_draw()
            return False

        GLib.idle_add(apply)

    def persist(self):
        self.cfg["positions"] = self.layout.copy()
        self.s.commit()

    def center(self, index):
        col, r = divmod(index, self.rows)
        return int(self.s.W - 16 - (col + 0.5) * self.dx), int(
            44 + r * self.dy + self.size / 2
        )

    def slot_at(self, x, y):
        col = math.floor((self.s.W - 16 - x) / self.dx)
        r = math.floor((y - 44) / self.dy)
        if 0 <= col < self.cols and 0 <= r < self.rows:
            return col * self.rows + r
        return None

    def hit(self, x, y):
        if not self.cfg["show_items"]:
            return None
        index = self.slot_at(x, y)
        for name, n in self.layout.items():
            if index == n:
                cx, cy = self.center(index)
                if (
                    abs(x - cx) < self.dx / 2 - 5
                    and cy - self.size / 2 <= y <= cy + self.size / 2 + 26
                ):
                    return name
        return None

    def draw(self, c):
        if self.widget and c.clip_extents()[0] < 375 and c.clip_extents()[1] < 240:
            draw_day(self.s, c)
        if not self.cfg["show_items"]:
            return
        for name, n in self.layout.items():
            if self.drag and name == self.selected:
                continue
            self.draw_item(c, name, *self.center(n))
        if self.marquee:
            x, y, a, b = self.marquee
            c.rectangle(x, y, a - x, b - y)
            c.set_source_rgba(0.34, 0.62, 1, 0.23)
            c.fill_preserve()
            c.set_source_rgba(0.95, 0.98, 1, 0.85)
            c.set_line_width(1)
            c.stroke()
        if self.drag and self.selected in self.items:
            self.draw_item(c, self.selected, *self.drag)

    def draw_item(self, c, name, x, y):
        s = self.size
        c.save()
        if name in self.selection or name == self.hover:
            rounded(c, x - s / 2 - 4, y - s / 2 - 3, s + 8, s + 7, 12)
            c.set_source_rgba(1, 1, 1, 0.26 if name in self.selection else 0.12)
            c.fill()
        pic = next((v for k, v in self.images.items() if k[0] == name), None)
        if pic:
            w, h = pic.get_width(), pic.get_height()
            rounded(c, x - w / 2 - 2, y - h / 2 - 2, w + 4, h + 4, 3)
            c.set_source_rgb(1, 1, 1)
            c.fill()
            Gdk.cairo_set_source_pixbuf(c, pic, x - w / 2, y - h / 2)
        else:
            Gdk.cairo_set_source_pixbuf(
                c, icon(self.items[name], s), x - s / 2, y - s / 2
            )
        c.paint()
        p = PangoCairo.create_layout(c)
        p.set_font_description(Pango.FontDescription("Inter Semi-Bold 10"))
        p.set_width((self.dx - 18) * Pango.SCALE)
        p.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        p.set_single_paragraph_mode(True)
        p.set_alignment(Pango.Alignment.CENTER)
        p.set_text(name, -1)
        width, height = p.get_pixel_size()
        top = y + s / 2 + 5
        if name in self.selection:
            rounded(c, x - width / 2 - 5, top - 2, width + 10, height + 4, 6)
            color = Gdk.RGBA()
            color.parse(self.s.accent)
            Gdk.cairo_set_source_rgba(c, color)
            c.fill()
        left = x - (self.dx - 18) / 2
        c.move_to(left, top)
        PangoCairo.layout_path(c, p)
        c.set_line_width(2.4)
        c.set_source_rgba(0.03, 0.05, 0.1, 0.48)
        c.stroke_preserve()
        c.set_source_rgb(1, 1, 1)
        c.fill()
        c.restore()

    def select(self, names, primary=None):
        self.selection = set(names)
        self.selected = (
            primary if primary in self.selection else next(iter(self.selection), None)
        )
        self.area.queue_draw()

    def select_range(self, name):
        order = sorted(self.layout, key=self.layout.get)
        if self.anchor not in order:
            self.anchor = name
        a, b = sorted((order.index(self.anchor), order.index(name)))
        self.select(order[a : b + 1], name)

    def key(self, w, e):
        if self.s.popup:
            return False
        mods = e.state & Gtk.accelerator_get_default_mod_mask()
        ctrl = Gdk.ModifierType.CONTROL_MASK
        shift = Gdk.ModifierType.SHIFT_MASK
        base = Gdk.Keymap.get_default().translate_keyboard_state(
            e.hardware_keycode, Gdk.ModifierType(0), 0
        )
        key = Gdk.keyval_name(base[1] if base[0] else e.keyval)
        if mods == ctrl | shift and key == "n":
            self.s.new_folder()
            return True
        if mods == ctrl and key == "v":
            self.paste()
            return True
        if not self.cfg["show_items"]:
            return False
        if mods == ctrl:
            if key == "a":
                self.select(
                    self.layout, min(self.layout, key=self.layout.get, default=None)
                )
            elif key in ("x", "c") and self.selection:
                self.copy(key == "x")
            elif key == "z" and self.undo_layout is not None:
                self.cfg["positions"] = self.undo_layout
                self.undo_layout = None
                self.arrange()
                self.persist()
            else:
                return False
        elif (
            mods in (0, shift)
            and key in ("Left", "Right", "Up", "Down")
            and self.layout
        ):
            order = sorted(self.layout, key=self.layout.get)
            step = {"Left": self.rows, "Right": -self.rows, "Up": -1, "Down": 1}[key]
            pos = order.index(self.selected) + step if self.selected in order else 0
            name = order[min(max(0, pos), len(order) - 1)]
            if mods:
                self.select_range(name)
            else:
                self.anchor = name
                self.select({name}, name)
        elif not mods:
            if key == "Escape":
                self.select([])
            elif key == "Delete" and self.selection:
                self.trash(tuple(self.selection))
            elif self.selected:
                if key == "F2" and len(self.selection) == 1:
                    self.s.new_folder(self.selected)
                elif key == "space":
                    self.preview(self.selected)
                elif key in ("Return", "KP_Enter"):
                    self.open(self.selected)
                else:
                    return False
            else:
                return False
        else:
            return False
        return True

    def copy(self, cut=False):
        self.s.close()
        # Publish both file-manager and standard URI formats from one selection owner.
        self.outgoing = [(self.folder / n).as_uri() for n in self.selection]
        self.cut = cut
        Gtk.selection_owner_set(self.owner, Gdk.SELECTION_CLIPBOARD, Gdk.CURRENT_TIME)

    def send(self, owner, data, info, stamp):
        if info == 0:
            data.set(
                data.get_target(),
                8,
                (
                    ("cut" if self.cut else "copy") + "\n" + "\n".join(self.outgoing)
                ).encode(),
            )
        elif info == 1:
            data.set_uris(self.outgoing)
        else:
            data.set_text(
                "\n".join(Gio.File.new_for_uri(u).get_path() for u in self.outgoing), -1
            )

    def click(self, e):
        if self.widget and 24 <= e.x <= 364 and 56 <= e.y <= 226:
            if e.button == 1:
                self.s.calendar()
            if e.button == 3:
                self.view()
            return True
        self.area.get_window().focus(e.time)
        name = self.hit(e.x, e.y)
        self.drag = self.press = self.marquee = None
        ctrl = e.state & Gdk.ModifierType.CONTROL_MASK
        if not name:
            if not ctrl:
                self.select([])
            if e.button == 1:
                self.marquee = (e.x, e.y, e.x, e.y)
                self.initial = self.selection.copy()
            return False
        if e.button == 3:
            if name not in self.selection:
                self.select({name})
            self.context(name, e)
        elif e.button == 2:
            self.preview(name)
        elif e.button == 1:
            if e.type == Gdk.EventType.DOUBLE_BUTTON_PRESS:
                self.open(name)
            elif ctrl:
                self.anchor = name
                self.select(self.selection ^ {name}, name)
            elif e.state & Gdk.ModifierType.SHIFT_MASK:
                self.select_range(name)
            else:
                self.anchor = name
                self.select({name}, name)
                self.press = (e.x, e.y)
        return True

    def motion(self, w, e):
        if self.marquee and e.state & Gdk.ModifierType.BUTTON1_MASK:
            x, y, _, _ = self.marquee
            self.marquee = (x, y, e.x, e.y)
            inside = set()
            for name, i in self.layout.items():
                a, b = self.center(i)
                if min(x, e.x) <= a <= max(x, e.x) and min(y, e.y) <= b <= max(y, e.y):
                    inside.add(name)
            self.select(inside | self.initial)
            return
        if self.press and self.selected and e.state & Gdk.ModifierType.BUTTON1_MASK:
            if math.hypot(e.x - self.press[0], e.y - self.press[1]) > 6:
                self.drag = (e.x, e.y)
                self.area.queue_draw()
        else:
            name = self.hit(e.x, e.y)
            if name != self.hover:
                self.hover = name
                self.area.queue_draw()

    def leave(self, *_):
        self.hover = None
        self.area.queue_draw()

    def release(self, w, e):
        self.marquee = None
        target = self.slot_at(e.x, e.y)
        if self.drag and target != None and self.selected in self.layout:
            self.undo_layout = self.layout.copy()
            old = self.layout[self.selected]
            other = next((k for k, n in self.layout.items() if n == target), None)
            if other:
                self.layout[other] = old
            self.layout[self.selected] = target
            self.persist()
        self.drag = self.press = None
        self.area.queue_draw()

    def context(self, name, event):
        s = self.s
        t = s.tr
        menu = row(
            label(
                (
                    name
                    if len(self.selection) == 1
                    else str(len(self.selection)) + t(" items", " عناصر")
                ),
                "strong",
                24,
            ),
            s.choice("copy", t("Copy", "نسخ"), self.copy, "Ctrl C"),
            s.choice("scissors", t("Cut", "قص"), lambda: self.copy(True), "Ctrl X"),
            s.choice("folder-open", t("Open", "فتح"), lambda: self.open(name)),
            s.choice("eye", t("Quick Look", "نظرة سريعة"), lambda: self.preview(name)),
            s.choice(
                "folder",
                t("Show in Files", "إظهار في الملفات"),
                lambda: s.reveal(self.folder / name),
            ),
            s.choice(
                "keyboard", t("Rename…", "إعادة التسمية…"), lambda: s.new_folder(name)
            ),
            s.choice(
                "files", t("Copy Path", "نسخ المسار"), lambda: self.copy_path(name)
            ),
            Gtk.Separator(),
            s.choice(
                "minus",
                t("Move to Trash…", "نقل للمهملات…"),
                lambda: self.trash(tuple(self.selection)),
            ),
            vertical=True,
            gap=4,
        )
        s.sheet("file", menu, 255, anchor=(int(event.x_root), int(event.y_root)))

    def preview(self, name):
        s = self.s
        s.close()
        t = s.tr
        path = self.folder / name
        try:
            stat = path.lstat()
        except OSError as e:
            return self.error(str(e))
        head = s.top(t("Quick Look", "نظرة سريعة"))
        box = row(head, selectable(label(name, "strong", 45), s), vertical=True, gap=10)
        area = row(vertical=True)
        box.add(area)
        footer = row(
            label(
                (
                    GLib.format_size(stat.st_size)
                    if self.items[name] != "folder"
                    else t("Folder", "مجلد")
                ),
                "sub",
            )
        )
        footer.pack_end(
            s.choice("folder-open", t("Open", "فتح"), lambda: self.open(name)),
            False,
            False,
            0,
        )
        box.add(footer)
        width = min(660, s.W - 90)
        height = min(370, s.H - 280)
        area.set_size_request(width - 40, height)
        fallback = Gtk.Image.new_from_pixbuf(icon(self.items[name], 112))
        fallback.set_valign(Gtk.Align.CENTER)
        area.pack_start(fallback, True, True, 0)
        s.sheet("preview", box, width, "center")
        current = s.popup

        def show(image, text):
            if s.popup != current or (image is None and text is None):
                return False
            fallback.destroy()
            if image is not None:
                widget = Gtk.Image.new_from_pixbuf(image)
            else:
                view = Gtk.TextView(
                    editable=False,
                    cursor_visible=False,
                    wrap_mode=Gtk.WrapMode.WORD_CHAR,
                    left_margin=10,
                    right_margin=10,
                    top_margin=10,
                )
                view.get_buffer().set_text(text)
                selectable(view, s)
                widget = Gtk.ScrolledWindow()
                widget.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
                widget.add(view)
            area.pack_start(widget, True, True, 0)
            area.show_all()
            return False

        def load():
            if path.is_symlink() or not path.is_file():
                return
            try:
                if path.suffix.lower() in (
                    ".png",
                    ".jpg",
                    ".jpeg",
                    ".gif",
                    ".bmp",
                    ".webp",
                ):
                    GLib.idle_add(show, preview_image(path, width - 40, height), None)
                elif path.suffix.lower() in (
                    ".txt",
                    ".log",
                    ".md",
                    ".json",
                    ".py",
                    ".csv",
                    ".css",
                    ".ini",
                    ".xml",
                    ".js",
                    ".sh",
                ):
                    with path.open("r", encoding="utf-8", errors="replace") as f:
                        text = f.read(16385).replace(chr(0), "")
                    GLib.idle_add(
                        show, None, text[:16384] + ("…" if len(text) > 16384 else "")
                    )
            except (OSError, ValueError, Image.DecompressionBombError):
                pass

        self.workers.submit(load)

    def open(self, name):
        path = self.folder / name
        if path.is_symlink() or (
            not path.is_dir()
            and (os.access(path, os.X_OK) or path.suffix.lower() == ".desktop")
        ):
            self.s.reveal(path)
        elif path.is_dir():
            self.s.external("thunar", str(path))
        else:
            self.s.external("xdg-open", str(path))

    def copy_path(self, name):
        self.s.close()
        cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        cb.set_text(str(self.folder / name), -1)
        cb.store()

    def trash(self, names):
        s = self.s
        s.close()
        t = s.tr
        d = Gtk.MessageDialog(
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.CANCEL,
            text=t("Move to Trash?", "نقل إلى المهملات؟"),
        )
        d.format_secondary_text(
            "\n".join(sorted(names)[:6]) + (" …" if len(names) > 6 else "")
        )
        d.add_button(t("Move to Trash", "نقل للمهملات"), Gtk.ResponseType.OK)
        d.set_default_response(Gtk.ResponseType.CANCEL)
        ok = d.run() == Gtk.ResponseType.OK
        d.destroy()
        if ok:
            try:
                for name in names:
                    Gio.File.new_for_path(str(self.folder / name)).trash(None)
            except GLib.Error as ex:
                self.error(ex.message)

    def receive(self, w, ctx, x, y, data, info, stamp):
        uris = data.get_uris()
        if not uris:
            return
        self.copy_items(uris)

    def paste(self):
        self.s.close()
        cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)

        def handle(cb, data, *_):
            payload = data.get_data()
            if payload:
                action, *uris = bytes(payload).decode("utf8", "replace").splitlines()
                if action in ("cut", "copy") and uris:
                    self.transfer(uris, action == "cut")
                    return
            cb.request_uris(lambda cb, uris, *_: self.transfer(uris or [], False), None)

        cb.request_contents(self.target, handle, None)

    def transfer(self, uris, move):
        paths = []
        for uri in uris:
            path = Gio.File.new_for_uri(uri).get_path()
            if (
                not path
                or os.path.islink(path)
                or not (os.path.isfile(path) or os.path.isdir(path))
            ):
                return self.error(
                    self.s.tr(
                        "Use Files for links or remote items.",
                        "استخدم مدير الملفات للروابط والملفات البعيدة.",
                    )
                )
            if move and Path(path).parent == self.folder:
                continue
            paths.append(path)
        if not paths:
            if not uris:
                self.error(self.s.tr("Copy files first.", "انسخ ملفات أولاً."))
            return

        # Delegate recursive copies, conflicts and progress dialogs to Thunar.
        def done(bus, result, *_):
            try:
                bus.call_finish(result)
            except GLib.Error:
                if move:
                    self.error(
                        self.s.tr(
                            "Could not move files. Open Files and try again.",
                            "تعذّر النقل. حاول مجددًا عبر مدير الملفات.",
                        )
                    )
                else:
                    self.copy_items(uris)

        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            bus.call(
                "org.xfce.FileManager",
                "/org/xfce/FileManager",
                "org.xfce.FileManager",
                "MoveInto" if move else "CopyInto",
                GLib.Variant(
                    "(sassss)",
                    (
                        str(self.folder),
                        paths,
                        str(self.folder),
                        os.environ["DISPLAY"],
                        "",
                    ),
                ),
                None,
                Gio.DBusCallFlags.NONE,
                -1,
                None,
                done,
                None,
            )
        except GLib.Error as ex:
            self.error(ex.message)

    def copy_items(self, uris):
        def worker():
            failed = 0
            for uri in uris:
                try:
                    copy_local(uri, self.folder)
                except (GLib.Error, ValueError, OSError):
                    failed += 1
            if failed:
                GLib.idle_add(
                    self.error,
                    self.s.tr(
                        "Some items could not be copied. Use Files for folders or existing names.",
                        "تعذّر نسخ بعض العناصر. استخدم مدير الملفات للمجلدات والأسماء الموجودة.",
                    ),
                )

        threading.Thread(target=worker, daemon=True).start()

    def error(self, message):
        dialog = Gtk.MessageDialog(
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.CLOSE,
            text=message,
        )
        dialog.run()
        dialog.destroy()
        return False

    def view(self):
        s = self.s
        t = s.tr

        def choose(key, value):
            self.cfg[key] = value
            self.arrange()
            s.commit()
            s.close()

        def order(key):
            self.arrange(key)
            s.close()

        visible = self.cfg["show_items"]
        menu = row(
            s.top(t("Desktop", "سطح المكتب")),
            s.choice(
                "eye-off" if visible else "eye",
                (
                    t("Hide icons", "إخفاء الأيقونات")
                    if visible
                    else t("Show icons", "إظهار الأيقونات")
                ),
                lambda: choose("show_items", not visible),
            ),
            s.choice(
                "clock",
                (
                    t("Hide calendar widget", "إخفاء التقويم")
                    if self.cfg["widget"]
                    else t("Show calendar widget", "عرض التقويم")
                ),
                lambda: choose("widget", not self.cfg["widget"]),
            ),
            s.button_group(
                [t("Small", "صغير"), t("Medium", "متوسط"), t("Large", "كبير")],
                self.cfg["icon_size"],
                lambda i: choose("icon_size", i),
            ),
            s.choice(
                "files", t("Arrange by name", "ترتيب حسب الاسم"), lambda: order("name")
            ),
            s.choice(
                "layout-grid",
                t("Group by kind", "ترتيب حسب النوع"),
                lambda: order("type"),
            ),
            vertical=True,
            gap=8,
        )
        s.sheet("view", menu, 355, "center")
