main board 9 guide 1 functions.md   2026-12-14

# Main board 9 guide, part 1: functions and pin choices

**Status:** written 2026-12-07. **Updated 2026-12-14 to match KiCad `kicad/main_board_9v2/`**
(the panel parts moved onto the main board, button 3 was dropped, the panel LEDs were
renumbered, the power LED moved to GPIO5, and parts now carry their KiCad names). Not built, not bench-tested.
Pin-by-pin comparison with KiCad and the bench test plan: `main_board_9v2_pin_check.md`.
**Pi boards (interchangeable):** Pi 3 B (preferred), Zero 2 W, Zero W.
All three have the same 40-pin header for the pins used here.

## The four parts of this guide

| Part | File | Answers the question |
|---|---|---|
| 1 | `main_board_9_guide_1_functions.md` (this file) | What does the board need, and which pins could do each job? Which did we pick? |
| 2 | `main_board_9_guide_2_pin_list.md` | What is on each of the 40 header pins, in pin order? |
| 3 | `main_board_9_guide_3_by_function.md` | For each function: wiring list, setup notes, why we chose it, warnings. |
| 4 | `main_board_9_guide_4_circuits.md` | Every small circuit (MOSFET, ESD diode, pull-up, filter), all in one place. |

**The older files stay.** They are the source for this guide:
`main_board_9_design.md`, `main_board_9_pin_analysis.md`, `main_board_9_spec.md`,
`audio_pin_analysis.md`, `main_board_9_deprecated_options.md`.
They keep material this guide only points to:

- Power button software behavior and bench checks: `main_board_9_spec.md` sections 3.4 to 3.9.
- Full ESD diode discussion: `main_board_9_spec.md` section 3.10.
- Full copper-strip procedure and checks: `main_board_9_spec.md` section 3.11.
- Dropped options and old pin maps: `main_board_9_deprecated_options.md`.

---

## How names and numbers are written in this guide

This guide has many numbers that look alike. These rules keep them apart.

### Pi header pins: two different numbers for the same pin

- **Pi-Pin N** is the position on the 40-pin header, 1 to 40. **Use this for the circuit board.**
  - Odd Pi-Pins (1, 3, 5, ...) are on the inside row, nearer the middle of the Pi.
  - Even Pi-Pins (2, 4, 6, ...) are on the outside row, nearest the edge of the Pi.
- **GPIO N** is the chip's signal number. **Use this in software and `config.txt`.**
  - It is written without a space in this guide: GPIO3.
- The two numbers are different, and they collide:

| If you read | It means | Not to be confused with |
|---|---|---|
| Pi-Pin 2 | 5 V power | GPIO2, which is Pi-Pin 3 |
| Pi-Pin 3 | GPIO2 (backlight) | GPIO3, which is Pi-Pin 5 |
| Pi-Pin 4 | 5 V power | GPIO4, which is Pi-Pin 7 |
| Pi-Pin 5 | GPIO3 (power button) | GPIO5, which is Pi-Pin 29 (power LED) |
| Pi-Pin 10 | GPIO15 (spare) | GPIO10, which is Pi-Pin 19 |
| Pi-Pin 12 | GPIO18 (I²S clock) | GPIO12, which is Pi-Pin 32 |

- This guide never writes a bare number where either meaning is possible.

### Pins on other parts

Part names are the KiCad v2 reference names, so each one can be found on the board.

| Written as | Means |
|---|---|
| **U1** | The Pi header socket (2×20). Since v2, **U1 is not the 595.** |
| **U2-14** | Pin 14 of the 74HC595 chip U2. **Not** Pi-Pin 14. (Before v2 this guide called the 595 "U1".) |
| **J10-4**, **J7-2**, **J9-8** | Pins of the display sockets that hold the Adafruit 1651 shield. Before v2 they were called **Ja, Jb, Jc**: J10 = Ja (4 pins), J7 = Jb (3 pins), J9 = Jc (10 pins). |
| **J10** | Since v2, the display's 4-pin socket. **It is no longer the panel connector.** There is no panel connector: the buttons and panel LEDs are on the main board. |
| **J2-1 to J2-7** | The 7-pin socket for the Adafruit 3006 amp: J2-1 LRC, J2-2 BCLK, J2-3 DIN, J2-4 GAIN, J2-5 SD, J2-6 GND, J2-7 Vin. The order still needs checking against the amp's silkscreen. |
| **J4** | 1-Wire screw terminal: J4-1 GND, J4-2 DATA, J4-3 +3.3 V. (Replaces the GX12 connector of earlier drafts.) |
| **J5, J6** | The two light-board connectors (12 pins each, same wiring): pin 1 GND, 2 1-Wire, 3 +3.3 V, 4 and 5 color LEDs 1 and 2, 6 and 7 +5 V, 8 to 12 color LEDs 3 to 7. |
| **SW1, SW2, SW3** | Power button, button 1, button 2 |
| **D10, D12, D13, D14** | Power LED, indicator LEDs 1, 2, 3 |
| **JP1 to JP8** | Solder jumpers. JP1 and JP8 choose the power button's contact. JP2 to JP7 choose direct drive or Option M for the indicator LEDs. |
| **Option M** | Optional MOSFET drive from 5 V for indicator LEDs 1 to 3 (not the power LED). See part 4, section 4.1. |

### Signal and part names (each name means one thing)

| Name | Means |
|---|---|
| **Power button** | The button (SW1) that starts, restarts or shuts down the Pi. Also called the restart button. |
| **Button 1, 2** | The two program buttons (SW2, SW3). Button 3 was dropped in v2. |
| **Power LED** | The light (D10) that shows the Pi is running. |
| **Indicator LED 1, 2, 3** | The three program lights (D12, D13, D14). KiCad's net names are PANEL LED1 to PANEL LED3. |
| **Panel LEDs** | The power LED and indicator LEDs together. They poke out through the case. Since v2 they sit on the main board. |
| **Color LED 1 to 7** | The seven colored measurement lights, switched by the 74HC595 and MOSFETs. These are **not** panel LEDs. |
| **Amp SD** | The amplifier's shutdown (mute) pad. **Not** an SD card. |
| **SD-card CS** | The display shield's SD card chip select, J7-3. Not connected to the Pi. |
| **TSIRQ** | Touch screen interrupt: a wire that tells the Pi the screen was touched. |
| **LITE** | Display backlight control. |
| **CE0, CE1** | The two chip-select wires of SPI0. CE0 selects the display. CE1 is used as the 595's latch. |
| **/OE** | Output enable of the 595. The slash means active low: low = on. |
| **Bus 3** | The software I²C bus's name in Linux (`/dev/i2c-3`). Unrelated to Pi-Pin 3 or GPIO3. |

---

# 1. What the board needs, and which pins could do each job

**In this section GPIO numbers come first.** Pi-Pin numbers are in brackets.
"Any free GPIO" means any of the 28 signal pins, minus the ones already taken.

## 1.0 Quick table

| Function | GPIO choices available | What we chose |
|---|---|---|
| Power button | GPIO3 only (if wake from halt is needed) | GPIO3 |
| Power LED | Any free GPIO | GPIO5 (since 2026-12-14; was GPIO16, then briefly GPIO20) |
| I²C for touch, hardware | GPIO2 and GPIO3 only | Not used |
| I²C for touch, software | Any two free GPIOs | GPIO13 (data) and GPIO26 (clock) |
| SPI for display, hardware SPI0 | GPIO10, GPIO9, GPIO11, GPIO8 (and GPIO7) | SPI0 |
| SPI for the 595 | Share SPI0, or any 3 free GPIOs | Share SPI0, latch on GPIO7 |
| 1-Wire | Any free GPIO | GPIO17 |
| Audio I²S | GPIO18, GPIO19, GPIO21 only | Those three |
| Buttons 1 and 2 | Any free GPIO | GPIO27, GPIO22 (button 3 dropped in v2) |
| Indicator LEDs 1 to 3 | Any free GPIO | GPIO23, GPIO24, GPIO16 (renumbered in v2) |
| Single wires (display DC, reset, backlight, TSIRQ, 595 /OE, amp mute) | Any free GPIO each | See section 2 |

## 1.1 Power management (power button and power light)

### Power button (also called the restart button)

- **What it needs:** one GPIO, wired to ground through a switch, that also **wakes a halted Pi**.
- **Choices:** GPIO3 only [Pi-Pin 5].
  - GPIO3 is the only pin the Pi firmware watches while halted.
  - This works on the Pi 3 and Zero 2 W.
  - On the original Zero W it is **not confirmed**.
- **If wake from halt were not needed:** any free GPIO. We need it, so GPIO3.
- **Side effect:** GPIO3 is also the hardware I²C clock, so touch I²C had to move (section 1.2).

### Power light

- **What it needs:** one GPIO output.
- **Choices:** any free GPIO.
- **Chosen:** GPIO5 [Pi-Pin 29] in KiCad v2 (2026-12-14, 22:28). It was GPIO16 [Pi-Pin 36] before v2, then GPIO20 [Pi-Pin 38] earlier on 2026-12-14.
- **Why not GPIO20:** it is an I²S pin, and the audio overlay might claim it (section 3, discrepancy 6). GPIO5 is used by nothing else in the board 9 settings.
- **Side effect:** GPIO5 starts with a pull-up at reset, so the LED may glow faintly (about 25 µA) before the kernel takes over. Harmless.

### Hard reset (not a GPIO)

- The Pi's **RUN** pads give a true hardware reset.
- They are **not** on the 40-pin header.
- Plan pads for a small recessed button. It stays separate from the power button.
- Location of the RUN pads on each Pi model: not yet checked.

## 1.2 Buses

### I²C for the display's touch controller

- **What it needs:** two wires (data SDA, clock SCL), plus one interrupt wire (TSIRQ).
- **Hardware I²C choices:** GPIO2 (SDA) and GPIO3 (SCL) only. [Pi-Pins 3 and 5]
  - The Pi 3 and Zero have one hardware I²C bus on the header.
  - GPIO0 and GPIO1 are a second bus, but they are reserved for the Pi's ID chip. Never use them.
- **Software I²C choices:** any two free GPIOs (Linux `i2c-gpio` overlay, about 100 kHz).
- **Conflict:** hardware I²C needs GPIO3, which is the power button. So board 9 uses software I²C.
- **TSIRQ choices:** any free GPIO.
- **Chosen:** software I²C on GPIO13 (SDA) and GPIO26 (SCL). TSIRQ on GPIO4.

### SPI for the display

- **What it needs:** data out (MOSI), data in (MISO), clock (SCLK), a chip select (CE0), plus separate wires for data/command (DC), reset, and backlight.
- **Hardware SPI0 choices:** one fixed set only:
  - GPIO10 = MOSI [Pi-Pin 19]
  - GPIO9 = MISO [Pi-Pin 21]
  - GPIO11 = SCLK [Pi-Pin 23]
  - GPIO8 = CE0 [Pi-Pin 24]
  - GPIO7 = CE1 [Pi-Pin 26]
- **Hardware SPI1 choices:** GPIO20, GPIO19, GPIO21 plus chip selects. **Not available**: GPIO18, GPIO19 and GPIO21 belong to the audio I²S.
- **Software SPI:** any pins, but slow. Not wanted for a display.
- **DC, reset, backlight:** any free GPIO each.
- **Chosen:** SPI0, display on CE0. DC on GPIO6, reset on GPIO12, backlight on/off on GPIO2.

### SPI for the 74HC595 (color LED driver)

- **What it needs:** data (SER), shift clock (SRCLK), latch (RCLK), and output enable (/OE).
- **Choices:**
  1. **Share SPI0 with the display.** Data = GPIO10, clock = GPIO11, latch = CE1 = GPIO7. /OE on any free GPIO. **This is our choice.**
  2. A separate software SPI on three free GPIOs. **Dropped:** there are not enough free GPIOs.
  3. SPI1. **Not available** (audio I²S uses its pins).
- **/OE choices:** any free GPIO. Chosen: GPIO25.
- **Still to confirm:** that sharing SPI0 works (the display's data also reaches the 595 but is never latched).

### 1-Wire (temperature sensors)

- **What it needs:** one GPIO and a 4.7 kΩ pull-up resistor.
- **Choices:** any free GPIO (Linux `w1-gpio` overlay). The overlay's default is GPIO4, which we use for TSIRQ, so the overlay must be told a different pin.
- **Chosen:** GPIO17. Sensors: U4 on the board, plus J4 (screw terminal), J5 and J6 (light boards).

## 1.3 Audio (I²S to the MAX98357A amplifier)

- **What it needs:** three I²S wires plus power, plus an optional mute wire.
- **I²S choices: none.** On the 40-pin header the Pi's I²S exists on one set only:
  - GPIO18 = bit clock BCLK [Pi-Pin 12]
  - GPIO19 = left/right clock LRCLK [Pi-Pin 35]
  - GPIO21 = data to the amp DIN [Pi-Pin 40]
  - GPIO20 is the I²S data **input** [Pi-Pin 38]. The amp does not need it. It is spare in v2. (It drove the power LED briefly; see section 3, discrepancy 6.)
- **Mute (Amp SD) choices:** any free GPIO. Chosen: GPIO14.

## 1.4 Panel interface (buttons and lights)

- Since v2 all panel parts are on the main board. There is no panel connector or perf board.
- **Buttons 1 and 2:** each needs one GPIO with a pull-up. Any free GPIO. Chosen: GPIO27, GPIO22. **Button 3 was dropped** (confirmed 2026-12-14).
- **Indicator LEDs 1 to 3:** each needs one GPIO output. Any free GPIO. Chosen: GPIO23, GPIO24, GPIO16.
- The power button and power LED are also panel parts. See section 1.1.

## 1.5 Pins nobody may use

- GPIO0 and GPIO1 [Pi-Pins 27 and 28]: the Pi's ID chip. Never use them. In v2 the footprint has no holes there, and those two sockets are pulled out of the header.
- GPIO14 and GPIO15 [Pi-Pins 8 and 10]: the Pi's serial port. Board 9 uses them as ordinary pins, so the **serial console must stay off**.

---

# 2. Our choices, by function, then by Pi-Pin

**From here on, Pi-Pin numbers come first.** GPIO numbers are in brackets.
Part 2 of this guide lists the same choices in pin order. Part 3 gives the detail.

## 2.1 Power button and power LED

| Pi-Pin | GPIO | Job |
|---|---|---|
| 5 | GPIO3 | Power button SW1 |
| 29 | GPIO5 | Power LED D10 (was Pi-Pin 36 before v2, then Pi-Pin 38) |

## 2.2 Touch I²C (software I²C, bus 3) and touch interrupt

| Pi-Pin | GPIO | Job |
|---|---|---|
| 7 | GPIO4 | TSIRQ (touch interrupt), to J7-1 |
| 33 | GPIO13 | Touch SDA (data), to J9-8 |
| 37 | GPIO26 | Touch SCL (clock), to J9-9 |

## 2.3 Display (SPI0 and control wires)

| Pi-Pin | GPIO | Job |
|---|---|---|
| 3 | GPIO2 | Backlight on/off, to J7-2 (LITE) |
| 19 | GPIO10 | SPI0 MOSI, to J9-3 (also goes to the 595, section 2.4) |
| 21 | GPIO9 | SPI0 MISO, to J9-4 |
| 23 | GPIO11 | SPI0 SCLK, to J9-5 (also goes to the 595) |
| 24 | GPIO8 | SPI0 CE0 = display chip select, to J9-2 |
| 31 | GPIO6 | Display DC (data/command), to J9-1 |
| 32 | GPIO12 | Display reset, to J10-4 |

## 2.4 Color LED driver (one 74HC595, U2)

| Pi-Pin | GPIO | Job |
|---|---|---|
| 19 | GPIO10 | SPI0 MOSI, to U2-14 (SER, data in). Shared with the display. |
| 22 | GPIO25 | /OE, to U2-13 (output enable) |
| 23 | GPIO11 | SPI0 SCLK, to U2-11 (SRCLK, shift clock). Shared with the display. |
| 26 | GPIO7 | SPI0 CE1, to U2-12 (RCLK, latch) |

## 2.5 1-Wire

| Pi-Pin | GPIO | Job |
|---|---|---|
| 11 | GPIO17 | 1-Wire data (through 100 Ω) to U4 (on-board DS18B20), J4-2, J5-2, J6-2 |

## 2.6 Audio

| Pi-Pin | GPIO | Job |
|---|---|---|
| 2 and 4 | none (5 V power) | J2-7, Amp Vin (through the fuse) |
| 8 | GPIO14 | J2-5, Amp SD (mute) |
| 12 | GPIO18 | J2-2, I²S BCLK |
| 35 | GPIO19 | J2-1, I²S LRCLK |
| 40 | GPIO21 | J2-3, I²S DIN |
| any ground | none | J2-6, Amp GND |

## 2.7 Panel buttons and indicator LEDs (on the main board since v2)

| Pi-Pin | GPIO | Job |
|---|---|---|
| 13 | GPIO27 | Button 1 (SW2) |
| 15 | GPIO22 | Button 2 (SW3) |
| 16 | GPIO23 | Indicator LED 1 (D12) |
| 18 | GPIO24 | Indicator LED 2 (D13) |
| 36 | GPIO16 | Indicator LED 3 (D14) |

## 2.8 Power and ground

| Pi-Pin | Job |
|---|---|
| 1 | 3.3 V. Feeds every 3.3 V load on the board. |
| 2 | 5 V (joined with Pi-Pin 4, then fused) |
| 4 | 5 V (joined with Pi-Pin 2, then fused) |
| 6, 9, 14, 20, 25, 30, 34, 39 | Ground (eight pins, one ground net) |
| 17 | 3.3 V. Not wired on the board (the Pi joins it to Pi-Pin 1). |

## 2.9 Reserved and spare

| Pi-Pin | GPIO | Status |
|---|---|---|
| 10 | GPIO15 | **Spare.** A serial pin; the console stays off. |
| 38 | GPIO20 | **Spare.** An I²S pin: check that the audio overlay leaves it free before using it. |
| 27 | GPIO0 | Reserved (ID chip). No hole; socket removed. |
| 28 | GPIO1 | Reserved (ID chip). No hole; socket removed. |
| (U2-7) | (595 output 8) | **Spare** output on the 595. Not a Pi pin. |

---

# 3. Discrepancies found while reorganizing

These are places where the older files disagree, or where something is not documented.
Each says what this guide did.

| # | Finding | What this guide did |
|---|---|---|
| 1 | **5 V pins.** The pin tables say Pi-Pin 2 goes "to Ja2 (display)" and Pi-Pin 4 goes "to amp Vin". Design file section 5A says pins 2 and 4 are **joined first**, then go through one fuse, then feed every 5 V load. | Followed section 5A. Both pins are one fused 5 V node. |
| 2 | **Power LED overlay line.** The design file says `default-state=on`. The spec file says `trigger=default-on`. | Used the spec file's line. **Unverified** on a Pi. Check the overlay's README. |
| 3 | **Pin 10 means two things.** The pin analysis writes "/SRCLR (pin 10)", which is U1-10, near text about Pi-Pin 10 (GPIO15, spare). | Always written with the part name and Pi-Pin 10 here. Since v2 the 595 is U2, so its pin is U2-10. |
| 4 | **Pi-Pin 21 (MISO) goes to one place only (J9-4).** The 595 does not use MISO, and U2-9 is not connected. | Pi-Pins 19 and 23 get two lines in part 2. Pi-Pin 21 gets one. |
| 5 | **Color LED current limiting.** The three source files do not say where each color LED's current-limiting resistor is, or what the MOSFET drain connects to. | KiCad v2: each drain goes straight to J5 and J6 (light boards). Any current-limiting resistor is therefore on the light board, not the main board. |
| 6 | **The power LED was on GPIO20** (KiCad v2 until 22:28 on 2026-12-14; before v2 indicator LED 1 was there). GPIO20 is the I²S data-input pin. I recall the Pi's I²S pin group covering GPIO18 to GPIO21 together, which would stop GPIO20 working as an LED output. **Not checked. From memory.** | **Resolved 2026-12-14:** Bill moved the power LED to GPIO5 (Pi-Pin 29). GPIO20 is now spare. |
| 7 | **KiCad schematic.** This guide was first written from the documents only. | **Compared with `kicad/main_board_9v2/` on 2026-12-14** and updated to match. Results: `main_board_9v2_pin_check.md`. |
| 8 | **Ground pin per wire.** All eight ground pins are one net. | Which ground serves each wire is a layout choice. |
| 9 | **Panel connector J10.** Its pin numbers were never assigned. | Gone in v2. The panel parts are on the main board, and the name J10 now belongs to the display's 4-pin socket. |
| 11 | **595 /OE pull-up.** Every design file has 4.7 kΩ from U2-13 to 3.3 V. KiCad v2 (2026-12-14) did not have it. | Confirmed as needed (part 4, section 4.4). Added as **R49**, but valued 470 Ω in KiCad: **change it to 4.7 kΩ**. |
| 12 | **Power button contact.** SW1 is a two-way switch (pad 2 common). Grounding both other pads would hold GPIO3 low all the time. | KiCad v2 now has JP1 (closed) on pad 1 and JP8 (open) on pad 3. Close exactly one; decide which on the bench (part 3, section 3.2). |
| 10 | **MOSFET gate threshold.** The design file and older notes say 1.0 to 1.5 V. The AO3400A datasheet in `PartDataSheets/` says 0.65 V minimum, 1.05 V typical, 1.45 V maximum. | Used the datasheet's numbers in part 4. The conclusion is unchanged: 3.3 V drive turns it fully on. |

---

# 4. Open items

Carried over from the design file (section 8) and the other files, in plain words.

1. Color LED count: 7 or 8. U2-7 is the spare eighth output.
2. Meter check: does the header's RESET reach the display chip's reset (J10-4)? What does LITE (J7-2) actually do, and what level means "on"?
3. Confirm that sharing SPI0 between the display and the 595 works (display writes never change an LED; the latch edge arrives after the last clock edge).
4. Read the Adafruit 3006 amp's silkscreen: header order (against J2) and the speaker + and − marks.
5. Check the speaker's wire colors on delivery.
6. Confirm the four panel LEDs stay off during boot, and that the backlight state at boot (GPIO2 reads high) is acceptable.
7. Bench-test each panel LED type at 330 Ω from 3.3 V. Only one blue LED has been measured.
8. Check the fuse part numbers, resistance, and hold current at case temperature against the datasheet.
9. Decide how indicator LEDs 1 to 3 are driven when the LED requirements are final: directly from GPIOs, or Option M (MOSFETs from 5 V). On v2 this is a choice of solder jumpers and fitted parts (part 4, section 4.1).
10. Software and config changes: `config.txt`, the `spi0-2cs` overlay, touch bus 3, `w1-gpio`, `gpio-led` (now `gpio=5`).
11. Check the `sdmode-pin` parameter name, and its default pin, on the `max98357a` overlay.
12. Check the syntax of `gpio=27,22=ip,pu` in `config.txt` (button pull-ups).
13. Whether the Zero W wakes from halt on GPIO3.
14. **Before the fab:** change R49 (the /OE pull-up) from 470 Ω to 4.7 kΩ. (The GPIO20 question is closed: the power LED moved to GPIO5.)
15. **Before the fab:** which SW1 contact closes on a press, so the right one of JP1 and JP8 is closed.
16. ESD diode voltages: uClamp3301H (3.3 V) on the 3.3 V lines; **5 V parts on D7, D8, D9, D11, D15, D16 if Option M is ever used** (part 4, section 4.3).
