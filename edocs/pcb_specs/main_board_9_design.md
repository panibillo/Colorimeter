# Main board 9: circuit design (starting point for the schematic)

> **Out of date for KiCad v2 (notice added 2026-12-14).** The pin table and connector names
> below predate `kicad/main_board_9v2/`. The current documents are the 4-part guide
> (`main_board_9_guide_1_functions.md` to `_4_circuits.md`), updated 2026-12-14 to match KiCad,
> and `main_board_9v2_pin_check.md` (comparison and bench tests). Main differences: power LED on
> GPIO5 (Pi-Pin 29); indicator LEDs 1, 2, 3 on GPIO23, GPIO24, GPIO16; button 3 dropped; spares
> GPIO15 and GPIO20; panel parts on the main board (no J10 panel connector); 595 is U2; display sockets
> are J10, J7, J9 (formerly Ja, Jb, Jc); Option M by solder jumpers instead of J11.

**Status:** design decisions, 2026-12-06. Not drawn in KiCad, not built, not bench-tested.
**Dropped options and old pin maps:** `main_board_9_deprecated_options.md`.
**Sources:** `main_board_9_pin_analysis.md` (pin table, rewritten 2026-12-07 to match this file), `main_board_9_spec.md`
(power button), `audio_pin_analysis.md`, `adafruit_1651_rpi_interface_reference_markdown.md`,
cal8 notes, and the 74HC595 datasheet (`PartDataSheets/74HC_HCT595.pdf`).

## 0. How to read this file

- **Pin N** = physical position on the Pi's 40-pin header. **GPIOn** = signal number for code.
- **J-pin** = pin on the new connectors Ja, Jb, Jc, which replace cal8's single J1.
- Items marked **UNVERIFIED** were not confirmed from a source or a bench test.

## 1. Decisions made

| # | Decision |
|---|---|
| 1 | Pi 3 B is preferred. Zero 2 W and Zero W are compatible substitutes (same 40-pin header). |
| 2 | The perf (panel) board holds only: the GPIO3 button, the power LED, 3 program buttons, 3 program indicator LEDs. There is no power switch cutting the supply. The panel connector (J10) is split across both sides of the Pi header. |
| 3 | There is **one** 74HC595 (U1), switching the color LEDs only (through MOSFETs). The second chip (old U2) is removed. The 4 panel LEDs (power plus 3 indicators) run directly from GPIOs. The backlight, amp mute and display reset also use GPIOs. |
| 4 | All 1-Wire devices are powered from 3.3 V (no parasite power). |
| 5 | The 595 shares SPI0 with the display (latch = CE1). **Assumed; confirm.** |
| 6 | Ja, Jb and Jc connect the Adafruit 1651 shield to the Pi. Section 3 gives the board 9 pins. |
| 7 | Pins 8 and 10 (the UART) are used. The serial console stays off. Each part's pin is on the same side of the header as the part. |
| 8 | The USB power cable plugs into the Pi, not the board. The board takes 5 V from header pins 2 and 4. A resettable fuse (PTC, 2 A hold, low resistance) protects that 5 V branch. See section 5A. |
| 9 | All four panel LEDs (power plus 3 indicators) run directly from GPIOs at 3.3 V, **high = on**, LED cathode to ground, 330 Ω series resistor on the main board at the Pi end of the wire. Each LED draws about 2 to 4 mA. The LEDs poke out through the case, so each LED wire has an ESD diode footprint. Option M (MOSFET drive from 5 V, header J11) is kept open. See section 4. |

## 2. Pi header use (board 9)

Pin number styles:

- *Italic* = dedicated use or hardware-fixed (power, ground, power button, I²S, reserved EEPROM pins). Do not change. I treated every ground pin as fixed, because it cannot carry a signal. Which ground serves which wire is still a layout choice.
- **Bold** = free to move.
- Plain = SPI0 and I²C bus pins. The channels are chosen. Do not change.

| Pin | GPIO | Function | Pin | GPIO | Function |
|---|---|---|---|---|---|
| *1* | | *3.3 V* | *2* | | *5 V* to Ja2 |
| **3** | GPIO2 | Backlight on/off to Jb2 | *4* | | *5 V* to amp Vin |
| *5* | *GPIO3* | *Power button (panel)* | *6* | | *GND* (power button ground, Ja1) |
| **7** | GPIO4 | TSIRQ to Jb1 | **8** | GPIO14 | Amp SD (mute) |
| *9* | | *GND* (Jc6) | **10** | GPIO15 | spare |
| **11** | GPIO17 | 1-Wire data | *12* | GPIO18 | I2S BCLK to amp |
| **13** | GPIO27 | Panel button 1 | *14* | | GND |
| **15** | GPIO22 | Panel button 2 | **16** | GPIO23 | Panel indicator LED 3 |
| *17* | | *3.3 V* | **18** | GPIO24 | Panel indicator LED 2 |
| 19 | GPIO10 | *SPI0 MOSI* (to Jc3 and 595 SER) | *20* | | GND |
| 21 | GPIO9 | *SPI0 MISO* to Jc4 | **22** | GPIO25 | 595 /OE |
| 23 | GPIO11 | *SPI0 SCLK* (to Jc5 and 595 SRCLK) | 24 | GPIO8 | *SPI0 CE0*, TFT CS to Jc2 |
| *25* | | *GND* | 26 | GPIO7 | *SPI0 CE1*, 595 RCLK (latch) |
| *27* | *GPIO0* | *Reserved (EEPROM). Do not use.* | *28* | *GPIO1* | *Reserved (EEPROM). Do not use.* |
| **29** | *GPIO5* | Panel button 3 | *30* | | *GND* |
| **31** | GPIO6 | TFT DC to Jc1 | **32** | GPIO12 | TFT /RESET to Ja4 |
| 33 | GPIO13 | Touch SDA (software *I²C*) to Jc8 | *34* | | *GND* (amp) |
| *35* | *GPIO19* | *I2S LRCLK to amp* | **36** | GPIO16 | Power LED |
| 37 | GPIO26 | Touch SCL (software *I²C*) to Jc9 | **38** | GPIO20 | Panel indicator LED 1 |
| *39* | | *GND* | *40* | *GPIO21* | *I2S DIN to amp* |

Spare: pin 10 (GPIO15) and 595 output 8.

**Indicator LEDs:** LED 1 on pin 38, LED 2 on pin 18, LED 3 on pin 16. I used pin 16 for LED 3, not pin 3, because pin 3 carries the backlight. The power LED is on pin 36. All four are high = on (section 4).

**Config lines this implies** (bench-check each; not tested):

- Touch bus: `i2c-gpio` with `i2c_gpio_sda=13,i2c_gpio_scl=26`, bus 3.
- 1-Wire: `w1-gpio` with `gpiopin=17`.
- Power LED: `gpio-led` with `gpio=16`.
- Amp mute: `sdmode-pin=14` on the `max98357a` overlay (parameter name not yet confirmed).
- The serial console stays off (pins 8 and 10 are the UART pins).

**Boot notes:**

- The Pi sets GPIO9 to GPIO27 as inputs with pull-downs at reset, which should keep the indicator LEDs (pins 38, 18, 16) off at boot. High = on wiring was chosen for this reason. The exact state is unverified.
- The power LED (GPIO16, pin 36) is also a pull-down pin, so it stays off until `gpio-led` turns it on. Set `default-state=on` for it if you want it lit as early as the kernel allows.
- GPIO2 (pin 3) has a 1.8 kΩ pull-up to 3.3 V on the Pi. The backlight pin therefore reads high at boot. The LITE level that means "on" is unverified.

## 3. Display connectors Ja, Jb, Jc (Adafruit 1651, Arduino Uno footprint)

Old = cal8 J1 pin. Keep a 33 Ω series resistor on every signal line to the shield, as on cal8.

| Connector pin | Old J1 | Shield signal | Pi pin | GPIO | Note |
|---|---|---|---|---|---|
| Ja1 | J3 | GND | 6 | n/a | ground |
| Ja2 | J1 | 5 V (Vin) | 2 | n/a | 5 V |
| Ja3 | none | not connected | | | |
| Ja4 | J14 | /RESET | 32 | GPIO12 | UNVERIFIED: whether header RESET reaches the ILI9341 reset. Check with a meter on the shield. |
| Jb1 | J10 | TSIRQ (D2) | 7 | GPIO4 | needs shield TSIRQ jumper closed |
| Jb2 | J9 | LITE (D3) | 3 | GPIO2 | on/off only. Shield LITE/#3 jumper must be **closed**. UNVERIFIED: what D3 drives and its default level. |
| Jb3 | J8 | SD card CS (D4) | none | none | **Not connected to the Pi.** GPIO5 now belongs to panel button 3. Add a DNP 10 kΩ pull-up pad to 3.3 V on this wire, to be fitted only if an SD card is inserted. |
| Jc1 | J7 | TFT DC (D9) | 31 | GPIO6 | |
| Jc2 | J6 | TFT CS (D10) | 24 | GPIO8 | CE0 |
| Jc3 | J13 | MOSI (D11) | 19 | GPIO10 | |
| Jc4 | J12 | MISO (D12) | 21 | GPIO9 | |
| Jc5 | J11 | SCLK (D13) | 23 | GPIO11 | |
| Jc6 | none | GND | 9 | n/a | ground |
| Jc7 | none | not connected | | | |
| Jc8 | J2 | I2C SDA | 33 | GPIO13 | was GPIO2 on cal8. No pull-up on the main board (the shield has 4.7 kΩ). |
| Jc9 | J4 | I2C SCL | 37 | GPIO26 | was GPIO3 on cal8 |

Shield jumpers (unchanged from cal8, plus LITE): VddIO on **3V**; TSIRQ, SI/11, SO/12, SCK/13 **closed**; LITE/#3 **closed** (new).

Backlight on/off: GPIO2 (pin 3) as a plain output, set by software. No PWM.

## 4. The 74HC595 (one chip, U1)

Pin numbers are the standard 16-pin package numbers. The datasheet in
`PartDataSheets/` uses the second name in each row (Q0 to Q7, DS, SHCP, STCP, MR, OE, Q7S).

| 595 pin | Name here | Datasheet name | U1 connects to |
|---|---|---|---|
| 1 | QB | Q1 | color LED output 2 |
| 2 | QC | Q2 | color LED output 3 |
| 3 | QD | Q3 | color LED output 4 |
| 4 | QE | Q4 | color LED output 5 |
| 5 | QF | Q5 | color LED output 6 |
| 6 | QG | Q6 | color LED output 7 |
| 7 | QH | Q7 | spare |
| 8 | GND | GND | ground |
| 9 | QH' (serial out) | Q7S | not connected |
| 10 | /SRCLR (clear, active low) | MR | 3.3 V, direct (no GPIO) |
| 11 | SRCLK (shift clock) | SHCP | Pi pin 23 (GPIO11) |
| 12 | RCLK (latch) | STCP | Pi pin 26 (GPIO7, CE1) |
| 13 | /OE (output enable, active low) | OE | Pi pin 22 (GPIO25), pulled up to 3.3 V by 4.7 kΩ |
| 14 | SER (serial data in) | DS | Pi pin 19 (GPIO10) |
| 15 | QA | Q0 | color LED output 1 |
| 16 | VCC | VCC | 3.3 V, 100 nF to GND at the pin |

**Output list** (output number = bit in the 8-bit word):

| Output | Chip, pin | Use |
|---|---|---|
| 1 to 7 | U1 pins 15, 1, 2, 3, 4, 5, 6 | Color LEDs 1 to 7, each through an AO3400A MOSFET |
| 8 | U1 pin 7 | Spare |

The 7 color LED count comes from the pin analysis. Output 8 stays spare in case you want an 8th channel (cal8 had 10 color channels). **Confirm the count.**

- **Data:** one 8-bit SPI write per update, sent on CE1.
- **Latching:** the outputs change only when RCLK rises, at the end of a transfer on CE1. Display writes (CE0) never latch.
- **Clock speed:** write the 595 at 4 MHz or less. The chip is rated 20 to 30 MHz at 3.3 V.
- **/OE and boot (checked against the datasheet):** /OE high makes all outputs high-impedance without changing stored data. /SRCLR clears only the shift register, not the latch, so it cannot stop a power-up flash. /OE is the fix. Boot order: /OE high; software writes zeros and latches; then GPIO25 goes low.
- **Pull-up value:** 4.7 kΩ to 3.3 V on /OE. The Pi's GPIO25 has a pull-down at reset, so 4.7 kΩ beats 10 kΩ for margin.

### MOSFET stage (as built on cal8)

Each color LED channel: 595 output, then **470 Ω in series to the gate**, **10 kΩ from gate to GND** (bleeder), AO3400A. The bleeder holds the gate low while /OE is high. With a 470 Ω series resistor and 10 kΩ bleeder, a high output (about 3.3 V) puts about 3.15 V on the gate, which fully turns the MOSFET on (threshold 1.0 to 1.5 V).

### Panel LEDs (power LED and 3 indicators)

None of these use a 595. Each is driven directly by a GPIO at 3.3 V:

```text
 GPIO (pin 36, 38, 18 or 16) ──── 330 Ω ──── (J10 wire) ──── LED anode
                                                         LED cathode ──── GND
```

- **High = on.** Do not wire them low = on (LED anode to 3.3 V). The Pi's pull-downs at reset would light the LEDs during boot, and a halted Pi would leave the power LED lit.
- **Current limit:** 8 mA or less per LED. That is the Pi's default pin drive, so no configuration is needed. Four LEDs at 8 mA is 32 mA, under the roughly 50 mA group limit. The 20 mA LED rating is a maximum, not a target. 2 to 5 mA is bright enough for an indicator.
- **Resistor: 330 Ω on all four channels**, at the Pi end of the wire (on the main board, not at the LED). A wire shorted to ground then passes only 3.3 V ÷ 330 Ω = 10 mA, which the pin can take.
- **Bench test (2026-12-07):** an Inland blue LED (rated 2.8 to 3.6 V, 20 mA) with a 200 Ω resistor drew 4 mA at 3.300 V, 2 mA at 3.001 V and 1 mA at 2.800 V. It lit reliably down to 2.9 V, and its brightness changed by less than half over that range. That puts its forward voltage at about 2.5 to 2.6 V at these low currents, not the 3.0 V of its label. Direct drive from 3.3 V therefore works for blue.
- **Expected current at 330 Ω** (estimates, with the pin at about 3.2 V): blue about 2 mA, red about 4 mA. A bench check of each LED type you actually use is still needed, because forward voltage varies between types and reels.
- **ESD:** the LEDs poke out through the case, so a person can touch the lens. Put an ESD diode footprint at the connector on each of the four LED wires (populate if the check in the spec fails). Add a grounded copper strip around the lenses, connected at one point, the perf board ground socket. Layout, connection and checks are in `main_board_9_spec.md` section 3.11.

### Option M (kept open): panel LEDs through MOSFETs from 5 V

Keep this option until the LED requirements are final. It uses the same four
GPIOs (pins 36, 38, 18, 16), so the pin map does not change. Each channel is the
same stage as the color LEDs:

```text
 GPIO ── 470 Ω ──┬── gate               J11 +5 V ──── (panel board: R_led ── LED anode)
                 │    AO3400A           J11 LEDn ──── (panel board: LED cathode)
               10 kΩ  drain ── J11 LEDn pin
                 │    source ── GND
                GND
```

- **What it buys:** the GPIO supplies only the gate current, so the LED current is
  not limited by the Pi's pin limits (8 mA default, about 50 mA per group), and
  any LED color works from 5 V. The Pi pins are isolated from the panel wires.
- **Separate header, J11.** The direct-drive header J10 sends a 3.3 V signal to
  the LED **anode**. Option M sends the MOSFET drain to the LED **cathode**, with
  the anode on +5 V. The two cannot share a pin, so option M has its own header
  J11: one common +5 V pin, plus one drain pin per LED (5 pins). (J11 is a new part
  reference. It is not the old cal8 J1 pin 11 in section 3.)
- **Panel board decides.** A panel board connects each LED either directly (J10)
  or through a MOSFET (J11), in any mix, and does not connect unused pins.
  - A motherboard populated for a different choice than the panel board may not
    light the LED, but it cannot be damaged.
  - A fully populated motherboard (both options) works for any panel board.
- **LED resistor on the panel board.** The resistor depends on the LED color,
  which the panel board chooses. Put R_led, (5 V − forward voltage) ÷ current, in
  series with each LED on the panel board. For a red LED at 10 mA, about 300 Ω.
  The tradeoff: a short on the +5 V wire is limited only by the fuse (section 5A),
  not by a resistor. The wires run inside the case, so this is accepted.
- **Avoid cross-plugging.** The one damage path is a panel plugged into the wrong
  header: a direct-drive panel has ground pins that could land on the +5 V pin of
  J11, and a MOSFET panel on J10 lights its LEDs backward. Use a different
  connector series or pin count for J10 and J11, and label both on the silkscreen.
- **Boot:** the 10 kΩ bleeder holds each gate low, so the LEDs are off at boot, and
  a halted Pi leaves the power LED dark.
- **ESD:** the LEDs poke out through the case, so put diode footprints on each
  J11 LED wire, as for J10 (section 4 above, spec section 3.11).
- **Fuse budget:** the four LEDs add 0.014 A (minimum) to 0.065 A (maximum) to the
  5 V branch, so the worst case is about 1.57 A, about 78% of a 2 A fuse
  (section 5A).
- **Layout:** the four LED GPIOs (pins 16, 18, 36, 38) are all on the even side of
  the Pi header, so J11 and the four MOSFET stages fit on that side. For
  direct-drive-only builds, leave the MOSFETs, bleeders, gate resistors and J11
  unpopulated (DNP). Footprints for all of them are kept on the board.

## 5. Speaker and amp (Adafruit 3006 MAX98357A)

| Amp pin | Function | Pi pin | Pi GPIO | Other |
|---|---|---|---|---|
| 1 | LRC | pin 35 | GPIO19 |
| 2 | BCLK | pin 12 | GPIO18 |
| 3 | DIN | pin 40 | GPIO21 |
| 4 | GAIN | | | 100 kΩ to Vin = 3 dB (footprint for other values) |
| 5 | SD | pin 8 | GPIO14 | High (3.3 V) = on, **Left channel only**. Low = shutdown. See notes below. |
| 6 | GND | | | ground (Pi pin 34, near pin 35) |
| 7 | Vin | pin 4 | +5V | put 100 to 470 µF plus 10 µF ceramic near the pin |
| | + | | | Connect **red** speaker wire |
| | − | | | Connect **black** speaker wire |

- **Never ground the speaker −:** the amp output is a bridge (BTL). Neither speaker wire may touch ground.
- **Power:** 5 V can give 1.8 W at 10% distortion. The speaker is rated 1 W normal and 1.2 W maximum. Hold the volume below that in software.
- **SD levels (Adafruit 3006 pinout page, read 2026-12-02):** 
    - under 0.16 V = shutdown; 
    - 0.16 to 0.77 V = (L+R)/2; 
    - 0.77 to 1.4 V = Right only; 
    - above 1.4 V = Left only. 
    - The board has a 1 MΩ resistor from SD to Vin and an internal 100 kΩ pull-down. At 5 V that makes about 0.45 V, which is the (L+R)/2 mix.
  - **Channel:** 3.3 V is above 1.4 V, so a GPIO driving SD high plays the **Left** channel only. That is fine if the software sends the same sound on both channels (mono sound in stereo frames). Do not send a sound on the Right channel only.
  - **Boot:** GPIO14 (pin 8) defaults to a pull-down at reset (with the serial console off). With the board's 1 MΩ to Vin and its 100 kΩ pull-down, SD then sits near the 0.16 V shutdown threshold. **UNVERIFIED:** whether the amp is off or in the (L+R)/2 mode at boot. Listen on the bench. If it matters, a pull-down of about 2 kΩ forces shutdown, at about 1.7 mA when the GPIO drives high.
- **Mono board facts (same page):** the speaker terminals are 3.5 mm screw blocks, outputs are bridged with no ground connection, Vin 2.5 to 5.5 V, and 5 V into 8 Ω is 1.8 W at 10% distortion. The page says to power-cycle the board after changing the GAIN wiring.
- **Not stated on the page:** the "+" and "−" labels, the 7-pin header order, the on-board GAIN resistor values, and any bulk capacitor values. Read the silkscreen on your board. The 100 to 470 µF capacitor above is my own suggestion.

## 5A. 5 V branch and fuse

Power enters through the Pi's micro-USB port. The board takes 5 V from header pins 2 and 4. The Pi Zero has no fuse of its own, and a Pi 3 B's fuse is bypassed by the header pins. A fault on the board's 5 V would therefore be limited only by the wall supply.

**Worst-case load on the board's 5 V branch:**

| Load | Current |
|---|---|
| Display shield and backlight (Ja2) | about 0.2 A |
| Amp, loud peaks (pin 4) | about 0.5 A |
| 4 color LEDs, measured (2026-12-06) | 0.28 A (minimum) to 0.80 A (maximum) |
| **Total, worst case** | **about 1.5 A**. Typical continuous load is about 1.0 to 1.3 A. |

- The color LEDs run from 5 V, switched low-side by the AO3400A, as on cal8. Your measurements (at 5.000 V) are 0.07 A to 0.20 A per LED, 4 on at a time.
- **Panel LEDs are not in this table.** They run from the GPIOs at 3.3 V (section 4). If option M is used, add 0.014 A (minimum) to 0.065 A (maximum), for a worst case of about 1.57 A.
- **Fuse:** resettable PTC, **2 A hold**, trips at about 4 A, rated 6 V or more, 1812 or 1206 size. Pick a **low-resistance** part, about 0.03 to 0.08 Ω, which gives about 50 to 120 mV at 1.5 A (UNVERIFIED, from memory). Candidate families: Bourns MF-MSMF and Littelfuse 1812L (UNVERIFIED part numbers; check each datasheet for the resistance and the hold current at temperature).
- **Heat derating:** a PTC's hold current falls as it warms. Inside a case at 40 to 60 °C, a 2 A part may hold only about 1.4 to 1.7 A, which is close to the 1.5 A worst case. If it nuisance-trips in testing, use a 2.5 A hold part. Check the derating curve in the datasheet.
- **Limit:** a PTC takes a moment to trip, and a 2.5 A wall supply limits its own current before a 2 A part trips fast. A hard short may leave the PTC hot but not tripped while the supply sags. That is still safe for the wiring. The PTC chiefly covers bigger supplies or power banks.
- **Aging:** a tripped PTC's resistance stays slightly higher afterward. If the drop at the Pi header looks high after a trip, replace the part.
- **Traces:** make the 5 V traces 0.75 mm or wider so the fuse opens before the trace does.
- **Placement:** join header pins 2 and 4 first, then one fuse (it protects against abnormal board failure only), then every other 5 V load on the board (Ja2, amp Vin, color LEDs). The Pi's own power is not fused, and it keeps running if the fuse trips.
- **What it does not cover:** the 3.3 V pins and GPIO. The Pi limits those itself.
- **Bulk capacitance after the fuse:** 100 to 470 µF plus 10 µF ceramic near the amp's Vin (section 5).
- **Wall supply and cable:** the Pi Zero draws 0.3 to 0.6 A through the same USB cable, so the total can exceed 2.3 A. Use a 2.5 A or better supply and a short, good cable.

## 6. 1-Wire connector with ESD protection (all devices 3.3 V powered)

Connector: **GX12, 3 pins** (twist-lock "aviation" connector, keyed, panel-mount with a cable plug). Buy from a known seller, since quality varies. Pins: 1 = +3.3 V, 2 = DATA, 3 = GND. The key prevents reversed plugging, which can destroy a DS18B20. Metal shell: leave it floating or tie it to ground at the board end only. The Pi side is GPIO17 (pin 11).

```text
 +3.3 V ──┬── 4.7 kΩ ──┬──────── 100 Ω ──── GPIO17 (pin 11)
          │            │
          │            └──────── connector DATA ──┬── ESD diode ── GND
          │                                       │
          └─────────────────── connector +3.3 V ──┴── ESD diode ── GND (optional)
```

- **4.7 kΩ pull-up** to 3.3 V on the connector side of the 100 Ω resistor.
- **100 Ω in series** between the connector and GPIO17. It limits current if a spark gets past the diode.
- **ESD diode** (single line, one direction, 3.3 V working voltage, ±8 kV contact or better, SOD-523 or SOD-323) on the DATA wire right at the connector, shortest trace to GND.
- **Capacitance:** 1-Wire is slow, but a long sensor cable adds its own capacitance. Prefer a diode under about 50 pF for this line. The 207 pF PESD3V3S1UB suits a short cable; check against your cable length. **UNVERIFIED:** I did not check a specific low-capacitance part.
- **Leakage:** under 2 µA at 3.3 V so the 4.7 kΩ pull-up still holds the line.
- **Power pin:** a second diode on the +3.3 V wire is optional. Put a 0.1 µF bypass capacitor near the connector.
- **Many sensors:** put one ESD diode at each external connector. Internal board connections need none.

## 7. Panel connector (to the perf board)

The panel connector J10 is split across both sides of the Pi header, so each wire takes the pin on its own side. Option M adds a second header, J11, on the even side (section 4).

| Panel wire | Pi pin | GPIO |
|---|---|---|
| Power button | 5 | GPIO3 |
| Button 1 | 13 | GPIO27 |
| Button 2 | 15 | GPIO22 |
| Button 3 | 29 | GPIO5 |
| Power LED | 36 | GPIO16 |
| Indicator LED 1 | 38 | GPIO20 |
| Indicator LED 2 | 18 | GPIO24 |
| Indicator LED 3 | 16 | GPIO23 |

Grounds: use the nearest ground pin on the same side as the wire (odd 9, 25, 39; even 6, 14, 20, 30, 34). The exact ground pin for each wire is a layout choice.

- **ESD:** the four button wires (power button and buttons 1 to 3) get an ESD diode at the connector. The four LED wires get a diode footprint too, because the LEDs poke out through the case (section 4 and spec 3.11).
- **Button circuit:** 100 Ω in series, **100 nF** (0.1 µF, not µF) to ground, internal pull-up, as in the spec section 3. Figures, numbers and checks for buttons 1 to 3 are in `main_board_9_spec.md` section 3.2a. The 100 nF part is a ceramic SMD capacitor, **X7R**, 0603 or 0805, **16 V or more**. Avoid Y5V and Z5U. Do not use thin film or radial parts.
- **Debounce:** the 100 Ω × 100 nF filter has a 10 µs time constant. It blunts noise and ESD at the pin but does not debounce a button. Debounce in software.

## 8. Open items

1. Color LED count (7 or 8).
2. Meter check: does header RESET reach the ILI9341 reset, and what does D3/LITE do?
3. Confirm shared SPI0 for the 595 (decision 5).
4. Read the 3006's silkscreen for the header order and the +/- terminal marks.
5. Verify the speaker's wire colors on delivery.
6. Confirm that the four panel LEDs stay off during boot (GPIO pull-downs), and that the backlight state at boot (GPIO2 pull-up) is acceptable.
7. Bench-test each LED type at 330 Ω from the Pi's 3.3 V (section 4). Only one Inland blue LED has been measured.
8. Confirm the panel LEDs stay on 3.3 V GPIO drive (not 5 V), and check the PTC part numbers, resistance and hold current at case temperature against the datasheet (section 5A).
9. Decide panel LED drive when the LED requirements are final: direct GPIO (section 4) or option M, MOSFETs from 5 V.
10. Software and config changes (`config.txt`, `spi0-2cs` overlay, touch bus 3, `w1-gpio`, `gpio-led`) per spec section 3.8.
