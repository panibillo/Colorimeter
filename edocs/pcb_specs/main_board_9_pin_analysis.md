# Main board 9: pin use analysis

**Status:** planning, 2026-11-29. Not built, not bench-tested.
**Superseded 2026-12-07:** the pin assignments, the one-595 decision, the panel LED
drive, the 5 V fuse and the 1-Wire connector now live in
`main_board_9_design.md`. Where this file disagrees (pin table, section 2), the
design file wins. The footnotes below were updated to match it.
**Pi boards (interchangeable):** Zero W (slow backup), Zero 2 W, Pi 3 B. All
three have the same 40-pin header for the pins used here.
**Companion files:** `main_board_9_spec.md` (power button, touch I²C),
`audio_pin_analysis.md` (I²S amp). This file replaces the audio file's
suggestion to put the LED driver on GPIO5 and GPIO2; see section 4.

## How to read the numbers

- **Pin N** = the physical position on the 40-pin header (1 to 40). Use this
  for the PCB. Odd pins are on the inside row, even pins on the outside row.
- **GPION** = the chip's signal number (BCM number). Use this in code and
  `config.txt`. It is a different number: for example **pin 5 is GPIO3**, and
  **pin 3 is GPIO2**.
- In prose this file always writes them as "pin 5" (physical) and "GPIO3" (code),
  never a bare number.

Group letters used in the table and text:

| Letter | Group | Letter | Group |
|---|---|---|---|
| **P** | Power button and power LED | **B** | Buttons for the app |
| **D** | Display (SPI0) | **W** | 1-Wire temperature |
| **T** | Touch and I²C | **X** | Other chips (extra SPI or I²C) |
| **L** | LED driver (two 74HC595) | **S** | Spare |
| **A** | Audio (I²S amp) | **E** | Reserved, do not use |
| **V** | 3.3 V or 5 V rail | **G** | Ground |

---

## 1. Fixed facts that shape everything

1. **I²S audio can only use GPIO18, GPIO19 and GPIO21** (pins 12, 35, 40). That
   takes away SPI1, which cal8b used for the LED driver (GPIO21 was its clock).
2. **The power button must be GPIO3** (pin 5), the only pin that can wake a
   halted Pi 3 or Zero 2 W.
3. **Hardware I²C exists only on GPIO2 and GPIO3** on these Pis. GPIO3 is the
   button, so touch uses a software (bit-banged) I²C bus on other pins.
4. **GPIO0 and GPIO1** (pins 27, 28) are the ID EEPROM pins. Never use them.
5. **GPIO14 and GPIO15** (pins 8, 10) are the serial port. Usable only if the
   serial console stays off, so they rank last.

---

## 2. Recommended pin set, by function

### P. Power button and power LED
| Signal | Pin | GPIO |
|---|---|---|
| Power button (to GND) | 5 | GPIO3 |
| Power LED | 37 | GPIO26 |
| Ground for the panel | 6 (next to the button), 39 (next to the LED) | n/a |

Options: none for the button. The LED can use any free GPIO, but it must be a
real GPIO (not a 595 output), because it has to light during boot.

### D. Display (ILI9341, SPI0)
| Signal | Pin | GPIO |
|---|---|---|
| MOSI | 19 | GPIO10 |
| MISO | 21 | GPIO9 |
| SCLK | 23 | GPIO11 |
| CE0 (chip select) | 24 | GPIO8 |
| DC | 31 | GPIO6 |
| RST | 11 | GPIO17 |
| Backlight (hardware PWM) | 33 | GPIO13 |

**Backlight:** you proposed driving it from a 595. A 595 output can only switch
on and off, so it cannot dim. Recommended: keep the backlight on GPIO13 (pin 33)
so it can dim. Option: put it on a 595 output for on/off only, and free pin 33.
**RST:** keep on a real GPIO. It is needed before any SPI traffic.

### T. Touch and I²C
| Signal | Pin | GPIO |
|---|---|---|
| SDA (software I²C, bus 3) | 15 | GPIO22 |
| SCL (software I²C, bus 3) | 13 | GPIO27 |
| TSIRQ (touch interrupt) | 7 | GPIO4 |

Options: SDA and SCL can be any two free GPIOs (`i2c-gpio` overlay). A
hardware-I²C variant is in column C of the table (it loses the button's
wake-up, so rank it last).

### L. LED driver: two 74HC595 (16 outputs)
**Recommended: share SPI0 with the display.** The 595s use the display's clock
and data lines, and the latch is SPI0's second chip select.

| Signal | Pin | GPIO |
|---|---|---|
| 595 SRCLK (clock) | 23 | GPIO11 (shared with display) |
| 595 SER (data) | 19 | GPIO10 (shared with display) |
| 595 RCLK (latch) | 26 | GPIO7 (SPI0 CE1) |
| 595 /OE (output enable, low = on) | 38 | GPIO20 |

How it works: the 595 only changes its outputs when RCLK rises. CE1 rises
at the end of each transfer to the 595s, which does exactly that. When the
display is written, CE1 stays high, so the 595s' outputs do not move. The
display's data does get shifted into the 595s, but it is overwritten by the
next full 16-bit write before anything is latched. This is safe only if every
595 update is a single, complete 16-bit transfer (it is, with the kernel SPI
driver).

**/OE:** pull it up to 3.3 V with 10 kΩ. The 595s power up with random contents,
and this keeps all outputs off until software writes zeros and then pulls
GPIO20 low. It prevents a random flash of LEDs at power-up. Keep the bleed
resistors on the MOSFET gates as well, so the LEDs stay off while the 595s are
disabled.

**Option B: separate, software-timed bus (`spi-gpio` overlay).** Use three
free GPIOs, for example SCLK = GPIO23 (pin 16), SER = GPIO24 (pin 18), RCLK =
GPIO25 (pin 22), with /OE still on a GPIO. It is slower and uses some CPU
(noticeable only on a Zero W), but it is independent of the display, and it
leaves SPI0 CE1 free for another chip. See column B.

**Safety net for a short schedule:** put 0 Ω resistor (or solder-jumper) pads on
the three 595 input nets so each can go to either the shared-SPI0 pin or the
Option B pin. Then the choice can be made on the bench, not at layout time.

**595 output budget (16):**

| Outputs | Use |
|---|---|
| 7 | Color LEDs (through MOSFETs) |
| 4 | Indicator LEDs (a 330 Ω to 1 kΩ resistor each is enough for a few mA) |
| 1 | Backlight on/off (only if you drop the PWM option) |
| 4 to 5 | Spare: sensor power enables, extra relays or LEDs |

A 74HC595 can supply about 6 mA per output and about 70 mA per chip, so
indicators go straight on the outputs and the color LEDs need the MOSFETs.
**The amp's mute pin cannot go on a 595.** The kernel's audio overlay needs a
real GPIO to mute the amp between sounds (see A below).

**Not recommended on a 595:** display RST (needed too early, and the outputs
are undefined until the first write).

### A. Audio (MAX98357A on I²S)
| Signal | Pin | GPIO |
|---|---|---|
| BCLK | 12 | GPIO18 |
| LRCLK | 35 | GPIO19 |
| DIN (data to the amp) | 40 | GPIO21 |
| SD (mute) | 29 | GPIO5 |
| Vin | 2 or 4 | 5 V rail |
| GND | any ground pin (34 is close to pin 35) | n/a |

There are no options for the three I²S signals. The mute pin can be any free
GPIO (the overlay's `sdmode-pin` parameter, name still to be confirmed). Leaving
SD unconnected is possible, with a faint idle hiss and a pop at start-up.

### B. Buttons for the colorimeter app (up to 3)
| Signal | Pin | GPIO |
|---|---|---|
| Button 1 | 16 | GPIO23 |
| Button 2 | 18 | GPIO24 |
| Button 3 | 22 | GPIO25 |
| Panel ground | 20 (between them) | n/a |

Pins 16, 18, 20 and 22 sit next to each other, so one 4-pin panel connector
fits. Options: GPIO2 (pin 3), GPIO12 (pin 32), GPIO20 (pin 38) if the first
three are taken (column B).

**Wiring:** each button goes between its pin and ground, using the Pi's built-in
pull-up (software setting), with 100 Ω in series and 100 nF to ground, as for
the power button. Add the same ESD diode if the button is on a cable.

**Interrupts, polling, or something else?**

| Method | What it is | Good | Bad |
|---|---|---|---|
| **Polling** | The main loop reads each pin on every pass. | Simplest. No threads. | A tap is missed if the loop is busy or slow at that moment, and debounce is your code. Worst on the Zero W. |
| **Edge callbacks** (lgpio alerts) | The kernel notices the pin change and a library thread calls your function, which only drops the event in a queue. The main loop reads the queue. | Never misses a tap. Little CPU. `src/beeper.py` already uses lgpio. | Needs a small bit of thread-safe code. |
| **Kernel button overlay** (`gpio-key`) | The kernel turns each button into a keyboard event. | Debounce is built in. Fits if the app already reads keyboard events (see `kb_reader.py`; not yet checked). Do not give any button the power key code. | One more overlay line to keep in step. |
| **A chip with its own interrupt line** | An I²C or SPI input chip watches the buttons. | Only worth it for many buttons. | Extra part, extra pin. |

**Recommendation:** edge callbacks into a queue (or `gpio-key` if the app
already reads keyboard events). Polling is acceptable as a fallback for slow
taps. Do not use a button expander chip for three buttons.

### W. 1-Wire temperature
GPIO16 (pin 36), 4.7 kΩ pull-up to 3.3 V. Unchanged. Option: any free GPIO works
(`w1-gpio` overlay). Avoid GPIO4, which is the touch interrupt.

### X1. Other SPI chips
Use the display's bus (SPI0: pins 19, 21, 23), with its own chip-select pin per
chip:

| Chip select | Pin | GPIO | Note |
|---|---|---|---|
| In the recommended set | 3 | GPIO2 | Spare |
|  | 32 | GPIO12 | Spare |
|  | 8 | GPIO14 | UART pin; last choice |
|  | 10 | GPIO15 | UART pin; last choice |
| If the 595s use Option B | 26 | GPIO7 | SPI0 CE1, hardware chip select |

Check each new chip: it must release the MISO line (pin 21) when not selected,
and it must be happy with the clock speed and mode the display uses. SPI0 can
serve more than two chips by using GPIO chip selects (the kernel supports this;
the overlay name and parameters still need to be confirmed).

### X2. Other I²C chips
- I²C chips have no chip-enable pin. They are picked by an address, the way
  the touch chip is 0x48. Put them on the same two wires (pin 15 SDA GPIO22,
  pin 13 SCL GPIO27).
- Two chips with the same address cannot share a bus. Change an address
  jumper, add an I²C multiplexer chip, or use a second bus.
- If a chip has its own enable, reset, or interrupt pin, give it a spare GPIO
  or a spare 595 output.
- Pull-ups: the Adafruit 1651 already has 4.7 kΩ on SDA and SCL. Do not add
  more. Extra chip boards with their own pull-ups make the bus too
  strong; check the combined value stays above about 1.5 kΩ.
- Voltage: 3.3 V only. Keep the bus at about 100 kHz.
- Second bus option: any other two free GPIOs, such as GPIO2 and GPIO12
  (pins 3 and 32), using another `i2c-gpio` line.
- Software I²C uses CPU time. It is fine for a touch panel, but test on a
  Zero W.

---

## 3. Pin table

**Columns 1 and 2 are the pin number (PCB) and GPIO number (code).** Each of
columns A, B and C is a whole, consistent pin set, ranked best first.

- **A: recommended.** 595s share SPI0 with the display. Touch on software I²C.
- **B: second choice.** 595s on their own software-timed SPI bus. Differs from A
  only in the rows marked with an asterisk (\*).
- **C: last choice.** Touch on hardware I²C (GPIO2, GPIO3). The power button
  moves to GPIO27 and **loses wake-from-halt**. Otherwise as A. Rows marked
  with a dagger (†).

Cell format: group letter, signal (footnote numbers).

| Pin | GPIO | A: recommended | B: separate 595 bus | C: hardware I²C touch |
|---|---|---|---|---|
| 1 | | V 3.3 V | V 3.3 V | V 3.3 V |
| 2 | | V 5 V | V 5 V | V 5 V |
| 3 | GPIO2 | S spare (7) | \* B btn_1 (5) | † T SDA hw (9) |
| 4 | | V 5 V (amp Vin) (10) | V 5 V (amp Vin) (10) | V 5 V (amp Vin) (10) |
| 5 | GPIO3 | P btn_power (1) | P btn_power (1) | † T SCL hw (9) |
| 6 | | G ground | G ground | G ground |
| 7 | GPIO4 | T TSIRQ | T TSIRQ | T TSIRQ |
| 8 | GPIO14 | S spare (6) | S spare (6) | S spare (6) |
| 9 | | G ground | G ground | G ground |
| 10 | GPIO15 | S spare (6) | \* L /OE (4)(6) | S spare (6) |
| 11 | GPIO17 | D RST | D RST | D RST |
| 12 | GPIO18 | A BCLK (8) | A BCLK (8) | A BCLK (8) |
| 13 | GPIO27 | T SCL sw (2) | T SCL sw (2) | † P btn_power, no wake (9) |
| 14 | | G ground | G ground | G ground |
| 15 | GPIO22 | T SDA sw (2) | T SDA sw (2) | † S spare |
| 16 | GPIO23 | B btn_1 (5) | \* L SRCLK, own bus (3) | B btn_1 (5) |
| 17 | | V 3.3 V | V 3.3 V | V 3.3 V |
| 18 | GPIO24 | B btn_2 (5) | \* L SER, own bus (3) | B btn_2 (5) |
| 19 | GPIO10 | D MOSI + L SER (3) | D MOSI | D MOSI + L SER (3) |
| 20 | | G ground | G ground | G ground |
| 21 | GPIO9 | D MISO | D MISO | D MISO |
| 22 | GPIO25 | B btn_3 (5) | \* L RCLK, own bus (3) | B btn_3 (5) |
| 23 | GPIO11 | D SCLK + L SRCLK (3) | D SCLK | D SCLK + L SRCLK (3) |
| 24 | GPIO8 | D CE0 | D CE0 | D CE0 |
| 25 | | G ground | G ground | G ground |
| 26 | GPIO7 | L RCLK = CE1 (3) | \* X spare chip select | L RCLK = CE1 (3) |
| 27 | GPIO0 | E reserved (EEPROM) | E reserved (EEPROM) | E reserved (EEPROM) |
| 28 | GPIO1 | E reserved (EEPROM) | E reserved (EEPROM) | E reserved (EEPROM) |
| 29 | GPIO5 | A amp SD mute (8) | A amp SD mute (8) | A amp SD mute (8) |
| 30 | | G ground | G ground | G ground |
| 31 | GPIO6 | D DC | D DC | D DC |
| 32 | GPIO12 | S spare, PWM (7) | \* B btn_2 (5) | S spare, PWM (7) |
| 33 | GPIO13 | D backlight PWM (11) | D backlight PWM (11) | D backlight PWM (11) |
| 34 | | G ground | G ground | G ground |
| 35 | GPIO19 | A LRCLK (8) | A LRCLK (8) | A LRCLK (8) |
| 36 | GPIO16 | W 1-Wire (12) | W 1-Wire (12) | W 1-Wire (12) |
| 37 | GPIO26 | P power LED (1) | P power LED (1) | P power LED (1) |
| 38 | GPIO20 | L /OE (4) | \* B btn_3 (5) | L /OE (4) |
| 39 | | G ground | G ground | G ground |
| 40 | GPIO21 | A DIN (8) | A DIN (8) | A DIN (8) |

Spare after column A: pin 3 (GPIO2), pin 32 (GPIO12), pin 8 (GPIO14), pin 10
(GPIO15). Pins 3 and 32 are the better ones; pins 8 and 10 are the serial
port. Spare after column B: pin 8 (GPIO14) and pin 26 (GPIO7, a hardware chip
select).

### Footnotes

(Updated 2026-12-07 to match `main_board_9_design.md`. The pin table above is the
old 2026-11-29 plan; use the pins named in these footnotes.)

1. Power button on GPIO3 (pin 5): 100 Ω, 100 nF (X7R ceramic) and an ESD diode
   at the connector. The power LED is on GPIO16 (pin 36), driven directly from
   the GPIO at 3.3 V, **high = on**, with its resistor on the main board at the
   Pi end of the wire (design file sections 4 and 7). Set up with the
   `gpio-led` overlay. Details in `main_board_9_spec.md` section 3.
2. Software I²C (`i2c-gpio`, bus 3, about 100 kHz): SDA on GPIO13 (pin 33), SCL
   on GPIO26 (pin 37). The TSIRQ line stays on GPIO4 (pin 7). Hardware I²C is
   only on GPIO2/3 on these Pis.
3. 595 sharing SPI0: there is now **one** 74HC595 (U1), with 7 color LED outputs
   and output 8 spare. Each update is one complete **8-bit** transfer on CE1
   (GPIO7, pin 26). The display's data is clocked into the 595 but not
   latched, because only CE1 rising latches. The `spi0-2cs` overlay (or
   equivalent) must give spidev0.1. Unverified: test that display writes never
   change an LED, and that the latch edge arrives after the last clock edge.
   The second chip is removed, and /SRCLR (pin 10) is tied to 3.3 V.
4. /OE is on GPIO25 (pin 22), pulled up to 3.3 V by **4.7 kΩ** (the design file
   chose this over 10 kΩ). Software writes zeros and latches, then pulls it
   low.
5. Buttons are on GPIO27 (pin 13), GPIO22 (pin 15) and GPIO5 (pin 29). Each
   uses the internal pull-up, 100 Ω series, a 100 nF X7R ceramic SMD capacitor
   (0603 or 0805, 16 V or more) to ground, and an ESD diode at the connector.
   The 10 µs filter does not debounce, so debounce in software.
6. GPIO14 (pin 8) is now the amp's SD mute and GPIO15 (pin 10) is spare. The
   serial console stays off. The old Option B /OE on GPIO15 is not used.
7. GPIO2 (pin 3) is now the backlight on/off output. Its 1.8 kΩ Pi pull-up
   makes it read high at boot, and the LITE level that means "on" is
   unverified. GPIO12 (pin 32) is the TFT /RESET.
8. I²S pins are fixed. The mute pin is now GPIO14 (pin 8), not GPIO5. Amp boot
   state is unverified.
9. Column C only: hardware I²C. The button loses wake-from-halt, because the
   Pi only wakes on GPIO3. Column C is not used.
10. USB power goes into the Pi. The board takes 5 V from header pins 2 and 4
    through a resettable fuse (PTC, 2 A hold, low resistance). Worst-case 5 V
    load is about 1.5 A (display 0.2 A, amp 0.5 A, color LEDs up to 0.8 A).
    Use a 2.5 A or better supply. Design file section 5A.
11. The backlight is on/off only on GPIO2, with no PWM. Display RST is on GPIO12.
12. 1-Wire is on GPIO17 (pin 11): 4.7 kΩ pull-up to 3.3 V, 100 Ω series, ESD
    diode on DATA, GX12 3-pin connector (design file section 6).

---

## 4. Changes from the other planning files

- **Audio analysis:** it suggested moving the LED driver to the software bus
  on GPIO5 and GPIO2. This file recommends sharing SPI0 instead, with Option B
  on GPIO23, 24 and 25. GPIO5 becomes the amp's mute pin.
- **Board 9 spec:** the spare list (GPIO2, 5, 14, 15, 18) is now: GPIO2,
  GPIO12, GPIO14, GPIO15 (GPIO18 is I²S). Beeper pin GPIO12 and the LED
  driver pins (GPIO7 direct LED, GPIO20, GPIO21, GPIO23, GPIO24, GPIO25) all
  get new jobs.
- **Design file, 2026-12-05 to 2026-12-07:** one 595 instead of two, 7 color LEDs,
  panel LEDs driven directly by GPIOs, new pin map, 5 V PTC fuse, GX12
  1-Wire connector. See `main_board_9_design.md`.

## 5. Things you may have forgotten

- **595 power-up flash:** covered by /OE above.
- **RUN reset button:** not on the 40-pin header, but plan its pads.
- **Panel connector:** power button, LED, three buttons and grounds. Put an
  ESD diode on every wire that leaves the box.
- **Interrupt for I²C chips:** reserve GPIO2 or GPIO12 if a new chip needs one.
- **Speaker noise:** the amp runs from 5 V. Keep BCLK short and the speaker
  leads away from the touch and display wires.
- **Zero W:** needs a soldered header, and wake-from-halt on GPIO3 is not
  confirmed for it. The software I²C and shared SPI0 are the items most likely
  to feel slow on it.

## 6. Not yet checked against sources

- SPI0 CE1 as a latch for a 595 (timing and overlay setup).
- The `spi0-2cs` overlay options, and GPIO chip selects on SPI0.
- `spi-gpio` overlay parameters for Option B.
- The `sdmode-pin` parameter name on the `max98357a` overlay.
- `lgpio` button debounce calls, and the `gpio-key` overlay.
- Whether `kb_reader.py` reads the events a `gpio-key` button would send.
- Current `config.txt` handling of SPI0 chip selects (GPIO7 was a direct LED
  pin on cal8b).
- Which pins the Pi 3 uses for its internal Bluetooth (believed not the
  header).
