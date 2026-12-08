# Main board 9 — specification

**Status:** planning. Not designed in KiCad, not built.
**Based on:** main_board_cal8b.
**Pi targets:** Raspberry Pi Zero 2 W and Raspberry Pi 3.

This file holds the board 9 power button and power LED design, and the touch
I²C move that goes with it. The pin assignments are in
`main_board_9_design.md`. The built board (cal8 / cal8b) is unchanged. Its pin map,
its `config.txt`, and the software that drives it stay the reference until
board 9 boards exist. Nothing in this file should be applied to a cal8 board.

## Change log

| Date | Change |
|---|---|
| 2026-10-30 | Started the spec. Added a remote power button and power LED; moved touch I²C off GPIO2/3. |
| 2026-12-07 | Section 2 now points to `main_board_9_design.md` for the pin map. The old 2026-10 full pin map moved to `main_board_9_deprecated_options.md` (D1). Power LED is on GPIO16 (pin 36) and touch I²C on GPIO13/26. Power switch is the GPIO3 button only. Sections 3.2, 3.3, 3.5 and bench check 2 updated to match. |
| 2026-12-07 | Panel LEDs poke out of the case: added the grounded copper strip around the lenses and its single ground point at the perf board ground socket (3.11), diode footprints on the four LED wires (3.2, 3.10). Sources renumbered to 3.12. |
| 2026-12-07 | Added section 3.2a: the three panel buttons, with circuit figures, numbers, differences from the power button, early pull-up, parts and bench checks. |
| 2026-11-29 | Power button: added a plain-English word list, the failure cases and what the design does about each (3.9), a recommended ESD protection diode (3.10), a "did the app answer?" rule in 3.4, and more bench checks. |

---

## 1. Changes from cal8b

Add each new change here, then give it a section below.

1. **Remote power button and power LED** (section 3). The button needs GPIO3,
   so touch I²C moves to a software I²C bus on GPIO13/26, and GPIO2 is freed (it now carries the backlight on/off).

---

## 2. Pin map

The pin map for board 9 is in `main_board_9_design.md` section 2. This file
needs only these pins:

| Function | GPIO | Pin |
|---|---|---|
| Power button (to GND) | 3 | 5 |
| Power LED | 16 | 36 |
| Touch SDA (software I²C, bus 3) | 13 | 33 |
| Touch SCL (software I²C, bus 3) | 26 | 37 |

Ground pins: 6, 9, 14, 20, 25, 30, 34, 39. Pin 6 sits next to the button
(pin 5). The grounds nearest the power LED (pin 36) are pin 34 and pin 39.

---

## 3. Remote power button and power LED

**What this does.** A button on the outside of the instrument lets you start,
restart or shut down the colorimeter when the touch screen is not working and
you cannot log in over the network. A press is either *short* (a tap) or
*long* (a hold). The button works whether or not the colorimeter program is
running. It can also turn the Pi back on after it has shut down.

### Words used in this section

| Word | Meaning |
|---|---|
| **GPIO** | One of the Pi's general-purpose pins on the 40-pin header. "GPIO3" is the pin the chip calls number 3, which is header pin 5. |
| **GND** | Ground, the 0 V connection that every circuit needs. |
| **Pull-up** | A resistor that holds a pin at 3.3 V (logic "high") when nothing else is pushing it. Pressing the button connects the pin to GND and the pin reads "low". |
| **Halted** | Shut down but still plugged in. The Pi is off, but a tiny part of it is watching GPIO3. |
| **Service** | A small program that Linux starts at boot and keeps running in the background, with no screen. `colorimeter.service` runs the colorimeter program. The *button service* is the new program described in 3.8. |
| **Signal** | A one-word message that one running program sends to another. SIGUSR1 and SIGUSR2 are two "user" signals that programs may give their own meaning. |
| **Main loop** | The colorimeter program's endless cycle of "check for work, do a little, repeat". If the program is stuck inside one slow step, the loop does not come around and nothing gets checked. |
| **Flag** | A yes/no note a program leaves for itself. Here the signal handler sets a flag, and the main loop reads it on its next pass. |
| **Debounce** | Ignoring the rapid on-off flicker that a mechanical switch makes in the first few thousandths of a second after it is pressed or released. |
| **ESD** | Electrostatic discharge: the spark when a charged person touches metal. |
| **TVS / ESD diode** | A small part that does nothing in normal use but conducts to GND when the voltage jumps too high, which "clamps" a spark down to a harmless level. See 3.10. |
| **Series resistor** | A resistor placed in line with a wire to limit how much current can flow through it. |

### 3.1 Why GPIO3

On the Pi 3 and Zero 2 W, **GPIO3 is the only pin that can wake the board from
halt**. After `poweroff`, the firmware watches GPIO3 and boots when it is pulled
low. No other pin does this, and it works without any software running. On
cal8b, GPIO3 is the touch controller's I²C clock, so the button can't share it
cleanly: a press while running would hold the I²C clock low and could hang the
touch bus. Board 9 therefore moves touch to two free pins.

### 3.2 Circuit

```text
 Pi side (on board 9)                     cable              remote panel

 GPIO3 (pin 5) ──┬── 100 Ω ──────────── BTN ──────────── switch ──┐
                 │                                                │
               100 nF                                             │
                 │                                                │
 GND (pin 6) ────┴──────────────────── GND ───────────────────────┴──┐
                                                                     │
 GPIO16 (pin 36) ── 330 Ω ──────────── LED ──────────── LED anode    │
                                                        LED cathode ─┘
```

- **Button pull-up.** The Pi already has a 1.8 kΩ pull-up to 3.3 V on GPIO3.
  It stays powered while the Pi is halted, which is what makes wake work. Do
  not add another one.
- **Why 100 Ω and not 1 kΩ in series.** The series resistor and the 1.8 kΩ
  pull-up form a divider. With 1 kΩ, a pressed button leaves about 1.2 V on
  GPIO3, which is above a valid logic low. With 100 Ω it leaves about 0.17 V.
  The resistor's job is only to limit current if the cable picks up a spike.
- **100 nF capacitor** at the Pi end filters noise picked up by the cable.
  Contact bounce is handled in software (about 50 ms).
- **ESD diode:** fit one at the connector on the button wire. The panel LEDs
  poke out through the case, so their wires get a diode footprint too, and a
  grounded copper strip around the lenses (3.11). Part, placement and reasons
  are in 3.10. Leave the footprints on the board even if you decide not to
  populate some of them.
- **LED current.** With 3.3 V and 330 Ω, a red LED draws about 4 mA and a blue
  LED (about 2.5 V at low current, measured 2026-12-07) about 2 mA. That is
  plenty for an indicator and well inside the GPIO limit. Put the resistor at the Pi end, so a shorted cable can't overload the
  pin.
- **Illuminated pushbuttons.** If the button and LED are one part, choose one
  *without* a built-in resistor, or one rated for 3.3 V. Parts made for 5 V or
  12 V are dim at 3.3 V.
- **Connector and cable:** 3 conductors (GND, BTN, LED). Twist BTN with GND.
  A few meters is fine at these speeds.

### 3.2a Panel buttons 1 to 3

The three program buttons on the perf (panel) board use the same protection
parts as the power button, but they sit on ordinary pins and have **no wake
function**. Pins: button 1 = GPIO27 (pin 13), button 2 = GPIO22 (pin 15),
button 3 = GPIO5 (pin 29). The pin map is in `main_board_9_design.md`
(sections 2 and 7). Each button is a plain momentary switch that connects its
wire to ground when pressed (a "normally open" switch).

**Figure 1: one button (the same circuit three times).**

```text
 Pi header (main board)                  J10 cable           perf (panel) board

                    ESD diode
                    (at the connector)
                        │
 GPIO27 ──┬── 100 Ω ────┼──────────── BTN1 wire ──────────── switch ──┐
 (pin 13) │             │                                             │
        100 nF         ─┴─ (diode to GND)                             │
          │             │                                             │
 GND ─────┴─────────────┴──────────── GND wire ───────────────────────┘

 The Pi's internal pull-up (about 50 kΩ, set in software) pulls the pin to 3.3 V
 inside the chip. It is not a part on the board.
```

Read it left to right: the signal leaves the Pi pin, passes the 100 Ω resistor,
reaches the connector, and goes down the cable to the switch. The 100 nF
capacitor sits at the Pi pin, on the Pi side of the resistor. The ESD diode sits
at the connector, on the cable side of the resistor. That order matters: a spark
reaches the diode first, and the resistor limits what gets through to the pin.

**Figure 2: all three buttons and the grounds on J10.**

```text
 Pi header                                          J10 to perf board

 pin 13 GPIO27 ─ 100 Ω ─┬─ ESD ──────────────────── BTN1 ──[ S1 ]──┐
                        └─ 100 nF ─ GND                            │
 pin 15 GPIO22 ─ 100 Ω ─┬─ ESD ──────────────────── BTN2 ──[ S2 ]──┤
                        └─ 100 nF ─ GND                            ├── GND wire(s)
 pin 29 GPIO5  ─ 100 Ω ─┬─ ESD ──────────────────── BTN3 ──[ S3 ]──┘   (nearest ground
                        └─ 100 nF ─ GND                                 pin, same side)
```

The three switch returns can share one ground wire or use several. Use the
nearest ground pin on the same side of the header as the button wire. The exact
pin is a layout choice (`main_board_9_design.md`, section 7).

**Figure 3: what the pin sees.**

```text
 Pin voltage

 3.3 V ──────────┐                        ┌─────────────      released: the
                 │                       ╱   (rises slowly,   pull-up pulls the
                 │                      ╱    about 5 ms)      pin up through the
 1.3 V ·· · · · ·│· · · · · · · · · ·  ╱· ·  input "high"      capacitor
                 │                    ╱                        threshold
 0.8 V ·· · · · ·│· · · · · · · · · ·╱· · ·  input "low"
                 │                  ╱                           threshold
 0 V             └─────────────────┘                            pressed: the
                 ^ press            ^ release                   capacitor
                 (falls in about 10 µs)                         discharges through
                                                                100 Ω
```

**What the numbers mean** (calculated here, not yet measured on a bench):

| Item | Value | How it is worked out |
|---|---|---|
| Pull-up | about 50 kΩ (50 to 65 kΩ in the chip's datasheet) | Inside the Pi chip. Software turns it on. |
| Pressed voltage | about 7 mV | 3.3 V × 100 Ω ÷ (50 kΩ + 100 Ω). Far below the 0.8 V "low" threshold. |
| Pressed current | about 66 µA, after the first 33 mA, 10 µs pulse | 3.3 V ÷ 50 kΩ. The pulse is the capacitor discharging through 100 Ω. |
| Fall time when pressed | about 10 µs | 100 Ω × 100 nF. |
| Rise time when released | about 5 ms for each time constant, about 2.5 ms to reach the 1.3 V "high" threshold | 50 kΩ × 100 nF. This is **much slower than the power button** (1.8 kΩ × 100 nF is 0.18 ms). |
| Diode leakage | at most about 0.1 V of sag | 2 µA (the diode's worst case, 3.10) × 50 kΩ. The pin stays at about 3.2 V, still a clear "high". The typical leakage is far lower. |

**Differences from the power button**

| | Power button (GPIO3) | Buttons 1 to 3 |
|---|---|---|
| Pull-up | Fixed 1.8 kΩ on the Pi board, always powered | Internal, about 50 kΩ, set in software |
| Wakes a halted Pi | Yes | No |
| Release speed | 0.18 ms | about 2.5 ms |
| Noise pickup on a long cable | Low (strong pull-up) | Higher (weak pull-up). The 100 nF capacitor matters more. |
| Pull-up active at boot | Always | Only after software sets it (see below) |
| ESD diode, 100 Ω, 100 nF | Yes | Yes, identical |

**Pull-up must be turned on early.** At reset, GPIO22 and GPIO27 are set to
pull-**down**, so they read low, which looks like a pressed button, until
software changes them. GPIO5 already pulls up. Two ways to fix this:

- **config.txt (preferred).** The firmware applies this before Linux starts:
  `gpio=27,22,5=ip,pu` (input, pull-up). **UNVERIFIED:** check the syntax on
  the Pi before relying on it.
- **If the `gpio-key` overlay is used** (pin_analysis section B), the overlay
  sets its own pull-up. Check the pull-up with `pinctrl get 27` after boot.
  It should show `hi` with the button released.

Either way, the app should ignore button input until the pull-up is set, and it
should debounce in software (about 20 to 50 ms).

**Parts for the three buttons** (the power button adds one more of each):

| Part | Value | Qty (3 buttons) | Notes |
|---|---|---|---|
| Series resistor | 100 Ω, 0603 | 3 | At the Pi end. |
| Capacitor | 100 nF, X7R, 0603 or 0805, 16 V or more | 3 | Not Y5V or Z5U. |
| ESD diode | 3.3 V, one direction, SOD-523 (3.10) | 3 | At the connector. |

**Bench checks for the panel buttons** (add to 3.7):

1. **Pressed and released voltage.** At each pin: under 0.1 V pressed, about
   3.2 to 3.3 V released. Compare with Figure 3.
2. **Pull-up state.** `pinctrl get 27`, `pinctrl get 22`, `pinctrl get 5`
   show `hi` released and `lo` pressed, right after boot.
3. **Boot.** With the buttons released, no button event appears while booting.
4. **Release time.** On a scope, the rise after release reaches 1.3 V in about
   2.5 ms. A much slower rise means the pin or cable adds extra capacitance.
5. **Long cable.** Repeat checks 1 and 4 with the real J10 cable length.
6. **ESD diode fitted.** Checks 1 and 2 still pass (the diode did not pull the
   released level down).

### 3.3 Touch I²C on the new pins

- SDA → GPIO13 (pin 33), SCL → GPIO26 (pin 37), as a software I²C bus
  (`i2c-gpio`, about 100 kHz), fixed as `/dev/i2c-3`.
- The Adafruit 1651 shield already has 4.7 kΩ pull-ups on SDA and SCL
  (`edocs/adafruit_1651_rpi_interface_reference_markdown.md`, "Important
  Pull-Up Note"). Add no pull-ups on board 9.
- Keep the 33 Ω series resistors on the rerouted SDA and SCL traces, as on cal8b.

### 3.4 Behavior

| Pi state | Short press (< 1 s) | Long press (≥ 3 s) | Hold ≥ 8 s |
|---|---|---|---|
| Halted | Boots the Pi (firmware; any press) | same | same |
| Running, app running | Passed to the app, which decides | App opens its shutdown screen (`src/shutdown_screen.py`) | Forced power off |
| Running, app not running | Starts `colorimeter.service` | Power off | Forced power off |

- A press between 1 s and 3 s does nothing, so short and long can't be mixed up.
- The 8 s hold is an escape hatch for when the app is hung.
- **The app must answer.** When the button service passes a press to the app,
  it expects the app to confirm within 5 seconds that it noticed. (The app does
  this on the next pass of its main loop.) If there is no answer, the app is
  treated as stuck:
  - *Long press, no answer:* the button service shuts the Pi down itself, using
    the normal polite shutdown (3.9, item 1).
  - *Short press, no answer:* the service does nothing to the app, and the
    LED does a double flash so you know the press was seen but the app did not
    respond. A long press then shuts down.
- **The press that turns the Pi on is not a command.** When the Pi boots
  because of a button press, the button may still be held down when the button
  service starts. The service ignores any press that began before it started,
  and only listens after it has seen the button released once.

| LED | Meaning |
|---|---|
| Off | Halted, or no power |
| Solid | Running, app running |
| Slow blink | Running, app not running |
| Fast blink | Long-press time reached ("let go now"), or shutting down |

One LED can't tell "halted" apart from "unplugged". See 3.6 if that matters.

### 3.5 `config.txt` for board 9

```ini
dtparam=i2c_arm=off
dtoverlay=i2c-gpio,bus=3,i2c_gpio_sda=13,i2c_gpio_scl=26,i2c_gpio_delay_us=2
dtoverlay=gpio-led,gpio=16,label=panel_led,trigger=default-on
```

- `i2c_arm=off` releases GPIO2/3 from the hardware I²C block, so GPIO3 reads as
  a plain input. Wake from halt is done by the firmware and needs no overlay.
- `gpio-led` with `default-on` lights the LED as soon as the kernel starts.
  The kernel's LED driver turns it off at shutdown, so "off" reliably means
  halted. Software changes its pattern through `/sys/class/leds/panel_led/`.

**Do not use** these overlays on board 9:

- `gpio-shutdown` or `gpio-key` for the button. They report the button as a
  power key, and systemd-logind shuts the Pi down on any press. That rules out
  short and long presses. The power key would also show up as an input device
  that `kb_reader.py` might pick up.
- `gpio-poweroff`. The overlay README says it disables waking by GPIO3.

### 3.6 Options still open

- **"Halted" vs "unplugged."** Add a second LED powered from the 3.3 V rail
  through a resistor. It stays lit while the Pi is halted and goes dark only
  when power is removed. A two-color LED can show both on one part.
- **Hard reset.** A small recessed button on the Pi's RUN pad resets the Pi
  even when software is stuck. It must stay separate from the power button,
  because pulling RUN low while running is an instant, unclean reset. This is
  the only remedy when the whole operating system has frozen (3.9, item 4).
  Find the RUN pads or header on each target board (Zero 2 W, Pi 3) from the
  Raspberry Pi documentation before laying out the board; I have not checked
  where they are.

### 3.7 Bench checks before the layout is committed

1. **GPIO3 wake.** On a spare Zero 2 W and a spare Pi 3, with nothing else on
   pins 3 and 5: `sudo poweroff`, wait for the green LED to stop, then briefly
   connect pin 5 to pin 6. The Pi must boot. This confirms the behavior on these
   exact boards with current firmware.
2. **Software I²C.** Wire a TSC2007 (or the 1651) to GPIO13/26 on a breadboard,
   add the `i2c-gpio` line, and check that `i2cdetect -y 3` shows `48`.
3. **Pressed voltage.** With the 100 Ω resistor, the voltage at pin 5 is under
   0.3 V when pressed, and `pinctrl get 3` reads `lo` when pressed and `hi` when
   released.
4. **LED.** It lights during boot and goes dark after `sudo poweroff`.
5. **Press that wakes the Pi.** Hold the button while the Pi boots, and keep
   holding for 30 seconds. Once the app is up, nothing should have been
   triggered by that press. Release, then tap: the tap should be handled.
6. **Stuck app.** Add a test line that freezes the main loop (for example a
   `time.sleep(600)`). Short press: LED double flash. Long press: the Pi shuts
   down on its own after about 5 seconds.
7. **Stopped app.** Run `sudo systemctl stop colorimeter`. A short press must
   start it again. A long press must shut the Pi down.
8. **8 s hold.** With the app running normally, hold the button for 10 seconds.
   The Pi must power off, and the SD card must boot cleanly afterward. Repeat
   five times.
9. **Shutdown during a capture.** Start a capture, then long-press. Afterward,
   check that the database opens without errors, that the capture's HDF5 file
   is either complete or absent (never half-written), and that nothing needs
   repair on the next start. Repeat with the 8 s hold.
10. **ESD diode.** With the diode fitted, the pressed voltage at pin 5 is still
    under 0.3 V, the released voltage is 3.3 V (check it did not sag), and the
    button still wakes a halted Pi.

### 3.8 Software impact when board 9 is built

These are notes, not designed yet. cal8 boards must keep working, so the
values that differ by board are chosen per board, not overwritten:

- Touch I²C bus: 1 on cal8, 3 on board 9 (`src/tsc2007.py`, `i2c_bus` default).
- The expected `/dev/i2c-*` node in `src/startup_checks.py` (`BUS_NODES`) and in
  its twin, `provisioning/deploy/commissioning_status.sh`.
- `provisioning/deploy/verify_peripherals.sh` I²C checks.
- `config.txt` block and commissioning docs for board 9
  (`docs/commissioning/02_peripherals.md`).
- New: a small root service that owns GPIO3 through `lgpio` (as
  `src/beeper.py` does). It times presses, drives the LED, checks whether
  `colorimeter.service` is running, and passes app presses to the app
  (SIGUSR1 = short, SIGUSR2 = long). The app's handler only sets a flag that
  the main loop checks. Only one process can hold a GPIO line, so the app never
  claims GPIO3 itself.
- The button service also does these jobs (all still to be designed):
  - Ignores a press that began before it started (3.4).
  - Waits up to 5 seconds for the app to confirm each press, and takes over if
    a long press goes unanswered (3.4).
  - Uses about 50 ms of debounce.
  - For the 8 s hold, runs a fast power-off that skips the polite shutdown but
    still writes pending data to the SD card. The exact command and what it
    skips must be confirmed from its manual page and tested (bench check 8).
- The colorimeter app must close its database and any open capture file
  cleanly when Linux asks it to stop (the "please stop" signal, SIGTERM). A
  normal power-off sends this signal to every service first. Check how
  `src/` writes capture files; see 3.9, item 2.

### 3.9 What can go wrong, and what the design does about it

| # | Problem | What happens | What the design does |
|---|---|---|---|
| 1 | **The app is stuck.** The main loop is blocked, so it never reads the "button pressed" note. | A long press would do nothing, and you could not shut the instrument down safely. | The button service waits 5 seconds for the app to confirm. With no answer, it starts the normal Linux power-off, which asks the app to stop (SIGTERM) and waits for it. Only if that also fails does the 8 s hold (forced power-off) apply. |
| 2 | **Shutdown in the middle of a capture.** Power is cut while a capture file is open. | The last capture file could be incomplete or unreadable. The database is safer (SQLite is built to survive a power cut, but check the settings that control this). | **Normal path:** the app's shutdown screen finishes or cancels the capture first. **Stop signal:** the app closes its files. **Forced 8 s path:** a half-written capture is possible, so it is the last resort. Check how `src/` writes captures. If a file stays open for the whole capture, consider writing it under a temporary name and renaming it when complete, so a half file is never mistaken for a good one. |
| 3 | **The press that starts the Pi.** The button is still held when the button service starts. | The same press could be counted as a command (for example a long press that shuts the Pi down right after it booted). | The service ignores any press that began before it started, and waits to see one release first (3.4). |
| 4 | **The whole operating system is frozen.** | The button service is frozen too, so no press does anything, including the 8 s hold. | Only a reset can help. The optional RUN-pad reset button (3.6) does this in hardware. Keep it a separate, recessed button. |
| 5 | **A static spark through the panel.** A person touches the button or the panel on a dry day. | A spark can travel down the cable and damage the GPIO3 pin. Because GPIO3 is also the wake-up pin, damage there is more serious than at an ordinary pin. | The 100 Ω series resistor, the 100 nF capacitor, and an ESD diode at the connector (3.10). |
| 6 | **Button wired wrong, shorted, or cable cut.** | A short to 3.3 V or 5 V could overload a pin. | The series resistors at the Pi end limit current. The LED line has its own 330 Ω. |
| 7 | **Wrong overlay.** A standard Pi shutdown-button overlay is turned on by mistake. | It either cannot tell a short from a long press, or it disables wake-up (3.5). | Do not use `gpio-shutdown`, `gpio-key` or `gpio-poweroff`. Add a note to the commissioning docs (`docs/commissioning/02_peripherals.md`) when board 9 gets its section. |
| 8 | **Zero W (original) wake-up.** | The spec names only the Zero 2 W and the Pi 3 for GPIO3 wake-up. | Bench check 1 must be run on a Zero W if that board is meant to be supported. Until then, treat wake-up on a Zero W as unconfirmed. |

### 3.10 ESD protection diode

**What it is for.** The button is on a cable that people touch. A static spark
can send a very short, very high voltage pulse (thousands of volts, lasting
about a hundred billionths of a second) down that cable. The Pi's own pins are
only meant for about 0 to 3.6 V. An ESD diode sits between the wire and GND.
Below a certain voltage it does nothing. Above it, it conducts and holds the
wire at a safer level until the pulse is over.

**Where it goes.** Put it right at the connector, on the cable side of the
100 Ω resistor, with a short, direct trace to GND. A spark should reach the
diode before it reaches anything else:

```text
 GPIO3 (pin 5) ──┬─── 100 Ω ───┬──── connector ─── BTN
                 │             │                    │
              100 nF       ESD diode                │
                 │             │                    │
                GND          GND                   GND
```

The resistor matters as much as the diode. The diode holds the pulse to
roughly 7 V or more, which is still above what the Pi pin is rated for. The
resistor limits the current that reaches the pin, so the Pi's own built-in
protection can absorb the rest. Both are needed. Use the same arrangement on
the LED wire (diode at the connector, then the 330 Ω resistor), because the LEDs
poke out through the case. The copper strip in 3.11 is added to that.

**What to look for (specifications):**

| Property | Choose | Why |
|---|---|---|
| Type | Single-line, **one-direction** (unidirectional) ESD diode | The signal is only ever 0 to 3.3 V. A one-direction part is simpler, and it still clamps a negative spike. |
| Working voltage ("standoff") | **3.3 V** | The diode must not conduct at the line's normal 3.3 V. A 5 V part also works, but it clamps at a higher voltage and protects less. |
| Leakage at 3.3 V | **Under about 2 µA** | The 1.8 kΩ pull-up has to hold the pin at 3.3 V. At 2 µA the dip is far below 0.01 V. |
| Spark rating (IEC 61000-4-2) | At least **±8 kV contact** (±15 kV air) | This is the standard test for people-touch sparks. "Level 4" is the usual rating. |
| Capacitance | **Under 300 pF** is fine for a button | A button is slow. (High-speed lines like the display bus need parts under 1 pF, but this is not that.) |
| Clamping voltage | As low as practical; **under about 10 V** at the test current | Lower clamp means less stress on the pin. |
| Package | Small surface-mount (SOD-523 or SOD-323), with a short trace | Fits the board, and the part reacts in under a nanosecond. |

**Example part.** The **Nexperia PESD3V3S1UB** (3.3 V, one direction, SOD-523)
fits these specifications. Its datasheet lists a breakdown of 5.2–6 V, about
7 V of clamping at 1 A and 20 V at 18 A, a typical capacitance of about 207 pF,
and leakage of 2 µA at most at 3.3 V. Buy it from DigiKey or another
authorized dealer. I found that other makers sell parts with the same name and
different specifications (one listing showed a different breakdown voltage and
another called it two-direction), so check the datasheet for the exact part on
the order. I could not confirm the exact spark rating from the sources I found.
Read it on the datasheet before ordering, and pick another 3.3 V part if the
rating is below ±8 kV contact.

**Not needed:** a bigger "transient suppressor" (the 600 W kind). Static
sparks carry very little energy, and a larger part has more leakage and
capacitance.

### 3.11 Panel LEDs: grounded copper strip around the lenses

**What it is for.** The four panel LEDs (power LED and 3 indicators) poke out
through holes in the case, so a person can touch the lens. A lens is plastic, so
a static spark usually creeps along the plastic to the edge of the hole and then
looks for the nearest metal. If that metal is the LED's own leads, the spark
runs down the LED wire toward the Pi. A grounded copper strip that touches each
lens gives the spark a better place to land. The strip is the first layer of
protection. The ESD diodes (3.10) are the second layer, and they stay.

**Material.** Copper foil tape for stained glass (glazing strip), **1/4 inch
(6.35 mm) wide**, adhesive on one side, made for soldering. A measured 1/2 inch
length reads 0.05 to 0.15 Ω. Do not rely on the adhesive to carry current. The
adhesive only holds the strip in place. The ground connection is a soldered
tail (below).

**How it is laid out.**

1. Use **one continuous piece** of strip for all four LEDs. Run it on the
   **inside** of the case, past each LED hole, in one line with no loop and no
   branches.
2. At each hole, press the strip against the inside edge of the hole so the
   foil **touches the side of the lens**. The foil goes around the lens, not
   over its face. The light must still get out. Confirm the hole size and cut or
   fold the foil to fit once the LEDs are chosen. **(open)**
3. The foil must be **closer to the outside of the case than the LED leads and
   the LED's solder pads are**. If the leads are level with the foil or in front
   of it, the spark prefers the leads, and the strip does nothing. Recess the
   LEDs or move the strip if needed.
4. The strip must **not touch** any LED lead, any solder pad or trace on the
   perf board, any 3.3 V or 5 V point, or any metal part of the case, a bracket
   or a screw. Keep at least 2 mm of clearance. **(proposed value; check it
   against the real case)** Cover any place where the foil could touch a lead
   with Kapton or similar tape.

**Where and how it is connected to ground (one place only).**

1. Connect the strip to ground at **one point: the ground socket on the perf
   board** (the J10 ground pin). From there the J10 ground wire carries it to
   the main board ground plane, the same ground as the LED cathodes.
2. Make the connection with a **tail of the same foil strip**, not a thin wire.
   Make it as short as the case allows, **30 mm or less**. Leave it unfolded and
   not twisted. A wide strap has much less impedance to a spark than a long
   thin wire. Impedance matters more than the strip's 0.1 Ω.
3. **Solder the tail** to the ground pin or ground pad of the perf board
   socket. Do this on the bench before the strip is stuck down, and keep the
   heat away from the lenses. Use a tinned end on the foil. Do not use the
   adhesive, a clip or a screw as the connection.
4. Use the **ground pin of the J10 socket that is nearest the LED wires**. If
   J10 has a spare ground pin, give the strip its own pin, so the pulse does
   not share a wire with the button returns. **(open: depends on the J10 pin
   count)**
5. **Do not connect the strip anywhere else.** A second ground connection makes
   a loop, and a spark current then flows through the loop. If the case ever
   gets a metal chassis, connect the chassis to ground at this same point.

**What it does not do.** The pulse still ends up on the board ground, and it can
make the Pi's ground jump for an instant. The strip does not replace the diodes
at the connector or the 100 Ω and 100 nF parts on the button wires. It only
makes it less likely that a spark gets as far as the wires.

**Diode footprints for the LED wires.** Put an ESD diode footprint at the
connector on each of the four LED wires (same part as 3.10, before the 330 Ω).
Populate them if the check below shows glitches. An ESD diode across each LED on
the perf board is optional and protects the LED itself. Blue, green and white
LEDs are often rated only about 1 to 2 kV.

**Checks (before the case is closed, and again once a year).** Switch the meter
to its lowest ohms range.

1. **Ground link.** From the foil at each lens to the ground pin on the main
   board, under 1 Ω. Measure all four lenses.
2. **No shorts.** The foil has no continuity to any LED wire, 3.3 V, 5 V, or to
   the case metal.
3. **Spark test (rough).** With the system running and logging, strike each
   lens several times with a piezo grill-lighter spark. Look for reset, a frozen
   screen, a wrong button reading or an LED that changes. A pass does not prove
   it is safe. A failure means the strip or its ground link is not working. A
   proper test needs an ESD gun (IEC 61000-4-2).
4. **Tarnish.** Surface tarnish does not matter for catching a spark, because
   the spark breaks through it. It matters only at the soldered joint, so
   recheck check 1.

### 3.12 Sources

- Raspberry Pi device-tree overlays README (`gpio-shutdown`, `gpio-poweroff`,
  `gpio-led`, `i2c-gpio`):
  <https://github.com/raspberrypi/firmware/blob/master/boot/overlays/README>
- Power button with GPIO3 wake and systemd-logind:
  <https://www.stderr.nl/Blog/Hardware/RaspberryPi/PowerButton.html>
- Community short/long-press script:
  <https://github.com/fire1ce/raspberry-pi-power-button>
- Nexperia PESD3V3S1UB datasheet (copy on Arrow's site; confirm against
  Nexperia's own sheet before ordering):
  <https://static6.arrow.com/aropdfconversion/2ddc39cc1a29a3cfebd7ad35c7a8bea2366ccec1/pesd3v3s1ub.pdf>

---

## 4. Other changes

To be added.
