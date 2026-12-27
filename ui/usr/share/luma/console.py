"""Single-instance Luma Terminal using GTK and VTE."""

import os, pwd, re, sys
from pathlib import Path
from studio import Studio, run, Gtk, GLib, Gdk, Gio, Pango, row, label, btn, gi

gi.require_version("Vte", "2.91")
from gi.repository import Vte


def color(hexcode):
    c = Gdk.RGBA()
    c.parse(hexcode)
    return c


class Console(Studio):
    def __init__(self, app):
        super().__init__(app, "Luma Terminal", "square-terminal", 6)
        t = self.t
        self.book = Gtk.Notebook(scrollable=True, show_border=False)
        self.root.pack_start(self.book, True, True, 0)
        self.book.connect("switch-page", lambda *_: GLib.idle_add(self.status))
        self.search = Gtk.SearchEntry(
            placeholder_text=t("Find in terminal", "البحث في الطرفية")
        )
        self.search.set_width_chars(16)
        self.search.set_no_show_all(True)
        self.search.connect("activate", lambda *_: self.find())
        self.head.pack_end(
            self.action("plus", t("New tab", "تبويب جديد"), self.new, "<Ctrl><Shift>t"),
            False,
            False,
            0,
        )
        self.head.pack_end(
            self.action("search", t("Find", "بحث"), self.show_search, "<Ctrl><Shift>f"),
            False,
            False,
            0,
        )
        self.head.pack_end(self.search, False, False, 0)
        self.actions.update(
            {
                "<Ctrl><Shift>c": self.copy,
                "<Ctrl><Shift>v": self.paste,
                "<Ctrl><Shift>w": lambda: self.close_tab(self.current()),
                "<Ctrl>Page_Down": lambda: self.cycle(1),
                "<Ctrl>Page_Up": lambda: self.cycle(-1),
                "<Ctrl>equal": lambda: self.zoom(0.1),
                "<Ctrl><Shift>equal": lambda: self.zoom(0.1),
                "<Ctrl>minus": lambda: self.zoom(-0.1),
                "<Ctrl>0": lambda: self.zoom(0),
            }
        )
        self.info = label("", "caption", 60)
        self.scale = label("100%", "caption")
        self.foot.add(self.icon_image("terminal", 16, "accent"))
        self.foot.add(self.info)
        self.foot.pack_end(
            row(
                self.action("minus", "−", lambda: self.zoom(-0.1)),
                self.scale,
                self.action("plus", "+", lambda: self.zoom(0.1)),
                gap=5,
            ),
            False,
            False,
            0,
        )
        self.connect("delete-event", self.confirm)
        self.connect(
            "key-press-event",
            lambda w, e: (
                self.hide_search()
                if e.keyval == Gdk.KEY_Escape and self.search.is_visible()
                else False
            ),
        )
        self.show_all()

    def current(self):
        page = self.book.get_nth_page(self.book.get_current_page())
        return page.term if page else None

    def cwd(self, term):
        if term:
            try:
                return os.readlink(f"/proc/{term.pid}/cwd")
            except OSError:
                pass
        return str(Path.home())

    def new(self, directory=None, argv=None):
        directory = directory or self.cwd(self.current())
        shell = pwd.getpwuid(os.getuid()).pw_shell or "/bin/sh"
        argv = argv or [shell]
        term = Vte.Terminal()
        term.pid = -1
        term.launch = Path(argv[0]).name
        term.set_scrollback_lines(12000)
        term.set_scroll_on_output(False)
        term.set_scroll_on_keystroke(True)
        term.set_font(Pango.FontDescription("DejaVu Sans Mono 11.5"))
        term.set_allow_hyperlink(False)
        term.set_audible_bell(False)
        self.theme_term(term)
        page = row(gap=3)
        page.term = term
        term.page = page
        term.set_margin_start(15)
        term.set_margin_end(5)
        term.set_margin_top(16)
        term.set_margin_bottom(15)
        page.pack_start(term, True, True, 0)
        page.pack_end(
            Gtk.Scrollbar(
                orientation=Gtk.Orientation.VERTICAL, adjustment=term.get_vadjustment()
            ),
            False,
            False,
            0,
        )
        title = label(term.launch, "", 22)
        title.set_width_chars(12)
        tab = row(
            self.icon_image("terminal", 15, "accent"),
            title,
            btn(self.icon_image("x", 13, "dim"), lambda: self.close_tab(term)),
        )
        term.connect(
            "window-title-changed",
            lambda *_: title.set_text((term.get_window_title() or term.launch)[:80]),
        )
        term.connect("child-exited", lambda *_: self.remove_tab(term))
        term.connect("button-press-event", self.menu)
        term.connect("size-allocate", lambda *_: self.status())
        page.show_all()
        tab.show_all()
        self.book.append_page(page, tab)
        self.book.set_tab_reorderable(page, True)
        self.book.set_current_page(-1)
        self.book.show_all()
        term.grab_focus()

        def spawned(term, pid, err, *_):
            term.pid = pid
            if err:
                self.dialog(err.message)
                self.remove_tab(term)
            else:
                self.status()

        term.spawn_async(
            Vte.PtyFlags.DEFAULT,
            directory,
            argv,
            ["TERM=xterm-256color", "COLORTERM=truecolor"],
            GLib.SpawnFlags.SEARCH_PATH,
            None,
            None,
            -1,
            None,
            spawned,
            None,
        )

    def theme_term(self, term):
        term.set_color_background(color(self.paper))
        term.set_color_foreground(color(self.fg))
        term.set_color_cursor(color(self.accent))
        term.set_color_highlight(color("#374b79" if self.dark else "#c5dcff"))

        palette = (
            [
                "#252b39",
                "#ff8096",
                "#6bddb0",
                "#f0cb79",
                "#83aaff",
                "#d9a5ff",
                "#62d4ed",
                "#e9efff",
            ]
            if self.dark
            else [
                "#17223c",
                "#b61d44",
                "#0c714d",
                "#996116",
                "#185ed1",
                "#8840b8",
                "#00758f",
                "#536381",
            ]
        )
        term.set_colors(
            color(self.fg), color(self.paper), [color(c) for c in palette * 2]
        )

    def status(self):
        term = self.current()
        if term:
            self.info.set_text(
                f"{term.launch}   ·   {term.get_column_count()} × {term.get_row_count()}   ·   UTF-8"
            )
            self.scale.set_text(f"{term.get_font_scale()*100:.0f}%")
        return False

    def confirm(self, *_):
        return not self.dialog(
            self.t(
                "Close this terminal and stop its sessions?",
                "إغلاق الطرفية وإنهاء جلساتها؟",
            ),
            self.t("Close", "إغلاق"),
        )

    def close_tab(self, term):
        if term and self.dialog(
            self.t(
                "Close this tab and stop its session?", "إغلاق التبويب وإنهاء جلسته؟"
            ),
            self.t("Close", "إغلاق"),
        ):
            self.remove_tab(term)

    def remove_tab(self, term):
        pos = self.book.page_num(term.page)
        if pos >= 0:
            self.book.remove_page(pos)
            term.page.destroy()
        if not self.book.get_n_pages():
            self.destroy()

    def cycle(self, d):
        self.book.set_current_page(
            (self.book.get_current_page() + d) % self.book.get_n_pages()
        )
        self.current().grab_focus()

    def zoom(self, d):
        term = self.current()
        if term:
            term.set_font_scale(
                max(0.6, min(2.4, term.get_font_scale() + d)) if d else 1
            )
        self.status()

    def show_search(self):
        self.search.show()
        self.search.grab_focus()

    def hide_search(self):
        self.search.hide()
        self.current().search_set_regex(None, 0)
        self.current().grab_focus()
        return True

    def find(self):
        term = self.current()
        text = self.search.get_text()
        if text:
            regex = Vte.Regex.new_for_search(re.escape(text), -1, 0x00000400)
            term.search_set_regex(regex, 0)
            term.search_set_wrap_around(True)
            term.search_find_next()

    def copy(self):
        if self.current():
            self.current().copy_clipboard_format(Vte.Format.TEXT)

    def paste(self):
        term = self.current()

        def received(_, text, *args):
            if not text or not term or not term.get_mapped():
                return
            if any(ch in text for ch in "\r\n\x1b") and not self.dialog(
                self.t(
                    "Paste multiple lines or control characters? Commands may run immediately.",
                    "لصق عدة أسطر أو رموز تحكم؟ قد تُنفّذ الأوامر مباشرة.",
                ),
                self.t("Paste", "لصق"),
            ):
                return
            if term.get_mapped():
                term.paste_text(text)

        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).request_text(received, None)

    def menu(self, term, e):
        if e.button != 3:
            return False
        menu = Gtk.Menu()
        for name, func in [
            (self.t("Copy", "نسخ"), self.copy),
            (self.t("Paste", "لصق"), self.paste),
            (self.t("Select all", "تحديد الكل"), term.select_all),
            (self.t("New tab", "تبويب جديد"), self.new),
        ]:
            it = Gtk.MenuItem(label=name)
            it.connect("activate", lambda _, f=func: f())
            menu.add(it)
        self.menu_widget = menu
        menu.show_all()
        menu.popup_at_pointer(e)
        return True


def launch(app, args, cwd):
    win = next((w for w in app.get_windows() if isinstance(w, Console)), None)
    directory = next(
        (
            arg.split("=", 1)[1]
            for arg in args
            if arg.startswith("--working-directory=")
        ),
        None,
    )
    command = args[1:] if args[:1] == ["--execute"] else None
    create = win is None
    if create:
        win = Console(app)
    if create or directory or command or "--tab" in args:
        if Path(cwd) == Path(__file__).resolve().parent:
            cwd = str(Path.home())
        win.new(directory or cwd, command)
    win.present()


if __name__ == "__main__":
    run("luma-terminal", "Luma Terminal", launch)
