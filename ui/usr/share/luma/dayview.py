"""Compact desktop clock / month calendar rendered from local time."""

import calendar
import datetime
from gi.repository import Gdk, Pango, PangoCairo
from dock import rounded


def text(c, word, x, y, pt, color, weight="Medium"):
    p = PangoCairo.create_layout(c)
    p.set_font_description(Pango.FontDescription(f"Inter {weight} {pt}"))
    p.set_text(str(word), -1)
    width, height = p.get_pixel_size()
    c.move_to(round(x - width / 2), round(y - height / 2))
    c.set_source_rgb(*color)
    PangoCairo.show_layout(c, p)


def draw_day(shell, c):
    now = datetime.datetime.now()
    arabic = shell.cfg["arabic"]
    theme = shell.dark
    fg = (0.98, 0.98, 1) if theme else (0.09, 0.10, 0.16)
    secondary = (0.8, 0.84, 0.93) if theme else (0.31, 0.3, 0.39)
    hot = (1, 0.48, 0.43) if theme else (0.78, 0.12, 0.18)
    c.save()
    for i in range(6, 0, -1):
        rounded(c, 24 - i, 61 - i, 340 + i * 2, 170 + i * 2, 26 + i)
        c.set_source_rgba(0.03, 0.03, 0.12, 0.025)
        c.fill()
    rounded(c, 24, 56, 340, 170, 26)
    c.save()
    c.clip_preserve()
    Gdk.cairo_set_source_pixbuf(c, shell.blur, 0, 0)
    c.paint()
    c.restore()
    c.set_source_rgba(*((0.08, 0.10, 0.18, 0.74) if theme else (1, 0.99, 1, 0.84)))
    c.fill_preserve()
    c.set_source_rgba(1, 1, 1, 0.43)
    c.set_line_width(1)
    c.stroke()
    divider = 221 if arabic else 167
    c.set_source_rgba(*fg, 0.12)
    c.rectangle(divider, 77, 1, 128)
    c.fill()
    x = 293 if arabic else 95
    label = (
        "الإثنين الثلاثاء الأربعاء الخميس الجمعة السبت الأحد".split()[now.weekday()]
        if arabic
        else [
            "MONDAY",
            "TUESDAY",
            "WEDNESDAY",
            "THURSDAY",
            "FRIDAY",
            "SATURDAY",
            "SUNDAY",
        ][now.weekday()]
    )
    text(c, label, x, 88, 11 if arabic else 9, hot, "Bold")
    text(c, now.day, x, 134, 43, fg, "Semi-Bold")
    text(
        c,
        now.strftime("%H:%M" if shell.cfg["clock24"] else "%I:%M %p"),
        x,
        189,
        13,
        fg,
        "Semi-Bold",
    )
    cx = 123 if arabic else 265
    month = (
        "يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر نوفمبر ديسمبر".split()[
            now.month - 1
        ]
        if arabic
        else "January February March April May June July August September October November December".split()[
            now.month - 1
        ]
    )
    text(c, month + " " + str(now.year), cx, 78, 10, fg, "Semi-Bold")
    week = "ن ث ر خ ج س ح".split() if arabic else list("MTWTFSS")
    weeks = calendar.Calendar(0).monthdayscalendar(now.year, now.month)
    stride = 105 / len(weeks)
    for j, day in enumerate(week):
        dayx = cx + (3 - j if arabic else j - 3) * 23
        text(c, day, dayx, 99, 8, secondary, "Bold")
        for i, days in enumerate(weeks):
            if not days[j]:
                continue
            y = 109 + stride * (i + 0.5)
            current = days[j] == now.day
            if current:
                c.arc(dayx, y, min(stride / 2, 10), 0, 6.2832)
                c.set_source_rgb(0.94, 0.24, 0.26)
                c.fill()
            text(
                c,
                days[j],
                dayx,
                y,
                9,
                (1, 1, 1) if current else secondary if j >= 5 else fg,
                "Semi-Bold",
            )
    c.restore()
