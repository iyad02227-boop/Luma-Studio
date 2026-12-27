"""Luma Notes, a UTF-8 text editor with undo and conflict checks."""

from pathlib import Path
from studio import Studio, run, Gtk, GLib, Gdk, Gio, Pango, row, label, btn, gi

gi.require_version("GtkSource", "4")
from gi.repository import GtkSource


class Notes(Studio):
    def __init__(self, app):
        super().__init__(app, "Luma Notes", "pen-line", 5)
        self.path = self.etag = None
        self.buf = GtkSource.Buffer()
        self.buf.set_max_undo_levels(300)
        self.editor = GtkSource.View.new_with_buffer(self.buf)
        self.editor.set_name("editor")
        self.editor.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.editor.set_left_margin(22)
        self.editor.set_right_margin(22)
        self.editor.set_top_margin(17)
        self.editor.set_bottom_margin(17)
        self.editor.set_pixels_below_lines(3)
        self.editor.set_tab_width(4)
        self.editor.set_auto_indent(True)
        self.buf.connect("changed", self.status)
        self.buf.connect("modified-changed", self.status)
        self.buf.connect("notify::cursor-position", self.status)
        t = self.t
        self.search = Gtk.SearchEntry(placeholder_text=t("Find text", "ابحث في النص"))
        self.search.set_no_show_all(True)
        self.search.connect("activate", lambda *_: self.find())
        self.root.add(self.search)
        self.actions.update(
            {
                "<Ctrl>s": self.save,
                "<Ctrl><Shift>s": lambda: self.save(True),
                "<Ctrl>w": self.close,
                "Escape": self.hide_search,
            }
        )
        for symbol, tip, fn, keys in [
            ("plus", t("New", "جديد"), self.new, "<Ctrl>n"),
            ("folder-open", t("Open", "فتح"), self.open_dialog, "<Ctrl>o"),
            ("search", t("Find", "بحث"), self.show_search, "<Ctrl>f"),
            ("wrap-text", t("Wrap lines", "التفاف النص"), self.wrap, "<Ctrl><Shift>l"),
            (
                "save",
                t("Save as", "حفظ باسم"),
                lambda: self.save(True),
                "<Ctrl><Shift>s",
            ),
        ]:
            self.head.add(self.action(symbol, tip, fn, keys))
        self.head.pack_end(
            btn(t("Save", "حفظ"), self.save, "primary", "Ctrl + S"), False, False, 0
        )
        area = Gtk.ScrolledWindow()
        area.add(self.editor)
        area.set_name("paper")
        self.root.pack_start(area, True, True, 0)
        self.info = label("", "caption")
        self.file = label("", "caption", 48)
        self.foot.add(self.icon_image("pen-line", 15, "accent"))
        self.foot.add(self.file)
        self.foot.pack_end(self.info, False, False, 0)
        self.connect("delete-event", lambda *_: not self.discard())
        self.status()
        self.show_all()
        self.editor.grab_focus()

    def wrap(self):
        self.editor.set_wrap_mode(
            Gtk.WrapMode.WORD_CHAR
            if self.editor.get_wrap_mode() == Gtk.WrapMode.NONE
            else Gtk.WrapMode.NONE
        )

    def hide_search(self):
        self.search.hide()
        self.editor.grab_focus()

    def show_search(self):
        self.search.show()
        self.search.grab_focus()

    def find(self):
        key = self.search.get_text()
        if not key:
            return
        cursor = self.buf.get_iter_at_mark(self.buf.get_insert())
        flags = Gtk.TextSearchFlags.CASE_INSENSITIVE
        match = cursor.forward_search(
            key, flags, None
        ) or self.buf.get_start_iter().forward_search(key, flags, None)
        if match:
            self.buf.select_range(match[1], match[0])
            self.editor.scroll_to_iter(match[0], 0.15, True, 0, 0.5)
        else:
            self.info.set_text(self.t("No match", "لا نتائج"))

    def status(self, *_):
        name = self.path.name if self.path else self.t("Untitled", "بلا اسم")
        name = ("●  " if self.buf.get_modified() else "") + name
        self.set_title(name + "  ·  Luma Notes")
        self.file.set_text(name)
        cur = self.buf.get_iter_at_mark(self.buf.get_insert())
        self.info.set_text(
            f"UTF-8   ·   {cur.get_line()+1} : {cur.get_line_offset()+1}   ·   {self.buf.get_char_count()} "
            + self.t("characters", "حرف")
        )

    def discard(self):
        if not self.buf.get_modified():
            return True
        t = self.t
        d = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.CANCEL,
            text=t("Save changes before continuing?", "حفظ التعديلات قبل المتابعة؟"),
        )
        d.add_button(t("Discard", "تجاهل"), Gtk.ResponseType.NO)
        d.add_button(t("Save", "حفظ"), Gtk.ResponseType.YES)
        d.set_default_response(Gtk.ResponseType.YES)
        result = d.run()
        d.destroy()
        return result == Gtk.ResponseType.NO or (
            result == Gtk.ResponseType.YES and self.save()
        )

    def pick(self, saving):
        t = self.t
        title = t("Save as", "حفظ باسم") if saving else t("Open", "فتح")
        d = Gtk.FileChooserDialog(
            title=title,
            transient_for=self,
            action=Gtk.FileChooserAction.SAVE if saving else Gtk.FileChooserAction.OPEN,
        )
        d.add_buttons(
            t("Cancel", "إلغاء"), Gtk.ResponseType.CANCEL, title, Gtk.ResponseType.OK
        )
        d.set_do_overwrite_confirmation(True)
        if saving:
            d.set_current_name(self.path.name if self.path else "Notes.txt")
        if self.path:
            d.set_current_folder(str(self.path.parent))
        path = d.get_filename() if d.run() == Gtk.ResponseType.OK else None
        d.destroy()
        return Path(path) if path else None

    def replace(self, path, text, etag):
        self.path, self.etag = path, etag
        self.buf.begin_not_undoable_action()
        self.buf.set_text(text)
        self.buf.end_not_undoable_action()
        self.buf.set_modified(False)
        self.buf.place_cursor(self.buf.get_start_iter())
        self.editor.grab_focus()
        self.status()

    def new(self):
        if self.discard():
            self.replace(None, "", None)

    def open_dialog(self):
        path = self.pick(False)
        if path:
            self.read(path)

    def read(self, path):
        if not self.discard():
            return
        try:
            if (
                path.is_symlink()
                or not path.is_file()
                or path.stat().st_size > 8 * 1024 * 1024
            ):
                raise ValueError(
                    self.t(
                        "Select a local text file under 8 MiB.",
                        "اختر ملف نص محلي حتى 8 ميبيبايت.",
                    )
                )
            ok, data, etag = Gio.File.new_for_path(str(path)).load_contents(None)
            if not ok or b"\x00" in data:
                raise ValueError(self.t("Not a text file", "ملف غير نصي"))
            self.replace(path, bytes(data).decode("utf8"), etag)
        except (ValueError, OSError, GLib.Error) as e:
            self.dialog(str(e))

    def save(self, choose=False):
        path = self.pick(True) if choose or not self.path else self.path
        if not path:
            return False
        try:
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise ValueError(self.t("Choose a regular file.", "اختر ملفًا عاديًا."))
            text = self.buf.get_text(*self.buf.get_bounds(), True)
            file = Gio.File.new_for_path(str(path))
            expected = self.etag if path == self.path else None
            if expected and not path.exists():
                raise ValueError(
                    self.t(
                        "File was removed. Use Save as.", "حُذف الملف، اختر حفظ باسم."
                    )
                )
            ok, etag = file.replace_contents(
                text.encode("utf8"), expected, False, Gio.FileCreateFlags.NONE, None
            )
            if not ok:
                return False
            self.path, self.etag = path, etag
            self.buf.set_modified(False)
            self.status()
            return True
        except (ValueError, OSError, GLib.Error) as e:
            self.dialog(
                str(e) + "\n" + self.t("Try Save as (Ctrl+Shift+S).", "جرّب حفظ باسم.")
            )
            return False


def launch(app, args, cwd):
    win = next((w for w in app.get_windows() if isinstance(w, Notes)), None) or Notes(
        app
    )
    win.present()
    if args:
        win.read(Path(cwd) / args[0])


if __name__ == "__main__":
    run("luma-notes", "Luma Notes", launch)
