"""Shared GTK widgets and small monochrome vector icons."""

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GdkPixbuf, Pango

from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=160)
def graphic(key, size, color):
    svg = Path("symbols", key + ".svg").read_text().replace("currentColor", color)
    loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
    loader.set_size(size, size)
    loader.write(svg.encode())
    loader.close()
    return loader.get_pixbuf()


def glyph(key, size=18, color="#ffffff"):
    if key == "brand":
        return Gtk.Image.new_from_pixbuf(brand(size))
    return Gtk.Image.new_from_pixbuf(graphic(key, size, color))


@lru_cache(maxsize=12)
def brand(size):
    return GdkPixbuf.Pixbuf.new_from_file_at_scale("brand.png", size, size, True)


def label(txt, name="", limit=0):
    l = Gtk.Label(label=txt, xalign=0)
    if name:
        l.set_name(name)
    if limit:
        l.set_max_width_chars(limit)
        l.set_ellipsize(Pango.EllipsizeMode.END)
    return l


def row(*items, gap=8, vertical=False):
    b = Gtk.Box(
        orientation=(
            Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL
        ),
        spacing=gap,
    )
    for item in items:
        b.pack_start(item, False, True, 0)
    return b


def btn(child, fn, name="", tip=""):
    b = Gtk.Button()
    b.add(label(child) if isinstance(child, str) else child)
    b.set_focus_on_click(False)
    if name:
        b.set_name(name)
    if tip:
        b.set_tooltip_text(tip)
    b.connect("clicked", lambda _: fn())
    return b


def style(provider, dark, composited, ink, highlight):
    text, dim, accent = (
        ("#fafaff", "#bdc6dc", "#82bbff") if dark else ("#1e2336", "#536177", "#1466de")
    )
    surface = "24,29,46" if dark else "246,248,255"
    card = "255,255,255,.10" if dark else "255,255,255,.76"
    alpha = ".97" if composited else "1"
    css = f"""
    * {{font-family: Inter, 'Noto Sans Arabic', Ubuntu, 'DejaVu Sans', sans-serif; font-size:14px;}}
    #bar, #sheet {{background:transparent;}}
    button,button:hover,button:active,button:checked {{background:none; color:{text};border:0;box-shadow:none;text-shadow:none;min-height:0;min-width:0;padding:0;border-radius:9px;}}
    #bar button {{padding:0 10px;color:{ink};border-radius:6px;text-shadow:0 1px 2px rgba(0,0,0,.24);}}
    #bar button#status {{padding:0 8px;}}
    #bar button:hover {{background:rgba(255,255,255,.19);}}
    #brand {{font-weight:700;font-size:15px;}}
    #surface {{background:rgba({surface},{alpha});border-radius:22px;border:1px solid rgba(255,255,255,.54);padding:14px;color:{text};}}
    #surface #head {{font-size:20px;font-weight:700;padding:3px 4px;}}
    #surface #sub {{font-size:12px;color:{dim};font-weight:600;}}
    #surface #strong {{font-size:14px;font-weight:600;}}
    #surface button {{padding:8px 10px;}}
    #surface #tile,#surface #paper,#surface #inset {{background:rgba({card});border-radius:13px;box-shadow:0 1px 3px rgba(5,13,54,.09);}}
    #surface #tile {{padding:10px;}}
    #surface #inset {{padding:10px;}}
    #surface button:hover,#surface button#tile:hover,#surface button:focus {{background:rgba(64,145,255,.19);}}
    #surface #paper,#surface #selected {{padding:4px;border-radius:12px;}}
    #surface button#selected,#surface button#paper:hover {{background:{highlight};color:white;}}
    #surface button#small {{padding:6px;}}
    #surface #dot {{background:{highlight};padding:8px;border-radius:30px;}}
    #surface scale {{padding:8px 6px;}}
    #surface scale trough {{background:rgba(130,143,164,.35);min-height:6px;border:none;}}
    #surface scale highlight {{background:{highlight};border:none;}}
    #surface scale slider {{background:white;border:1px solid #ddd;box-shadow:0 1px 4px rgba(0,0,0,.2);}}
    #surface separator {{background:rgba(130,145,163,.3);min-height:1px;}}
    #surface entry {{background:transparent;color:{text};font-size:21px;box-shadow:none;border:none;padding:4px;caret-color:{accent};}}
    #surface list, #surface list row, #surface scrolledwindow, #surface viewport, #surface calendar {{background:none;color:{text};border:none;}}
    #surface list row {{border-radius:10px;padding:6px 10px;}}
    #surface list row:selected {{background:{highlight};color:white;}}
    #surface list row:selected #sub {{color:white;}}
    #surface list row:hover {{background:rgba(75,140,240,.3);color:{text};}}
    #surface calendar:selected {{background:{highlight};color:white;}}
    #surface calendar:indeterminate {{color:{dim};}}
    #surface #sidebar {{background:rgba(130,142,177,.12);border-radius:14px;padding:8px;}}
    #surface button#chosen {{background:{highlight};color:white;}}
    #surface progressbar trough {{border:none; min-height:9px; border-radius:9px; background:rgba(140,155,173,.2);}}
    #surface progressbar progress {{border:none; min-height:9px; border-radius:9px; background:{highlight};}}
    #surface progressbar#disk progress {{background:#15b89d;}}
    #surface #hero {{font-size:24px;font-weight:700;}}
    #surface #sub {{font-size:13px;}}
    #surface #sidebar button {{padding:6px 9px;}}
    #surface #sidebar button:focus {{outline:none;}}
    #surface #sidebar button:focus {{background:transparent;}}
    #surface #sidebar button#chosen:focus {{background:{highlight};}}
    #surface switch slider {{background:white;border:1px solid rgba(25,30,60,.17);}}
    #surface switch:checked {{background:{highlight};}}
    #surface #round {{border-radius:40px;padding:5px;background:rgba(135,145,160,.15);}}
    #surface button#round:hover {{background:#ed584e;}}
    #surface #warn {{color:#ec644f;}}
    #bar #status label {{font-size:13px;font-weight:600;}}
    #bar button {{padding:0 9px;}}
    #bar button#status {{padding:0 7px;}}
    #bar label {{font-size:14px;}}
    #bar #strong {{font-weight:600;}}
    #bar #brand {{font-weight:700;}}
    #surface button, #bar button, #surface list row, #surface scale slider {{
        transition: background-color 150ms ease-out, box-shadow 180ms ease, opacity 110ms ease;
    }}
    #bar label {{font-weight:500;}}
    #surface button#iconface {{border-radius:16px;padding:9px 6px;}}
    #surface button#iconface:hover {{background-color:rgba(118,161,236,.18);box-shadow:inset 0 0 0 1px rgba(173,196,250,.3);}}
    #surface #appname {{font-size:13px;font-weight:600;}}
    #surface button#pin {{padding:0;border-radius:14px;background-color:rgba(132,150,190,.18);min-height:22px;min-width:22px;}}
    #surface button#pin:hover {{background-color:{highlight};color:white;}}
    #surface button#pin label {{font-size:15px;font-weight:600;}}
    #surface button:active, #bar button:active {{opacity:.63;}}
    #surface #filter {{background-color:rgba(132,150,190,.14);border-radius:12px;font-size:15px;padding:4px 10px;}}
    #surface #filter:focus {{box-shadow:inset 0 0 0 1px {highlight};}}
    #surface #tile:hover {{box-shadow:0 2px 6px rgba(8,30,74,.14);}}
    #surface #round {{min-height:19px;min-width:19px;}}
    #surface #sub {{font-weight:500;}}
    #surface.context-list {{padding:8px;border-radius:16px;}}
    #surface.context-list button {{padding:4px 10px;}}
    #surface.context-list separator {{margin:2px 6px;}}
    """
    provider.load_from_data(css.encode())
