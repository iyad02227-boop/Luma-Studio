"""Read-only status probes. No shell expansion, elevated commands or polling on the UI thread."""

import os, subprocess, re, ctypes as C, json, tempfile
from pathlib import Path
import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GLib, GdkPixbuf
from PIL import Image, ImageOps
from functools import lru_cache

PAPERS = ["coast.png", "aurora.png", "dawn.jpg", "night.jpg"] + [
    f"{n}-{m}.{ext}"
    for n, ext in [
        ("field", "svg"),
        ("drool", "svg"),
        ("blobs", "svg"),
        ("wood", "webp"),
        ("adwaita", "webp"),
        ("grid", "webp"),
        ("pixels", "webp"),
        ("symbolic", "webp"),
    ]
    for m in ["l", "d"]
]
NAMES = [
    "Solstice",
    "Borealis",
    "Dawn",
    "Midnight",
    "Fields",
    "Iris",
    "Drift",
    "Bloom",
    "Opal",
    "Cosmos",
    "Birch",
    "Walnut",
    "Prism",
    "Indigo",
    "Studio",
    "Graphite",
    "Tiles",
    "Arcade",
    "Blueprint",
    "Ink",
]
COLORS = ["#1676ee", "#7651db", "#cb376f", "#008371", "#bb540f"]
LAYOUTS = {
    "us": "English (US)",
    "ara": "العربية",
    "fr": "Français",
    "gb": "English (UK)",
    "de": "Deutsch",
    "es": "Español",
    "it": "Italiano",
    "tr": "Türkçe",
    "ru": "Русский",
    "pt": "Português",
    "ma": "المغرب",
    "dz": "الجزائر",
}
DEFAULTS = dict(
    positions={},
    show_items=True,
    widget=True,
    icon_size=1,
    mode=2,
    wall=0,
    pair=True,
    size=55,
    motion=False,
    magnify=False,
    accent=0,
    arabic=False,
    audio=True,
    net=False,
    battery=False,
    keyboard=True,
    tray=True,
    seconds=False,
    percent=True,
    clock24=True,
    favorites=[],
    idle=10,
    custom="",
    layout="",
    welcomed=True,
    dnd=False,
    low_battery=False,
    auto_copy=False,
    snap=True,
    mouse_scroll=0,
    touchpad_scroll=0,
    file_search=True,
    lid=True,
    startup=[],
    blank=0,
    pins=[0, 1, 2, 3, 4, 12, 8, 5, 6, 11, 7],
    dock_mode=1,
)
config = Path(GLib.get_user_config_dir()) / "luma" / "settings.json"


def load():
    data = DEFAULTS.copy()
    try:
        src = json.loads(config.read_text())
        if src.get("auto_hide") is True:
            data["dock_mode"] = 2
        for k, v in src.items():
            if k in data and type(v) is type(data[k]):
                data[k] = v
    except (OSError, ValueError, AttributeError):
        pass
    for k, top in [
        ("mode", 3),
        ("dock_mode", 3),
        ("mouse_scroll", 3),
        ("touchpad_scroll", 3),
        ("wall", len(PAPERS) + 1),
        ("accent", len(COLORS)),
    ]:
        if not 0 <= data[k] < top:
            data[k] = DEFAULTS[k]
    if data["icon_size"] not in (0, 1, 2):
        data["icon_size"] = 1
    data["size"] = max(38, min(64, data["size"]))
    if (
        not data["pins"]
        or any(type(i) != int or i not in (*range(9), 11, 12) for i in data["pins"])
        or len(data["pins"]) != len(set(data["pins"]))
    ):
        data["pins"] = DEFAULTS["pins"]
    data["favorites"] = list(
        dict.fromkeys(
            k
            for k in data["favorites"]
            if isinstance(k, str)
            and k.endswith(".desktop")
            and "/" not in k
            and len(k) < 250
        )
    )[:6]
    if data["blank"] not in (0, 1, 5, 10):
        data["blank"] = 0
    data["startup"] = list(
        dict.fromkeys(
            k
            for k in data["startup"]
            if isinstance(k, str)
            and k.endswith(".desktop")
            and "/" not in k
            and "\x00" not in k
            and len(k) < 250
        )
    )[:12]
    if data["idle"] not in (1, 5, 10, 15):
        data["idle"] = 10
    return data


def save(data):
    config.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(mode="w", dir=config.parent, delete=False) as f:
        json.dump(data, f)
    os.replace(f.name, config)


def cover(file, w, h):
    if file.suffix == ".svg":
        side = max(w, h)
        p = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(file), side, side, False)
        return p.new_subpixbuf((side - w) // 2, (side - h) // 2, w, h)
    with Image.open(file, formats=["JPEG", "PNG", "WEBP"]) as im:
        if im.width * im.height > 45000000:
            raise ValueError("Image too large")
        im.draft("RGB", (w, h))
        scaled = ImageOps.fit(
            ImageOps.exif_transpose(im),
            (w, h),
            method=(
                Image.Resampling.LANCZOS
                if hasattr(Image, "Resampling")
                else Image.LANCZOS
            ),
        ).convert("RGB")
        return GdkPixbuf.Pixbuf.new_from_bytes(
            GLib.Bytes.new(scaled.tobytes()),
            GdkPixbuf.Colorspace.RGB,
            False,
            8,
            w,
            h,
            3 * w,
        )


@lru_cache(maxsize=48)
def thumbnail(index, width):
    return cover(Path("wallpapers", PAPERS[index]), width, round(width * 0.55))


def query(*cmd):
    try:
        return subprocess.check_output(
            cmd,
            env=dict(os.environ, LC_ALL="C"),
            text=True,
            errors="replace",
            timeout=1.3,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def read_stats():
    result = dict(
        level=None,
        muted=False,
        net="wifi-off",
        ssid="",
        power=None,
        charging=False,
        layout="",
    )
    level = re.search(r"(\d+)%", query("pactl", "get-sink-volume", "@DEFAULT_SINK@"))
    if level:
        result["level"] = int(level[1])
        result["muted"] = query("pactl", "get-sink-mute", "@DEFAULT_SINK@").endswith(
            "yes"
        )
    for line in query(
        "nmcli", "-t", "-f", "TYPE,STATE,CONNECTION", "device", "status"
    ).splitlines():
        parts = line.split(":", 2)
        if (
            len(parts) == 3
            and parts[1] == "connected"
            and parts[0] in ("wifi", "ethernet", "gsm")
        ):
            result["net"] = {
                "wifi": "wifi",
                "ethernet": "ethernet-port",
                "gsm": "network",
            }[parts[0]]
            result["ssid"] = parts[2].replace("\\:", ":")
            if parts[0] == "wifi":
                for line in query(
                    "nmcli",
                    "-t",
                    "-f",
                    "IN-USE,SIGNAL",
                    "dev",
                    "wifi",
                    "list",
                    "--rescan",
                    "no",
                ).splitlines():
                    if line.startswith("*:") and line[2:].isdigit():
                        result["net"] = (
                            "wifi"
                            if int(line[2:]) > 66
                            else ("wifi-high" if int(line[2:]) > 33 else "wifi-low")
                        )
            break
    for path in sorted(Path("/sys/class/power_supply").glob("*")):
        try:
            if (path / "type").read_text().strip() != "Battery":
                continue
            if (path / "scope").exists() and (
                path / "scope"
            ).read_text().strip() == "Device":
                continue
            result["power"] = int((path / "capacity").read_text().strip())
            from energy import reading

            result.update(reading(path))
            break
        except (OSError, ValueError):
            continue
    layout = query("setxkbmap", "-query")
    result["layout"] = next(
        (
            s.split(":", 1)[1].strip()
            for s in layout.splitlines()
            if s.startswith("layout:")
        ),
        "",
    )
    from hardware import light_level

    result["brightness"] = light_level("screen")
    result["keylight"] = light_level("keyboard")
    result["mic_muted"] = query(
        "pactl", "get-source-mute", "@DEFAULT_SOURCE@"
    ).endswith("yes")
    return result


def layout_pair(layout):
    codes = list(dict.fromkeys(x for x in layout.split(",") if x))
    if not codes:
        codes = ["us"]
    if len(codes) == 1:
        codes.append("us" if codes[0] in ("ara", "ma", "dz") else "ara")
    return ",".join(codes[:4])


def dock_margin(cfg):
    return 0 if cfg["dock_mode"] else cfg["size"] + 44


class Keyboard:
    # XkbStateRec begins with the active group number.
    def __init__(self):
        self.x = C.CDLL("libX11.so.6")
        self.x.XOpenDisplay.restype = C.c_void_p
        self.display = C.c_void_p(self.x.XOpenDisplay(None))
        self.state = C.create_string_buffer(128)

    def current(self):
        if self.display and self.x.XkbGetState(self.display, 256, self.state) == 0:
            return self.state.raw[0]
        return 0

    def switch(self, i):
        if self.display:
            self.x.XkbLockGroup(self.display, 256, i)
            self.x.XFlush(self.display)
