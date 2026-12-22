"""Run the panel:   python3 -m panel [--sim FOLDER] [--bench]"""

import argparse
import json
import os
import signal
import sys
import time

from . import FRAME_BYTES

DEFAULTS = {
    "server_url": "",
    "key": "",
    "hardware_mapping": "adafruit-hat-pwm",   # "adafruit-hat" without the GPIO4-18 solder mod
    "gpio_slowdown": 2,                        # what a Zero 2 W needs
    "pwm_bits": 11,
    "limit_refresh_hz": 120,
    "rotation": 90,          # used until the server says otherwise
}

CONFIG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.json")


def load_config(path):
    config = dict(DEFAULTS)
    if os.path.exists(path):
        with open(path) as f:
            config.update(json.load(f))
    return config


def current_state(state, setup, rotation):
    """What to draw: Wi-Fi setup if it's running, else the server's last word."""
    if setup is not None:
        return {"screen": "setup", "data": setup, "brightness": 50,
                "rotation": (state or {}).get("rotation", rotation)}
    if state is None:
        return {"screen": "connecting", "brightness": 40, "rotation": rotation}
    return state


def read_setup(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def bench(panel):
    """Time the work behind one animation frame, on the real hardware."""
    from PIL import Image

    from .engine import Engine, transition

    images = {"a": os.urandom(FRAME_BYTES)}
    music = {"linked": True, "playing": True, "asset": "a", "now_progress_ms": 1, "duration_ms": 9}
    weather = {"temp": 72, "high": 80, "low": 60, "code": 2, "city": "TEST", "updated": 1}
    saver = {"animations": ["plasma"], "cycle": 99, "fade": 0}
    for name, data in (("spotify", music), ("weather", weather), ("screensaver", saver),
                       ("clock", {"face": "analog"})):
        state = {"screen": name, "data": data, "rotation": 90}
        engine, spent = Engine(), []
        for i in range(30):
            engine.shown = engine.key = None          # force a full redraw
            start = time.perf_counter()
            frame, brightness, _ = engine.step(state, images, i, 0)
            panel.show(frame, brightness)
            spent.append((time.perf_counter() - start) * 1000)
        print("%-8s full redraw: %.1f ms average" % (name, sum(spent) / len(spent)))
    a, b = Image.new("RGB", (64, 64)), Image.frombytes("RGB", (64, 64), images["a"])
    for style in ("fade", "slide"):
        start = time.perf_counter()
        for i in range(30):
            panel.show(transition(a, b, style, i / 30), 60)
        print("%-5s transition frame: %.1f ms average" % (style, (time.perf_counter() - start) * 1000 / 30))
    print("Transitions run at 50 fps, which is 20 ms a frame.")


def main():
    parser = argparse.ArgumentParser(prog="panel")
    parser.add_argument("--config", default=CONFIG)
    parser.add_argument("--sim", metavar="FOLDER", help="write PNGs instead of driving a panel")
    parser.add_argument("--bench", action="store_true", help="time frame drawing and exit")
    args = parser.parse_args()
    config = load_config(args.config)

    from .display import LedPanel, SimPanel
    panel = SimPanel(args.sim) if args.sim else LedPanel(config)
    if args.bench:
        return bench(panel)
    if not config["server_url"] or not config["key"]:
        sys.exit("Set server_url and key in %s" % args.config)

    from .engine import Engine
    from .link import Link
    from .wifi import STATUS_FILE

    setup, checked = None, -1.0
    link = Link(config["server_url"], config["key"])
    engine = Engine()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    link.start()
    print("[panel] running", flush=True)

    while True:
        link.changed.clear()
        started = time.monotonic()
        if started - checked >= 1:
            setup, checked = read_setup(STATUS_FILE), started
        try:
            frame, brightness, delay = engine.step(
                current_state(link.state, setup, config["rotation"]), link.images,
                time.monotonic(), link.received_at)
            if frame is not None:
                panel.show(frame, brightness)
                link.report(engine.upright.tobytes())
        except Exception as error:
            # One bad frame or screen must not take the display down.
            print("[panel] draw error: %r" % error, flush=True)
            delay = 1.0
        if delay < 0.1:
            # Count the time spent drawing, so animations keep their pace.
            time.sleep(max(0.005, delay - (time.monotonic() - started)))
        else:
            link.changed.wait(delay)


if __name__ == "__main__":
    main()
