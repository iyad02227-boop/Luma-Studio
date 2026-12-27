"""Legacy XEmbed notification area. Never replace another tray manager."""

from gi.repository import Gtk, GLib
from Xlib import X, display, protocol, Xatom
from Xlib.protocol import event


class Tray:
    def __init__(self, box):
        self.box = box
        self.d = display.Display()
        self.root = self.d.screen().root
        self.sockets = {}
        atom = self.d.intern_atom
        self.selection = atom(f"_NET_SYSTEM_TRAY_S{self.d.get_default_screen()}")
        if self.d.get_selection_owner(self.selection):
            return
        self.op = atom("_NET_SYSTEM_TRAY_OPCODE")
        self.window = self.root.create_window(0, 0, 1, 1, 0, X.CopyFromParent)
        self.window.change_property(
            atom("_NET_SYSTEM_TRAY_ORIENTATION"), Xatom.CARDINAL, 32, [0]
        )
        rgba = next(
            (
                v.visual_id
                for depth in self.d.screen().allowed_depths
                if depth.depth == 32
                for v in depth.visuals
                if v.visual_class == X.TrueColor
            ),
            self.d.screen().root_visual,
        )
        self.window.change_property(
            atom("_NET_SYSTEM_TRAY_VISUAL"), Xatom.VISUALID, 32, [rgba]
        )
        self.window.change_property(
            atom("_NET_SYSTEM_TRAY_ICON_SIZE"), Xatom.CARDINAL, 32, [18]
        )
        self.window.set_selection_owner(self.selection, X.CurrentTime)
        self.root.send_event(
            event.ClientMessage(
                window=self.root,
                client_type=atom("MANAGER"),
                data=(32, [X.CurrentTime, self.selection, self.window.id, 0, 0]),
            ),
            event_mask=X.StructureNotifyMask,
        )
        self.d.flush()
        GLib.io_add_watch(self.d.fileno(), GLib.IO_IN, self.dispatch)

    def dispatch(self, *_):
        while self.d.pending_events():
            e = self.d.next_event()
            if e.type == X.SelectionClear:
                return False
            if (
                e.type == X.ClientMessage
                and e.client_type == self.op
                and e.data[0] == 32
                and e.data[1][1] == 0
            ):
                xid = e.data[1][2]
                if xid and xid not in self.sockets:
                    sock = Gtk.Socket()
                    self.sockets[xid] = sock
                    sock.set_size_request(20, 20)
                    sock.set_valign(Gtk.Align.CENTER)
                    self.box.pack_start(sock, False, False, 2)
                    sock.connect("plug-removed", self.remove, xid)
                    sock.show()
                    sock.realize()
                    sock.add_id(xid)
                    if sock.get_plug_window() is None:
                        self.sockets.pop(xid, None)
                        sock.destroy()
        return True

    def remove(self, sock, xid):
        self.sockets.pop(xid, None)
        return False
