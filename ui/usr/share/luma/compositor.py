"""Select only presets supported by the installed Picom. Never execute settings."""

import os, re, subprocess
from pathlib import Path
from system import load

os.chdir(Path(__file__).resolve().parent)


def choose(version, motion):
    match = re.search(r"v?(\d+)\.", version)
    if motion and match and int(match[1]) >= 12:
        return Path("motion.conf").read_text()
    cfg = Path("picom.conf").read_text()
    if not motion:
        cfg = cfg.replace("fading = true;", "fading = false;")
    return cfg


if __name__ == "__main__":
    version = subprocess.run(
        ["picom", "--version"], stdout=subprocess.PIPE, text=True
    ).stdout
    print(choose(version, load()["motion"]))
