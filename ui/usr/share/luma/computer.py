"""Machine overview. Keep serial numbers, user names and network addresses private."""

from pathlib import Path
import platform, time
import psutil
from gi.repository import Gtk, Gdk, GLib
from visuals import glyph, label, row, btn
from integration import watcher, selectable


def safe_line(path):
    try:
        return Path(path).read_text(errors="replace").strip().splitlines()[0][:100]
    except (OSError, IndexError):
        return ""


def computer_details():
    try:
        system = platform.freedesktop_os_release().get("PRETTY_NAME") or "Linux"
    except OSError:
        system = "Linux"
    cpu = ""
    try:
        with open("/proc/cpuinfo", errors="replace") as f:
            cpu = next(
                (v.partition(":")[2].strip() for v in f if v.startswith("model name")),
                "",
            )
    except OSError:
        pass
    model = safe_line("/sys/class/dmi/id/product_name")
    if model.lower() in (
        "system product name",
        "default string",
        "to be filled by o.e.m.",
    ):
        model = ""
    return (
        system,
        model or platform.machine(),
        cpu or platform.machine(),
        platform.release(),
    )


def gib(n):
    return f"{n/2**30:.1f} GiB"


def about(s):
    t = s.tr
    os_name, model, cpu, kernel = computer_details()

    def spec(symbol, name, value):
        line = row(glyph(symbol, 17, s.accent), label(name, "strong"))
        txt = selectable(label(value, "sub", 41), s)
        txt.set_tooltip_text(value)
        line.pack_end(txt, False, False, 0)
        return line

    details = [
        ("cpu", t("Processor", "المعالج"), cpu),
        ("monitor", t("Display", "الشاشة"), f"\u200e{s.W} × {s.H}"),
        ("app-window", t("Session", "الجلسة"), "Luma 0.7.0  ·  X11  ·  Openbox"),
        ("settings", t("Kernel", "النواة"), kernel),
    ]
    intro = row(
        glyph("brand", 54, s.accent),
        row(label(model, "head", 30), label(os_name, "sub", 40), vertical=True, gap=3),
        gap=13,
    )
    copy = btn(t("Copy details", "نسخ التفاصيل"), lambda: copy_details(), "tile")
    copy.set_valign(Gtk.Align.CENTER)
    intro.pack_end(copy, False, False, 0)
    bars = row(gap=12)
    bars.set_homogeneous(True)
    fields = []
    for icon, title, color in [
        ("memory-stick", t("Memory", "الذاكرة"), "ram"),
        ("hard-drive", t("Home drive", "قرص المنزل"), "disk"),
    ]:
        value = label("—", "strong")
        header = row(glyph(icon, 18, s.accent), label(title, "strong"))
        header.pack_end(value, False, False, 0)
        bar = Gtk.ProgressBar()
        bar.set_name(color)
        caption = label("—", "sub")
        fields.append((value, bar, caption))
        bars.add(s.card(header, bar, caption))
    status = row(
        glyph("shield-check" if watcher() else "triangle-alert", 17, s.accent),
        label(
            (
                t("Lock watcher active", "مراقب القفل يعمل")
                if watcher()
                else t("Check automatic locking", "تحقّق من القفل التلقائي")
            ),
            "strong",
        ),
    )
    status.pack_end(
        btn(t("Security", "الأمان"), lambda: s.settings("security"), "tile"),
        False,
        False,
        0,
    )
    power = label("", "sub")
    up = label("", "sub")
    meta = row(up)
    meta.pack_end(power, False, False, 0)
    body = row(
        s.top(t("About this computer", "حول هذا الجهاز")),
        intro,
        bars,
        s.card(*(spec(*item) for item in details), Gtk.Separator(), meta),
        status,
        row(
            s.choice(
                "activity", t("Activity Monitor", "مدير المهام"), lambda: s.launch(11)
            ),
            s.choice(
                "folder-open",
                t("Open Home", "المجلد الشخصي"),
                lambda: s.external("thunar", str(Path.home())),
            ),
            s.choice("settings", t("Settings", "الإعدادات"), s.settings),
        ),
        vertical=True,
        gap=12,
    )

    def copy_details():
        text = "\n".join(
            [
                model,
                os_name,
                *[f"{name}  {value}" for _, name, value in details],
                t("Memory", "الذاكرة") + "  " + gib(psutil.virtual_memory().total),
            ]
        )
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(text, -1)
        copy.get_child().set_text(t("Copied", "تم النسخ"))

    def refresh():
        ram = psutil.virtual_memory()
        try:
            drive = psutil.disk_usage(str(Path.home()))
        except OSError:
            drive = None
        for data, (value, bar, caption) in zip((ram, drive), fields):
            if not data:
                continue
            free = ram.available if data is ram else data.free
            value.set_text(f"{data.percent:.0f}%")
            bar.set_fraction(max(0, min(1, data.percent / 100)))
            caption.set_text(
                t(
                    f"{gib(free)} free of {gib(data.total)}",
                    f"المتاح  {gib(free)} من {gib(data.total)}",
                )
            )
        minutes = max(0, int(time.time() - psutil.boot_time()) // 60)
        up.set_text(t("Uptime  ", "وقت التشغيل  ") + f"{minutes//60}h {minutes%60}m")
        battery = s.fact.get("power")
        power.set_text(
            (t("Battery  ", "البطارية  ") + str(battery) + "%")
            if battery is not None
            else f"{psutil.cpu_count() or 1} " + t("logical CPUs", "معالجات منطقية")
        )
        return True

    refresh()
    s.sheet("about", body, 586, "center", persistent=True)
    timer = GLib.timeout_add_seconds(3, refresh)
    s.popup.connect("destroy", lambda *_: GLib.source_remove(timer))
