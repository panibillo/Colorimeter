# Audio pin analysis: MAX98357A I2S amplifier

**Status:** updated 2026-12-07 to match `main_board_9_design.md`. Nothing here has
been built or bench-tested.
**Parts:** Adafruit 3006 (MAX98357A breakout, I2S input only, no analog input),
Ole Wolff OWS-131845W50A-8 speaker (8 ohm, 1 W rated, about 1.2 W max).
**Pins on board 9:** BCLK pin 12 (GPIO18), LRCLK pin 35 (GPIO19), DIN pin 40
(GPIO21), SD (mute) pin 8 (GPIO14), Vin from the fused 5 V (pin 4), GND pin 34.
Older options considered for the LED driver and audio are in
`main_board_9_deprecated_options.md` (D5, D6).

## 1. Bottom line

1. The amp needs three signals: **BCLK, LRCLK and DIN**. Power is 5 V and ground.
2. On a 40-pin Raspberry Pi header, I2S exists on only one set of pins:
   **GPIO18 (BCLK), GPIO19 (LRCLK), GPIO21 (data out to the amp)**. GPIO20 is the
   I2S data *input* and is not needed. There is no alternative pin choice for
   I2S on this header. The Adafruit guide uses these same pins.
3. The LED driver (one 74HC595) shares SPI0 with the display, so nothing else
   claims these pins.
4. **Optional mute pin:** the amp's SD pin goes to GPIO14 (pin 8). The
   `max98357a` overlay has an `sdmode-pin` parameter. It keeps the amp muted
   between sounds, which removes idle hiss and start-up pops. Confirm the
   parameter name in the overlays README.

## 2. Pin facts

| Signal | GPIO | Header pin | I2S name | Needed by amp |
|---|---|---|---|---|
| BCLK | 18 | 12 | PCM_CLK | yes |
| LRCLK | 19 | 35 | PCM_FS | yes |
| Data into amp (DIN) | 21 | 40 | PCM_DOUT | yes |
| Data from codec | 20 | 38 | PCM_DIN | no (pin 38 is panel indicator LED 1) |
| Mute (SD) | 14 | 8 | n/a | optional |
| 5 V | n/a | 4 | n/a | yes (Vin) |
| Ground | n/a | 34 | n/a | yes |

Why there is no choice: the Pi's I2S block (called PCM in the chip manual) is
wired to GPIO18 to 21 on the 40-pin header. The other place it appears,
GPIO28 to 31, is not on the 40-pin header (see section 3). The Raspberry Pi
audio overlays and the Adafruit guide assume 18, 19 and 21. Confirm against the
BCM2835 peripherals manual and the overlays README before relying on this.

## 3. Pi model compatibility

| Board | I2S on header | Notes |
|---|---|---|
| Zero W, Zero 2 W | GPIO18, 19, 21 | Same 40-pin header. The Zero W (one core) is slow, but I2S is DMA driven. Pre-build the beep samples at start-up. |
| Pi 3, Pi 3 B+, Pi 2, Pi 1 B+ (40 pins) | GPIO18, 19, 21 | Same as above. Has a headphone jack, but the 3006 cannot use it. |
| Original Pi 1 Model B (26-pin) | Only GPIO18 on P1 | GPIO19 and 21 are not on the 26-pin header. I2S appears on the unpopulated P5 header (GPIO28 to 31), which needs soldering and a custom overlay. The Adafruit guide also notes older 26-pin Pis do not bring out the I2S pins. **Treat as unsupported.** |

The audio jack cannot feed the 3006. If the PCB must also work from the jack,
it needs a second, analog amp path. That is a decision for Bill.

## 4. Amp board settings to check

From the Adafruit guide (verified by search, 2026-11-29):

- GAIN pin: unconnected = 9 dB (default); to Vin = 6 dB; 100 k to Vin = 3 dB;
  to GND = 12 dB; 100 k to GND = 15 dB. For a 1 W speaker, **3 dB** (100 k to
  Vin) is the safest hardware choice. Software volume does the rest.
- SD pin: pulled low (under about 0.16 V) means shutdown. It also selects the
  channel: 0.16 to 0.77 V = (L+R)/2 (the board's own 1 MΩ and 100 kΩ give
  this at 5 V), 0.77 to 1.4 V = Right, above 1.4 V = Left. **A GPIO driving SD
  at 3.3 V gives Left only**. Send identical sound on both channels.
- The guide says speaker impedance must be 4 ohm or more. The 8 ohm speaker is fine.

Output power: the Adafruit page gives 1.8 W into 8 ohm at 5 V (10% distortion),
above the speaker's 1.2 W maximum. Hold the volume below that in software.

## 5. PCB notes

- Keep BCLK short, run it next to a ground, and consider a 33 ohm series
  resistor at the Pi end.
- Put 100 to 470 uF plus 10 uF ceramic near the amp's Vin and GND.
- Run speaker leads as a twisted pair, away from the display and touch lines.
- If the amp board plugs in, give it a 7-pin header or pad row: Vin, GND, DIN,
  BCLK, LRC, SD, GAIN.

## 6. Sources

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
