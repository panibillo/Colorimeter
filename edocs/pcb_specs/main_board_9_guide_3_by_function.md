main board 9 guide 3 by function.md   2026-12-14

# Main board 9 guide, part 3: Pi pins grouped by function

**Status:** written 2026-12-07. **Updated 2026-12-14 to match KiCad `kicad/main_board_9v2/`** (last checked against the PCB saved 22:28: power LED on GPIO5, /OE pull-up R49).
Not built, not bench-tested. Bench test plan: `main_board_9v2_pin_check.md`.
Anything marked **UNVERIFIED** was not confirmed from a source or on a bench.
**Naming rules** are in part 1. In short: **Pi-Pin** = header position (for the circuit board).
**GPIO** = signal number (for software). Parts carry their KiCad v2 names:
**U1** = Pi header, **U2-N** = pin N of the 74HC595, **J10, J7, J9** = display sockets
(formerly Ja, Jb, Jc), **J2** = amp socket. There is no panel connector: the buttons and
panel LEDs are on the main board.

Each section has four parts: a wiring list, setup and programming notes, why these pins were chosen, and warnings.
The "Circuit" column points to a section in part 4.

| Circuit ref | Part 4 section |
|---|---|
| 4.1 | MOSFET LED controller (color LEDs) |
| 4.2 | ESD protection and filter on button wires |
| 4.3 | Panel LEDs: resistor, ESD protection, copper strip |
| 4.4 | Pull-ups, pull-downs and bleeders |
| 4.5 | Noise filters and bypass capacitors |
| 4.6 | 1-Wire connector circuit |
| 4.7 | 5 V fuse and bulk capacitors |
| 4.8 | Passive parts summary |

## Sections in this file

- 3.1 Power rails and grounds
- 3.2 Power button and power LED
- 3.3 Touch I²C and touch interrupt
- 3.4 Display: SPI0 and control wires
- 3.5 Color LED driver (74HC595)
- 3.6 1-Wire temperature sensors
- 3.7 Audio (I²S amplifier)
- 3.8 Panel buttons 1 and 2
- 3.9 Panel indicator LEDs 1 to 3
- 3.10 Reserved and spare pins, and adding something new
- 3.11 Other notes

## A trap: pins that changed jobs since the built board (cal8b)

Software and notes written for cal8b will point at the wrong things on board 9.

| GPIO (Pi-Pin) | cal8b job | Board 9 job |
|---|---|---|
| GPIO2 (Pi-Pin 3) | Touch SDA | Backlight on/off |
| GPIO3 (Pi-Pin 5) | Touch SCL | Power button |
| GPIO5 (Pi-Pin 29) | SD-card CS on the shield (cal8 connector table) | Power LED (button 3 dropped in v2) |
| GPIO7 (Pi-Pin 26) | Direct LED channel (royal blue) | SPI0 CE1 = 595 latch |
| GPIO12 (Pi-Pin 32) | Beeper | Display reset |
| GPIO13 (Pi-Pin 33) | Backlight (PWM) | Touch SDA |
| GPIO16 (Pi-Pin 36) | 1-Wire | Indicator LED 3 |
| GPIO17 (Pi-Pin 11) | Display reset | 1-Wire |
| GPIO19 (Pi-Pin 35) | SPI1 (unwired) | I²S LRCLK |
| GPIO20 (Pi-Pin 38) | SPI1 MOSI to the 595 | Spare |
| GPIO21 (Pi-Pin 40) | SPI1 SCLK to the 595 | I²S DIN |
| GPIO23 (Pi-Pin 16) | SPI1 chip select | Indicator LED 1 |
| GPIO24 (Pi-Pin 18) | 595 latch | Indicator LED 2 |
| GPIO25 (Pi-Pin 22) | Direct LED channel (violet) | 595 /OE |

Source: `main_board_9_deprecated_options.md`, D1.

---

## 3.1 Power rails and grounds

### Wiring list

| Pi-Pin | GPIO | Connects to | Circuit |
|---|---|---|---|
| 1 | none | The 3.3 V rail. Feeds every 3.3 V load on the board. | 4.4, 4.5 |
| 2 | none | 5 V, joined to Pi-Pin 4, then to fuse F1 | 4.7 |
| 4 | none | 5 V, joined to Pi-Pin 2, then to fuse F1 | 4.7 |
| 17 | none | 3.3 V. **Not wired on the board.** The Pi joins it to Pi-Pin 1. | |
| 6, 9, 14, 20, 25, 30, 34, 39 | none | Ground. Eight pins, one net. | |

**What the 3.3 V rail feeds** (KiCad v2):

| Load | Where |
|---|---|
| U2-16 (595 power) and C3 (100 nF) | 4.5 |
| U2-10 (/SRCLR), tied directly to 3.3 V | 3.5 |
| R49, 4.7 kΩ pull-up on U2-13 (/OE). **KiCad value is 470 Ω: change to 4.7 kΩ.** | 4.4 |
| R1, 4.7 kΩ pull-up on the 1-Wire data wire | 4.6 |
| U4 (on-board DS18B20), J4-3, J5-3, J6-3 (+3.3 V to the sensors) | 4.6 |

**What the fused 5 V node feeds** (KiCad v2):

| Load | Current (worst case) |
|---|---|
| Display shield and backlight, to J10-2 | about 0.2 A |
| Amp's Vin pad, J2-7 (and R8, the GAIN resistor) | about 0.5 A at loud peaks |
| Color LEDs, J5 and J6 pins 6 and 7 (4 on at a time, measured 2026-12-06) | 0.28 A to 0.80 A |
| Option M jumpers JP2, JP4, JP6 (only if closed) | 0.014 A to 0.065 A |
| **Total, worst case** | **about 1.5 A** |

Capacitors on the fused 5 V: C1 (100 µF), C2 and C4 (10 µF), C9 (100 nF).

All eight ground pins are one net. Which ground serves each part is a layout choice.

### Setup and notes

- The Pi gets its own power from its micro-USB port. The board takes 5 V from the header (Pi-Pins 2 and 4).
- Use a supply of 2.5 A or better and a short, good cable. A Pi Zero draws 0.3 to 0.6 A through the same cable.
- No software setting is involved.

### Why these pins

- Pi-Pins 2 and 4 are the header's two 5 V pins. Both are used so the current is shared.
- Joining them before the fuse puts one fuse on the whole board's 5 V.
- The Pi's own power is **not** fused, so it keeps running if the board's fuse trips.

### Warnings

- **Pi-Pin 2 and Pi-Pin 4 are 5 V power. GPIO2 and GPIO4 are Pi-Pin 3 and Pi-Pin 7.** Never connect 5 V to any GPIO pin.
- The fuse does not protect the 3.3 V pins or the GPIO. The Pi limits those itself.
- A Pi 3 B's own fuse is bypassed by the header 5 V pins, and a Pi Zero has none. A fault on the board's 5 V is limited only by the wall supply and by the board's fuse.
- A resettable fuse holds less current when warm. Inside a case it may hold only 1.4 to 1.7 A against a 1.5 A worst case. See 4.7.
- In KiCad v2, Pi-Pin 1 feeds every 3.3 V part, and Pi-Pin 17 is unused.

---

## 3.2 Power button and power LED

### Wiring list

| Pi-Pin | GPIO | Connects to | Circuit |
|---|---|---|---|
| 5 | GPIO3 | R43 (100 Ω) in series, then SW1 pad 2 (the switch's common). C5 (100 nF) from the pin to ground, at the Pi end. D2 (ESD diode, uClamp3301H) from SW1 pad 2 to ground. | 4.2 |
| 29 | GPIO5 | R9 (330 Ω) in series, then the anode of D10 (power LED). D10 cathode to ground. D6 (ESD diode) on the anode. Direct drive only: the power LED has no Option M. | 4.3 |

**The power button's contact jumpers.** SW1 (E-Switch LC1258, momentary) is a two-way switch:
pad 2 is the common, pads 1 and 3 are the two contacts. One contact touches the common
at rest, the other while pressed. If both were grounded, GPIO3 would read low all the
time, pressed or not.

| Jumper | Joins | As made |
|---|---|---|
| JP1 | SW1 pad 1 to ground | Closed (bridged) |
| JP8 | SW1 pad 3 to ground | Open |

**Close exactly one of them: the one on the contact that touches the common while the
button is pressed.** Then GPIO3 is high at rest and low while pressed. Find it on the bench
with a meter on a loose switch (pad 2 to pad 1, then pad 2 to pad 3, pressed and released).
If it turns out to be pad 3, cut JP1 and close JP8.

### Setup and programming notes

- `config.txt` lines for board 9 (from the spec, **UNVERIFIED** until bench-tested):
  - `dtparam=i2c_arm=off`. This frees GPIO2 and GPIO3 from the hardware I²C block, so GPIO3 reads as a plain input.
  - `dtoverlay=gpio-led,gpio=5,label=panel_led,trigger=default-on`. This lights the power LED as soon as the kernel starts. The kernel turns it off at shutdown, so off means halted. (GPIO5 since 2026-12-14; it was GPIO16 before v2, then GPIO20.)
- Wake from halt is done by the Pi firmware. It needs no overlay and no software.
- **No pull-up setting is needed or wanted.** The Pi board already has a fixed 1.8 kΩ pull-up to 3.3 V on GPIO3.
- A small service running as root reads the button through `lgpio`, the way `src/beeper.py` does.
  - Only one process can hold a GPIO line, so the colorimeter app never claims GPIO3.
  - The service tells the app about short and long presses using signals SIGUSR1 (short) and SIGUSR2 (long).
- Press timing (in the spec, section 3.4):
  - Under 1 second is a short press.
  - 3 seconds or more is a long press.
  - 1 to 3 seconds does nothing.
  - Holding 8 seconds or more forces power off.
- Software changes the LED pattern through `/sys/class/leds/panel_led/`.
- **Do not use** these overlays:
  - `gpio-shutdown`: reports the button as a power key, so short and long presses cannot be told apart.
  - `gpio-key` for this button: same problem. It may also show up as a keyboard that `kb_reader.py` picks up.
  - `gpio-poweroff`: its README says it disables waking by GPIO3.
- Full software behavior, failure cases and bench checks: `main_board_9_spec.md` sections 3.4 to 3.9.

### Why these pins

- **GPIO3 (Pi-Pin 5)** is the only pin that can wake a halted Pi 3 or Zero 2 W. The requirement fixes the pin.
- **100 Ω, not 1 kΩ, in series.**
  - The series resistor and the Pi's 1.8 kΩ pull-up form a divider when the button is pressed.
  - With 1 kΩ, a pressed button leaves about 1.2 V on the pin. That is not a clean low.
  - With 100 Ω it leaves about 0.17 V.
- **LED on GPIO5 (Pi-Pin 29)** since 2026-12-14. Any free GPIO works for a light. It was on GPIO20 (Pi-Pin 38) until Bill moved it, because GPIO20 is an I²S pin the audio overlay might claim. Nothing in the board 9 settings uses GPIO5.
- **LED wired "high = on" (pin drives the LED anode, cathode to ground).** A low = on wiring would light the LED fully at boot, and a halted Pi would leave it lit.
- **GPIO5 starts with a pull-up at reset** (GPIO0 to GPIO8 do; the other LED pins start with a pull-down). From power-on until the kernel drives the pin, about 25 µA flows through the pull-up, R9 and the LED: (3.3 − about 2) V ÷ 50 kΩ. The LED may glow faintly in a dim room. Harmless. **UNVERIFIED:** whether it shows, and whether a halted Pi leaves the pin driven low or back on the pull-up.

### Warnings

- **Pi-Pin 5 is GPIO3. Pi-Pin 3 is GPIO2 (the backlight).** Do not mix them up.
- **Pi-Pin 29 is GPIO5 (the power LED). Pi-Pin 5 is GPIO3 (the power button).** Do not mix them up.
- Bench check (test T2 in `main_board_9v2_pin_check.md`): with everything loaded, `pinctrl get 5` shows an output driven high, and the LED stays lit while a sound plays.
- **Power button jumpers:** closing both JP1 and JP8 holds GPIO3 low all the time. Exactly one must be closed.
- GPIO3 wake-from-halt is confirmed for the Zero 2 W and Pi 3 only by documentation. **Bench check 1 in the spec must be run** on each board type. On the original **Zero W it is not confirmed.**
- Static damage at GPIO3 is worse than at other pins, because it is also the wake-up pin. The 100 Ω, the 100 nF and the ESD diode (4.2) matter here.
- **The press that boots the Pi is not a command.** The button may still be held when the service starts. The service ignores any press that began before it started and waits to see one release.
- If the app is stuck, the service waits 5 seconds for the app to confirm a press. With no answer, a long press shuts the Pi down.
- If the whole operating system is frozen, no button press helps. Only a hardware reset on the Pi's **RUN pads** does. Those pads are not on the 40-pin header. Plan a small recessed button, separate from the power button. Where the RUN pads are on each Pi model: not yet checked.
- One LED cannot show "halted" and "unplugged" apart. An optional second LED from 3.3 V through a resistor would stay lit while halted.
- An illuminated pushbutton must be rated for 3.3 V and have no built-in resistor. Parts made for 5 V or 12 V are dim at 3.3 V.
- The power LED's overlay line differs between the design file (`default-state=on`) and the spec (`trigger=default-on`). This guide uses the spec's. **UNVERIFIED.**
- The 8-second forced power-off may leave a half-written capture file. It is the last resort.

---

## 3.3 Touch I²C and touch interrupt

The touch controller is on the Adafruit 1651 display shield. It is a TSC2007 at I²C address 0x48.

### Wiring list

| Pi-Pin | GPIO | Connects to | Circuit |
|---|---|---|---|
| 7 | GPIO4 | R29 (33 Ω) in series, then J7-1 (TSIRQ, touch interrupt) | 4.5 |
| 33 | GPIO13 | R22 (33 Ω) in series, then J9-8 (SDA, data) | 4.4, 4.5 |
| 37 | GPIO26 | R24 (33 Ω) in series, then J9-9 (SCL, clock) | 4.4, 4.5 |

### Setup and programming notes

- `config.txt` (from the spec, **UNVERIFIED**):
  - `dtparam=i2c_arm=off`
  - `dtoverlay=i2c-gpio,bus=3,i2c_gpio_sda=13,i2c_gpio_scl=26,i2c_gpio_delay_us=2`
- This makes a software I²C bus, `/dev/i2c-3`, at about 100 kHz.
- Check: `i2cdetect -y 3` should show `48`.
- Shield jumpers: the TSIRQ jumper must be **closed**.
- **Software changes when board 9 exists** (spec section 3.8): the bus number is 1 on cal8 and 3 on board 9 (`src/tsc2007.py`, `src/startup_checks.py` `BUS_NODES`, `provisioning/deploy/commissioning_status.sh`, `provisioning/deploy/verify_peripherals.sh`, `docs/commissioning/02_peripherals.md`). Choose per board; do not overwrite cal8's values.

### Why these pins

- The power button needs GPIO3, which is the hardware I²C clock. So touch moved to a software bus.
- A software bus can use any two free GPIOs. GPIO13 (Pi-Pin 33) and GPIO26 (Pi-Pin 37) were free and on the same (odd) side as the display connector wires.
- TSIRQ is any free GPIO. GPIO4 (Pi-Pin 7) was used. The `w1-gpio` overlay defaults to GPIO4, so 1-Wire had to be told a different pin (3.6).

### Warnings

- **"Bus 3" is only the Linux name of the software bus.** It has nothing to do with Pi-Pin 3 or GPIO3.
- **Add no pull-ups on the main board.** The 1651 shield already has 4.7 kΩ on SDA and SCL. If you add chips later, keep the combined pull-up above about 1.5 kΩ.
- Keep the 33 Ω series resistors on both wires, as on cal8b.
- 3.3 V only on this bus.
- Software I²C uses processor time. It should be tested on a Zero W, the slowest board.
- There is **no free pair** of GPIOs for a second I²C bus.

---

## 3.4 Display: SPI0 and control wires

The display is an ILI9341 on the Adafruit 1651 shield (Arduino Uno footprint). It plugs into the three sockets J10, J7 and J9 (formerly Ja, Jb, Jc).

### Wiring list, in Pi-Pin order

| Pi-Pin | GPIO | Connects to | Circuit |
|---|---|---|---|
| 3 | GPIO2 | R18 (33 Ω) in series, then J7-2 (LITE, backlight on/off) | 4.5 |
| 19 | GPIO10 | R27 (33 Ω) in series, then J9-3 (MOSI). Also U2-14 (see 3.5). | 4.5 |
| 21 | GPIO9 | R26 (33 Ω) in series, then J9-4 (MISO). One place only. | 4.5 |
| 23 | GPIO11 | R25 (33 Ω) in series, then J9-5 (SCLK). Also U2-11 (see 3.5). | 4.5 |
| 24 | GPIO8 | R35 (33 Ω) in series, then J9-2 (TFT CS, chip select, CE0) | 4.5 |
| 31 | GPIO6 | R20 (33 Ω) in series, then J9-1 (TFT DC, data/command) | 4.5 |
| 32 | GPIO12 | R45 (33 Ω) in series, then J10-4 (/RESET) | 4.5 |

### The shield side: sockets J10, J7, J9

| Socket pin | Was | Shield signal | From Pi-Pin | GPIO | Note |
|---|---|---|---|---|---|
| J10-1 | Ja-1 | GND | any ground | none | Ground |
| J10-2 | Ja-2 | 5 V (Vin) | fused 5 V node | none | From Pi-Pins 2 and 4 joined (see 3.1) |
| J10-3 | Ja-3 | Not connected | | | |
| J10-4 | Ja-4 | /RESET | 32 | GPIO12 | **UNVERIFIED:** whether the header's RESET reaches the display chip's reset. Check with a meter on the shield. |
| J7-1 | Jb-1 | TSIRQ (shield D2) | 7 | GPIO4 | Needs the TSIRQ jumper closed |
| J7-2 | Jb-2 | LITE (shield D3) | 3 | GPIO2 | On/off only. LITE/#3 jumper must be closed. D3 drives the backlight switch; on = high. The shield pulls D3 up to its 3.3 V logic supply (measured 3.3 V, bench 2026-12-15). |
| J7-3 | Jb-3 | SD-card CS (shield D4) | none | none | **Not connected to the Pi.** The optional 10 kΩ pull-up pad of earlier drafts is not on the v2 board. Do not put an SD card in the shield. (KiCad net name: "D4-SC CS".) |
| J9-1 | Jc-1 | TFT DC (shield D9) | 31 | GPIO6 | |
| J9-2 | Jc-2 | TFT CS (shield D10) | 24 | GPIO8 | CE0 |
| J9-3 | Jc-3 | MOSI (shield D11) | 19 | GPIO10 | |
| J9-4 | Jc-4 | MISO (shield D12) | 21 | GPIO9 | |
| J9-5 | Jc-5 | SCLK (shield D13) | 23 | GPIO11 | |
| J9-6 | Jc-6 | GND | any ground | none | Ground |
| J9-7 | Jc-7 | Not connected | | | |
| J9-8 | Jc-8 | I²C SDA | 33 | GPIO13 | See 3.3. No pull-up on the main board. |
| J9-9 | Jc-9 | I²C SCL | 37 | GPIO26 | See 3.3 |
| J9-10 | Jc-10 | Not connected | | | |

**Shield jumpers** (unchanged from cal8, plus LITE):
- VddIO on **3V**.
- TSIRQ, SI/11, SO/12 and SCK/13 **closed**.
- LITE/#3 **closed** (new on board 9).

### Setup and programming notes

- SPI0 needs the `spi0-2cs` overlay (or equivalent) so there are two device files: spidev0.0 for the display (CE0) and spidev0.1 for the 595 (CE1). **UNVERIFIED:** the overlay's exact options.
- The backlight (GPIO2) is a plain output set by software. No PWM, so no dimming.
- Display reset (GPIO12) is a plain GPIO output. It must be set before any SPI traffic.
- Display DC (GPIO6) is a plain GPIO output.

### Why these pins

- SPI0 has one fixed set of pins on the header, so MOSI, MISO, SCLK and CE0 had no alternative. SPI1 is not available because the I²S audio takes GPIO18, GPIO19 and GPIO21.
- DC, reset and backlight are plain outputs, so any free GPIO works. GPIO6, GPIO12 and GPIO2 were free and on the right side for the connectors.
- A 595 could switch the backlight, but GPIO2 was free. Reset stays on a real GPIO because it is needed before any SPI traffic.
- The 33 Ω resistor on every signal line follows cal8.

### Warnings

- **Pi-Pin 3 is GPIO2 (backlight).** Pi-Pin 5 is GPIO3 (power button). J7-3 is a socket pin, not Pi-Pin 3.
- **Checked on the bench (2026-12-15):** the backlight is on when LITE (D3) is high. With only 5 V and GND connected, the shield's D3 reads 3.3 V: its default-on pull-up goes to the 3.3 V logic supply (VddIO jumper on 3V), not to 5 V, so Pi-Pin 3 is safe. GPIO2's 1.8 kΩ pull-up on the Pi board also holds it high, so the backlight is on from power-up until software drives Pi-Pin 3 low.
- **Backlight off after shutdown is a software job.** A pulldown on LITE would have to beat two pull-ups (the Pi's 1.8 kΩ and the shield's own), so it would be a few hundred ohms: not worth it. Instead, drive Pi-Pin 3 low before the halt; the pin is expected to keep that level while the Pi is halted (check in bench test W).
- **UNVERIFIED:** whether J10-4 really resets the display chip.
- J7-3 (SD-card CS) is **not connected**. On cal8 it was GPIO5. An SD card in the shield would see a floating chip select.
- The 595 shares SPI0 (3.5). Display writes also clock data into the 595. That data is never latched. **UNVERIFIED** on a bench.
- Any other chip that shares SPI0 must let go of MISO when not selected.

---

## 3.5 Color LED driver (one 74HC595, U2)

The 595 is a shift register: it takes 8 bits of data and holds them on 8 output pins.
Seven outputs switch the seven color LEDs (each through a MOSFET). One output is spare.

### Wiring list, Pi side

| Pi-Pin | GPIO | Connects to | Circuit |
|---|---|---|---|
| 19 | GPIO10 | R27 (33 Ω), then U2-14 (SER, serial data in). Shared with the display (J9-3). | |
| 22 | GPIO25 | R38 (33 Ω), then U2-13 (/OE, output enable). R49, 4.7 kΩ pull-up to 3.3 V on the U2 side of R38. **KiCad gives R49 470 Ω (2026-12-14, 22:28): change it to 4.7 kΩ.** | 4.4 |
| 23 | GPIO11 | R25 (33 Ω), then U2-11 (SRCLK, shift clock). Shared with the display (J9-5). | |
| 26 | GPIO7 | R40 (33 Ω), then U2-12 (RCLK, latch). This is SPI0 CE1. | |

### Wiring list, U2 side

U2-N are pin numbers of the 74HC595 chip, **not** Pi-Pin numbers.
"Datasheet name" is the name used in `PartDataSheets/74HC_HCT595.pdf`.

| U2 pin | Name here | Datasheet name | Connects to | Circuit |
|---|---|---|---|---|
| U2-1 | QB | Q1 | Color LED 2 gate resistor | 4.1 |
| U2-2 | QC | Q2 | Color LED 3 gate resistor | 4.1 |
| U2-3 | QD | Q3 | Color LED 4 gate resistor | 4.1 |
| U2-4 | QE | Q4 | Color LED 5 gate resistor | 4.1 |
| U2-5 | QF | Q5 | Color LED 6 gate resistor | 4.1 |
| U2-6 | QG | Q6 | Color LED 7 gate resistor | 4.1 |
| U2-7 | QH | Q7 | **Spare** (output 8) | |
| U2-8 | GND | GND | Ground | |
| U2-9 | QH' (serial out) | Q7S | Not connected | |
| U2-10 | /SRCLR (clear, active low) | MR | 3.3 V directly. No GPIO. | |
| U2-11 | SRCLK (shift clock) | SHCP | Pi-Pin 23 (GPIO11) | |
| U2-12 | RCLK (latch) | STCP | Pi-Pin 26 (GPIO7, CE1) | |
| U2-13 | /OE (output enable, active low) | OE | Pi-Pin 22 (GPIO25), 4.7 kΩ pull-up to 3.3 V | 4.4 |
| U2-14 | SER (serial data in) | DS | Pi-Pin 19 (GPIO10) | |
| U2-15 | QA | Q0 | Color LED 1 gate resistor | 4.1 |
| U2-16 | VCC | VCC | 3.3 V, with 100 nF (C3) to ground at the pin | 4.5 |

The gate resistors are Rg1, Rg2, Rg3, R54, R55, R56, R57 (color LEDs 1 to 7, 470 Ω each; R55 was Rg5),
the bleeders R61 to R67 (10 kΩ), and the MOSFETs Q1 to Q7.

### Setup and programming notes

- Each update is **one complete 8-bit write** on CE1 (spidev0.1).
- The output number is the bit number in the 8-bit word.
- Write the 595 at **4 MHz or less.** The chip is rated 20 to 30 MHz at 3.3 V.
- The outputs change **only when U2-12 (RCLK) rises.** That happens when CE1 goes high at the end of a transfer on CE1.
- Display writes use CE0. CE1 stays high, so they never latch.
- **Boot order** (checked against the datasheet):
  1. /OE is high (the 4.7 kΩ pull-up). All outputs are off. The stored data is untouched.
  2. Software writes zeros to the 595 and latches them.
  3. Software drives GPIO25 low. The outputs are now live.
- The `spi0-2cs` overlay must provide spidev0.1.

### Why these pins

- **SPI0 shared with the display (decision 5, still to be confirmed).** There is no spare GPIO for a separate bus. A separate software bus needs three more GPIOs. The old option is in `main_board_9_deprecated_options.md`, D3.
- **CE1 as the latch.** The latch needs a wire that rises at the end of a transfer. CE1 does exactly that.
- **/OE on a GPIO.** U2-10 (/SRCLR) clears only the shift register, not the stored outputs, so it cannot stop a flash of light at power-up. /OE can.
- **4.7 kΩ, not 10 kΩ, on /OE.** The Pi's GPIO25 has a pull-down at reset. 4.7 kΩ wins that contest by a bigger margin. The numbers are in part 4, section 4.4.
- **U2-10 tied to 3.3 V.** No GPIO is spent on it.
- **MOSFETs on every color LED.** A 74HC595 output can supply only about 6 mA, far too little.
- **7 color LEDs, 1 spare.** cal8 had 10 color channels. Whether board 9 needs 7 or 8 is open.
- **The amp's mute (Amp SD) cannot go on the 595.** The kernel's audio overlay needs a real GPIO.

### Warnings

- **U2-10 is not Pi-Pin 10.** U2-10 (/SRCLR) is tied to 3.3 V. Pi-Pin 10 (GPIO15) is the spare GPIO. The same goes for U2-11, U2-12, U2-13 and U2-14 against Pi-Pins 11 to 14.
- **UNVERIFIED:** that display writes never change an LED.
- **UNVERIFIED:** that the latch edge arrives after the last clock edge.
- The display's clock also reaches U2-11 (SRCLK) at the display's speed, which may be faster than the 595's 4 MHz limit. Nothing is latched then, so only the shifted-in bits are junk. **This is my inference, not in the source files.** Include it in the bench test.
- Color LED count (7 or 8) is open.
- The gate resistors and the part that carries the LED current are in 4.1. Each MOSFET drain goes straight to J5 and J6, so any current-limiting resistor for a color LED is on the light board, not the main board.
- **Fit the /OE pull-up at 4.7 kΩ** (R49; 470 Ω would make GPIO25 sink 6.6 mA whenever the LEDs are enabled). Without it, GPIO25's reset pull-down enables the outputs while the latch holds random data, and color LEDs can light during boot.

---

## 3.6 1-Wire temperature sensors

All sensors are powered from 3.3 V. No parasite power.

### Wiring list

| Pi-Pin | GPIO | Connects to | Circuit |
|---|---|---|---|
| 11 | GPIO17 | R28 (100 Ω) in series, then the 1-Wire node. On the far side of R28: R1 (4.7 kΩ) pull-up to 3.3 V and D1 (ESD diode) to ground. | 4.6 |

**Where the 1-Wire node goes** (KiCad v2; replaces the GX12 connector of earlier drafts):

| Part | Pin 1 | Pin 2 | Pin 3 |
|---|---|---|---|
| U4 (DS18B20, on the board) | Ground | DATA | +3.3 V |
| J4 (screw terminal, external sensors) | Ground | DATA | +3.3 V |
| J5, J6 (light-board connectors) | Ground | DATA | +3.3 V |

J5 and J6 have 12 pins. Pins 1 to 3 carry 1-Wire as above; the rest are color LEDs and +5 V.

### Setup and programming notes

- `config.txt`: `dtoverlay=w1-gpio,gpiopin=17` (**UNVERIFIED** until tested).
- The overlay's own default is GPIO4. That is TSIRQ on board 9, so the pin **must** be given.
- Sensor driver in the code: `src/DS18B20.py`.

### Why these pins

- 1-Wire works on any free GPIO. GPIO17 (Pi-Pin 11) was free and on the right side.
- Everything on 3.3 V, so the 4.7 kΩ pull-up goes to 3.3 V and nothing needs 5 V.
- U4 on the board gives a sensor reading without any cable.

### Warnings

- **A reversed wire can destroy a DS18B20 sensor.** The screw terminal J4 is not keyed. Mark pin 1 (ground) on the silkscreen and check each sensor's wire colors before tightening.
- On cal8b, 1-Wire was on GPIO16 (Pi-Pin 36). On board 9, GPIO16 is indicator LED 3. Old configuration lines will be wrong.
- On cal8b, GPIO17 (Pi-Pin 11) was the display reset. On board 9 it is 1-Wire.
- The ESD diode adds capacitance, and a long cable adds its own. Prefer a diode under about 50 pF. **The uClamp3301H suits this line:** 14 pF at 3.3 V (30 pF maximum at 0 V) and 0.5 µA maximum leakage at 3.3 V (datasheet `PartDataSheets/uClamp3301H.pdf`). If D1 is fitted with it, this item is closed.
- Diode leakage must be under 2 µA at 3.3 V so the 4.7 kΩ pull-up still holds the line high.
- D1 is the only ESD diode on the 1-Wire node. It serves J4, J5 and J6 together.

---

## 3.7 Audio (Adafruit 3006 MAX98357A amplifier)

### Wiring list, in J2 order

The amp plugs into J2, a 7-pin socket. In KiCad v2:

| J2 pin | Amp pad | Connects to | Circuit |
|---|---|---|---|
| J2-1 | LRC (left/right clock) | R34 (33 Ω), then Pi-Pin 35 (GPIO19) | 4.5 |
| J2-2 | BCLK (bit clock) | R39 (33 Ω), then Pi-Pin 12 (GPIO18) | 4.5 |
| J2-3 | DIN (data) | R42 (33 Ω), then Pi-Pin 40 (GPIO21) | 4.5 |
| J2-4 | GAIN | R8 (100 kΩ) to fused 5 V: gives 3 dB. Other values can be fitted. | |
| J2-5 | SD (mute). High = on. | R44 (33 Ω), then Pi-Pin 8 (GPIO14) | 4.4 |
| J2-6 | GND | Ground | |
| J2-7 | Vin | Fused 5 V (Pi-Pins 2 and 4 joined, then F1). C1 (100 µF), C2 and C4 (10 µF) are on this node. | 4.5, 4.7 |

The speaker connects to the amp's own terminal block: + red, − black. Nothing on the main board.

**Check before plugging in:** this pin order is the order Adafruit prints on the 3006 board,
as far as I know. **Confirm against the silkscreen.** A wrong order could put 5 V on a Pi pin.

### Setup and programming notes

- `config.txt`: `dtoverlay=max98357a,sdmode-pin=14` for the mute. **UNVERIFIED:** the parameter name, and its default pin. I believe the default is GPIO4, which is TSIRQ on board 9, so the pin must be given. Check `/boot/firmware/overlays/README` on the Pi.
- The mute keeps the amp quiet between sounds. It removes idle hiss and start-up pops.
- **Send the same sound on both channels.** With the mute pin driven at 3.3 V, the amp plays only the Left channel. Never send a sound on the Right channel only.
- Pre-build the beep sounds at start-up. This matters most on a Zero W.
- Keep the software volume low. The amp can give 1.8 W at 5 V. The speaker is rated 1 W normal and 1.2 W maximum.
- Power-cycle the amp after changing the GAIN wiring.

**How the SD pad reads its voltage** (Adafruit 3006 page, read 2026-12-02):

| Voltage on Amp SD | Result |
|---|---|
| Under 0.16 V | Shut down |
| 0.16 to 0.77 V | Left and Right mixed ((L+R)/2) |
| 0.77 to 1.4 V | Right only |
| Above 1.4 V | Left only |

The amp board has a 1 MΩ resistor from SD to Vin and an internal 100 kΩ pull-down. At 5 V that gives about 0.45 V, the mixed mode.

### Why these pins

- **I²S has no alternative pins.** On this header it exists only on GPIO18, GPIO19 and GPIO21.
- **The mute can be any GPIO.** GPIO14 (Pi-Pin 8) was free, on the even row near the other amp pins.
- **Amp 5 V and ground.** The 5 V comes from the fused 5 V node (Pi-Pins 2 and 4 joined, see 3.1). Ground is the board's ground net.

### Warnings

- **Never connect either speaker wire to ground.** The amp's output is a bridge. Neither speaker wire may touch ground.
- **Pi-Pin 4 is 5 V. GPIO4 is Pi-Pin 7 (TSIRQ).**
- **Pi-Pin 12 is GPIO18. GPIO12 is Pi-Pin 32 (display reset).**
- **UNVERIFIED:** the amp's state at boot. GPIO14 starts as pull-down. With the amp's resistors, SD then sits near the 0.16 V shutdown threshold. Listen on a bench.
  - If it matters, a pull-down of about 2 kΩ on SD forces shutdown. It costs about 1.7 mA when the GPIO drives high.
- GPIO14 and GPIO15 are serial-port pins. The serial console must stay off.
- **Not confirmed:** the amp board's header order (against J2), the "+" and "−" labels, and the on-board GAIN resistor values. Read the silkscreen.
- The 1-W speaker and the amp's boot state are covered by the bench test in `main_board_9v2_pin_check.md`, section 5.
- Keep BCLK short, next to a ground. Run the speaker leads as a twisted pair, away from the display and touch wires.
- The audio jack on a Pi 3 cannot feed this amp.
- The original Pi 1 Model B (26-pin header) is not supported.

---

## 3.8 Panel buttons 1 and 2

Each is a plain push switch on the main board (SW2, SW3) that connects its wire to ground when pressed.
**Button 3 was dropped in v2** (confirmed 2026-12-14). Its pin, GPIO5 (Pi-Pin 29), now drives the power LED.

### Wiring list

| Pi-Pin | GPIO | Connects to | Circuit |
|---|---|---|---|
| 13 | GPIO27 | R37 (100 Ω) in series, then SW2 (button 1), then ground. C6 (100 nF) from the pin to ground at the Pi end. D3 (ESD diode, uClamp3301H) on the switch side. | 4.2 |
| 15 | GPIO22 | R36 (100 Ω), SW3 (button 2), C7 (100 nF), D4 (ESD, uClamp3301H). Same circuit. | 4.2 |

### Setup and programming notes

- Each button uses the **Pi's internal pull-up** (about 50 kΩ), turned on by software. No resistor on the board.
- **Turn the pull-up on early.**
  - GPIO27 and GPIO22 start as pull-**down** at reset, so they read low, which looks like a pressed button.
  - Preferred fix: a `config.txt` line `gpio=27,22=ip,pu` (input, pull-up). The firmware applies it before Linux starts. **UNVERIFIED:** check the syntax on a Pi.
  - If the `gpio-key` overlay is used, it sets its own pull-up.
  - Check after boot: `pinctrl get 27` should show `hi` with the button released. Do the same for GPIO22.
- Ignore button input until the pull-up is set.
- **Debounce in software**, about 20 to 50 ms. The 100 Ω and 100 nF filter does not debounce.
- Ways to read the buttons:
  - **Edge callbacks into a queue** (`lgpio`, as `src/beeper.py` does). Never misses a tap. **Recommended.**
  - **`gpio-key` overlay.** The kernel turns each button into a keyboard event, with debounce built in. Fits only if the app reads keyboard events (`kb_reader.py`, not yet checked). **Never give either button the power key code.**
  - **Polling in the main loop.** Simplest, but a tap can be missed if the loop is busy.

### Why these pins

- The pins are ordinary GPIOs, easily swapped.
- The internal pull-up needs no extra parts.

### Warnings

- **Pi-Pin 5 is GPIO3 (the power button). GPIO5 is Pi-Pin 29 (the power LED).** Do not mix them up.
- With a weak (50 kΩ) pull-up, a released button's line rises slowly: about 2.5 ms to reach a clear high. The power button's strong 1.8 kΩ pull-up takes about 0.1 ms.
- Buttons 1 and 2 do **not** wake a halted Pi.

---

## 3.9 Panel indicator LEDs 1 to 3

The power LED has its own section (3.2). It is wired like these, but has no Option M.
**Renumbered in v2:** LED 1 is now GPIO23, LED 3 is now GPIO16, and the power LED went to GPIO20 and then to GPIO5 (GPIO20 is now spare).

### Wiring list

| Pi-Pin | GPIO | LED | Direct drive (330 Ω) | Option M gate (470 Ω), MOSFET, drain resistor | Circuit |
|---|---|---|---|---|---|
| 16 | GPIO23 | Indicator LED 1 (D12) | R10 | R50, Q8, R2 (470 Ω) | 4.3, 4.1 |
| 18 | GPIO24 | Indicator LED 2 (D13) | R11 | R58, Q11, R3 (1.5 kΩ) | 4.3, 4.1 |
| 36 | GPIO16 | Indicator LED 3 (D14) | R12 | R59, Q9, R4 (470 Ω) | 4.3, 4.1 |

Each LED has an ESD diode on its anode (D7, D8, D9) and on its cathode (D11, D15, D16).
Solder jumpers pick the drive (part 4, section 4.1):

| LED | Anode to +5 V (Option M) | Cathode to ground (direct) |
|---|---|---|
| LED 1 | JP2 | JP3 |
| LED 2 | JP4 | JP5 |
| LED 3 | JP6 | JP7 |

All six jumpers are open as made. **Direct drive:** close JP3, JP5, JP7. **Option M:** close
JP2, JP4, JP6, and leave R10, R11, R12 off.

### Setup and programming notes

- Each is a plain GPIO output. **High = on**, with either drive.
- Direct drive: about 2 mA (blue) to 4 mA (red) at 330 Ω. The Pi's default pin strength is 8 mA, so no configuration is needed.
- The Pi sets GPIO9 to GPIO27 to pull-down at reset, so these LEDs should stay off during boot. **UNVERIFIED** on a bench.
- No special overlay. (The power LED is the one that uses `gpio-led`.)

### Why these pins

- Any free GPIO works for an LED.
- **Direct drive from 3.3 V** is the default. It needs the fewest parts. A bench test showed a blue LED lights well from 3.3 V.
- **Option M** (MOSFETs from 5 V) is on the board, chosen by jumpers. It uses the same GPIOs.
- The 330 Ω resistor is next to the Pi pin, so a short to ground passes only 10 mA.

### Warnings

- **Option M and R10, R11, R12.** With an anode jumper closed, the anode sits at 5 V, and the 330 Ω still joins it to the GPIO. That pushes about 5 mA into a 3.3 V pin. **Leave R10, R11, R12 off in Option M.** Never close an anode jumper (JP2, JP4, JP6) and a cathode jumper (JP3, JP5, JP7) of the same LED together: that puts 5 V straight across the LED.
- **ESD diode voltage.** In Option M, D7, D8, D9 (anodes) and D11, D15, D16 (cathodes) see up to 5 V, so they must be **5 V parts**. A 3.3 V part (uClamp3301H, which starts to conduct at 3.5 V) would conduct. With direct drive only, the 3.3 V part is right for D7, D8, D9, and D11, D15, D16 sit at ground through their jumpers.
- The LEDs poke out through the case, so a person can touch the lens. A grounded copper strip around the lenses is the first layer of protection. See 4.3.
- **UNVERIFIED:** only one LED type (an Inland blue) has been bench-measured. Check each LED type you actually use at 330 Ω.
- The four panel LEDs together draw at most 4 × 8 mA = 32 mA, under the roughly 50 mA group limit for the Pi's pins.
- **Pi-Pin 16 is GPIO23. GPIO16 is Pi-Pin 36 (indicator LED 3).** Pi-Pin 18 is GPIO24 and GPIO18 is Pi-Pin 12 (I²S BCLK). Take care.

---

## 3.10 Reserved and spare pins, and adding something new

### Wiring list

| Pi-Pin | GPIO | Status |
|---|---|---|
| 10 | GPIO15 | **Spare.** Not connected. A serial pin; the serial console stays off. |
| 38 | GPIO20 | **Spare.** Not connected. The I²S data-input pin: check that the audio overlay leaves it free (`pinctrl get 20`) before using it. |
| 27 | GPIO0 | **Reserved** for the Pi's ID chip. No hole; that socket is pulled from the header. |
| 28 | GPIO1 | **Reserved** for the Pi's ID chip. No hole; that socket is pulled from the header. |
| (U2-7) | (595 output 8) | **Spare** output on the 595. Not a Pi pin. |

The spare GPIOs have no pads on the v2 board. Using one later means a wire to the header.

### Adding another SPI chip

- Use the display's bus (SPI0: Pi-Pins 19, 21, 23).
- A spare GPIO (GPIO15 or GPIO20) can be a GPIO chip select.
- The new chip must let go of MISO (Pi-Pin 21) when not selected.
- It must work with the clock speed and mode the display uses.
- **UNVERIFIED:** the overlay name and options for GPIO chip selects on SPI0.

### Adding another I²C chip

- I²C chips have addresses, like the touch chip's 0x48. Put new chips on the same two wires (Pi-Pin 33, Pi-Pin 37).
- Two chips with the same address cannot share a bus. Change an address jumper, add an I²C multiplexer, or use a second software bus on the two spare GPIOs (GPIO15 and GPIO20).
- 3.3 V only. Keep the bus at about 100 kHz.

---

## 3.11 Other notes

- **RUN reset button:** the RUN pads are not on the 40-pin header. Plan pads for a recessed button on the board.
- **No panel connector in v2.** The power button, both buttons, the power LED and the three indicator LEDs are on the main board.
- **Zero W:** needs a soldered header. Wake-from-halt on GPIO3 is not confirmed for it. The software I²C and the shared SPI0 are the items most likely to feel slow on it.
- **Not yet checked against sources:**
  - SPI0 CE1 as a latch for a 595 (timing and overlay setup).
  - The `spi0-2cs` overlay options, and GPIO chip selects on SPI0.
  - The `sdmode-pin` parameter name and default pin on the `max98357a` overlay.
  - Whether the audio overlay takes GPIO20 (now spare; matters only if it is used later).
  - `lgpio` debounce calls, and the `gpio-key` overlay.
  - Whether `kb_reader.py` reads the events a `gpio-key` button would send.
  - The `config.txt` handling of SPI0 chip selects (GPIO7 was a direct LED pin on cal8b).
  - Which pins the Pi 3 uses for its internal Bluetooth (believed not the header).
