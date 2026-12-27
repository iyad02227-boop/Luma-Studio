"""Luma Activity. User-level process monitoring, sampled away from GTK."""

import gi, os, time, math, threading, collections, datetime
from pathlib import Path


gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk, GLib, Pango
import cairo
from system import load, COLORS
from visuals import label, row, btn, glyph

class Sampler:
    """Android commonly hides /proc/stat, /proc/net, and other apps' tasks."""
    def __init__(self):
        self.start=time.monotonic()
        self.last=self.start
        self.times={}
        self.cores=os.cpu_count() or 1
        self.model="Visible Linux processes"
    def snapshot(self):
        now=time.monotonic();dt=max(.01,now-self.last);self.last=now
        rows=[];ticks=os.sysconf("SC_CLK_TCK");page=os.sysconf("SC_PAGE_SIZE")/1048576
        times={};threads=0
        try: entries=[p for p in Path("/proc").iterdir() if p.name.isdecimal()]
        except OSError: entries=[]
        if not entries: entries=[Path("/proc")/str(os.getpid())]
        for folder in entries:
            try:
                stat=(folder/"stat").read_text(errors="replace")
                head,rest=stat.rsplit(")",1); f=rest.split()
                pid=int(folder.name);key=(pid,int(f[19]))
                clock=(int(f[11])+int(f[12]))/ticks
                cpu=100*max(0,clock-self.times.get(key,clock))/dt
                times[key]=clock;threads+=int(f[17])
                rows.append((head.split("(",1)[-1],pid,cpu,int(f[21])*page,str(folder.stat().st_uid),float(key[1])))
            except (OSError,ValueError,IndexError):continue
        self.times=times
        return rows,[sum(r[2] for r in rows),sum(r[3] for r in rows),len(rows),threads],int(now-self.start)


class Graph(Gtk.DrawingArea):
    def __init__(self, color, percent):
        super().__init__()
        self.data = collections.deque(maxlen=35)
        self.percent = percent
        self.color = Gdk.RGBA()
        self.color.parse(color)
        self.set_size_request(96, 46)
        self.connect("draw", self.paint)

    def paint(self, w, c):
        width, height = self.get_allocated_width(), self.get_allocated_height()
        rgb = (self.color.red, self.color.green, self.color.blue)
        c.set_line_width(1)
        for i in (1, 2, 3):
            c.move_to(0, i * height / 4)
            c.line_to(width, i * height / 4)
        c.set_source_rgba(*rgb, 0.17)
        c.stroke()
        if not self.data:
            return
        maximum = 100 if self.percent else max(1024, max(self.data) * 1.15)
        points = [
            (
                width - (len(self.data) - i - 1) * width / 34,
                height - 3 - (height - 6) * min(1, v / maximum),
            )
            for i, v in enumerate(self.data)
        ]
        c.move_to(*points[0])
        for point in points[1:]:
            c.line_to(*point)
        c.set_line_width(2)
        c.set_line_join(cairo.LINE_JOIN_ROUND)
        c.set_source_rgb(*rgb)
        c.stroke_preserve()
        c.line_to(width, height)
        c.line_to(points[0][0], height)
        c.close_path()
        grad = cairo.LinearGradient(0, 0, 0, height)
        grad.add_color_stop_rgba(0, *rgb, 0.5)
        grad.add_color_stop_rgba(1, *rgb, 0.06)
        c.set_source(grad)
        c.fill()
        c.arc(*points[-1], 3, 0, math.tau)
        c.set_source_rgb(*rgb)
        c.fill()


class Activity(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        cfg = load()
        self.ar = cfg["arabic"]
        t = self.t
        dark = cfg["mode"] == 1 or (
            cfg["mode"] == 2 and not 7 <= datetime.datetime.now().hour < 19
        )
        if self.ar:
            Gtk.Widget.set_default_direction(Gtk.TextDirection.RTL)
        self.set_title(t("Luma Activity", "مراقب نشاط Luma"))
        self.set_icon_from_file("icons/11.svg")
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_default_size(
            min(965, self.get_screen().get_width() - 70),
            min(580, self.get_screen().get_height() - 165),
        )
        self.set_name("activity")
        self.sampler = Sampler()
        self.stopped = self.pending = False
        self.colors = ["#3388fa", "#9756eb", "#0eb697", "#ed8535"]
        self.graphs = []
        self.values = []
        self.details = []
        bg, card, fg, muted, line = (
            ("#191d29", "#252b3a", "#f3f6ff", "#b0bad0", "#3c445a")
            if dark
            else ("#f1f4fa", "white", "#19243b", "#566781", "#dae0ec")
        )
        css = Gtk.CssProvider()
        css.load_from_data(f"""
        * {{font-family:Inter,'Noto Sans Arabic',sans-serif;font-size:13px;}}
        #activity {{background:{bg};color:{fg};}}
        #title {{font-size:23px;font-weight:700;}}
        #number {{font-size:22px;font-weight:600;}}
        #detail {{color:{muted};font-size:12px;}}
        #card {{background:{card};padding:13px;border-radius:15px;border:1px solid {line};}}
        #activity button, #activity entry {{background:{card};color:{fg};border:1px solid {line};box-shadow:none;text-shadow:none;border-radius:9px;padding:4px 11px;}}
        #activity button:hover {{background:alpha({muted},.14);}}
        #activity button#end {{color:#e45457;}}
        #activity button:disabled {{opacity:.45;}}
        #activity treeview.view {{background:{card};color:{fg};-GtkTreeView-vertical-separator:13;}}
        #activity treeview.view:selected {{background:{COLORS[cfg['accent']]};color:white;}}
        #activity treeview header button {{background:{bg};color:{muted};border-radius:0;border:none;}}
        #activity scrolledwindow {{border:1px solid {line};}}
        """.encode())
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), css, 810)
        root = row(vertical=True, gap=13)
        root.set_border_width(18)
        self.add(root)
        head = row(
            glyph("activity", 25, COLORS[cfg["accent"]]),
            label(self.get_title(), "title"),
        )
        self.pause = btn(t("Pause", "إيقاف مؤقت"), self.toggle)
        self.search = Gtk.SearchEntry(
            placeholder_text=t("Process, user or PID", "عملية أو مستخدم أو رقم")
        )
        self.search.set_width_chars(18)
        head.pack_end(self.pause, False, False, 0)
        head.pack_end(self.search, False, False, 0)
        root.add(head)
        cards = row(gap=10)
        cards.set_homogeneous(True)
        for i, (name, sym) in enumerate(
            [
                (t("CPU", "المعالج"), "cpu"),
                (t("Memory", "الذاكرة"), "memory-stick"),
                (t("Processes", "العمليات"), "network"),
                (t("Threads", "المسارات"), "hard-drive"),
            ]
        ):
            g = Graph(self.colors[i], False)
            self.graphs.append(g)
            v = label("—", "number", 12)
            d = label("—", "detail", 27)
            self.values.append(v)
            self.details.append(d)
            cardbox = row(
                row(glyph(sym, 17, self.colors[i]), label(name)),
                v,
                g,
                d,
                vertical=True,
                gap=5,
            )
            cardbox.set_name("card")
            cards.pack_start(cardbox, True, True, 0)
        root.add(cards)
        self.count = label("", "detail")
        self.end = btn(t("End process…", "إنهاء العملية…"), self.terminate, "end")
        self.end.set_sensitive(False)
        tools = row(self.count)
        
        root.add(tools)
        self.model = Gtk.ListStore(str, int, float, float, str, float)
        self.tree = Gtk.TreeView(model=self.model)
        self.tree.set_enable_search(False)
        for i, (name, width) in enumerate(
            zip(
                [
                    t("Name", "العملية"),
                    "PID",
                    "CPU %",
                    t("Memory · MiB", "الذاكرة · MiB"),
                    t("User", "المستخدم"),
                ],
                [190, 76, 100, 140, 110],
            )
        ):
            cell = Gtk.CellRendererText(ellipsize=Pango.EllipsizeMode.END)
            col = Gtk.TreeViewColumn(name, cell, text=i)
            col.set_sort_column_id(i)
            col.set_expand(i in (0, 4))
            col.set_min_width(width)
            col.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
            col.set_fixed_width(width)
            if i in (2, 3):
                col.set_cell_data_func(
                    cell,
                    lambda col, renderer, model, it, data=None, k=i: renderer.set_property(
                        "text", f"{model[it][k]:.1f}"
                    ),
                )
            self.tree.append_column(col)
        self.model.set_sort_column_id(3, Gtk.SortType.DESCENDING)
        self.tree.get_selection().connect("changed", self.selection)
        self.search.connect("search-changed", lambda *_: self.populate())
        self.sc = Gtk.ScrolledWindow()
        self.sc.add(self.tree)
        root.pack_start(self.sc, True, True, 0)
        self.footer = label("", "detail", 85)
        root.add(self.footer)
        self.rows = []
        self.connect("destroy", self.cleanup)
        self.connect("key-press-event", self.key)
        self.show_all()
        self.timer = GLib.timeout_add(3500, self.refresh)
        self.refresh()

    def key(self, w, e):
        if e.state & Gdk.ModifierType.CONTROL_MASK and e.keyval == Gdk.KEY_f:
            self.search.grab_focus()
        if e.keyval == Gdk.KEY_Escape:
            self.search.set_text("")

    def t(self, a, b):
        return b if self.ar else a

    def cleanup(self, *_):
        self.stopped = True
        GLib.source_remove(self.timer)

    def toggle(self):
        self.stopped = not self.stopped
        self.pause.get_child().set_text(
            self.t("Resume", "استئناف")
            if self.stopped
            else self.t("Pause", "إيقاف مؤقت")
        )
        self.refresh()

    def refresh(self):
        if self.pending or self.stopped:
            return True
        self.pending = True

        def worker():
            try:
                result = self.sampler.snapshot()
            except Exception as e:
                result = str(e)
            GLib.idle_add(self.apply, result)

        threading.Thread(target=worker, daemon=True).start()
        return True

    def apply(self, data):
        self.pending = False
        if self.stopped:
            return False
        if isinstance(data, str):
            self.footer.set_text(data)
            return False
        self.rows,values,up=data
        for index,(v,caption) in enumerate(zip(values,["Across visible tasks","Sum of resident sets","Visible to this app","Across visible tasks"])):
            self.values[index].set_text([f"{v:.1f}%",f"{v:.0f} MiB",str(v),str(v)][index])
            self.graphs[index].data.append(v)
            self.graphs[index].queue_draw()
            self.details[index].set_text(caption)
        self.footer.set_text(f"Android permissions limit visibility    ·    {up}s monitored")
        self.populate()
        return False

    def selected(self):
        model, it = self.tree.get_selection().get_selected()
        return list(model[it]) if it is not None else None

    def selection(self,*_):pass
    def populate(self):
        q = self.search.get_text().strip().casefold()
        data = [r for r in self.rows if q in f"{r[0]} {r[1]} {r[4]}".casefold()]
        keep = {(r[1], r[5]): r for r in data}
        for r in list(self.model):
            k = (r[1], r[5])
            if k not in keep:
                self.model.remove(r.iter)
            else:
                v = keep.pop(k)
                self.model.set(r.iter, 0, v[0], 2, v[2], 3, v[3], 4, v[4])
        for r in keep.values():
            self.model.append(r)
        self.count.set_text(
            f"{len(data)} / {len(self.rows)} " + self.t("processes", "عملية")
        )
        self.selection()

    def terminate(self):pass

def activate(app):
    win = app.get_active_window() or Activity(app)
    win.present()


if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)
    GLib.set_prgname("luma-activity")
    Gdk.set_program_class("Luma Activity")
    app = Gtk.Application(application_id="io.luma.Activity")
    app.connect("activate", activate)
    app.run()
