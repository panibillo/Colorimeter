# Audio pin analysis: MAX98357A I2S amplifier

**Status:** planning, 2026-11-29. Written for another agent to read before
touching pins. Nothing here has been built or bench-tested.
**Superseded 2026-12-07 for board 9 pins:** the amp uses Pi pins 12, 35 and 40
(I²S) and pin 8 (GPIO14) for the SD mute, with 5 V from the fused branch (pin 4).
The LED driver stays on shared SPI0 (one 595), not the `spi-gpio` bus in
option A below. See `main_board_9_design.md` sections 2 and 5. Options B and C
below are history.
**Parts:** Adafruit 3006 (MAX98357A breakout, I2S input only, no analog input),
Ole Wolff OWS-131845W50A-8 speaker (8 ohm, 1 W rated, about 1.2 W max).
**Boards compared:** main_board_cal8b (built) and main board 9 (planned,
`main_board_9_spec.md`).

## 1. Bottom line

1. The amp needs three signals: **BCLK, LRCLK and DIN**. Power is 5 V and ground.
2. On a 40-pin Raspberry Pi header, I2S exists on only one set of pins:
   **GPIO18 (BCLK), GPIO19 (LRCLK), GPIO21 (data out to the amp)**. GPIO20 is the
   I2S data *input* and is not needed. There is no alternative pin choice for
   I2S on this header. The Adafruit guide uses these same pins.
3. **Two of those pins are already taken** on both boards by the LED driver's
   SPI1 bus (GPIO19 MISO, unwired but claimed by the overlay; GPIO21 SCLK, wired
   to the 74HC595). The conflict is real, so something must move.
4. **Preferred fix:** move the 74HC595 LED driver off hardware SPI1 and onto
   the kernel's bit-banged SPI (`spi-gpio` overlay) on two spare pins. Details
   in section 4.

## 2. Pin facts

| Signal | GPIO | Header pin | I2S name | Needed by amp | Board 9 status today |
|---|---|---|---|---|---|
| BCLK | 18 | 12 | PCM_CLK | yes | **spare** (cal8b: routed to J3-4 via JP2) |
| LRCLK | 19 | 35 | PCM_FS | yes | SPI1 MISO, unwired, claimed by `spi1-1cs` overlay |
| Data into amp (DIN) | 21 | 40 | PCM_DOUT | yes | **SPI1 SCLK to 74HC595 SRCLK: conflict** |
| Data from codec | 20 | 38 | PCM_DIN | no | SPI1 MOSI to 74HC595 SER (stays free of I2S) |
| 5 V | n/a | 2 or 4 | n/a | yes (Vin) | free |
| Ground | n/a | 6, 9, 14, 20, 25, 30, 34, 39 | n/a | yes | free |

Why there is no choice: the Pi's I2S block (called PCM in the chip manual) is
wired to GPIO18 to 21 on the 40-pin header. The other place it appears,
GPIO28 to 31, is not on the 40-pin header (see section 5). The Raspberry Pi
audio overlays and the Adafruit guide assume 18, 19 and 21. Confirm against the
BCM2835 peripherals manual and the overlays README before relying on this.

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

## 5. Pi model compatibility

| Board | I2S on header | Notes |
|---|---|---|
| Zero W, Zero 2 W | GPIO18, 19, 21 | Same 40-pin header. The Zero W (one core) is slow, but I2S is DMA driven. Pre-build the beep samples at start-up. |
| Pi 3, Pi 3 B+, Pi 2, Pi 1 B+ (40 pins) | GPIO18, 19, 21 | Same as above. Has a headphone jack, but the 3006 cannot use it. |
| Original Pi 1 Model B (26-pin) | Only GPIO18 on P1 | GPIO19 and 21 are not on the 26-pin header. I2S appears on the unpopulated P5 header (GPIO28 to 31), which needs soldering and a custom overlay. The Adafruit guide also notes older 26-pin Pis do not bring out the I2S pins. **Treat as unsupported.** |

The audio jack cannot feed the 3006. If the PCB must also work from the jack,
it needs a second, analog amp path. That is a decision for Bill.

## 6. Amp board settings to check

From the Adafruit guide (verified by search, 2026-11-29):

- GAIN pin: unconnected = 9 dB (default); to Vin = 6 dB; 100 k to Vin = 3 dB;
  to GND = 12 dB; 100 k to GND = 15 dB. For a 1 W speaker, **3 dB** (100 k to
  Vin) is the safest hardware choice. Software volume does the rest.
- SD pin: pulled low (under about 0.16 V) means shutdown. It also selects the
  channel: 0.16 to 0.77 V = (L+R)/2 (the board's own 1 MΩ and 100 kΩ give
  this at 5 V), 0.77 to 1.4 V = Right, above 1.4 V = Left. **A GPIO driving SD
  at 3.3 V gives Left only** (corrected 2026-12-02; send identical sound on
  both channels).
- The guide says speaker impedance must be 4 ohm or more. The 8 ohm speaker is fine.

Still unchecked: output power into 8 ohm at 5 V. Read the MAX98357A datasheet.

## 7. PCB notes

- Keep BCLK short, run it next to a ground, and consider a 33 ohm series
  resistor at the Pi end.
- Put about 100 uF of bulk capacitance near the amp's Vin and GND.
- Run speaker leads as a twisted pair, away from the display and touch lines.
- If the amp board plugs in, give it a 7-pin header or pad row: Vin, GND, DIN,
  BCLK, LRC, SD, GAIN.

## 8. Sources

- Adafruit MAX98357 guide, pinouts and Raspberry Pi pages:
  <https://learn.adafruit.com/adafruit-max98357-i2s-class-d-mono-amp/pinouts?view=all>,
  <https://learn.adafruit.com/adafruit-max98357-i2s-class-d-mono-amp/raspberry-pi-usage>
- Linux binding for the chip (SD_MODE handling):
  <https://kernel.org/doc/Documentation/devicetree/bindings/sound/maxim%2Cmax98357a.yaml>
- Raspberry Pi overlays README (not yet read; verify `max98357a`, `sdmode-pin`,
  `no-sdmode`, `spi-gpio`, `audremap`):
  <https://github.com/raspberrypi/firmware/blob/master/boot/overlays/README>
- Speaker listing (datasheet PDF not found; one regional listing gives a
  different frequency range, so check the PDF):
  <https://www.digikey.com/en/products/detail/ole-wolff-electronics-inc/OWS-131845W50A-8/17636883>
