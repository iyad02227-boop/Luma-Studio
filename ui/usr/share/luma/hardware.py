"""X11 input and hardware controls. No system configuration files are modified."""

import os, re, subprocess, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from gi.repository import Gdk, GLib, Gtk, Gio
from visuals import row, glyph, label


def command(*args):
    try:
        p = subprocess.run(
            args,
            text=True,
            errors="replace",
            capture_output=True,
            timeout=2,
            env=dict(os.environ, LC_ALL="C"),
        )
        if p.returncode == 0:
            return p.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def lights(kind, root=Path("/sys/class")):
    options = []
    base = root / ("leds" if kind == "keyboard" else "backlight")
    for p in sorted(base.glob("*")):
        if kind == "keyboard" and not p.name.endswith("kbd_backlight"):
            continue
        try:
            capacity = int((p / "max_brightness").read_text())
            value = int((p / "brightness").read_text())
            if capacity <= 0:
                continue
            ty = (p / "type").read_text().strip() if (p / "type").exists() else ""
            priority = {"raw": 3, "platform": 2, "firmware": 1}.get(ty, 0)
            options.append((priority, capacity, p, value))
        except (OSError, ValueError):
            continue
    return sorted(options, reverse=True)


def light_level(kind):
    for _, maximum, path, current in lights(kind):
        return round(100 * current / maximum)
    return None


def set_light(kind, op):
    devices = lights(kind)
    if not devices:
        return None
    for _, maximum, path, current in devices:
        minimum = 0 if kind == "keyboard" else max(1, round(0.05 * maximum))
        step = 1 if maximum <= 10 else max(1, round(maximum * 0.05))
        if op == "toggle":
            new = 0 if current >= maximum else current + max(1, round(maximum / 3))
        elif op in ("up", "down"):
            new = current + (step if op == "up" else -step)
        else:
            new = round(maximum * int(op) / 100)
        new = max(minimum, min(maximum, new))
        subsystem = path.parent.name
        # logind authorizes the active local session; no chmod, groups or sudo.
        methods = [
            (
                "busctl",
                "--system",
                "--timeout=1s",
                "call",
                "org.freedesktop.login1",
                "/org/freedesktop/login1/session/self",
                "org.freedesktop.login1.Session",
                "SetBrightness",
                "ssu",
                subsystem,
                path.name,
                str(new),
            ),
            ("brightnessctl", "-q", "-c", subsystem, "-d", path.name, "set", str(new)),
        ]
        for method in methods:
            if command(*method) is None:
                continue
            for _ in range(4):
                try:
                    read = int((path / "brightness").read_text())
                    if read == new:
                        return round(read * 100 / maximum)
                except (OSError, ValueError):
                    break
                time.sleep(0.035)
    return None


def preferred_scroll(kind, choice):
    if choice:
        return choice == 2
    schema = Gio.SettingsSchemaSource.get_default()
    key = "org.gnome.desktop.peripherals." + kind
    if (
        schema
        and schema.lookup(key, True)
        and schema.lookup(key, True).has_key("natural-scroll")
    ):
        return Gio.Settings.new(key).get_boolean("natural-scroll")
    return kind == "touchpad"


def input_type(props):
    if "libinput Natural Scrolling Enabled (" not in props:
        return None
    return (
        "touchpad"
        if "libinput Tapping Enabled (" in props
        or "libinput Disable While Typing Enabled (" in props
        else "mouse"
    )


def apply_scroll(mouse, touchpad):
    result = {}
    for line in (command("xinput", "list", "--short") or "").splitlines():
        match = re.search(r"id=(\d+)\s+\[slave\s+pointer", line)
        if not match:
            continue
        device = match[1]
        props = command("xinput", "list-props", device) or ""
        kind = input_type(props)
        if not kind:
            continue
        flag = str(
            int(preferred_scroll(kind, touchpad if kind == "touchpad" else mouse))
        )
        ok = (
            command(
                "xinput", "set-prop", device, "libinput Natural Scrolling Enabled", flag
            )
            is not None
        )
        result[kind] = ok and result.get(kind, True)
    return result


def control(name, op):
    if name in ("screen", "keyboard"):
        return set_light(name, op)
    if name == "media":
        return command("playerctl", op)
    source = name == "mic"
    target = "@DEFAULT_SOURCE@" if source else "@DEFAULT_SINK@"
    kind = "source" if source else "sink"
    if op == "toggle":
        if command("pactl", "set-" + kind + "-mute", target, "toggle") is None:
            return None
        state = command("pactl", "get-" + kind + "-mute", target)
        if state:
            return state.endswith("yes")
        return None
    if op in ("up", "down"):
        m = re.search(r"(\d+)%", command("pactl", "get-sink-volume", target) or "")
        if not m:
            return None
        op = int(m[1]) + (5 if op == "up" else -5)
    value = max(0, min(100, int(op)))
    if command("pactl", "set-sink-volume", target, f"{value}%") is not None:
        if value:
            command("pactl", "set-sink-mute", target, "0")
        return value


class Controls:
    def __init__(self, s):
        self.s = s
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.timer = {}
        self.toast = None
        self.scroll()
        Gdk.Display.get_default().get_device_manager().connect(
            "device-added", lambda *_: self.scroll()
        )

    def scroll(self, feedback=False):
        cfg = self.s.cfg

        def worker():
            result = apply_scroll(cfg["mouse_scroll"], cfg["touchpad_scroll"])
            if feedback:
                t = self.s.tr
                message = (
                    t("Scroll direction updated", "تغيّر اتجاه التمرير")
                    if result.get(feedback)
                    else t(
                        "No matching libinput device",
                        "لم يُعثر على جهاز libinput مناسب",
                    )
                )
                GLib.idle_add(self.osd, "settings", message, None)

        self.pool.submit(worker)

    def schedule(self, name, op):
        if self.timer.get(name):
            GLib.source_remove(self.timer[name])

        def send():
            self.timer.pop(name, None)
            self.request(name, op)
            return False

        self.timer[name] = GLib.timeout_add(90, send)

    def request(self, name, op):
        def worker():
            value = control(name, op)
            GLib.idle_add(self.report, name, op, value)

        self.pool.submit(worker)

    def report(self, name, op, value):
        t = self.s.tr
        icon, en, ar = {
            "screen": ("sun", "Brightness", "السطوع"),
            "keyboard": ("keyboard", "Keyboard light", "إضاءة المفاتيح"),
            "volume": ("volume-2", "Volume", "الصوت"),
            "mic": ("mic", "Microphone", "الميكروفون"),
            "media": ("audio-lines", "Playback", "التشغيل"),
        }[name]
        text = t(en, ar)
        if value is None:
            icon = "triangle-alert"
            text += t(" unavailable", " غير متاح")
        elif type(value) == bool:
            text += t(" muted", " مكتوم") if value else t(" on", " مفعّل")
            if value:
                icon = "mic-off" if name == "mic" else "volume-x"
        elif type(value) == int:
            text += f"   {value}%"
            self.s.fact[
                {"screen": "brightness", "keyboard": "keylight", "volume": "level"}[
                    name
                ]
            ] = value
        elif name == "media":
            return False
        self.osd(icon, text, value if type(value) == int else None)
        self.s.poll()
        return False

    def osd(self, icon, text, value):
        from integration import locked

        if locked():
            return False
        if self.toast:
            self.toast.destroy()
        s = self.s
        window = self.toast = Gtk.Window(type=Gtk.WindowType.POPUP)
        window.set_visual(s.screen.get_rgba_visual() or s.screen.get_system_visual())
        window.set_accept_focus(False)
        window.set_type_hint(Gdk.WindowTypeHint.NOTIFICATION)
        window.set_name("sheet")
        body = row(
            row(glyph(icon, 21, s.accent), label(text, "strong")), vertical=True, gap=10
        )
        body.set_name("surface")
        if value is not None:
            bar = Gtk.ProgressBar()
            bar.set_fraction(max(0, min(1, value / 100)))
            body.add(bar)
        window.add(body)
        window.set_size_request(255, -1)
        window.move((s.W - 255) // 2, s.H - 205)
        window.show_all()

        def hide():
            if self.toast == window:
                window.destroy()
                self.toast = None
            return False

        GLib.timeout_add(1350, hide)
        return False
