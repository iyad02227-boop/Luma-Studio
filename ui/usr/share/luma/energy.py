"""Read the first laptop battery via sysfs. Do not change power policy."""

from gi.repository import Gio, GLib, Gtk
from visuals import label, row, glyph


def reading(path):
    def number(name):
        try:
            n = int((path / name).read_text().strip())
            if n >= 0:
                return n
        except (ValueError, OSError):
            pass
        return None

    status = (path / "status").read_text().strip()
    result = {
        "charging": status == "Charging",
        "battery_state": status,
        "cycles": number("cycle_count"),
    }
    for family, rate_name in (("energy", "power_now"), ("charge", "current_now")):
        full = number(family + "_full")
        if not full:
            continue
        design = number(family + "_full_design")
        if design:
            result["health"] = min(100, round(100 * full / design))
        current = number(family + "_now")
        rate = number(rate_name)
        if current is not None and rate and status in ("Charging", "Discharging"):
            remaining = current if status == "Discharging" else full - current
            mins = round(60 * remaining / rate)
            if 0 < mins < 24 * 60:
                result["minutes"] = mins
        break
    return result


def low_battery(stats, level):
    power = stats.get("power")
    if power is None or stats.get("charging") or power > 20:
        return 0
    if stats.get("battery_state") != "Discharging":
        return level
    return max(level, 2 if power <= 5 else 1 if power <= 15 else 0)


def notify(s, stats):
    before = getattr(s, "low_level", 0)
    s.low_level = low_battery(stats, before)
    if not s.cfg["low_battery"] or s.low_level <= before:
        return
    title = (
        s.tr("Battery low", "بطارية منخفضة")
        if s.low_level == 1
        else s.tr("Battery critical", "البطارية على وشك النفاد")
    )
    body = (
        str(stats["power"])
        + "%  ·  "
        + s.tr("Plug in your charger and save your work.", "صِل الشاحن واحفظ عملك.")
    )
    s.notices.bus.call(
        "org.freedesktop.Notifications",
        "/org/freedesktop/Notifications",
        "org.freedesktop.Notifications",
        "Notify",
        GLib.Variant(
            "(susssasa{sv}i)", ("Luma", 0, "battery-low", title, body, [], {}, 8500)
        ),
        None,
        Gio.DBusCallFlags.NONE,
        2000,
        None,
        None,
    )


def battery(s):
    t = s.tr
    top = s.top(t("Battery", "البطارية"))
    bar = Gtk.ProgressBar()
    number = label("", "hero")
    state = label("", "strong")
    info = label("", "sub")
    health = label("", "sub")
    summary = s.card(
        row(glyph("battery", 36, s.accent), number, state), bar, info, health
    )
    body = row(
        top,
        summary,
        s.toggle("low_battery", t("Alerts at 15% and 5%", "تنبيه عند 15٪ و5٪")),
        s.choice(
            "lock-keyhole",
            t("Lock and display settings", "إعدادات القفل والشاشة"),
            lambda: s.settings("security"),
        ),
        s.choice(
            "activity",
            t("Activity Monitor", "مراجعة استهلاك التطبيقات"),
            lambda: s.launch(11),
        ),
        vertical=True,
        gap=14,
    )

    def update():
        d = s.fact
        p = d.get("power")
        number.set_text(f"{p}%" if p is not None else "—")
        bar.set_fraction(max(0, min(1, (p or 0) / 100)))
        state.set_text(
            {
                "Charging": t("Charging", "قيد الشحن"),
                "Not charging": t("Not charging", "متوقفة عن الشحن"),
                "Full": t("Full", "ممتلئة"),
                "Discharging": t("On battery", "على البطارية"),
            }.get(d.get("battery_state"), t("Unknown", "غير معروف"))
        )
        minutes = d.get("minutes")
        estimate = (
            t("Until full", "حتى اكتمال الشحن")
            if d.get("charging")
            else t("Estimated time left", "الوقت المتبقي تقديريًا")
        )
        info.set_text(
            estimate + f"  ·  {minutes//60}h {minutes%60:02d}m"
            if minutes
            else t("Time estimate unavailable", "لا يتوفر تقدير للوقت")
        )
        parts = []
        if d.get("health") is not None:
            parts.append(t("Health", "الصحة") + f"  {d['health']}%")
        if d.get("cycles") is not None:
            parts.append(t("Cycles", "الدورات") + f"  {d['cycles']}")
        health.set_text("     ·     ".join(parts))
        health.set_visible(bool(parts))
        return True

    update()
    s.sheet("battery", body, 365)
    if s.kind == "battery":
        update()
        timer = GLib.timeout_add_seconds(4, update)
        s.popup.connect("destroy", lambda *_: GLib.source_remove(timer))
