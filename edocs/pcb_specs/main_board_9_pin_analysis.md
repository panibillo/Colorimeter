# Main board 9: pin use analysis

**Status:** updated 2026-12-07 to match `main_board_9_design.md`. Not built, not
bench-tested. If this file and the design file disagree, the design file wins.
**Pi boards (interchangeable):** Zero W (slow backup), Zero 2 W, Pi 3 B. All
three have the same 40-pin header for the pins used here.
**Companion files:** `main_board_9_design.md` (the netlist reference),
`main_board_9_spec.md` (power button, touch I²C), `audio_pin_analysis.md`
(I²S amp).

## How to read the numbers

- **Pin N** = the physical position on the 40-pin header (1 to 40). Use this
  for the PCB. Odd pins are on the inside row, even pins on the outside row.
- **GPION** = the chip's signal number (BCM number). Use this in code and
  `config.txt`. It is a different number: for example **pin 5 is GPIO3**, and
  **pin 3 is GPIO2**.
- In prose this file always writes them as "pin 5" (physical) and "GPIO3" (code),
  never a bare number.

---

## 1. Fixed facts that shape everything

1. **I²S audio can only use GPIO18, GPIO19 and GPIO21** (pins 12, 35, 40).
2. **The power button must be GPIO3** (pin 5), the only pin that can wake a
   halted Pi 3 or Zero 2 W.
3. **Hardware I²C exists only on GPIO2 and GPIO3.** GPIO3 is the button, so
   touch uses a software (bit-banged) I²C bus on GPIO13 and GPIO26 (bus 3).
4. **GPIO0 and GPIO1** (pins 27, 28) are the ID EEPROM pins. Never use them.
5. **GPIO14 and GPIO15** (pins 8, 10) are the serial port. Board 9 uses them
   (pin 8 is the amp mute, pin 10 is spare), so the serial console stays off.
6. **SPI0 is shared** by the display and the single 74HC595 (decision 5 in the
   design file).
7. **Even/odd rule:** wires can cross the header only at its ends or at pins
   27 and 28, so each part's pin was chosen on the same side of the header as
   the part.

---

## 2. Pin table (current)

*Italic* = fixed. **Bold** = free to move. Plain = SPI0 or I²C bus pin. Same
convention as the design file section 2.

| Pin | GPIO | Function | Notes |
|---|---|---|---|
| *1* | | *3.3 V* | |
| *2* | | *5 V* | to Ja2 (display) |
| **3** | GPIO2 | Backlight on/off, to Jb2 | (7) |
| *4* | | *5 V* | to amp Vin |
| *5* | *GPIO3* | *Power button* | (1) |
| *6* | | *GND* | power button ground, Ja1 |
| **7** | GPIO4 | TSIRQ, to Jb1 | |
| **8** | GPIO14 | Amp SD (mute) | (6)(8) |
| *9* | | *GND* | Jc6 |
| **10** | GPIO15 | Spare | (6) |
| **11** | GPIO17 | 1-Wire data | (12) |
| *12* | *GPIO18* | *I²S BCLK* | (8) |
| **13** | GPIO27 | Panel button 1 | (5) |
| *14* | | *GND* | |
| **15** | GPIO22 | Panel button 2 | (5) |
| **16** | GPIO23 | Panel indicator LED 3 | (1) |
| *17* | | *3.3 V* | |
| **18** | GPIO24 | Panel indicator LED 2 | (1) |
| 19 | GPIO10 | SPI0 MOSI (Jc3 and 595 SER) | (3) |
| *20* | | *GND* | |
| 21 | GPIO9 | SPI0 MISO, to Jc4 | |
| **22** | GPIO25 | 595 /OE | (4) |
| 23 | GPIO11 | SPI0 SCLK (Jc5 and 595 SRCLK) | (3) |
| 24 | GPIO8 | SPI0 CE0, TFT CS to Jc2 | |
| *25* | | *GND* | |
| 26 | GPIO7 | SPI0 CE1, 595 RCLK (latch) | (3) |
| *27* | *GPIO0* | *Reserved (EEPROM)* | |
| *28* | *GPIO1* | *Reserved (EEPROM)* | |
| **29** | GPIO5 | Panel button 3 | (5) |
| *30* | | *GND* | |
| **31** | GPIO6 | TFT DC, to Jc1 | |
| **32** | GPIO12 | TFT /RESET, to Ja4 | (11) |
| 33 | GPIO13 | Touch SDA (software I²C), to Jc8 | (2) |
| *34* | | *GND* | amp ground |
| *35* | *GPIO19* | *I²S LRCLK* | (8) |
| **36** | GPIO16 | Power LED | (1) |
| 37 | GPIO26 | Touch SCL (software I²C), to Jc9 | (2) |
| **38** | GPIO20 | Panel indicator LED 1 | (1) |
| *39* | | *GND* | |
| *40* | *GPIO21* | *I²S DIN* | (8) |

**Spare:** pin 10 (GPIO15) and 595 output 8.

**Retired options.** The 2026-11-29 plan had two other columns. They are no
longer valid, and the design file does not use them:

- *Column B, 595 on its own software bus.* It needed three free GPIOs
  (SCLK, SER, RCLK) and only one is spare now. Keeping the 0 Ω pads on the 595
  inputs (design file decision 5) keeps the idea open, but the bus would need
  two more pins (RCLK can stay on CE1). **Open: free two pins, or drop the
  option.**
- *Column C, hardware-I²C touch.* It would put touch on GPIO2 and GPIO3 and
  lose the power button's wake-up. Touch is now on GPIO13 and GPIO26.

### Footnotes

1. Power button on GPIO3 (pin 5): 100 Ω, 100 nF (X7R ceramic) and an ESD diode
   at the connector. The four panel LEDs (power on GPIO16 pin 36, indicators
   on GPIO20 pin 38, GPIO24 pin 18, GPIO23 pin 16) are driven directly from
   the GPIOs at 3.3 V, **high = on**, each with a series resistor on the main
   board at the Pi end of the wire, 8 mA or less per LED. The LEDs are inside
   the case, so no ESD diodes. The power LED uses the `gpio-led` overlay.
   Details: `main_board_9_spec.md` section 3 and design file section 4.
2. Software I²C (`i2c-gpio`, bus 3, about 100 kHz): SDA on GPIO13 (pin 33), SCL
   on GPIO26 (pin 37). The TSIRQ line is on GPIO4 (pin 7).
3. One 74HC595 (U1) shares SPI0. It has 7 color LED outputs and output 8
   spare. Each update is one complete **8-bit** transfer on CE1. The display's
   data is clocked into the 595 but not latched, because only CE1 rising
   latches. The `spi0-2cs` overlay (or equivalent) must give spidev0.1.
   Unverified: test that display writes never change an LED, and that the latch
   edge arrives after the last clock edge. /SRCLR (pin 10) is tied to 3.3 V.
4. /OE is on GPIO25 (pin 22), pulled up to 3.3 V by 4.7 kΩ. Software writes
   zeros and latches, then pulls it low. The MOSFET gates keep a 10 kΩ bleeder.
5. Buttons are on GPIO27 (pin 13), GPIO22 (pin 15) and GPIO5 (pin 29). Each
   uses the internal pull-up, 100 Ω series, a 100 nF X7R ceramic SMD capacitor
   (0603 or 0805, 16 V or more) to ground, and an ESD diode at the connector.
   The 10 µs filter does not debounce, so debounce in software.
6. GPIO14 (pin 8) is the amp's SD mute and GPIO15 (pin 10) is spare. The serial
   console stays off.
7. GPIO2 (pin 3) is the backlight on/off output, with no PWM. Its 1.8 kΩ Pi
   pull-up makes it read high at boot, and the LITE level that means "on" is
   unverified.
8. I²S pins are fixed. Amp mute is GPIO14. Amp boot state is unverified.
9. (Not used.)
10. USB power goes into the Pi. The board takes 5 V from header pins 2 and 4
    through a resettable fuse (PTC, 2 A hold, low resistance). Worst-case 5 V
    load is about 1.5 A (display 0.2 A, amp 0.5 A, color LEDs up to 0.8 A).
    Use a 2.5 A or better supply. Design file section 5A.
11. Display /RESET is on GPIO12 (pin 32).
12. 1-Wire on GPIO17 (pin 11): 4.7 kΩ pull-up to 3.3 V, 100 Ω series, ESD
    diode on DATA, GX12 3-pin connector (design file section 6).

---

## 3. Notes by function

### D. Display (ILI9341, SPI0)
MOSI pin 19, MISO pin 21, SCLK pin 23, CE0 pin 24, DC pin 31, /RESET pin 32.
The backlight is on/off only on GPIO2 (pin 3); a 595 could do the same, but
GPIO2 was free. Display /RESET stays on a real GPIO, because it is needed
before any SPI traffic.

### T. Touch and I²C
SDA pin 33 (GPIO13), SCL pin 37 (GPIO26), TSIRQ pin 7 (GPIO4). The 1651 shield
has 4.7 kΩ pull-ups on SDA and SCL, so the main board adds none.

### L. LED driver: one 74HC595
How it works: the 595 only changes its outputs when RCLK rises. CE1 rises at
the end of each transfer to the 595, which does exactly that. When the display
is written, CE1 stays high, so the 595's outputs do not move. The display's data
does get shifted into the 595, but it is overwritten by the next full 8-bit
write before anything is latched.

**/OE:** 4.7 kΩ pull-up to 3.3 V keeps all outputs off until software writes
zeros and then pulls GPIO25 low. This prevents a random flash of LEDs at
power-up. Keep the MOSFET gate bleeders as well.

**595 output budget (8):**

| Outputs | Use |
|---|---|
| 7 | Color LEDs (through MOSFETs) |
| 1 | Spare |

A 74HC595 can supply about 6 mA per output, so the color LEDs need MOSFETs. The
panel LEDs no longer use the 595. **The amp's mute pin cannot go on a 595.** The
kernel's audio overlay needs a real GPIO to mute the amp between sounds.

### A. Audio (MAX98357A on I²S)
BCLK pin 12, LRCLK pin 35, DIN pin 40, SD (mute) pin 8 (GPIO14), Vin from the
fused 5 V (pin 4), GND pin 34. There are no options for the three I²S signals.
The mute pin is the overlay's `sdmode-pin` parameter (name still to be
confirmed).

### B. Buttons for the colorimeter app (3)
Pins 13, 15 and 29 (GPIO27, GPIO22, GPIO5). They sit on the odd side because
the panel connector is split across both sides. Grounds: use the nearest
ground on the same side.

**Wiring:** each button goes between its pin and ground, using the Pi's built-in
pull-up (software setting), with 100 Ω in series, 100 nF to ground, and an ESD
diode at the connector.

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
GPIO17 (pin 11), 4.7 kΩ pull-up to 3.3 V, 100 Ω series, ESD diode, `w1-gpio`
overlay. Avoid GPIO4 (touch interrupt).

### X1. Other SPI chips
Use the display's bus (SPI0: pins 19, 21, 23). The only free chip select is
GPIO15 (pin 10, a UART pin), as a GPIO chip select. Check each new chip: it
must release the MISO line (pin 21) when not selected, and it must be happy
with the clock speed and mode the display uses. The overlay name and
parameters for GPIO chip selects on SPI0 still need to be confirmed.

### X2. Other I²C chips
- I²C chips are picked by an address, the way the touch chip is 0x48. Put them
  on the same two wires (pin 33 SDA GPIO13, pin 37 SCL GPIO26).
- Two chips with the same address cannot share a bus. Change an address
  jumper, add an I²C multiplexer chip, or use a second bus. There is **no
  free pair** of GPIOs for a second bus now.
- If a chip has its own enable, reset or interrupt pin, give it the spare
  GPIO (pin 10) or the spare 595 output.
- Pull-ups: the Adafruit 1651 already has 4.7 kΩ on SDA and SCL. Do not add
  more; check the combined value stays above about 1.5 kΩ.
- Voltage: 3.3 V only. Keep the bus at about 100 kHz. Software I²C uses CPU time
  and should be tested on a Zero W.

---

## 4. Changes from the other planning files

- **Audio analysis:** it suggested moving the LED driver to a software bus on
  GPIO5 and GPIO2. Board 9 shares SPI0 instead. GPIO14 is the amp mute.
- **Board 9 spec:** the section 2 pin map is superseded. Power LED is now on
  GPIO16 (was GPIO26), and touch is on GPIO13/26 (was GPIO22/27).
- **Design file, 2026-12-05 to 2026-12-07:** one 595 instead of two, 7 color
  LEDs, panel LEDs driven directly by GPIOs, new pin map, 5 V PTC fuse, GX12
  1-Wire connector. See `main_board_9_design.md`.

## 5. Things you may have forgotten

- **595 power-up flash:** covered by /OE above.
- **RUN reset button:** not on the 40-pin header, but plan its pads.
- **Panel connector:** power button, four LEDs, three buttons and grounds. Put an
  ESD diode on each button wire.
- **Interrupt for I²C chips:** the only spare GPIO is pin 10 (GPIO15).
- **Speaker noise:** the amp runs from 5 V. Keep BCLK short and the speaker
  leads away from the touch and display wires.
- **Zero W:** needs a soldered header, and wake-from-halt on GPIO3 is not
  confirmed for it. The software I²C and shared SPI0 are the items most likely
  to feel slow on it.

## 6. Not yet checked against sources

- SPI0 CE1 as a latch for a 595 (timing and overlay setup).
- The `spi0-2cs` overlay options, and GPIO chip selects on SPI0.
- The `sdmode-pin` parameter name on the `max98357a` overlay.
- `lgpio` button debounce calls, and the `gpio-key` overlay.
- Whether `kb_reader.py` reads the events a `gpio-key` button would send.
- Current `config.txt` handling of SPI0 chip selects (GPIO7 was a direct LED
  pin on cal8b).
- Which pins the Pi 3 uses for its internal Bluetooth (believed not the
  header).
