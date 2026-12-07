# Main board 9: circuit design (starting point for the schematic)

**Status:** design decisions, 2026-12-02. Not drawn in KiCad, not built, not bench-tested.
**Sources:** `main_board_9_pin_analysis.md` (column A pin set), `main_board_9_spec.md`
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
| 2 | The perf (panel) board holds only: the GPIO3 button, the power LED, 3 program buttons, 3 program indicator LEDs. There is no power switch cutting the supply. |
| 3 | The 595s switch LEDs only (color LEDs through MOSFETs, and indicator LEDs). The backlight, amp mute and display reset use real GPIOs. |
| 4 | All 1-Wire devices are powered from 3.3 V (no parasite power). |
| 5 | The 595s share SPI0 with the display (latch = CE1). This is still the pin-analysis choice. Put 0 Ω pads on SRCLK, SER and RCLK so the separate-bus option B stays open. **Assumed; confirm.** |
| 6 | The Ja/Jb/Jc to Pi pin table you gave described cal8. Section 3 replaces it with the board 9 pins. |

## 2. Pi header use (board 9)

| Pin | GPIO | Function | Pin | GPIO | Function |
|---|---|---|---|---|---|
| **1** | | 3.3 V                   | **2** | | 5 V to Ja2 |
| 3 | GPIO2 | spare                 | **4** | | 5 V to amp Vin |
| **5** | GPIO3 | Power button (panel)  | **6** | | GND (panel button ground) |
| 7 | GPIO4 | TSIRQ to Jb1          | 8 | GPIO14 | spare |
| 9 |       | GND                   | 10 | GPIO15 | spare |
| 11 | GPIO17 | TFT /RESET to Ja4   | **12** | GPIO18 | I2S BCLK to amp |
| 13 | GPIO27 | Touch SCL to Jc9    | **14** | | GND |
| 15 | GPIO22 | Touch SDA to Jc8    | 16 | GPIO23 | Panel button 1 |
| **17** |      | 3.3 V                 | 18 | GPIO24 | Panel button 2 |
| **19** | GPIO10 | SPI0 MOSI (to Jc3 and 595 SER) | 20 | | GND (panel buttons) |
| **21** | GPIO9 | SPI0 MISO to Jc4     | 22 | GPIO25 | Panel button 3 |
| **23** | GPIO11 | SPI0 SCLK (to Jc5 and 595 SRCLK) | 24 | GPIO8 | CE0, TFT CS to Jc2 |
| 25 |      | GND                   | 26 | GPIO7 | CE1, 595 RCLK (latch) |
| **27** | GPIO0| Reserved (EEPROM). Do not use.|  **28** | GPIO1 | Reserved (EEPROM). Do not use. |
| 29 | GPIO5 | Amp SD (mute)        | **30** |      | GND |
| 31 | GPIO6 | TFT DC to Jc1        | 32 | GPIO12 | spare (PWM) |
| 33 | GPIO13 | Backlight on/off to Jb2 || 34 | | GND |
| **35** | GPIO19 | I2S LRCLK to amp    | 36 | GPIO16 | 1-Wire data |
| 37 | GPIO26 | Power LED           | 38 | GPIO20 | 595 /OE | 
| **39** |      | GND (panel LED)       | **40** | GPIO21 | I2S DIN to amp  

Spare: GPIO2, GPIO12, GPIO14, GPIO15.

## 3. Display connectors Ja, Jb, Jc (Adafruit 1651, Arduino Uno footprint)

Old = cal8 J1 pin. Keep a 33 Ω series resistor on every signal line to the shield, as on cal8.

| Connector pin | Old J1 | Shield signal | Pi pin | GPIO | Note |
|---|---|---|---|---|---|
| Ja1 | J3 | GND | 6 | n/a | ground |
| Ja2 | J1 | 5 V (Vin) | 2 | n/a | 5 V |
| Ja3 | none | not connected | | | |
| Ja4 | J14 | /RESET | 11 | GPIO17 | UNVERIFIED: whether header RESET reaches the ILI9341 reset. Check with a meter on the shield. |
| Jb1 | J10 | TSIRQ (D2) | 7 | GPIO4 | needs shield TSIRQ jumper closed |
| Jb2 | J9 | LITE (D3) | 33 | GPIO13 | on/off only. Shield LITE/#3 jumper must be **closed**. UNVERIFIED: what D3 drives and its default level. |
| Jb3 | J8 | SD card CS (D4) | none | none | **Not connected to the Pi.** GPIO5 now belongs to the amp. Add a DNP 10 kΩ pull-up pad to 3.3 V on this wire, to be fitted only if an SD card is inserted. |
| Jc1 | J7 | TFT DC (D9) | 31 | GPIO6 | |
| Jc2 | J6 | TFT CS (D10) | 24 | GPIO8 | CE0 |
| Jc3 | J13 | MOSI (D11) | 19 | GPIO10 | |
| Jc4 | J12 | MISO (D12) | 21 | GPIO9 | |
| Jc5 | J11 | SCLK (D13) | 23 | GPIO11 | |
| Jc6 | none | GND | 9 | n/a | ground |
| Jc7 | none | not connected | | | |
| Jc8 | J2 | I2C SDA | 15 | GPIO22 | was GPIO2 on cal8. No pull-up on the main board (the shield has 4.7 kΩ). |
| Jc9 | J4 | I2C SCL | 13 | GPIO27 | was GPIO3 on cal8 |

Shield jumpers (unchanged from cal8, plus LITE): VddIO on **3V**; TSIRQ, SI/11, SO/12, SCK/13 **closed**; LITE/#3 **closed** (new).

Backlight on/off: GPIO13 as a plain output, set by software. No PWM.

## 4. The two 74HC595 chips

Pin numbers are the standard 16-pin package numbers. The datasheet in
`PartDataSheets/` uses the second name in each row (Q0 to Q7, DS, SHCP, STCP, MR, OE, Q7S).

| 595 pin | Name here | Datasheet name | U1 connects to | U2 connects to |
|---|---|---|---|---|
| 1 | QB | Q1 | color LED output 2 | indicator output |
| 2 | QC | Q2 | color LED output 3 | indicator output |
| 3 | QD | Q3 | color LED output 4 | spare |
| 4 | QE | Q4 | color LED output 5 | spare |
| 5 | QF | Q5 | color LED output 6 | spare |
| 6 | QG | Q6 | color LED output 7 | spare |
| 7 | QH | Q7 | spare | spare |
| 8 | GND | GND | ground | ground |
| 9 | QH' (serial out) | Q7S | **to U2 pin 14** | not connected |
| 10 | /SRCLR (clear, active low) | MR | 3.3 V, direct (no GPIO) | same |
| 11 | SRCLK (shift clock) | SHCP | Pi pin 23 (GPIO11) | same net as U1 |
| 12 | RCLK (latch) | STCP | Pi pin 26 (GPIO7, CE1) | same net as U1 |
| 13 | /OE (output enable, active low) | OE | Pi pin 38 (GPIO20), pulled up to 3.3 V by 4.7 kΩ | same net as U1 |
| 14 | SER (serial data in) | DS | Pi pin 19 (GPIO10) | **from U1 pin 9** |
| 15 | QA | Q0 | color LED output 1 | indicator output |
| 16 | VCC | VCC | 3.3 V, 100 nF to GND at the pin | same |

**Output list** (output number = bit in the 16-bit word; U1 holds outputs 1 to 8, U2 holds 9 to 16):

| Output | Chip, pin | Use |
|---|---|---|
| 1 to 7 | U1 pins 15, 1, 2, 3, 4, 5, 6 | Color LEDs 1 to 7, each through an AO3400A MOSFET |
| 8 | U1 pin 7 | Spare |
| 9 to 11 | U2 pins 15, 1, 2 | Panel indicator LEDs 1 to 3 |
| 12 to 16 | U2 pins 3, 4, 5, 6, 7 | Spare (5) |

The 7 color LED count comes from the pin analysis. Output 8 on U1 stays spare in case you want an 8th channel (cal8 had 10 color channels). **Confirm the count.**

- **Data order:** one 16-bit SPI write. The first byte shifted in ends up in U2 (outputs 9 to 16), the second in U1 (outputs 1 to 8).
- **Latching:** the outputs change only when RCLK rises, at the end of a transfer on CE1. Display writes (CE0) never latch.
- **Clock speed:** write the 595s at 4 MHz or less. The chip is rated 20 to 30 MHz at 3.3 V.
- **/OE and boot (checked against the datasheet):** /OE high makes all outputs high-impedance without changing stored data. /SRCLR clears only the shift register, not the latch, so it cannot stop a power-up flash. /OE is the fix. Boot order: /OE high; software writes zeros and latches; then GPIO20 goes low.
- **Pull-up value:** 4.7 kΩ to 3.3 V on /OE. The Pi's GPIO20 has a pull-down at reset, so 4.7 kΩ beats 10 kΩ for margin.

### MOSFET stage (as built on cal8, corrected)

Each color LED channel: 595 output, then **470 Ω in series to the gate**, **10 kΩ from gate to GND** (bleeder), AO3400A. The bleeder holds the gate low while /OE is high. With a 470 Ω series resistor and 10 kΩ bleeder, a high output (about 3.3 V) puts about 3.15 V on the gate, which fully turns the MOSFET on (threshold 1.0 to 1.5 V).

Note: the older cal8 notes (`Colorimeter As built components.txt`, `resume_prompt_2_tricky_bits.md`) say "500K". You say the as-built value is 470 Ω. Those notes probably need correcting.

### Panel indicator LEDs

Each LED from a 595 output through a resistor at the main board end: about 470 Ω gives roughly 3 mA for a green LED. A Hi-Z output (while /OE is high) leaves the LED off. ESD diode at the panel connector.

## 5. Speaker and amp (Adafruit 3006 MAX98357A)

| Amp pin | Functin | Pi pin | Pi GPIO | Other |
|---|---|---|
| 1 | LRC | pin 35 | GPIO19 |
| 2 | BCLK | pin 12 | GPIO18 |
| 3 | DIN | pin 40 | GPIO21 |
| 4 | GAIN | | | 100 kΩ to Vin = 3 dB (footprint for other values) |
| 5 | SD | pin 29 | GPIO5 | High (3.3 V) = on, **Left channel only**. Low = shutdown. See notes below. |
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
  - **Correction:** I earlier said a GPIO driving SD high gives the (L+R)/2 mix. It does not. 3.3 V is above 1.4 V, so the amp plays the **Left** channel only. This is fine if the software sends the same sound on both channels (mono sound in stereo frames). Do not send a sound on the Right channel only.
  - **Boot:** GPIO5 defaults to a pull-up at reset, so SD sits near 2 V and the amp is on (Left) until the overlay sets the pin. It makes no sound with no data. A hiss or pop at start-up is possible. Making SD shut down at boot would need a pull-down of about 2 kΩ, which costs about 1.7 mA when the GPIO drives high. Not planned; decide after bench listening.
- **Mono board facts (same page):** the speaker terminals are 3.5 mm screw blocks, outputs are bridged with no ground connection, Vin 2.5 to 5.5 V, and 5 V into 8 Ω is 1.8 W at 10% distortion. The page says to power-cycle the board after changing the GAIN wiring.
- **Not stated on the page:** the "+" and "−" labels, the 7-pin header order, the on-board GAIN resistor values, and any bulk capacitor values. Read the silkscreen on your board. The 100 to 470 µF capacitor above is my own suggestion.

## 6. 1-Wire connector with ESD protection (all devices 3.3 V powered)

Connector (3 pins): 1 = +3.3 V, 2 = DATA, 3 = GND. The Pi side is GPIO16 (pin 36).

```text
 +3.3 V ──┬── 4.7 kΩ ──┬──────── 100 Ω ──── GPIO16 (pin 36)
          │            │
          │            └──────── connector DATA ──┬── ESD diode ── GND
          │                                       │
          └─────────────────── connector +3.3 V ──┴── ESD diode ── GND (optional)
```

- **4.7 kΩ pull-up** to 3.3 V on the connector side of the 100 Ω resistor.
- **100 Ω in series** between the connector and GPIO16. It limits current if a spark gets past the diode.
- **ESD diode** (single line, one direction, 3.3 V working voltage, ±8 kV contact or better, SOD-523 or SOD-323) on the DATA wire right at the connector, shortest trace to GND.
- **Capacitance:** 1-Wire is slow, but a long sensor cable adds its own capacitance. Prefer a diode under about 50 pF for this line. The 207 pF PESD3V3S1UB suits a short cable; check against your cable length. **UNVERIFIED:** I did not check a specific low-capacitance part.
- **Leakage:** under 2 µA at 3.3 V so the 4.7 kΩ pull-up still holds the line.
- **Power pin:** a second diode on the +3.3 V wire is optional. Put a 0.1 µF bypass capacitor near the connector.
- **Many sensors:** put one ESD diode at each external connector. Internal board connections need none.

## 7. Panel connector (to the perf board)

Wires: GPIO3 button, power LED, button 1, button 2, button 3, indicator LED 1, 2, 3, and grounds. Every wire leaving the box gets an ESD diode at the connector. Button circuits: 100 Ω in series, 100 nF to ground, internal pull-up, as in the spec section 3.

## 8. Open items

1. Color LED count (7 or 8).
2. Meter check: does header RESET reach the ILI9341 reset, and what does D3/LITE do?
3. Confirm shared SPI0 for the 595s (decision 5).
4. Read the 3006's silkscreen for the header order and the +/- terminal marks.
5. Verify the speaker's wire colors on delivery.
6. Software and config changes (`config.txt`, `spi0-2cs` overlay, touch bus 3) per spec section 3.8.
