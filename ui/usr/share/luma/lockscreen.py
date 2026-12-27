"""Prepare the static i3lock backdrop before any suspend request. No password handling."""

import os
from pathlib import Path
import cairo, gi

gi.require_version("Wnck", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, Pango, PangoCairo
from system import load, cover
from visuals import graphic
from dock import rounded


def render(directory, width, height, arabic):
    output = Path(directory) / "lock.png"
    image = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
    c = cairo.Context(image)
    bg = cover(Path("wallpapers/aurora.png"), width, height)
    Gdk.cairo_set_source_pixbuf(c, bg, 0, 0)
    c.paint()
    c.set_source_rgba(0.01, 0.03, 0.12, 0.48)
    c.paint()

    def text(y, value, size, weight):
        layout = PangoCairo.create_layout(c)
        layout.set_font_description(
            Pango.FontDescription("Inter " + weight + " " + str(size))
        )
        layout.set_text(value, -1)
        w, h = layout.get_pixel_size()
        c.move_to((width - w) // 2, y - h // 2)
        c.set_source_rgb(0.99, 0.99, 1)
        PangoCairo.show_layout(c, layout)

    mid = width // 2
    top = max(42, height // 2 - 196)
    rounded(c, mid - 28, top - 28, 56, 56, 28)
    c.set_source_rgba(0.96, 0.97, 1, 0.17)
    c.fill()
    Gdk.cairo_set_source_pixbuf(
        c, graphic("lock-keyhole", 26, "#ffffff"), mid - 13, top - 13
    )
    c.paint()
    text(top + 57, "الشاشة مقفلة" if arabic else "Screen locked", 23, "Semi-Bold")
    text(
        height - 86,
        (
            "اكتب كلمة مرور أوبونتو ثم اضغط Enter"
            if arabic
            else "Type your Ubuntu password and press Enter"
        ),
        13,
        "Medium",
    )
    text(
        height - 48,
        (
            "Win + Space  ·  لغة الكتابة      Esc  ·  مسح الإدخال"
            if arabic
            else "Win + Space  ·  Switch keyboard      Esc  ·  Clear input"
        ),
        10,
        "Medium",
    )
    tmp = output.with_suffix(".new")
    image.write_to_png(str(tmp))
    tmp.replace(output)


if __name__ == "__main__":
    screen = Gdk.Screen.get_default()
    render(
        os.environ["LUMA_SESSION_DIR"],
        screen.get_width(),
        screen.get_height(),
        load()["arabic"],
    )
