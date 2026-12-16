#!/usr/bin/env python3
"""
board9_bench_test.py  -  breadboard test of the main board 9 pin plan
=====================================================================

Runs on a Raspberry Pi 3 B (also a Zero 2 W) with Raspberry Pi OS Trixie.
It checks, one function at a time, the pin choices in
edocs/pcb_specs/main_board_9_guide_2_pin_list.md (KiCad v2, 2026-12-14)
before that board goes to the fab:

    1  Pin states after boot (read only; run this first after a fresh boot)
    2  Power button GPIO3 (Pi-Pin 5) and power LED GPIO5 (Pi-Pin 29)
    3  Panel buttons 1 and 2: GPIO27, GPIO22 (Pi-Pins 13, 15)
    4  Indicator LEDs 1 to 3: GPIO23, GPIO24, GPIO16 (Pi-Pins 16, 18, 36)
    5  1-Wire on GPIO17 (Pi-Pin 11)
    6  Audio: MAX98357A on I2S, mute (SD) on GPIO14 (Pi-Pin 8)
    7  Display: SPI0 CE0, DC GPIO6, reset GPIO12, backlight GPIO2
    8  Touch: software I2C bus 3 on GPIO13/26, TSIRQ on GPIO4
    9  74HC595 on SPI0 CE1 with /OE on GPIO25 (optional, needs the chip)
    w  Wake test: power off, then wake the Pi with the GPIO3 button

Wiring, setup (board9_setup.sh writes the config.txt block) and what each
answer means are in docs/commissioning/board9_bench_test.md.

Run it with sudo (the power LED and the power-off step need root):

    sudo python3 board9_bench_test.py            # menu
    sudo python3 board9_bench_test.py --run 1    # one test
    sudo python3 board9_bench_test.py --run all  # every test in order
    sudo python3 board9_bench_test.py --tft-hz 16000000   # display at the app's speed

Every test asks you what you saw or heard and records PASS, FAIL, CHECK
(something to look at, not clearly wrong) or SKIP. Results go to the screen
and to a log file next to this script (board9_bench_<date-time>.log).
Nothing runs forever: every watch loop ends on Enter or after a time limit.

Why lgpio and not gpiozero (the app's rule, CODING_GUIDELINES.md): this is a
bench tool, not app code. It must read a pin without changing its pull-up or
pull-down, so that it reports what config.txt set at boot, and it polls pins
at a fixed rate to time presses. lgpio does both directly.

Needs: python3-lgpio (installed on Raspberry Pi OS), python3-spidev,
python3-smbus2, alsa-utils (aplay) and pinctrl (both installed on the OS).
"""

import argparse
import datetime
import math
import os
import re
import select
import struct
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

try:
    import lgpio
except ImportError:
    lgpio = None
try:
    import spidev
except ImportError:
    spidev = None
try:
    import smbus2
except ImportError:
    smbus2 = None


# ── Pin plan (main_board_9_guide_2_pin_list.md, KiCad v2, 2026-12-14) ────────
# GPIO numbers are what software uses. Pi-Pin is the header position.

GPIO_BACKLIGHT  = 2    # Pi-Pin 3,  display backlight on/off to shield LITE (D3)
GPIO_POWER_BTN  = 3    # Pi-Pin 5,  power button; the only wake-from-halt pin
GPIO_TSIRQ      = 4    # Pi-Pin 7,  touch interrupt from the TSC2007, low = touched
GPIO_POWER_LED  = 5    # Pi-Pin 29, power LED, owned by the gpio-led overlay
GPIO_TFT_DC     = 6    # Pi-Pin 31, display data/command select
GPIO_CE1        = 7    # Pi-Pin 26, SPI0 CE1 = 595 latch (RCLK)
GPIO_CE0        = 8    # Pi-Pin 24, SPI0 CE0 = display chip select
GPIO_TFT_RESET  = 12   # Pi-Pin 32, display reset, low = reset
GPIO_TOUCH_SDA  = 13   # Pi-Pin 33, software I2C data (bus 3)
GPIO_AMP_SD     = 14   # Pi-Pin 8,  amp SD (mute), driven by the max98357a driver
GPIO_SPARE      = 15   # Pi-Pin 10, spare
GPIO_LED3       = 16   # Pi-Pin 36, indicator LED 3
GPIO_ONEWIRE    = 17   # Pi-Pin 11, 1-Wire data, owned by the w1-gpio overlay
GPIO_I2S_BCLK   = 18   # Pi-Pin 12
GPIO_I2S_LRCLK  = 19   # Pi-Pin 35
GPIO_SPARE20    = 20   # Pi-Pin 38, spare (the I2S data-in pin)
GPIO_I2S_DOUT   = 21   # Pi-Pin 40, I2S data to the amp
GPIO_BTN2       = 22   # Pi-Pin 15, panel button 2
GPIO_LED1       = 23   # Pi-Pin 16, indicator LED 1
GPIO_LED2       = 24   # Pi-Pin 18, indicator LED 2
GPIO_595_OE     = 25   # Pi-Pin 22, 595 /OE, low = outputs on
GPIO_TOUCH_SCL  = 26   # Pi-Pin 37, software I2C clock (bus 3)
GPIO_BTN1       = 27   # Pi-Pin 13, panel button 1

# Header position of each GPIO, for messages that tell you where to look.
PI_PIN = {2: 3, 3: 5, 4: 7, 5: 29, 6: 31, 7: 26, 8: 24, 9: 21, 10: 19,
          11: 23, 12: 32, 13: 33, 14: 8, 15: 10, 16: 36, 17: 11, 18: 12,
          19: 35, 20: 38, 21: 40, 22: 15, 23: 16, 24: 18, 25: 22, 26: 37,
          27: 13}

PANEL_BUTTONS = [("Button 1", GPIO_BTN1), ("Button 2", GPIO_BTN2)]
INDICATOR_LEDS = [("Indicator LED 1", GPIO_LED1), ("Indicator LED 2", GPIO_LED2),
                  ("Indicator LED 3", GPIO_LED3)]

# ── Devices and files ─────────────────────────────────────────────────────────
GPIO_CHIP       = 0                       # /dev/gpiochip0 on a Pi 3 / Zero 2 W
CONFIG_TXT      = Path("/boot/firmware/config.txt")
CMDLINE_TXT     = Path("/boot/firmware/cmdline.txt")
POWER_LED_DIR   = Path("/sys/class/leds/panel_led")   # label= in gpio-led line
W1_DEVICES      = Path("/sys/bus/w1/devices")
TOUCH_I2C_BUS   = 3                        # i2c-gpio bus=3 -> /dev/i2c-3
TOUCH_I2C_ADDR  = 0x48                     # TSC2007, from src/tsc2007.py
SPI_BUS         = 0
SPI_DEV_TFT     = 0                        # CE0 -> /dev/spidev0.0
SPI_DEV_595     = 1                        # CE1 -> /dev/spidev0.1
WAKE_MARKER     = Path(__file__).resolve().with_name(".board9_wake_pending")

# ── Timing ────────────────────────────────────────────────────────────────────
POLL_S          = 0.002   # pin poll period while timing presses (s)
DEBOUNCE_S      = 0.050   # a level must hold this long to count (s); spec 3.4
SHORT_MAX_S     = 1.0     # power button: shorter than this = short press (s)
LONG_MIN_S      = 3.0     # power button: this long or more = long press (s)
HOLD_MIN_S      = 8.0     # power button: forced power-off hold (s); spec 3.4
WATCH_LIMIT_S   = 120.0   # every watch loop ends after this, even with no Enter
LED_SHOW_S      = 2.0     # how long each LED or backlight state is shown (s)

# ── Display (ILI9341, same sequence as src/ili9341.py) ───────────────────────
TFT_SPI_HZ      = 8_000_000    # bench default for jumper wires; --tft-hz 16000000 = the app's speed on a Pi 3
TFT_W, TFT_H    = 320, 240     # landscape pixels
TFT_RST_LOW_S   = 0.010        # reset hold low; datasheet minimum is 10 µs
TFT_RST_RECOV_S = 0.120        # after reset; datasheet minimum 120 ms
TFT_SLPOUT_S    = 0.060        # after sleep-out; datasheet minimum 60 ms
RGB565 = {"red": 0xF800, "green": 0x07E0, "blue": 0x001F,
          "white": 0xFFFF, "black": 0x0000}

# ── Touch (TSC2007 commands, from src/tsc2007.py) ────────────────────────────
TSC_CMD_X, TSC_CMD_Y, TSC_CMD_Z1 = 0xC4, 0xD4, 0xE4  # ADC on, PENIRQ off
TSC_CMD_END     = 0x00     # power down and re-enable PENIRQ
TSC_CONV_S      = 0.001    # wait between command and read (s)

# ── 74HC595 ───────────────────────────────────────────────────────────────────
SR_SPI_HZ       = 1_000_000    # well under the 4 MHz limit in design section 4

# ── Audio ─────────────────────────────────────────────────────────────────────
AUDIO_RATE_HZ   = 48_000
TONE_HZ         = 660          # test tone pitch
TONE_S          = 2.0          # test tone length (s)
RAMP_S          = 0.020        # fade in and out, prevents clicks (s)


# ══════════════════════════════════════════════════════════════════════════════
# Results and prompts
# ══════════════════════════════════════════════════════════════════════════════

class Results:
    """Collects PASS/FAIL/CHECK/SKIP lines, prints them and writes the log."""

    def __init__(self, log_path: Path):
        self.rows = []
        self.log_path = log_path
        self._log = open(log_path, "a", encoding="utf-8")
        self.note(f"board9_bench_test started {datetime.datetime.now():%Y-%m-%d %H:%M:%S}")

    def note(self, text: str):
        """Print a line and copy it to the log."""
        print(text)
        self._log.write(text + "\n")
        self._log.flush()

    def record(self, test: str, status: str, detail: str = ""):
        """Record one result. status is PASS, FAIL, CHECK or SKIP."""
        self.rows.append((test, status, detail))
        self.note(f"  [{status:5}] {test}" + (f": {detail}" if detail else ""))

    def summary(self):
        if self._log.closed:        # already printed (the power-off path)
            return
        self.note("\n" + "=" * 70 + "\nSummary\n" + "=" * 70)
        for test, status, detail in self.rows:
            self.note(f"  [{status:5}] {test}" + (f": {detail}" if detail else ""))
        self.note(f"\nLog file: {self.log_path}")
        self._log.close()


def ask(prompt: str) -> str:
    """Ask a question; returns 'y', 'n' or 's' (skip)."""
    while True:
        a = input(f"  {prompt} [y/n/s=skip] ").strip().lower()
        if a in ("y", "n", "s"):
            return a


def ask_record(res: Results, test: str, prompt: str, fail_detail: str = ""):
    """Ask a yes/no question and record PASS (y), FAIL (n) or SKIP (s)."""
    a = ask(prompt)
    if a == "y":
        res.record(test, "PASS")
    elif a == "n":
        res.record(test, "FAIL", fail_detail)
    else:
        res.record(test, "SKIP")
    return a


def pause(prompt: str = "Press Enter when ready (s + Enter to skip this test)") -> bool:
    """Wait for Enter. Returns False if the user typed s to skip."""
    return input(f"  {prompt} ").strip().lower() != "s"


def enter_pressed() -> bool:
    """True if a line is waiting on stdin (does not block)."""
    ready, _, _ = select.select([sys.stdin], [], [], 0)
    if ready:
        sys.stdin.readline()
        return True
    return False


def heading(res: Results, title: str):
    res.note("\n" + "-" * 70 + f"\n{title}\n" + "-" * 70)


# ══════════════════════════════════════════════════════════════════════════════
# Pin helpers
# ══════════════════════════════════════════════════════════════════════════════



def pinctrl_get(gpio: int) -> dict:
    """
    Read one pin with `pinctrl get`, which changes nothing.

    Returns a dict with func ('ip', 'op', 'a0' ...), pull ('pu', 'pd', 'pn'
    or '--'; '--' means unknown: a Pi 3 cannot report pulls), level ('hi' or 'lo') and the raw line. Example raw line:
        3: ip    pu | hi // GPIO3 = input
    """
    try:
        out = subprocess.run(["pinctrl", "get", str(gpio)], capture_output=True,
                             text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"func": "?", "pull": "?", "level": "?", "raw": f"pinctrl failed: {exc}"}
    # Outputs carry an extra drive token: "16: op dh pd | hi // GPIO16 = output".
    m = re.match(r"^\s*\d+:\s+(.*?)\s*\|\s*(\S+)", out)
    if not m:
        return {"func": "?", "pull": "?", "level": "?", "raw": out}
    tokens = m.group(1).split()
    pull = next((t for t in tokens[1:] if t in ("pu", "pd", "pn", "--")), "?")
    return {"func": tokens[0] if tokens else "?", "pull": pull,
            "level": m.group(2), "raw": out}


class Gpio:
    """Small wrapper around one lgpio chip handle; frees every pin it claimed."""

    def __init__(self):
        if lgpio is None:
            raise RuntimeError("lgpio missing: sudo apt install python3-lgpio")
        self.h = lgpio.gpiochip_open(GPIO_CHIP)
        self.claimed = set()

    def input(self, gpio: int, pull: str = "as-is"):
        """Claim an input. pull = 'as-is' (leave config.txt's setting), 'up' or 'down'."""
        flags = {"as-is": 0, "up": lgpio.SET_PULL_UP, "down": lgpio.SET_PULL_DOWN}[pull]
        lgpio.gpio_claim_input(self.h, gpio, flags)
        self.claimed.add(gpio)

    def output(self, gpio: int, level: int):
        lgpio.gpio_claim_output(self.h, gpio, level)
        self.claimed.add(gpio)

    def read(self, gpio: int) -> int:
        return lgpio.gpio_read(self.h, gpio)

    def write(self, gpio: int, level: int):
        lgpio.gpio_write(self.h, gpio, level)

    def free(self, gpio: int):
        if gpio in self.claimed:
            lgpio.gpio_free(self.h, gpio)
            self.claimed.discard(gpio)

    def close(self):
        for g in list(self.claimed):
            try:
                lgpio.gpio_free(self.h, g)
            except Exception:
                pass
        lgpio.gpiochip_close(self.h)


def claim_or_record(res: Results, test: str, fn, *args) -> bool:
    """Run a claim; on failure record FAIL (usually: a kernel driver owns the pin)."""
    try:
        fn(*args)
        return True
    except Exception as exc:
        res.record(test, "FAIL", f"could not claim pin ({exc}). A driver in "
                   "config.txt may own it; see test 1.")
        return False


# ══════════════════════════════════════════════════════════════════════════════
# Power LED through the gpio-led overlay (sysfs)
# ══════════════════════════════════════════════════════════════════════════════

def power_led(mode: str, on_ms: int = 500, off_ms: int = 500):
    """
    Set the power LED: 'on', 'off', 'blink' (with on_ms/off_ms) or 'default'
    (back to the overlay's default-on trigger).
    """
    trig = POWER_LED_DIR / "trigger"
    if mode == "default":
        trig.write_text("default-on")
    elif mode in ("on", "off"):
        trig.write_text("none")
        (POWER_LED_DIR / "brightness").write_text("1" if mode == "on" else "0")
    elif mode == "blink":
        trig.write_text("timer")
        (POWER_LED_DIR / "delay_on").write_text(str(on_ms))
        (POWER_LED_DIR / "delay_off").write_text(str(off_ms))


# ══════════════════════════════════════════════════════════════════════════════
# Test 1: pin states after boot, config.txt, serial console
# ══════════════════════════════════════════════════════════════════════════════

# (gpio, allowed functions, wanted pull or None, wanted level or None, meaning)
# 'op' on 7/8: the SPI driver runs chip selects as plain outputs.
# 13/26: i2c-gpio switches between input and output as it talks.
EXPECTED = [
    (2,  {"ip"},       None, "hi", "backlight: free of I2C, high from the 1.8k pull-up"),
    (3,  {"ip"},       None, "hi", "power button: free of I2C, high from the 1.8k pull-up"),
    (4,  {"ip"},       None, None, "TSIRQ: plain input (not the amp's SD pin)"),
    (5,  {"op"},       None, "hi", "power LED: output, on (gpio-led default-on)"),
    (27, {"ip"},       "pu", "hi", "button 1: pull-up at boot (reset default is pull-down)"),
    (22, {"ip"},       "pu", "hi", "button 2: pull-up at boot (reset default is pull-down)"),
    (7,  {"op", "a0"}, None, None, "SPI0 CE1 (595 latch)"),
    (8,  {"op", "a0"}, None, None, "SPI0 CE0 (display)"),
    (9,  {"a0"},       None, None, "SPI0 MISO"),
    (10, {"a0"},       None, None, "SPI0 MOSI"),
    (11, {"a0"},       None, None, "SPI0 SCLK"),
    (13, {"ip", "op"}, None, None, "touch SDA (i2c-gpio)"),
    (26, {"ip", "op"}, None, None, "touch SCL (i2c-gpio)"),
    (14, {"op"},       None, "lo", "amp SD: output, low (amp off) while idle"),
    (15, {"ip", "op"}, None, None, "spare: not taken by the UART"),
    (16, {"ip"},       "pd", "lo", "indicator LED 3: off at boot"),
    (17, {"ip", "op"}, None, None, "1-Wire (w1-gpio)"),
    (18, {"a0"},       None, None, "I2S BCLK"),
    (19, {"a0"},       None, None, "I2S LRCLK"),
    (21, {"a0"},       None, None, "I2S DOUT to the amp"),
    (20, {"ip", "a0"}, None, None, "spare (I2S data-in). Record only: 'a0' means the audio driver took it"),
    (23, {"ip"},       "pd", "lo", "indicator LED 1: off at boot"),
    (24, {"ip"},       "pd", "lo", "indicator LED 2: off at boot"),
    (25, {"ip"},       None, None, "595 /OE: level depends on the 4.7k pull-up (if fitted)"),
    (6,  {"ip"},       None, None, "display DC: unclaimed until the program runs"),
    (12, {"ip"},       None, None, "display reset: unclaimed until the program runs"),
]


def config_lines() -> list:
    """Active (not commented) lines of config.txt, stripped."""
    try:
        text = CONFIG_TXT.read_text()
    except OSError:
        return []
    return [ln.split("#", 1)[0].strip() for ln in text.splitlines()
            if ln.split("#", 1)[0].strip()]


def gpio_set_from_config(lines: list, attr: str) -> set:
    """GPIOs that a `gpio=<list>=...,<attr>,...` line in config.txt sets."""
    found = set()
    for ln in lines:
        m = re.match(r"^gpio=([\d,\-]+)=(.*)$", ln)
        if not m or attr not in m.group(2).split(","):
            continue
        for part in m.group(1).split(","):
            if "-" in part:
                a, b = part.split("-")
                found.update(range(int(a), int(b) + 1))
            elif part:
                found.add(int(part))
    return found


def test_pins_after_boot(res: Results, g):
    heading(res, "Test 1: config.txt, serial console, and pin states after boot")
    res.note("  Run this right after a fresh boot, before other tests touch the pins.")

    model = Path("/proc/device-tree/model").read_text().strip("\x00\n") \
        if Path("/proc/device-tree/model").exists() else "unknown"
    res.note(f"  Board: {model}")
    if "Pi 3" not in model and "Zero 2" not in model:
        res.record("1 board model", "CHECK", "this program expects a Pi 3 or Zero 2 W")

    # ── config.txt ────────────────────────────────────────────────────────
    lines = config_lines()
    if not lines:
        res.record("1 config.txt", "FAIL", f"cannot read {CONFIG_TXT}")
    joined = "\n".join(lines)

    def has(pattern):
        return re.search(pattern, joined, re.MULTILINE) is not None

    checks = [
        ("SPI0 on", has(r"^dtparam=spi=on$")),
        ("no spi0-1cs (board 9 needs CE1 for the 595)", not has(r"^dtoverlay=spi0-1cs")),
        ("hardware I2C off (frees GPIO2/3)", not has(r"^dtparam=i2c_arm=on")),
        ("touch bus: i2c-gpio bus=3 sda=13 scl=26",
         has(r"^dtoverlay=i2c-gpio(?=.*bus=3)(?=.*i2c_gpio_sda=13)(?=.*i2c_gpio_scl=26)")),
        ("1-Wire: w1-gpio,gpiopin=17", has(r"^dtoverlay=w1-gpio,.*gpiopin=17\b")),
        ("power LED: gpio-led gpio=5 label=panel_led",
         has(r"^dtoverlay=gpio-led(?=.*gpio=5\b)(?=.*label=panel_led)")),
        ("amp: max98357a with sdmode-pin=14 (the default is GPIO4 = TSIRQ)",
         has(r"^dtoverlay=max98357a,.*sdmode-pin=14\b")),
        ("buttons pulled up: gpio=...=ip,pu covers 22, 27",
         {22, 27} <= gpio_set_from_config(lines, "pu")),
        ("no gpio-shutdown / gpio-poweroff / gpio-key overlay",
         not has(r"^dtoverlay=gpio-(shutdown|poweroff|key)")),
        ("UART off (enable_uart not 1)", not has(r"^enable_uart=1")),
    ]
    for name, ok in checks:
        res.record(f"1 config: {name}", "PASS" if ok else "FAIL")

    try:
        cmdline = CMDLINE_TXT.read_text()
    except OSError:
        cmdline = ""
    serial = re.search(r"console=(serial0|ttyAMA0|ttyS0)", cmdline)
    res.record("1 serial console off in cmdline.txt", "PASS" if not serial else "CHECK",
               "" if not serial else f"'{serial.group(0)}' present; harmless with the "
               "UART off, but remove it (raspi-config, Serial Port: login shell No)")

    # ── live devices ──────────────────────────────────────────────────────
    for path, what in [("/dev/spidev0.0", "display SPI (CE0)"),
                       ("/dev/spidev0.1", "595 SPI (CE1)"),
                       (f"/dev/i2c-{TOUCH_I2C_BUS}", "touch I2C bus 3"),
                       (str(POWER_LED_DIR), "power LED in /sys/class/leds"),
                       ("/sys/bus/w1/devices/w1_bus_master1", "1-Wire bus master")]:
        res.record(f"1 device: {what}", "PASS" if Path(path).exists() else "FAIL", path)

    # ── pin states ────────────────────────────────────────────────────────
    res.note("\n  Pin states (pinctrl get; nothing is changed):")
    for gpio, funcs, pull, level, meaning in EXPECTED:
        st = pinctrl_get(gpio)
        problems = []
        if st["func"] not in funcs:
            problems.append(f"function {st['func']}, wanted {'/'.join(sorted(funcs))}")
        pull_note = ""
        if pull and st["pull"] == "--":
            # The Pi 3's chip (BCM2837) cannot report pull settings, so pinctrl
            # prints "--" (unknown). With nothing wired, the level shows the pull:
            # hi = pull-up, lo = pull-down. The wanted level is checked below.
            pull_note = f"pull not readable on this chip; level {st['level']} shows {pull}"
        elif pull and st["pull"] != pull:
            problems.append(f"pull {st['pull']}, wanted {pull}")
        if level and st["level"] != level:
            problems.append(f"level {st['level']}, wanted {level}")
        res.note(f"    {st['raw']}")
        name = f"1 GPIO{gpio} (Pi-Pin {PI_PIN[gpio]}) {meaning}"
        res.record(name, "PASS" if not problems else "CHECK",
                   "; ".join(problems) if problems else pull_note)

    res.note("\n  Watch the next boot too: the indicator LEDs should stay dark the whole")
    res.note("  time, and the power LED should light early (as soon as the kernel starts).")
    res.note("  GPIO5 starts with a pull-up, so a faint glow before that is expected.")


# ══════════════════════════════════════════════════════════════════════════════
# Press timing, shared by tests 2 and 3
# ══════════════════════════════════════════════════════════════════════════════

def watch_presses(res: Results, g, buttons: list, on_event=None) -> dict:
    """
    Poll the buttons and print each debounced press with its length.

    buttons  : list of (name, gpio); pressed = low.
    on_event : optional callback(name, kind, held_s); kind is 'down', 'held'
               (called while held) or 'up'.
    Ends on Enter or after WATCH_LIMIT_S. Returns {name: [press lengths in s]}.
    """
    stable = {gp: g.read(gp) for _, gp in buttons}
    cand = dict(stable)
    cand_t = {gp: time.monotonic() for _, gp in buttons}
    down_t = {}
    presses = {name: [] for name, _ in buttons}
    t_end = time.monotonic() + WATCH_LIMIT_S

    for name, gp in buttons:
        if stable[gp] == 0:
            res.note(f"    {name} reads PRESSED at the start (pull-up missing, or held).")
    res.note(f"  Watching. Press Enter to stop (stops by itself after {WATCH_LIMIT_S:.0f} s).")

    while time.monotonic() < t_end and not enter_pressed():
        now = time.monotonic()
        for name, gp in buttons:
            lvl = g.read(gp)
            if lvl != cand[gp]:
                cand[gp], cand_t[gp] = lvl, now
            elif lvl != stable[gp] and now - cand_t[gp] >= DEBOUNCE_S:
                stable[gp] = lvl
                if lvl == 0:
                    down_t[gp] = cand_t[gp]
                    res.note(f"    {name}: down")
                    if on_event:
                        on_event(name, "down", 0.0)
                elif gp in down_t:
                    held = cand_t[gp] - down_t.pop(gp)
                    presses[name].append(held)
                    res.note(f"    {name}: up after {held:.2f} s")
                    if on_event:
                        on_event(name, "up", held)
            if stable[gp] == 0 and gp in down_t and on_event:
                on_event(name, "held", now - down_t[gp])
        time.sleep(POLL_S)
    return presses


# ══════════════════════════════════════════════════════════════════════════════
# Test 2: power button and power LED
# ══════════════════════════════════════════════════════════════════════════════

def classify(held: float) -> str:
    """Spec 3.4 press classes."""
    if held < SHORT_MAX_S:
        return "short"
    if held < LONG_MIN_S:
        return "ignored (1 to 3 s)"
    if held < HOLD_MIN_S:
        return "long"
    return "forced-off hold (8 s+)"


def test_power_button(res: Results, g):
    heading(res, "Test 2: power button GPIO3 (Pi-Pin 5) and power LED GPIO5 (Pi-Pin 29)")

    # ── LED patterns through the gpio-led driver ─────────────────────────
    if not POWER_LED_DIR.exists():
        res.record("2 power LED", "FAIL", f"{POWER_LED_DIR} missing; gpio-led line in config.txt?")
    elif os.geteuid() != 0:
        res.record("2 power LED", "SKIP", "needs sudo")
    else:
        res.note("  The power LED should be ON now (default-on since boot).")
        ask_record(res, "2 power LED on since boot", "Is the power LED lit?")
        for mode, label, kw in [("off", "off", {}),
                                ("blink", "slow blink (1 per second)", {"on_ms": 500, "off_ms": 500}),
                                ("blink", "fast blink (5 per second)", {"on_ms": 100, "off_ms": 100}),
                                ("on", "on", {})]:
            power_led(mode, **kw)
            ask_record(res, f"2 power LED {label}", f"Is the power LED {label}?")
        power_led("default")

    # ── button presses ────────────────────────────────────────────────────
    st = pinctrl_get(GPIO_POWER_BTN)
    res.note(f"  {st['raw']}")
    if st["func"] != "ip":
        res.record("2 GPIO3 free", "FAIL", "GPIO3 is not a plain input; is dtparam=i2c_arm=on still set?")
        return
    res.note("  Released, GPIO3 should read high (the Pi's own 1.8k pull-up).")
    res.note("  Try: a tap (under 1 s), a 2 s press (ignored), a 4 s press (long),")
    res.note("  and a 9 s hold. While held past 3 s the power LED blinks fast.")
    if not pause():
        res.record("2 power button", "SKIP")
        return
    if not claim_or_record(res, "2 power button", g.input, GPIO_POWER_BTN, "as-is"):
        return

    led_ok = POWER_LED_DIR.exists() and os.geteuid() == 0
    state = {"fast": False}

    def on_event(name, kind, held):
        # Show "let go now" with a fast blink once the long-press time is reached.
        if not led_ok:
            return
        if kind == "held" and held >= LONG_MIN_S and not state["fast"]:
            power_led("blink", on_ms=100, off_ms=100)
            state["fast"] = True
        elif kind == "up":
            power_led("default")
            state["fast"] = False

    presses = watch_presses(res, g, [("Power button", GPIO_POWER_BTN)], on_event)
    g.free(GPIO_POWER_BTN)
    if led_ok:
        power_led("default")
    for held in presses["Power button"]:
        res.note(f"    press of {held:.2f} s -> {classify(held)}")
    if presses["Power button"]:
        ask_record(res, "2 power button press timing",
                   "Did each press appear once, with about the length you held it?",
                   "extra or missing presses: check the wiring, the 100 nF, debounce")
    else:
        res.record("2 power button press timing", "FAIL", "no presses seen")
    res.note("  Wake from halt is a separate step: menu item w.")


# ══════════════════════════════════════════════════════════════════════════════
# Test 3: panel buttons
# ══════════════════════════════════════════════════════════════════════════════

def test_panel_buttons(res: Results, g):
    heading(res, "Test 3: panel buttons 1 and 2, GPIO27 and GPIO22 (Pi-Pins 13, 15)")
    lines = config_lines()
    pulled = gpio_set_from_config(lines, "pu")
    for name, gp in PANEL_BUTTONS:
        st = pinctrl_get(gp)
        res.note(f"  {name}: {st['raw']}")
    res.note("  Press each button a few times. Each press should show once, as down then up.")
    if not pause():
        res.record("3 panel buttons", "SKIP")
        return
    for name, gp in PANEL_BUTTONS:
        # Keep config.txt's pull so this tests it; add a pull-up only if it is missing.
        pull = "as-is" if gp in pulled else "up"
        if pull == "up":
            res.note(f"    {name}: no gpio=...=pu line for GPIO{gp}; the test sets the pull-up itself.")
        if not claim_or_record(res, f"3 {name}", g.input, gp, pull):
            return
    presses = watch_presses(res, g, PANEL_BUTTONS)
    for _, gp in PANEL_BUTTONS:
        g.free(gp)
    for name, gp in PANEL_BUTTONS:
        n = len(presses[name])
        res.note(f"    {name} (GPIO{gp}, Pi-Pin {PI_PIN[gp]}): {n} presses")
        if n == 0:
            res.record(f"3 {name}", "FAIL", "no presses seen")
        else:
            ask_record(res, f"3 {name}", f"{name}: is {n} the number of times you pressed it?",
                       "count wrong: bounce or noise; note it in the log")


# ══════════════════════════════════════════════════════════════════════════════
# Test 4: indicator LEDs
# ══════════════════════════════════════════════════════════════════════════════

def test_indicator_leds(res: Results, g):
    heading(res, "Test 4: indicator LEDs 1 to 3, GPIO23, GPIO24, GPIO16 (Pi-Pins 16, 18, 36)")
    for name, gp in INDICATOR_LEDS:
        res.note(f"  {name}: {pinctrl_get(gp)['raw']}")
    if not pause():
        res.record("4 indicator LEDs", "SKIP")
        return
    for name, gp in INDICATOR_LEDS:
        if not claim_or_record(res, f"4 {name}", g.output, gp, 0):
            continue
        g.write(gp, 1)
        ask_record(res, f"4 {name} (GPIO{gp}, Pi-Pin {PI_PIN[gp]})",
                   f"Is {name} on, and only that one?")
        g.write(gp, 0)
    for _, gp in INDICATOR_LEDS:
        if gp in g.claimed:
            g.write(gp, 1)
    res.note("  All three on now. Optional: measure the current of one LED (2 to 4 mA expected).")
    ask_record(res, "4 all indicator LEDs on together", "Are all three on?")
    for _, gp in INDICATOR_LEDS:
        if gp in g.claimed:
            g.write(gp, 0)
            g.free(gp)


# ══════════════════════════════════════════════════════════════════════════════
# Test 5: 1-Wire
# ══════════════════════════════════════════════════════════════════════════════

def read_ds18b20(dev: Path):
    """Return (temperature in °C or None, crc_ok)."""
    try:
        text = (dev / "w1_slave").read_text()
    except OSError:
        return None, False
    crc_ok = "YES" in text.splitlines()[0] if text else False
    m = re.search(r"t=(-?\d+)", text)
    return (int(m.group(1)) / 1000.0 if m else None), crc_ok


def test_onewire(res: Results, g):
    heading(res, "Test 5: 1-Wire on GPIO17 (Pi-Pin 11)")
    st = pinctrl_get(GPIO_ONEWIRE)
    res.note(f"  {st['raw']}")
    if not Path(W1_DEVICES, "w1_bus_master1").exists():
        res.record("5 1-Wire bus", "FAIL", "no w1_bus_master1; check dtoverlay=w1-gpio,gpiopin=17")
        return
    sensors = sorted(W1_DEVICES.glob("28-*"))
    if not sensors:
        res.record("5 1-Wire sensor found", "FAIL",
                   "no 28-* device; check the 4.7k pull-up to 3.3 V and the probe wiring")
        return
    res.record("5 1-Wire sensor found", "PASS", ", ".join(s.name for s in sensors))
    for dev in sensors:
        temps, bad = [], 0
        for _ in range(3):
            t, ok = read_ds18b20(dev)
            if t is None or not ok:
                bad += 1
            else:
                temps.append(t)
        if temps and not bad:
            res.record(f"5 {dev.name} reads", "PASS", " ".join(f"{t:.3f} °C" for t in temps))
        else:
            res.record(f"5 {dev.name} reads", "FAIL", f"{bad} of 3 reads bad")
    res.note("  Optional: hold the probe in your hand and rerun; the reading should rise.")


# ══════════════════════════════════════════════════════════════════════════════
# Test 6: audio
# ══════════════════════════════════════════════════════════════════════════════

def find_amp_card():
    """ALSA card id of the MAX98357A, from /proc/asound/cards, or None."""
    try:
        text = Path("/proc/asound/cards").read_text()
    except OSError:
        return None
    for ln in text.splitlines():
        m = re.match(r"^\s*\d+\s+\[(\S+)\s*\]:\s*(.*)$", ln)
        if m and "max98357" in (m.group(1) + m.group(2)).lower():
            return m.group(1)
    return None


def write_tone(path: str, left: bool, right: bool, amp: float):
    """Write a stereo 16-bit tone, with short ramps so it does not click."""
    n = int(AUDIO_RATE_HZ * TONE_S)
    ramp = int(AUDIO_RATE_HZ * RAMP_S)
    frames = bytearray()
    for i in range(n):
        env = min(1.0, i / ramp, (n - 1 - i) / ramp)
        s = int(32767 * amp * env * math.sin(2 * math.pi * TONE_HZ * i / AUDIO_RATE_HZ))
        frames += struct.pack("<hh", s if left else 0, s if right else 0)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(AUDIO_RATE_HZ)
        w.writeframes(bytes(frames))


def play_and_watch_sd(res: Results, card: str, path: str) -> list:
    """Play a file and sample the amp SD pin (GPIO14) before, during and after."""
    levels = [("before", pinctrl_get(GPIO_AMP_SD)["level"])]
    p = subprocess.Popen(["aplay", "-q", "-D", f"plughw:CARD={card}", path],
                         stderr=subprocess.PIPE, text=True)
    time.sleep(TONE_S / 2)
    levels.append(("during", pinctrl_get(GPIO_AMP_SD)["level"]))
    try:
        _, err = p.communicate(timeout=TONE_S + 10)
    except subprocess.TimeoutExpired:
        p.kill()
        err = "aplay timed out"
    time.sleep(1.0)
    levels.append(("after", pinctrl_get(GPIO_AMP_SD)["level"]))
    if p.returncode:
        res.note(f"    aplay error: {err.strip()}")
        if "busy" in (err or "").lower():
            res.note("    The desktop's sound server holds the card. Try again, or run:")
            res.note("    systemctl --user stop pipewire pipewire-pulse wireplumber  (as your user)")
    return levels


def test_audio(res: Results, g, amp: float):
    """Bare-bones pin test: the card exists, the driver drives SD, a tone is heard."""
    heading(res, "Test 6: amp pins. I2S on Pi-Pins 12, 35, 40; SD (mute) on Pi-Pin 8 (GPIO14)")
    card = find_amp_card()
    if not card:
        res.record("6 amp sound card", "FAIL", "no MAX98357A card in /proc/asound/cards; "
                   "check dtoverlay=max98357a,sdmode-pin=14 and reboot")
        return
    res.record("6 amp sound card", "PASS", card)
    for gp in (GPIO_I2S_BCLK, GPIO_I2S_LRCLK, GPIO_I2S_DOUT, GPIO_AMP_SD, GPIO_SPARE20, GPIO_TSIRQ):
        res.note(f"    {pinctrl_get(gp)['raw']}")
    res.note(f"  One quiet tone: {TONE_HZ} Hz, {TONE_S:.0f} s, at {amp:.2f} of full scale.")
    if not pause():
        res.record("6 audio", "SKIP")
        return
    with tempfile.TemporaryDirectory() as tmp:
        tone = os.path.join(tmp, "both.wav")
        write_tone(tone, True, True, amp)
        levels = play_and_watch_sd(res, card, tone)
    res.note("    SD (GPIO14, Pi-Pin 8) level " + ", ".join(f"{k} {v}" for k, v in levels))
    sd_ok = [v for _, v in levels] == ["lo", "hi", "lo"]
    res.record("6 driver drives SD on GPIO14 (lo idle, hi while playing)",
               "PASS" if sd_ok else "CHECK", "" if sd_ok else "see levels above")
    ask_record(res, "6 tone heard (BCLK, LRC, DIN all work)", "Did you hear the tone?",
               "check the BCLK, LRC, DIN wires and the speaker terminals")


# ══════════════════════════════════════════════════════════════════════════════
# Test 7: display
# ══════════════════════════════════════════════════════════════════════════════

class Tft:
    """Minimal ILI9341 driver: the init sequence of src/ili9341.py, fills only."""

    def __init__(self, g: Gpio):
        self.g = g
        g.output(GPIO_TFT_DC, 1)
        g.output(GPIO_TFT_RESET, 1)
        self.spi = spidev.SpiDev()
        self.spi.open(SPI_BUS, SPI_DEV_TFT)
        self.spi.max_speed_hz = TFT_SPI_HZ
        self.spi.mode = 0

    def cmd(self, c, *data):
        self.g.write(GPIO_TFT_DC, 0)
        self.spi.writebytes([c])
        if data:
            self.g.write(GPIO_TFT_DC, 1)
            self.spi.writebytes(list(data))

    def reset_pulse(self):
        self.g.write(GPIO_TFT_RESET, 0)
        time.sleep(TFT_RST_LOW_S)
        self.g.write(GPIO_TFT_RESET, 1)
        time.sleep(TFT_RST_RECOV_S)

    def init(self):
        self.reset_pulse()
        self.cmd(0x11)                  # SLPOUT
        time.sleep(TFT_SLPOUT_S)
        self.cmd(0x3A, 0x55)            # COLMOD: 16-bit RGB565
        self.cmd(0x36, 0xE8)            # MADCTL: landscape, as the app
        self.cmd(0x29)                  # DISPON

    def fill(self, color: int):
        self.cmd(0x2A, 0, 0, (TFT_W - 1) >> 8, (TFT_W - 1) & 0xFF)   # CASET
        self.cmd(0x2B, 0, 0, (TFT_H - 1) >> 8, (TFT_H - 1) & 0xFF)   # PASET
        self.cmd(0x2C)                                               # RAMWR
        self.g.write(GPIO_TFT_DC, 1)
        self.spi.writebytes2(struct.pack(">H", color) * (TFT_W * TFT_H))

    def close(self):
        self.spi.close()
        self.g.free(GPIO_TFT_DC)
        self.g.free(GPIO_TFT_RESET)


def test_display(res: Results, g):
    heading(res, "Test 7: display. SPI0 CE0, DC GPIO6, reset GPIO12, backlight GPIO2")
    if spidev is None:
        res.record("7 display", "SKIP", "spidev missing: sudo apt install python3-spidev")
        return
    if not pause():
        res.record("7 display", "SKIP")
        return

    # Backlight level: which level is "on" is an open item (design section 3).
    on_level = None
    st = pinctrl_get(GPIO_BACKLIGHT)
    res.note(f"  Backlight pin at start: {st['raw']}")
    if claim_or_record(res, "7 backlight", g.output, GPIO_BACKLIGHT, 1):
        res.note(f"  Backlight pin HIGH for {LED_SHOW_S:.0f} s, then LOW.")
        time.sleep(LED_SHOW_S)
        g.write(GPIO_BACKLIGHT, 0)
        time.sleep(LED_SHOW_S)
        a = input("  Which level lit the backlight? [h=high / l=low / n=neither] ").strip().lower()
        if a in ("h", "l"):
            on_level = 1 if a == "h" else 0
            res.record("7 backlight on/off from GPIO2", "PASS",
                       f"on = {'high' if on_level else 'low'}")
        else:
            res.record("7 backlight on/off from GPIO2", "FAIL",
                       "no change: LITE jumper closed? D3 wire to Pi-Pin 3?")
        g.write(GPIO_BACKLIGHT, on_level if on_level is not None else 1)

    try:
        tft = Tft(g)
    except Exception as exc:
        res.record("7 display open", "FAIL", str(exc))
        return
    try:
        tft.init()
        for name in ("red", "green", "blue", "white"):
            tft.fill(RGB565[name])
            time.sleep(0.7)
        ask_record(res, "7 display colors (SPI CE0 + DC)",
                   "Did the screen show red, green, blue, then white?",
                   "check DC (Pi-Pin 31), CE0 (24), MOSI (19), SCLK (23)")

        tft.fill(RGB565["red"])
        res.note("  Screen is red. Now the reset pin (GPIO12) is pulsed low.")
        time.sleep(1.0)
        tft.reset_pulse()
        ask_record(res, "7 display reset reaches the ILI9341 (Pi-Pin 32 to shield RESET)",
                   "Did the red picture go away (white or blank) right after the pulse?",
                   "header RESET does not reach the display chip: open item 2")
        tft.init()
        tft.fill(RGB565["green"])
        ask_record(res, "7 display works again after reset", "Is the screen green?")
        tft.fill(RGB565["black"])
    finally:
        tft.close()
        g.free(GPIO_BACKLIGHT)


# ══════════════════════════════════════════════════════════════════════════════
# Test 8: touch
# ══════════════════════════════════════════════════════════════════════════════

def tsc_read(bus, cmd: int) -> int:
    """One TSC2007 channel, as src/tsc2007.py reads it. Returns 12 bits."""
    wr = smbus2.i2c_msg.write(TOUCH_I2C_ADDR, [cmd])
    rd = smbus2.i2c_msg.read(TOUCH_I2C_ADDR, 2)
    bus.i2c_rdwr(wr)
    time.sleep(TSC_CONV_S)
    bus.i2c_rdwr(rd)
    b = list(rd)
    return ((b[0] << 4) | (b[1] >> 4)) & 0xFFF


def test_touch(res: Results, g):
    heading(res, "Test 8: touch. I2C bus 3 on GPIO13/26 (Pi-Pins 33, 37), TSIRQ GPIO4 (Pi-Pin 7)")
    if smbus2 is None:
        res.record("8 touch", "SKIP", "smbus2 missing: sudo apt install python3-smbus2")
        return
    if not Path(f"/dev/i2c-{TOUCH_I2C_BUS}").exists():
        res.record("8 touch bus", "FAIL", f"/dev/i2c-{TOUCH_I2C_BUS} missing; check the i2c-gpio line")
        return
    try:
        bus = smbus2.SMBus(TOUCH_I2C_BUS)
        tsc_read(bus, TSC_CMD_END)
        res.record("8 TSC2007 answers at 0x48 on bus 3", "PASS")
    except OSError as exc:
        res.record("8 TSC2007 answers at 0x48 on bus 3", "FAIL",
                   f"{exc}. Shield powered? VddIO jumper on 3V? SDA/SCL swapped?")
        return
    if not claim_or_record(res, "8 TSIRQ", g.input, GPIO_TSIRQ, "up"):
        bus.close()
        return
    res.note(f"  TSIRQ now reads {'high (not touched)' if g.read(GPIO_TSIRQ) else 'LOW'}.")
    res.note("  Touch the screen in a few places, near the corners too.")
    if not pause():
        res.record("8 touch", "SKIP")
        bus.close()
        g.free(GPIO_TSIRQ)
        return

    res.note(f"  Watching. Press Enter to stop (stops by itself after {WATCH_LIMIT_S:.0f} s).")
    touches, was_down = 0, False
    t_end = time.monotonic() + WATCH_LIMIT_S
    try:
        while time.monotonic() < t_end and not enter_pressed():
            down = g.read(GPIO_TSIRQ) == 0
            if down:
                x, y, z1 = (tsc_read(bus, c) for c in (TSC_CMD_X, TSC_CMD_Y, TSC_CMD_Z1))
                tsc_read(bus, TSC_CMD_END)
                if not was_down:
                    touches += 1
                    res.note(f"    touch {touches}: x={x:4d} y={y:4d} z1={z1:4d}")
                time.sleep(0.05)
            was_down = down
            time.sleep(0.01)
    finally:
        bus.close()
        g.free(GPIO_TSIRQ)
    if touches == 0:
        res.record("8 TSIRQ goes low on touch", "FAIL", "TSIRQ jumper closed on the shield?")
    else:
        res.record("8 TSIRQ goes low on touch", "PASS", f"{touches} touches")
        ask_record(res, "8 touch positions", "Did x and y change with where you touched?")


# ══════════════════════════════════════════════════════════════════════════════
# Test 9: 74HC595 on SPI0 CE1 (optional)
# ══════════════════════════════════════════════════════════════════════════════

def test_595(res: Results, g):
    heading(res, "Test 9 (optional): 74HC595 on SPI0 CE1, /OE on GPIO25 (Pi-Pin 22)")
    res.note("  Needs a 74HC595 with 8 LEDs on the breadboard (see the doc).")
    if spidev is None:
        res.record("9 595", "SKIP", "spidev missing")
        return
    if not pause():
        res.record("9 595", "SKIP")
        return
    if not claim_or_record(res, "9 /OE", g.output, GPIO_595_OE, 1):
        return
    sr = spidev.SpiDev()
    try:
        sr.open(SPI_BUS, SPI_DEV_595)
        sr.max_speed_hz = SR_SPI_HZ
        sr.mode = 0

        def out(byte):
            sr.writebytes([byte])     # CE1 rises at the end: that is the latch

        out(0x00)
        g.write(GPIO_595_OE, 0)       # boot order from design section 4
        ask_record(res, "9 all off after clear", "Are all 8 LEDs off?")
        res.note("  Walking one LED from output 1 (QA, pin 15) to output 8 (QH, pin 7).")
        for i in range(8):
            out(1 << i)
            time.sleep(0.4)
        ask_record(res, "9 walk order", "Did one LED walk across all 8 outputs in order?",
                   "if reversed, the bit order in software must flip")

        out(0x55)
        ask_record(res, "9 pattern 0x55", "Are every other LED on (outputs 1, 3, 5, 7)?")
        res.note("  Now /OE goes high for 2 s: all LEDs should go dark, then come back.")
        g.write(GPIO_595_OE, 1); time.sleep(2.0); g.write(GPIO_595_OE, 0)
        ask_record(res, "9 /OE blanks the outputs", "Did they go dark, then return to the same pattern?")

        # Display traffic on CE0 must not latch the 595.
        res.note("  Now sending display data on CE0 (screen may change; LEDs must not).")
        tft = None
        try:
            tft = Tft(g)
            tft.init()
            for name in ("blue", "black"):
                tft.fill(RGB565[name])
        except Exception as exc:
            res.note(f"    display write failed ({exc}); the check still stands if no display is wired")
        finally:
            if tft:
                tft.close()
        ask_record(res, "9 display writes on CE0 do not change the 595",
                   "Do the LEDs still show the same every-other pattern?",
                   "shared SPI0 fails: decision 5 needs another latch method")
        out(0x00)
    finally:
        g.write(GPIO_595_OE, 1)
        g.free(GPIO_595_OE)
        sr.close()


# ══════════════════════════════════════════════════════════════════════════════
# Wake test
# ══════════════════════════════════════════════════════════════════════════════

def wake_poweroff(res: Results, g):
    heading(res, "Wake test: power off, then wake with the GPIO3 button")
    res.note("  1. The Pi powers off. Watch: the power LED goes dark when the Pi halts.")
    res.note("     Wait for the green ACT LED on the Pi to stop flashing.")
    res.note("  2. Tap the power button. The Pi should boot.")
    res.note("  3. During boot: the power LED lights early; indicator LEDs stay dark.")
    res.note("  4. After boot, run this program again. It asks what you saw.")
    if os.geteuid() != 0:
        res.record("w wake test", "SKIP", "needs sudo")
        return
    if input("  Power off now? Type yes to confirm: ").strip().lower() != "yes":
        res.record("w wake test", "SKIP")
        return
    WAKE_MARKER.write_text(datetime.datetime.now().isoformat())
    res.record("w power-off started", "PASS")
    res.summary()
    subprocess.run(["systemctl", "poweroff"])
    sys.exit(0)


def wake_followup(res: Results):
    """Ask about the last wake test, if one is pending."""
    if not WAKE_MARKER.exists():
        return
    heading(res, f"Wake test follow-up (powered off at {WAKE_MARKER.read_text().strip()})")
    ask_record(res, "w power LED dark after halt", "Did the power LED go dark when the Pi halted?")
    ask_record(res, "w GPIO3 button woke the Pi", "Did a press of the button boot the Pi?",
               "wake from GPIO3 failed: check gpio-poweroff is not loaded")
    a = ask("Before the LED came on fully, did it glow faintly (GPIO5 reset pull-up)?")
    res.record("w power LED faint glow before the kernel", {"y": "CHECK", "n": "CHECK", "s": "SKIP"}[a],
               {"y": "glow seen (expected, harmless)", "n": "no glow seen", "s": ""}[a])
    ask_record(res, "w power LED lit early in boot", "Did the power LED light fully during boot?")
    ask_record(res, "w indicator LEDs dark during boot", "Did the indicator LEDs stay dark during boot?",
               "boot pull state lit them: consider gpio=16,23,24=op,dl in config.txt")
    ask_record(res, "w no stray amp noise at boot", "Was the speaker quiet during boot (no hum or pop)?",
               "amp SD state at boot: consider a ~2k pull-down on SD (design section 5)")
    WAKE_MARKER.unlink()


# ══════════════════════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════════════════════

MENU = [
    ("1", "Pin states after boot, config.txt, serial console", test_pins_after_boot),
    ("2", "Power button (Pi-Pin 5) and power LED (Pi-Pin 29)", test_power_button),
    ("3", "Panel buttons 1, 2 (Pi-Pins 13, 15)", test_panel_buttons),
    ("4", "Indicator LEDs 1, 2, 3 (Pi-Pins 16, 18, 36)", test_indicator_leds),
    ("5", "1-Wire (Pi-Pin 11)", test_onewire),
    ("6", "Amp pins: I2S (Pi-Pins 12, 35, 40), SD (Pi-Pin 8)", None),   # needs --volume
    ("7", "Display: SPI0 CE0, DC, reset, backlight", test_display),
    ("8", "Touch: I2C bus 3 (Pi-Pins 33, 37), TSIRQ (Pi-Pin 7)", test_touch),
    ("9", "74HC595 on SPI0 CE1, /OE on Pi-Pin 22", test_595),
    ("w", "Wake test: power off, wake with the button", wake_poweroff),
]


def run_one(key: str, res: Results, g: Gpio, amp: float):
    for k, _, fn in MENU:
        if k == key:
            try:
                if k == "6":
                    test_audio(res, g, amp)
                else:
                    fn(res, g)
            except KeyboardInterrupt:
                res.record(f"{k} test", "SKIP", "stopped with Ctrl+C")
            except Exception as exc:
                res.record(f"{k} test", "FAIL", f"program error: {exc!r}")
            return
    print(f"  Unknown choice: {key}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--run", help="test to run (1-9, w, or all) instead of the menu")
    ap.add_argument("--volume", type=float, default=0.1,
                    help="tone level, 0 to 1 of full scale (default 0.1)")
    ap.add_argument("--tft-hz", type=int, default=TFT_SPI_HZ,
                    help=f"display SPI clock in Hz (default {TFT_SPI_HZ})")
    args = ap.parse_args()
    globals()["TFT_SPI_HZ"] = args.tft_hz
    amp = max(0.0, min(args.volume, 0.5))   # hard cap protects the 1 W speaker

    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    res = Results(Path(__file__).resolve().with_name(f"board9_bench_{stamp}.log"))
    if os.geteuid() != 0:
        res.note("  Note: not running as root. The power LED and wake tests need sudo.")
    try:
        g = Gpio()
    except Exception as exc:
        res.note(f"Cannot open the GPIO chip: {exc}")
        res.summary()
        return 1

    try:
        wake_followup(res)
        if args.run == "all":
            for k, _, _ in MENU:
                if k != "w":
                    run_one(k, res, g, amp)
        elif args.run:
            run_one(args.run, res, g, amp)
        else:
            while True:
                print("\nMain board 9 bench test")
                for k, title, _ in MENU:
                    print(f"  {k}  {title}")
                print("  q  Quit (prints the summary)")
                choice = input("Choice: ").strip().lower()
                if choice == "q":
                    break
                run_one(choice, res, g, amp)
    except (KeyboardInterrupt, EOFError):
        res.note("\n  Stopped.")
    finally:
        g.close()
        res.summary()
    return 0


if __name__ == "__main__":
    sys.exit(main())
