"""Transient, local search. No saved queries or file contents."""

import os, re, threading
from decimal import Decimal, DecimalException, localcontext
from pathlib import Path
from gi.repository import Gtk, Gio, Gdk, GLib
from visuals import row, label, glyph, graphic
from overview import activate_window


def calculate(text):
    """Parse bounded decimal arithmetic with no evaluation of Python expressions."""
    text = text.strip().translate(str.maketrans("×÷−٫", "*/-."))
    if not (1 <= len(text) <= 96) or not re.fullmatch(r"[\d.+*/()= \-]+", text):
        return None
    if not text.startswith("=") and not re.search(r"\d\s*[+*/-]", text):
        return None
    tokens = iter(re.findall(r"\d+(?:\.\d*)?|\.\d+|[^ ]", text.removeprefix("=")))
    token = next(tokens, None)

    def pop():
        nonlocal token
        prev = token
        token = next(tokens, None)
        return prev

    def expr(precedence=0):
        head = pop()
        if head == "(":
            value = expr()
            if pop() != ")":
                raise ValueError()
        elif head in ("-", "+"):
            value = expr(3)
            if head == "-":
                value = -value
        elif not head:
            raise ValueError()
        else:
            value = Decimal(head)
        while token in ("+", "-", "*", "/"):
            level = 1 if token in ("+", "-") else 2
            if level <= precedence:
                break
            op = pop()
            right = expr(level)
            if op == "+":
                value += right
            elif op == "-":
                value -= right
            elif op == "*":
                value *= right
            else:
                value /= right
        return value

    try:
        with localcontext() as context:
            context.prec = 22
            answer = expr()
            if token is not None or not answer.is_finite():
                return None
            return format(answer.normalize(), "f") if answer else "0"
    except (DecimalException, ValueError):
        return None


def filenames(roots, limit=650):
    """One level only, skip links, hidden items and non-regular files."""
    for root in dict.fromkeys(roots):
        try:
            if (
                root.is_symlink()
                or root.resolve() != root
                or root == Path.home()
                or not root.is_relative_to(Path.home())
            ):
                continue
            with os.scandir(root) as entries:
                for n, it in enumerate(entries):
                    if n >= limit:
                        break
                    if it.name.startswith(".") or not it.name.isprintable():
                        continue
                    directory = it.is_dir(follow_symlinks=False)
                    if directory or it.is_file(follow_symlinks=False):
                        yield (Path(it.path), directory)
        except (OSError, RuntimeError):
            continue


class Finder:
    def __init__(self, s, entry, results, sc):
        self.s = s
        self.entry = entry
        self.results = results
        self.sc = sc
        self.files = []
        self.loading = False
        self.dynamic = []
        self.stopped = False
        self.chosen = None
        results.connect("row-selected", self.highlight)
        self.query = ""
        self.pool = results.get_children()
        for index, item in enumerate(self.pool):
            item.rank = (2, index)
        results.set_filter_func(lambda r: r in self.dynamic or self.query in r.key)
        results.set_sort_func(lambda a, b: (a.rank > b.rank) - (a.rank < b.rank))
        results.set_placeholder(label(s.tr("No matches", "لا توجد نتائج"), "sub"))
        entry.connect("changed", self.update)
        entry.connect("destroy", self.stop)

    def highlight(self, box, line):
        old = self.chosen
        if old and old in self.dynamic and old.get_parent() == box:
            old.icon.set_from_pixbuf(graphic(old.symbol, 26, self.s.accent))
        self.chosen = line
        if line in self.dynamic:
            line.icon.set_from_pixbuf(graphic(line.symbol, 26, "#ffffff"))

    def stop(self, *_):
        self.stopped = True
        self.files.clear()

    def start(self):
        roots = [self.s.desktop.folder]
        for key in (
            GLib.UserDirectory.DIRECTORY_DOWNLOAD,
            GLib.UserDirectory.DIRECTORY_DOCUMENTS,
        ):
            name = GLib.get_user_special_dir(key)
            if name:
                roots.append(Path(name))
        self.loading = True

        def read():
            data = list(filenames(roots))
            GLib.idle_add(self.ready, data)

        threading.Thread(target=read, daemon=True).start()

    def ready(self, data):
        if not self.stopped:
            self.files = data
            self.update(preserve=True)
        return False

    def add(self, title, detail, symbol, fn, priority):
        line = Gtk.ListBoxRow()
        line.key = ""
        line.fn = fn
        line.rank = (priority, len(self.dynamic))
        line.symbol = symbol
        line.icon = glyph(symbol, 26, self.s.accent)
        line.add(
            row(
                line.icon,
                row(
                    label(title, "strong", 40),
                    label(detail, "sub", 49),
                    vertical=True,
                    gap=3,
                ),
                gap=14,
            )
        )
        if self.s.cfg["arabic"]:
            line.get_child().set_direction(Gtk.TextDirection.RTL)
        self.dynamic.append(line)
        self.results.add(line)
        line.show_all()

    def update(self, *_, preserve=False):
        s = self.s
        t = s.tr
        q = self.query = self.entry.get_text().casefold().strip()
        box = self.results
        selected = box.get_selected_row()
        for line in self.dynamic:
            line.destroy()
        self.dynamic.clear()
        result = calculate(q)
        if result is not None:

            def copy():
                Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(result, -1)

            self.add(
                result,
                t("Calculation  ·  Enter to copy", "الناتج  ·  Enter للنسخ"),
                "gauge",
                copy,
                -1,
            )
        for index, r in enumerate(self.pool):
            r.rank = (1 if not q or r.key.startswith(q) else 3, index)
        if q:
            for w in s.dock.apps:
                name = w.get_name() or ""
                if q in name.casefold():
                    self.add(
                        name,
                        t("Switch to window", "الانتقال إلى النافذة"),
                        "app-window",
                        lambda win=w: activate_window(s, win),
                        0,
                    )
        if len(q) >= 2 and s.cfg["file_search"] and result is None:
            if not self.loading:
                self.start()
            found = sorted(
                (
                    (path, folder)
                    for path, folder in self.files
                    if q in path.name.casefold()
                ),
                key=lambda f: (
                    not f[0].name.casefold().startswith(q),
                    f[0].name.casefold(),
                ),
            )
            for path, folder in found[:8]:
                desc = (
                    t("Open folder", "فتح المجلد")
                    if folder
                    else t("Show in Files", "عرض في مدير الملفات")
                )
                self.add(
                    path.name,
                    desc + "  ·  " + path.parent.name,
                    "folder" if folder else "files",
                    lambda p=path, d=folder: (
                        s.external("thunar", str(p))
                        if d and p.is_dir() and not p.is_symlink()
                        else s.reveal(p)
                    ),
                    2,
                )
        box.invalidate_filter()
        box.invalidate_sort()
        visible = [r for r in box.get_children() if r.get_child_visible()]
        self.sc.set_min_content_height(
            min(335, self.s.H - 225, max(79, 64 * len(visible)))
        )
        box.unselect_all()
        if visible:
            box.select_row(selected if preserve and selected in visible else visible[0])
        if not preserve:
            self.sc.get_vadjustment().set_value(0)
