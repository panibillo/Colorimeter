# Main board 9: deprecated options (for future reference)

**Status:** created 2026-12-07. Nothing here applies to board 9 as it is now
designed. The live design is `main_board_9_design.md`. These items were
considered, then dropped or replaced. They are kept so a later change of mind
does not have to start from nothing.

**One option was deliberately kept live, not deprecated:** driving the panel
LEDs through MOSFETs from 5 V. It is in `main_board_9_design.md` section 4 as
"Option M".

## Index

| # | Deprecated item | Dropped because |
|---|---|---|
| D1 | Old board 9 pin map (2026-10, based on cal8b) | Replaced by the 2026-12 pin map in the design file. |
| D2 | Pin analysis of 2026-11-29: two 595s, 16 outputs, columns A, B and C | Second 595 removed. Panel LEDs now use GPIOs. Pins were reassigned for layout. |
| D3 | 595 on its own software SPI bus (option B), including the 0 Ω pads | No free GPIOs left (only pin 10 is spare). |
| D4 | Hardware-I²C touch (column C) | Loses the power button's wake-from-halt. Touch is on GPIO13/26. |
| D5 | Audio analysis options A, B and C (LED driver on `spi-gpio`, PWM audio, SPI0 sharing) | Board 9 shares SPI0 with one 595, and uses the I²S amp. |
| D6 | cal8b pin facts in the audio analysis | History of cal8b only. |
| D7 | Resettable fuse versus one-shot fuse (2026-12-06) | You retested and chose the self-resetting part. |
| D8 | Early design-file corrections (SD channel, Ja/Jb/Jc table, 595 /SRCLR GPIO) | Fixed in the design file. Recorded here in case of confusion with old notes. |

---

## D1. Old board 9 pin map (2026-10, from `main_board_9_spec.md` section 2)

This is the full header as of the first spec. It is a copy of the cal8b map with
the power button, power LED and touch moves applied.

| Function | GPIO | Pin | Change vs cal8b |
|---|---|---|---|
| **Power button** (to GND) | 3 | 5 | **new** (was touch SCL) |
| **Power LED** | 26 | 37 | **new** |
| Touch SDA (software I²C, bus 3) | 22 | 15 | **moved** from GPIO2 / pin 3 |
| Touch SCL (software I²C, bus 3) | 27 | 13 | **moved** from GPIO3 / pin 5 |
| Touch TSIRQ | 4 | 7 | same |
| Display SPI0 MOSI | 10 | 19 | same |
| Display SPI0 MISO | 9 | 21 | same |
| Display SPI0 SCLK | 11 | 23 | same |
| Display SPI0 CE0 | 8 | 24 | same |
| Display DC | 6 | 31 | same |
| Display RST | 17 | 11 | same |
| Display backlight (PWM) | 13 | 33 | same |
| Beeper | 12 | 32 | same |
| 1-Wire temperature (DS18B20) | 16 | 36 | same |
| LED driver SPI1 MOSI | 20 | 38 | same |
| LED driver SPI1 SCLK | 21 | 40 | same |
| SPI1 MISO (claimed by the overlay, not wired) | 19 | 35 | same |
| SPI1 CS (`spi1-1cs,cs0_pin=23`) | 23 | 16 | same |
| LED driver RCLK (74HC595 latch) | 24 | 18 | same |
| LED direct channel: violet 410 nm | 25 | 22 | same |
| LED direct channel: royal_blue 455 nm | 7 | 26 | same |
| ID EEPROM (reserved, do not use) | 0, 1 | 27, 28 | same |
| **Spare** | 2, 5, 14, 15, 18 | 3, 29, 8, 10, 12 | GPIO2 newly freed |

Ground pins: 6, 9, 14, 20, 25, 30, 34, 39. Pin 6 sat next to the button
(pin 5), and pin 39 next to the LED (pin 37).

Where the "same" rows came from: `src/ili9341.py`, `src/tsc2007.py`,
`src/beeper.py`, `src/DS18B20.py`, `src/lighting_cal8.py`, and the overlay block
in `docs/commissioning/02_peripherals.md`.

## D2. Pin analysis of 2026-11-29 (two 595s, 16 outputs)

The full text of this file, including column A (recommended), column B (separate
595 bus), column C (hardware-I²C touch) and the 595 output budget of 16 outputs,
is in git commit `3231383`:

```text
git show 3231383:edocs/pcb_specs/main_board_9_pin_analysis.md
```

The pin table from that commit, verbatim:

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


Key facts from that version that no longer hold:

- Two 74HC595s in a chain (16 outputs): 7 color LEDs, 4 indicator LEDs, 1
  backlight on/off, 4 to 5 spare. Each update was one 16-bit transfer.
- /OE pull-up was 10 kΩ and /OE sat on GPIO20 (pin 38).
- Display RST was on GPIO17 (pin 11), the backlight was PWM on GPIO13 (pin 33),
  and 1-Wire was on GPIO16 (pin 36).
- Buttons were on GPIO23, 24 and 25 (pins 16, 18, 22). The amp mute was on GPIO5
  (pin 29). Touch I²C was on GPIO22/27. The power LED was on GPIO26 (pin 37).
- Spare pins were GPIO2, GPIO12, GPIO14 and GPIO15.

## D3. 595 on its own software SPI bus (old option B)

Use three free GPIOs with the `spi-gpio` overlay, for example SCLK = GPIO23
(pin 16), SER = GPIO24 (pin 18), RCLK = GPIO25 (pin 22), with /OE still on a
GPIO. It is slower and uses some CPU (noticeable only on a Zero W), but it is
independent of the display, and it leaves SPI0 CE1 free for another chip.

**Safety net for a short schedule (old design decision 5):** put 0 Ω resistor
(or solder-jumper) pads on the three 595 input nets (SRCLK, SER, RCLK) so each
can go to either the shared-SPI0 pin or the option B pin. Then the choice can be
made on the bench, not at layout time.

**Why it is deprecated:** the current pin map has only one spare GPIO (pin 10,
GPIO15). A separate bus needs two more (RCLK can stay on CE1). To bring it back,
free two pins first, for example by dropping the backlight on/off or the amp
mute.

## D4. Hardware-I²C touch (old column C)

Touch on hardware I²C (GPIO2, GPIO3). The power button moves to GPIO27 and
**loses wake-from-halt**, because the Pi only wakes on GPIO3. Otherwise the
same as column A. Dropped because wake-from-halt is a requirement.

## D5. Audio analysis options (from `audio_pin_analysis.md`, 2026-11-29)

## 4. Options, in order of preference

### A. I2S amp, LED driver moves to bit-banged SPI (preferred)

- Audio: GPIO18, 19, 21 as in the table. `dtoverlay=max98357a` in
  `config.txt`.
- LED driver: remove `spi1-1cs`. Use `spi-gpio` for the 74HC595 on two spare
  pins, for example **SCLK = GPIO5, MOSI = GPIO2** (GPIO2 is free on board 9
  because touch moved to GPIO22/27). The latch pin stays GPIO24. The 74HC595
  chain only needs clock, data and latch, so no chip select or MISO is needed.
- Cost: LED writes are slower and use CPU. Check how often the LED chain is
  written and how fast it must be (see `src/lighting_cal8.py`). LED writes
  are short, so this is expected to be fine, but it must be measured.
- Software impact: `lighting_cal8.py` opens a `/dev/spidev1.*` device today.
  The `spi-gpio` overlay creates a different device node. Check how the
  number is found.
- Optional mute pin: the amp's SD pin can go to any spare GPIO, for example
  GPIO14 or 15 if UART is unused, or another spare. The `max98357a` overlay has
  an `sdmode-pin` parameter. It keeps the amp muted between sounds, which
  removes idle hiss and start-up pops. Confirm the parameter name in the
  overlays README.

### B. Keep SPI1, use PWM audio with an analog amp (fallback)

- Do not use the 3006. Use an analog Class-D board (for example the PAM8302)
  fed by PWM audio through a small RC filter.
- `dtoverlay=audremap` supports `pins_12_13` and `pins_18_19`. Pins 12/13
  collide with the beeper and the backlight. Pins 18/19 collide with the SPI1
  claim on GPIO19 unless that overlay is changed.
- Lower sound quality, more filter tuning, and more noise. Only worth it if
  bit-banged SPI proves too slow.

### C. Move the display or LED driver to SPI0

Not recommended. The display owns SPI0. The 74HC595 has no chip select, so it
would shift data whenever the display is written.

## D6. cal8b pin facts from the audio analysis

## 3. Pins to leave alone

| GPIO | Reason |
|---|---|
| 0, 1 | ID EEPROM. |
| 3 | Board 9 power button (the only wake-from-halt pin). |
| 2, 3 on cal8b | Touch I2C. |
| 14, 15 | UART. Spare on board 9 only if the serial console stays off. |
| 12 | Existing beeper (CEM-1203 through a transistor). Frees up if the beeper is dropped. |
| 13 | Display backlight (hardware PWM). |

Spare on board 9 after the audio change: 2, 5, 12 (if beeper dropped), 14, 15
(if UART unused).

The old "Board 9 status today" column of the audio pin table described the
cal8b SPI1 LED driver: BCLK spare (cal8b: routed to J3-4 via JP2), LRCLK as SPI1
MISO (claimed by the `spi1-1cs` overlay, unwired), DIN as SPI1 SCLK to the 595
SRCLK (a conflict), and GPIO20 as SPI1 MOSI to the 595 SER.

## D7. Resettable fuse versus one-shot fuse (2026-12-06)

For the board's 5 V branch (about 1.5 A worst case), a real one-shot fuse
(Littelfuse 2 A time-lag, SMD, Nano2 SMF 2410 size, 0453 series, UNVERIFIED part
numbers) was considered to avoid a resettable fuse's voltage drop. A 2 A
one-shot fuse has about 0.03 to 0.06 Ω (50 to 90 mV at 1.5 A), a smaller drop
than a PTC. You retested and chose the self-resetting part.

## D8. Early design-file corrections

- **Amp SD channel:** I once wrote that a GPIO driving SD high gives the
  (L+R)/2 mix. It does not. 3.3 V is above 1.4 V, so the amp plays the **Left**
  channel only. Fixed in the design file and the audio analysis.
- **Ja/Jb/Jc table:** the first table described cal8's single J1 (GND/5 V pin
  numbers, SDA/SCL on GPIO2/3, SD CS on GPIO5). It was replaced by the board 9
  connector table in the design file section 3.
- **595 /SRCLR:** the design file once kept the option of connecting pin 10
  (/MR, active low) to a GPIO to clear the shift register. Removed at your
  request. Tied to 3.3 V.
- **MOSFET gate resistors:** older cal8 notes (`Colorimeter As built
  components.txt`, `resume_prompt_2_tricky_bits.md`) say "500K". The as-built
  value is 470 Ω series plus a 10 kΩ bleeder. Those notes probably need
  correcting.
