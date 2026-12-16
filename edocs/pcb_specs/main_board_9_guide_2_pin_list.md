main board 9 guide 2 pin list.md   2026-12-14

# Main board 9 guide, part 2: Pi header pins, in pin order

**Status:** first written 2026-12-07. **Updated 2026-12-14 to match the KiCad files of
`kicad/main_board_9v2/`** (PCB pad nets read directly; last checked against the PCB saved 22:28, after the power LED moved to GPIO5). Not built, not bench-tested.
The pin-by-pin comparison and the bench test plan are in `main_board_9v2_pin_check.md`.
**Other parts:** part 1 (functions and naming rules), part 3 (detail by function),
part 4 (circuits). Naming rules are in part 1. In short: **Pi-Pin** = header position
(1 to 40, for the circuit board). **GPIO** = signal number (for software).

**Part names follow KiCad v2:**

| Name | Part |
|---|---|
| **U1** | The Pi header socket (2×20). **Not** the 595. |
| **U2-N** | Pin N of the 74HC595. (Before v2 this guide called the 595 "U1".) |
| **J10-N, J7-N, J9-N** | Display shield sockets. Before v2 they were called Ja, Jb, Jc. **J10 is no longer the panel connector.** |
| **J2** | 7-pin socket for the Adafruit 3006 amp |
| **J4** | 1-Wire screw terminal. J5 and J6 (light-board connectors) also carry 1-Wire. |

## Changes in v2 (2026-12-14)

- The buttons and panel LEDs are **on the main board**. There is no panel connector and no perf board.
- **Button 3 is gone** (confirmed by Bill 2026-12-14). Its pin, GPIO5 (Pi-Pin 29), now drives the power LED.
- **Panel LEDs renumbered, power LED moved:** power LED GPIO5 (Pi-Pin 29), LED 1 GPIO23 (Pi-Pin 16),
  LED 2 GPIO24 (Pi-Pin 18), LED 3 GPIO16 (Pi-Pin 36).
- **The power LED was on GPIO20 (Pi-Pin 38) for part of 2026-12-14.** It moved to GPIO5 because GPIO20 is an I²S pin. GPIO20 is now spare.
- **Pi-Pins 27 and 28:** the footprint has no holes there. Those two sockets are pulled from the 2×20 header before fitting. The Pi's pins 27 and 28 touch nothing.
- **Pi-Pin 17** (3.3 V) is not wired on the board. Pi-Pin 1 feeds the 3.3 V loads. The Pi joins the two internally.

## How the pin styles work

| Style | Looks like | Meaning | Can it move? |
|---|---|---|---|
| Plain | 6 | Power or ground. No signal. | Not applicable |
| *Italic* | *5* | **Dedicated.** The chip allows only this pin for this job, or the pin is reserved. | **No.** |
| <u>Underline</u> | <u>19</u> | **Group.** One of a fixed set of pins that the chip assigns to a bus (SPI0). | **No**, not one at a time. |
| **Bold** | **13** | **Easily swapped.** Any free GPIO would work. | **Yes**, with a layout change and a software setting change. |
| <u>**Bold underline**</u> | <u>**33**</u> | **Swappable, but as a pair.** Both wires of a software bus are chosen together. | **Yes**, as a pair. |

- A pin that connects to two places gets **two lines**.
- "Rn" and "Dn" are KiCad part names, so you can find each part on the board.

---

## Table 1: all 40 pins, in Pi-Pin order

| Pi-Pin | GPIO | Function and where it connects | Footnotes |
|---|---|---|---|
| 1 | none | 3.3 V power. Feeds every 3.3 V load on the board. | [1] |
| 2 | none | 5 V power. Joined with Pi-Pin 4, then fuse F1. | [2] |
| **3** | **GPIO2** | Backlight on/off: R18 (33 Ω), then J7-2 (LITE) | [7] |
| 4 | none | 5 V power. Joined with Pi-Pin 2, then fuse F1. | [2] |
| *5* | *GPIO3* | Power button SW1: R43 (100 Ω), C5 (100 nF), D2 (ESD) | [4] |
| 6 | none | Ground | [3] |
| **7** | **GPIO4** | TSIRQ (touch interrupt): R29 (33 Ω), then J7-1 | [6] |
| **8** | **GPIO14** | Amp SD (mute): R44 (33 Ω), then J2-5 | [8] |
| 9 | none | Ground | [3] |
| **10** | **GPIO15** | **Spare.** Not connected. | [9] |
| **11** | **GPIO17** | 1-Wire data: R28 (100 Ω), then the 1-Wire node (U4, J4-2, J5-2, J6-2) | [10] |
| *12* | *GPIO18* | I²S BCLK: R39 (33 Ω), then J2-2 | [11] |
| **13** | **GPIO27** | Button 1, SW2: R37 (100 Ω), C6 (100 nF), D3 (ESD) | [12] |
| 14 | none | Ground | [3] |
| **15** | **GPIO22** | Button 2, SW3: R36 (100 Ω), C7 (100 nF), D4 (ESD) | [12] |
| **16** | **GPIO23** | Indicator LED 1 (D12): R10 (330 Ω). Option M gate: R50 (470 Ω) to Q8. | [13] |
| 17 | none | 3.3 V power. **Not wired on the board.** | [1] |
| **18** | **GPIO24** | Indicator LED 2 (D13): R11 (330 Ω). Option M gate: R58 (470 Ω) to Q11. | [13] |
| <u>19</u> | <u>GPIO10</u> | SPI0 MOSI: R27 (33 Ω), then J9-3 (display) | [14] |
| <u>19</u> | <u>GPIO10</u> | SPI0 MOSI: same wire, after R27, to U2-14 (595 SER) | [14] |
| 20 | none | Ground | [3] |
| <u>21</u> | <u>GPIO9</u> | SPI0 MISO: R26 (33 Ω), then J9-4 (display). One place only. | [14] |
| **22** | **GPIO25** | 595 /OE: R38 (33 Ω), then U2-13. R49 pull-up to 3.3 V (**4.7 kΩ; KiCad value still 470 Ω**). | [15] |
| <u>23</u> | <u>GPIO11</u> | SPI0 SCLK: R25 (33 Ω), then J9-5 (display) | [14] |
| <u>23</u> | <u>GPIO11</u> | SPI0 SCLK: same wire, after R25, to U2-11 (595 SRCLK) | [14] |
| <u>24</u> | <u>GPIO8</u> | SPI0 CE0 (display chip select): R35 (33 Ω), then J9-2 | [14] |
| 25 | none | Ground | [3] |
| <u>26</u> | <u>GPIO7</u> | SPI0 CE1, used as the 595 latch: R40 (33 Ω), then U2-12 (RCLK) | [16] |
| *27* | *GPIO0* | **Reserved** (ID chip). **No hole: socket removed.** | [18] |
| *28* | *GPIO1* | **Reserved** (ID chip). **No hole: socket removed.** | [18] |
| **29** | **GPIO5** | **Power LED** (D10): R9 (330 Ω), D6 (ESD). Direct drive only. (Was button 3.) | [13], [19] |
| 30 | none | Ground | [3] |
| **31** | **GPIO6** | Display DC: R20 (33 Ω), then J9-1 | [17] |
| **32** | **GPIO12** | Display reset: R45 (33 Ω), then J10-4 | [17] |
| <u>**33**</u> | <u>**GPIO13**</u> | Touch SDA (software I²C): R22 (33 Ω), then J9-8 | [5] |
| 34 | none | Ground | [3] |
| *35* | *GPIO19* | I²S LRCLK: R34 (33 Ω), then J2-1 | [11] |
| **36** | **GPIO16** | Indicator LED 3 (D14): R12 (330 Ω). Option M gate: R59 (470 Ω) to Q9. | [13] |
| <u>**37**</u> | <u>**GPIO26**</u> | Touch SCL (software I²C): R24 (33 Ω), then J9-9 | [5] |
| **38** | **GPIO20** | **Spare.** Not connected. (Was the power LED until 2026-12-14.) | [9] |
| 39 | none | Ground | [3] |
| *40* | *GPIO21* | I²S DIN: R42 (33 Ω), then J2-3 | [11] |

**Counts.** 40 pins = 2 pins of 3.3 V + 2 pins of 5 V + 8 ground pins + 28 GPIO pins.
Of the 28 GPIO pins: 24 are used, 2 are reserved (GPIO0, GPIO1), 2 are spare (GPIO15, GPIO20).

---

## Footnotes

**[1] 3.3 V (Pi-Pins 1 and 17).**
- Pi-Pin 1 feeds: U2-16 and U2-10 (/SRCLR, tied high), R1 (4.7 kΩ 1-Wire pull-up), U4 (DS18B20), J4-3, J5-3, J6-3, C3 (100 nF), and R49 (the /OE pull-up).
- Pi-Pin 17 is not wired. That is fine: the Pi joins the two pins on its own board.

**[2] 5 V (Pi-Pins 2 and 4).**
- Joined, then through F1 (resettable fuse), then to every 5 V load: J10-2 (display), J2-7 (amp Vin), J5/J6 pins 6 and 7 (color LEDs), R8 (amp GAIN), and the Option M jumpers JP2, JP4, JP6.
- Bulk and bypass capacitors on the fused 5 V: C1 (100 µF), C2 and C4 (10 µF), C9 (100 nF).

**[3] Ground (Pi-Pins 6, 9, 14, 20, 25, 30, 34, 39).** All eight are one ground net.

**[4] Power button (Pi-Pin 5, GPIO3).**
- The only pin that wakes a halted Pi 3 or Zero 2 W.
- The Pi board has a fixed 1.8 kΩ pull-up on this pin. Do not add another.
- SW1 is a two-way (SPDT) push switch: pad 2 is the common, pads 1 and 3 are the two contacts. **JP1** (closed as made) grounds pad 1. **JP8** (open as made) grounds pad 3. Close exactly one, so that the pin goes low only while the button is pressed. Which one is decided on the bench (part 3, section 3.2).

**[5] Software I²C pair (Pi-Pin 33 and Pi-Pin 37).** Linux `i2c-gpio`, bus 3, about 100 kHz. No pull-ups on the main board (the shield has 4.7 kΩ).

**[6] TSIRQ (Pi-Pin 7, GPIO4).** Needs the shield's TSIRQ jumper closed.

**[7] Backlight on/off (Pi-Pin 3, GPIO2).** On/off only. Shield LITE jumper closed. The Pi's 1.8 kΩ pull-up makes it read high at boot. **Unverified:** which level means "on".

**[8] Amp SD (Pi-Pin 8, GPIO14).** High = amp on, Left channel only. Low = shut down. Boot state **unverified**. The serial console must stay off.

**[9] Spares (Pi-Pin 10, GPIO15 and Pi-Pin 38, GPIO20).** Not connected. GPIO15 is a serial pin, so the console stays off. GPIO20 is the I²S data-input pin: before using it, check that the audio overlay leaves it free (`pinctrl get 20`).

**[10] 1-Wire (Pi-Pin 11, GPIO17).** R28 (100 Ω) in series. R1 (4.7 kΩ) pull-up to 3.3 V and D1 (ESD) on the far side of R28. Sensor U4 on the board. External sensors on J4, J5 or J6.

**[11] I²S (Pi-Pins 12, 35, 40).** Fixed by the chip. Each has a 33 Ω in series.

**[12] Buttons 1 and 2 (Pi-Pins 13, 15).** Internal pull-up turned on by software. GPIO27 and GPIO22 start as pull-down, so turn the pull-up on early or they read as pressed.

**[13] Panel LEDs (Pi-Pins 16, 18, 36, 29).**
- High = on. Driven directly at 3.3 V through 330 Ω.
- Indicator LEDs 1 to 3 can also be driven by Option M (MOSFET from 5 V), chosen with solder jumpers. See part 4, section 4.1. **The power LED (Pi-Pin 29) has no Option M.**

**[14] SPI0 (Pi-Pins 19, 21, 23, 24).** Shared by the display and the 595. The 33 Ω resistor sits at the Pi end, so the 595 branch is behind it too.

**[15] 595 /OE (Pi-Pin 22, GPIO25).** The 4.7 kΩ pull-up to 3.3 V (on the U2 side of R38) is **R49**. KiCad (2026-12-14, 22:28) gives it the value 470 Ω: **change it to 4.7 kΩ**. At 470 Ω, GPIO25 would sink 6.6 mA whenever the LEDs are enabled. It keeps the color LEDs off from power-on until software is ready. See part 4, section 4.4.

**[16] 595 latch (Pi-Pin 26, GPIO7, SPI0 CE1).** The 595 copies its data to its outputs when this wire rises at the end of a transfer on CE1.

**[17] Display DC and reset (Pi-Pins 31, 32).** **Unverified:** whether J10-4 reaches the display chip's reset.

**[18] Reserved (Pi-Pins 27, 28).** GPIO0 and GPIO1 are the Pi's ID chip wires. The footprint has no holes, and the matching sockets are removed from the header.

**[19] Power LED on GPIO5 (Pi-Pin 29).** Moved from GPIO20 on 2026-12-14, because GPIO20 is an I²S pin the audio overlay might claim. Nothing else in the board 9 settings uses GPIO5. GPIO5 starts with a **pull-up** at reset, so the LED may glow faintly (about 25 µA) from power-on until the kernel drives it. See `main_board_9v2_pin_check.md`, item I.

---

## Table 2: reverse lookup, in GPIO order

| GPIO | Pi-Pin | Use |
|---|---|---|
| GPIO0 | 27 | Reserved (no hole) |
| GPIO1 | 28 | Reserved (no hole) |
| GPIO2 | 3 | Backlight on/off |
| GPIO3 | 5 | Power button |
| GPIO4 | 7 | TSIRQ |
| GPIO5 | 29 | Power LED |
| GPIO6 | 31 | Display DC |
| GPIO7 | 26 | SPI0 CE1 (595 latch) |
| GPIO8 | 24 | SPI0 CE0 (display) |
| GPIO9 | 21 | SPI0 MISO |
| GPIO10 | 19 | SPI0 MOSI |
| GPIO11 | 23 | SPI0 SCLK |
| GPIO12 | 32 | Display reset |
| GPIO13 | 33 | Touch SDA |
| GPIO14 | 8 | Amp SD (mute) |
| GPIO15 | 10 | **Spare** |
| GPIO16 | 36 | Indicator LED 3 |
| GPIO17 | 11 | 1-Wire data |
| GPIO18 | 12 | I²S BCLK |
| GPIO19 | 35 | I²S LRCLK |
| GPIO20 | 38 | **Spare** |
| GPIO21 | 40 | I²S DIN |
| GPIO22 | 15 | Button 2 |
| GPIO23 | 16 | Indicator LED 1 |
| GPIO24 | 18 | Indicator LED 2 |
| GPIO25 | 22 | 595 /OE |
| GPIO26 | 37 | Touch SCL |
| GPIO27 | 13 | Button 1 |
