"""Small, bounded, session-only freedesktop notification history."""

import datetime
from gi.repository import Gio, GLib, Gtk, Gdk
from integration import locked, selectable
from visuals import row, label, btn, glyph

NAME = "org.freedesktop.Notifications"
PATH = "/org/freedesktop/Notifications"
API = Gio.DBusNodeInfo.new_for_xml("""
<node><interface name="org.freedesktop.Notifications">
 <method name="GetCapabilities"><arg type="as" direction="out"/></method>
 <method name="GetServerInformation"><arg type="s" direction="out"/><arg type="s" direction="out"/><arg type="s" direction="out"/><arg type="s" direction="out"/></method>
 <method name="Notify"><arg type="s"/><arg type="u"/><arg type="s"/><arg type="s"/><arg type="s"/><arg type="as"/><arg type="a{sv}"/><arg type="i"/><arg type="u" direction="out"/></method>
 <method name="CloseNotification"><arg type="u"/></method>
 <signal name="NotificationClosed"><arg type="u"/><arg type="u"/></signal>
</interface></node>""")


def clean(text, n):
    return " ".join(text[: n * 2].split())[:n]


class Notices:
    def __init__(self, s):
        self.s = s
        self.history = {}
        self.live = {}
        self.counter = 0
        self.toast = None
        self.visible = 0
        self.ready = False
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.obj = self.bus.register_object(
            PATH, API.interfaces[0], self.method, None, None
        )
        self.owner = Gio.bus_own_name_on_connection(
            self.bus, NAME, Gio.BusNameOwnerFlags.DO_NOT_QUEUE, self.acquired, self.lost
        )

    def acquired(self, *_):
        self.ready = True

    def lost(self, *_):
        self.ready = False

    def method(self, bus, sender, path, interface, name, params, call):
        if name == "GetCapabilities":
            return call.return_value(GLib.Variant("(as)", (["body"],)))
        if name == "GetServerInformation":
            return call.return_value(
                GLib.Variant("(ssss)", ("Luma", "Luma", "0.7.0", "1.2"))
            )
        if name == "CloseNotification":
            ident = params.unpack()[0]
            if ident in self.live and self.live[ident][0] == sender:
                self.finish(ident, 3)
            return call.return_value(None)
        app, replace, icon, summary, body, actions, hints, timeout = params.unpack()
        if replace in self.live and self.live[replace][0] == sender:
            ident = replace
            self.cancel(ident)
            self.history.pop(ident, None)
        else:
            self.counter += 1
            ident = self.counter
        if len(self.history) >= 32:
            self.finish(next(iter(self.history)), 2)
        self.history[ident] = (
            clean(app, 50) or "Luma",
            clean(summary, 140),
            clean(body, 750),
            datetime.datetime.now().strftime("%H:%M"),
        )
        timer = (
            GLib.timeout_add(
                5200 if timeout < 0 else max(250, timeout), self.expire, ident
            )
            if timeout
            else 0
        )
        self.live[ident] = (sender, timer)
        call.return_value(GLib.Variant("(u)", (ident,)))
        if self.s.kind == "notifications":
            self.panel(True)
        elif not self.s.cfg["dnd"] and not locked():
            self.show(ident)

    def cancel(self, ident):
        _, timer = self.live.pop(ident)
        if timer:
            GLib.source_remove(timer)
        if ident == self.visible:
            self.hide()

    def expire(self, ident):
        if ident in self.live:
            self.live[ident] = (self.live[ident][0], 0)
            self.finish(ident, 1)
        return False

    def finish(self, ident, reason):
        if reason != 1:
            self.history.pop(ident, None)
        if ident in self.live:
            self.cancel(ident)
            self.bus.emit_signal(
                None,
                PATH,
                NAME,
                "NotificationClosed",
                GLib.Variant("(uu)", (ident, reason)),
            )
        return False

    def hide(self, *_):
        if self.toast:
            self.toast.destroy()
            self.toast = None
        self.visible = 0
        return False

    def card(self, ident, mini=False):
        app, summary, body, clock = self.history[ident]
        head = row(
            glyph("bell", 15, self.s.accent), label(app, "sub", 24), label(clock, "sub")
        )

        def remove():
            self.finish(ident, 2)
            if not mini:
                self.panel(True)

        head.pack_end(btn(glyph("x", 14, self.s.fg), remove, "small"), False, False, 0)
        group = row(head, vertical=True, gap=4)
        for text, style in [(summary, "strong"), (body, "")]:
            if not text:
                continue
            l = label(text, style, 36 if mini else 39)
            if not mini:
                l.set_line_wrap(True)
                l.set_lines(4)
                selectable(l, self.s)
            group.add(l)
        group.set_name("surface" if mini else "inset")
        return group

    def show(self, ident):
        self.hide()
        if locked():
            return
        self.visible = ident
        win = self.toast = Gtk.Window(type=Gtk.WindowType.POPUP)
        win.set_name("sheet")
        win.set_visual(
            self.s.screen.get_rgba_visual() or self.s.screen.get_system_visual()
        )
        win.set_type_hint(Gdk.WindowTypeHint.NOTIFICATION)
        win.set_accept_focus(False)
        win.add(self.card(ident, True))
        win.set_size_request(354, -1)
        win.move(self.s.W - 378, 46)
        win.show_all()
        win.move(self.s.W - win.get_size()[0] - 18, 46)

        def check():
            if self.visible != ident or self.toast != win:
                return False
            if locked() or self.s.cfg["dnd"]:
                return self.hide()
            return True

        GLib.timeout_add(300, check)
        GLib.timeout_add(6500, lambda: self.hide() if self.toast == win else False)

    def panel(self, refresh=False):
        self.hide()
        s = self.s
        t = s.tr

        def clear():
            for ident in list(self.history):
                self.finish(ident, 2)
            self.panel(True)

        head = s.top(t("Notifications", "الإشعارات"))
        box = row(
            head,
            s.toggle("dnd", t("Do not disturb", "عدم الإزعاج")),
            vertical=True,
            gap=14,
        )
        if self.history:
            items = row(
                *(self.card(i) for i in reversed(self.history)), vertical=True, gap=8
            )
            sc = Gtk.ScrolledWindow()
            sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            sc.set_min_content_height(min(s.H - 260, 380, 130 * len(self.history)))
            sc.add(items)
            box.add(sc)
            box.add(s.choice("trash-2", t("Clear history", "مسح السجل"), clear))
        elif not self.ready:
            box.add(
                label(
                    t(
                        "Another service handles notifications.",
                        "تدير خدمة أخرى الإشعارات.",
                    ),
                    "sub",
                )
            )
        else:
            box.add(label(t("No notifications yet", "لا توجد إشعارات بعد"), "sub"))
        s.sheet("notifications", box, 410, persistent=refresh)
