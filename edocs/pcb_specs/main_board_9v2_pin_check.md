# Main board 9v2: pin check against the KiCad files, and the pin function tests

**Written 2026-12-14. Revised the same day** after Bill's answers and his KiCad edits
(PCB saved 18:39), and again for the power LED move to GPIO5 (PCB saved 22:28). Compares the board 9 design documents with
`kicad/main_board_9v2/main_board_9v2.kicad_pcb`, read pad by pad. The schematic and the PCB
hold the same list of parts.

**Bench results, 2026-12-15** (Pi 3 B, fresh OS, `docs/commissioning/board9_bench_test.md`):
tests 1 to 8 and W **passed**, including reset reaching the display and touch on bus 3.
Backlight on = high; the shield's D3 pull-up goes to 3.3 V (safe for Pi-Pin 3).
**Not run:** test 9 (595 and /OE) and test F (everything at once). Test S1 (SW1 contacts)
waits for the LC1258; JP1/JP8 let it be settled after the fab.
**KiCad (PCB saved 2026-12-14 22:37):** R49 = 4.7 kΩ. ESD diodes D1 to D9 all on SOD-523
(matches the uClamp3301H datasheet), pad 1 (cathode) on the signal, pad 2 on GND. Bill fits
the parts himself, so part values in KiCad do not hold up the fab.

The 4-part guide (`main_board_9_guide_1_functions.md` to `_4_circuits.md`) was updated
the same day to match KiCad v2. This file keeps the comparison, the decisions, and the
bench test plan.

Naming: **Pi-Pin N** = header position, **GPIO N** = signal number. KiCad v2 part names:
**U1** = Pi header, **U2** = 74HC595, **J10, J7, J9** = display sockets (formerly Ja, Jb, Jc),
**J2** = amp socket.

## 1. Which documents were current

No document had been written for v2 itself. The newest pin documents were the 4-part guide
(2026-12-07, edited 12-09), with part 2 as the main pin table. `main_board_9_design.md`
section 2 had the same pins and now carries a notice that it is out of date for v2.
Superseded before this check: `main_board_9_design_v1.md`, `main_board_9_spec-v0.md`,
`main_board_9_pin_analysis.md`.

## 2. Pin-by-pin comparison (guide before 2026-12-14 against KiCad v2)

✓ = matched. ✗ = differed (see section 3 for what was decided).

| Pi-Pin | GPIO | Guide said | KiCad v2 has | |
|---|---|---|---|---|
| 1 | | 3.3 V | +3.3V | ✓ |
| 2, 4 | | 5 V, joined, then the fuse | F1 pad 1 | ✓ |
| 3 | GPIO2 | Backlight to Jb-2 | R18 33 Ω to J7-2 (LITE) | ✓ |
| 5 | GPIO3 | Power button | R43 100 Ω, C5 100 nF, D2, SW1 pad 2 | ✓ pin. Switch wiring: **A** |
| 7 | GPIO4 | TSIRQ to Jb-1 | R29 33 Ω to J7-1 | ✓ |
| 8 | GPIO14 | Amp SD | R44 33 Ω to J2-5 | ✓ |
| 10 | GPIO15 | Spare | not connected | ✓ |
| 11 | GPIO17 | 1-Wire | R28 100 Ω; R1 4.7 kΩ; D1; U4, J4-2, J5-2, J6-2 | ✓ (connector changed) |
| 12 | GPIO18 | I²S BCLK | R39 33 Ω to J2-2 | ✓ |
| 13 | GPIO27 | Button 1 | R37, C6, D3, SW2 | ✓ |
| 15 | GPIO22 | Button 2 | R36, C7, D4, SW3 | ✓ |
| 16 | GPIO23 | Indicator LED 3 | Indicator LED 1 (D12), R10; Q8 via R50 | ✗ **F** |
| 17 | | 3.3 V | not wired | ✓ (the Pi joins it to Pi-Pin 1) |
| 18 | GPIO24 | Indicator LED 2 | Indicator LED 2 (D13), R11; Q11 via R58 | ✓ |
| 19 | GPIO10 | MOSI to display and 595 | R27 33 Ω to J9-3 and U2-14 | ✓ |
| 21 | GPIO9 | MISO to display | R26 33 Ω to J9-4 | ✓ |
| 22 | GPIO25 | 595 /OE, 4.7 kΩ pull-up | R38 33 Ω to U2-13; R49 pull-up added at 22:28, **valued 470 Ω** | ✗ **C** |
| 23 | GPIO11 | SCLK to display and 595 | R25 33 Ω to J9-5 and U2-11 | ✓ |
| 24 | GPIO8 | CE0 to display | R35 33 Ω to J9-2 | ✓ |
| 26 | GPIO7 | CE1 = 595 latch | R40 33 Ω to U2-12 | ✓ |
| 27, 28 | GPIO0, 1 | Reserved | no holes in the footprint | ✗ **B** |
| 29 | GPIO5 | Button 3 | **Power LED** (D10), R9, D6 (moved here from Pi-Pin 38 at 22:28) | ✗ **G**, **I** |
| 31 | GPIO6 | Display DC | R20 33 Ω to J9-1 | ✓ |
| 32 | GPIO12 | Display reset | R45 33 Ω to J10-4 | ✓ |
| 33 | GPIO13 | Touch SDA | R22 33 Ω to J9-8 | ✓ |
| 35 | GPIO19 | I²S LRCLK | R34 33 Ω to J2-1 | ✓ |
| 36 | GPIO16 | Power LED | Indicator LED 3 (D14), R12; Q9 via R59 | ✗ **F** |
| 37 | GPIO26 | Touch SCL | R24 33 Ω to J9-9 | ✓ |
| 38 | GPIO20 | Indicator LED 1 | not connected (power LED was here until 22:28) | ✗ **F**, **I** |
| 40 | GPIO21 | I²S DIN | R42 33 Ω to J2-3 | ✓ |
| all grounds | | GND | GND | ✓ |

Also matching: the 595's outputs (U2-15, 1 to 6 to color LEDs 1 to 7 through 470 Ω, 10 kΩ
bleeders and AO3400A), U2-7 spare, U2-9 open, U2-10 and U2-16 on 3.3 V; the display
sockets; the amp socket J2 (LRC, BCLK, DIN, GAIN, SD, GND, Vin) with R8 100 kΩ GAIN to 5 V
(3 dB).

## 3. Findings and decisions

| | Finding | Decision (Bill, 2026-12-14) | Status |
|---|---|---|---|
| **A** | SW1 is a two-way switch (pad 2 = common). Both other pads were on ground, so GPIO3 would read low all the time. | Solder jumpers on pads 1 and 3, so the right contact can be chosen once the button's behavior is known. | **Done in KiCad:** JP1 (closed as made) on pad 1, JP8 (open) on pad 3. Close exactly one; pick it with test T1 below. |
| **B** | The header footprint has no holes for Pi-Pins 27 and 28. | Pull sockets 27 and 28 from the 2×20 header. The Pi's pins there touch nothing. | Accepted. Note it in the assembly steps. |
| **C** | The 4.7 kΩ /OE pull-up is missing. | Add it once confirmed. | **Confirmed correct** (below). Added as **R49**, but its value in both the schematic and the PCB is **R470 (470 Ω)**. **Change it to 4.7 kΩ** (see below). |
| **D** | R50 had no value. | Fixed. | **Done:** R50 = 470 Ω. |
| **E** | ESD diode voltages not chosen. | uClamp3301H (3.3 V) ordered for the 3.3 V lines; 5 V parts where a line can reach 5 V (Option M). Note it in the docs. | D2, D3, D4 set to uClamp3301H. D11, D15, D16 marked 5 V. **Still "ESD5Zxx": D1, D6 (3.3 V lines, uClamp suits them) and D7, D8, D9** (indicator LED anodes: 5 V in Option M). Documented in guide part 4, sections 4.2 and 4.3. |
| **F** | Panel LEDs renumbered; the power LED moved to GPIO20. | Update the documents. | **Done.** Guide parts 1 to 4 follow KiCad. The GPIO20 question was then removed by item I. |
| F2 | Option M with R10 to R12 fitted would push 5 V into the GPIOs. | Bill is aware. | Documented in guide part 4, section 4.1. |
| **G** | Button 3 (GPIO5) missing. | Confirmed: button 3 is gone. | GPIO5 (Pi-Pin 29) was spare, and now drives the power LED (item I). |
| **I** | Power LED on GPIO20 might be taken by the audio overlay (an I²S pin). | Bill moved it to GPIO5 (Pi-Pin 29), 22:28. | **Checked: allowed** (below). Spares are now GPIO15 and GPIO20. Test T2 is replaced by a simple LED check. |
| H | Small items: no SD-card CS pull-up pad (J7-3); net misspelled "D4-SC CS"; GX12 replaced by J4/J5/J6; only one 3.3 V capacitor (C3); no ground pad near the LEDs for the copper strip. | | Noted in the guide. Not blocking. |

### C. The /OE pull-up: confirmed

The pull-up is **not** about the Pi needing time to set up an internal pull-up. GPIO25 has no
pull-up at reset. It has a **pull-down**, and a low /OE turns the 595's outputs **on**. The
595's latch holds random bits from power-on. Without the resistor, random color LEDs can light
from power-on through the whole boot (many seconds), and again whenever the Pi reboots or halts.
A `config.txt` setting cannot cover the time before the firmware runs, or a halted Pi.

Worst case at reset: 4.7 kΩ up against the Pi's 50 kΩ pull-down gives 3.3 × 50 ÷ 54.7 =
**3.02 V** on /OE. The 74HC595 datasheet's "high" threshold is 0.7 × VCC = **2.31 V** at 3.3 V.
That is 0.7 V of margin (10 kΩ would leave 0.38 V). When software drives GPIO25 low, the
resistor draws 0.7 mA. R38 (33 Ω) makes no difference. While /OE is high the outputs float and
the 10 kΩ gate bleeders keep every MOSFET off. **Fit 4.7 kΩ from U2-13 to 3.3 V, on the U2 side
of R38.** The chip must be a 74HC595, not a 74HCT595 (HCT needs a 4.5 to 5.5 V supply).

**R49 as drawn is 470 Ω, not 4.7 kΩ.** The schematic and the PCB both give its value as `R470`.
It would still keep the LEDs off at reset (/OE near 3.3 V), and /OE would still read low when
GPIO25 drives low (3.3 × 33 ÷ 503 = 0.22 V). But GPIO25 would then sink **6.6 mA** the whole
time the LEDs are enabled, ten times the 0.7 mA planned, and close to the Pi's default 8 mA drive
setting. Nothing gains from it. **Change R49's value to 4.7 kΩ (`R4K7`, as R1 uses).**

### I. Power LED on GPIO5 (Pi-Pin 29): checked, allowed

- **The pad exists.** The header footprint lacks only Pi-Pins 27 and 28. Pi-Pin 29 is wired to
  R9 (net "PWR LED"); Pi-Pin 38 is now unconnected.
- **No setting in the board 9 `config.txt` uses GPIO5.** SPI0 is GPIO7 to GPIO11; touch is GPIO13
  and GPIO26; 1-Wire is GPIO17; audio is GPIO18, 19, 21 with SD on GPIO14; the power button is
  GPIO3. The overlays whose default pin is not used here (w1-gpio GPIO4, gpio-shutdown GPIO3)
  are not GPIO5 either.
- **Its special functions are not used.** GPIO5's alternate function is a clock output
  (GPCLK1). It is off unless an overlay asks for it; `gpio-led` makes the pin a plain output.
- **On the shield, GPIO5 was the SD-card chip select (cal8).** On board 9, J7-3 is not
  connected, so there is no clash.
- **One difference from GPIO20: reset state.** GPIO0 to GPIO8 start with a **pull-up** (about
  50 kΩ), not a pull-down. From power-on until the kernel runs `gpio-led`, a tiny current flows
  through the pull-up, R9 and the LED: (3.3 − about 2) V ÷ 50 kΩ ≈ **25 µA**. A modern LED can
  glow faintly at that current in a dim room. It is harmless, and arguably useful ("power is on,
  not booted yet"). Bench check: note whether the glow is visible, and whether a halted Pi
  shows off or a faint glow. **UNVERIFIED** what GPIO5 does after halt.
- With the power LED off GPIO20, the I²S question no longer matters for the board. It still
  applies if GPIO20 is ever used as a spare.

## 4. Pin function tests (bench, before the fab)

**The step-by-step plan for the bench is now `docs/commissioning/board9_bench_test.md`**
(2026-12-14), with `provisioning/bench/board9_setup.sh` and `board9_bench_test.py`. This
section keeps the reasoning.

Goal: show that every pin can do its job **with all the board 9 settings loaded at once**.
Wire the real parts (display shield, amp, DS18B20, buttons, LEDs, one 595 with a MOSFET and
LED) to a Pi with jumper wires on the **board 9 Pi-Pins**, through the same series resistors.

### 4.1 Tests that can change the board (do these first)

| # | Test | Passes when | If it fails |
|---|---|---|---|
| **T1** | SW1 contacts: meter on a loose LC1258, pad 2 to pad 1, then pad 2 to pad 3, released and pressed. | You know which outer pad touches pad 2 **only while pressed**. | Not a failure: close that pad's jumper (JP1 = pad 1, JP8 = pad 3) and leave the other open. |
| **T2** | Power LED on GPIO5 with everything loaded: boot with the full `config.txt` below, run `pinctrl get 5`, play a sound, then halt. | `pinctrl` shows GPIO5 as an output, driven high. The LED stays lit through the sound. Note the faint glow before boot and the state after halt. | Unlikely to fail. If something does take GPIO5, move the LED to GPIO15 (Pi-Pin 10). |
| **T3** | 595 power-up with the 4.7 kΩ pull-up on the breadboard: power-cycle several times with the color LEDs connected. | No color LED lights until software writes zeros and drives GPIO25 low. | Check the pull-up value (4.7 kΩ, not 470 Ω) and the chip type (HC, not HCT). |

### 4.2 Test `config.txt` (bench-check each line)

```text
dtparam=i2c_arm=off          # GPIO2 and GPIO3 are not the hardware I2C bus on board 9
dtparam=spi=on               # SPI0: CE0 = display, CE1 = 595 latch
enable_uart=0                # GPIO14 = amp SD, GPIO15 = spare
dtparam=audio=off
gpio=27,22=ip,pu             # button pull-ups early (syntax unverified)
dtoverlay=i2c-gpio,bus=3,i2c_gpio_sda=13,i2c_gpio_scl=26,i2c_gpio_delay_us=2
dtoverlay=w1-gpio,gpiopin=17         # default is GPIO4 (= TSIRQ here), so gpiopin is required
dtoverlay=gpio-led,gpio=5,label=panel_led,trigger=default-on   # power LED, Pi-Pin 29
dtoverlay=max98357a,sdmode-pin=14    # default sdmode pin believed to be GPIO4: check README
```

- **No `gpio-shutdown` overlay.** Guide part 3, section 3.2: the power button is read by a separate service, and wake-from-halt needs no overlay.
- Check the parameter names of `max98357a` (and its default pin) and `gpio-led` in `/boot/firmware/overlays/README` on the Pi.
- **Do not enable SPI1.** It would take GPIO16 to GPIO21 (indicator LED 3 and I²S).

### 4.3 Per-pin tests

| Pi-Pin | GPIO | Function | Test | Passes when |
|---|---|---|---|---|
| 3 | GPIO2 | Backlight | `pinctrl set 2 op dl`, then `dh` | Backlight turns off and on. Done 2026-12-15: on = high. Shield D3 measured 3.3 V with only 5 V and GND connected (safe). |
| 5 | GPIO3 | Power button | `pinctrl get 3` released and pressed. Then `sudo halt`, wait, press. | `hi` released, `lo` pressed. A press wakes the halted Pi. |
| 7 | GPIO4 | TSIRQ | `pinctrl get 4` with a finger on and off the screen | Level changes with touch |
| 8 | GPIO14 | Amp SD | Section 5 | Section 5 |
| 11 | GPIO17 | 1-Wire | `cat /sys/bus/w1/devices/28-*/temperature` | Sensible temperature, also with a sensor on a long cable |
| 12, 35, 40 | GPIO18, 19, 21 | I²S | Section 5 | Section 5 |
| 13, 15 | GPIO27, 22 | Buttons 1, 2 | `pinctrl get 27` (and 22) right after boot, released and pressed | `hi` released, `lo` pressed. Note the level before the pull-up line takes effect. |
| 16, 18, 36 | GPIO23, 24, 16 | Indicator LEDs 1 to 3 | `pinctrl set N op dh`, then `dl` | LED on, then off. Measure the current (2 to 4 mA expected). |
| 29 | GPIO5 | Power LED | T2, plus a boot and a halt | Off or a faint glow in early boot, on once the kernel starts, off (or faint glow) after halt |
| 19, 21, 23, 24 | GPIO10, 9, 11, 8 | SPI0 to the display | Run the display with DC = GPIO6, reset = GPIO12, CS = CE0 | Clean picture, no stray marks while the 595 is written |
| 19, 23, 26 | GPIO10, 11, 7 | SPI0 CE1 to the 595 | Python `spidev`, bus 0, device 1: write one byte per color LED | Only the matching LED lights. Display writes do not change the LEDs. |
| 22 | GPIO25 | 595 /OE | T3, then `pinctrl set 25 op dl` after writing 0 | No flash at power-up. Outputs work only when /OE is low. |
| 31 | GPIO6 | Display DC | covered by the display test | |
| 32 | GPIO12 | Display reset | Hold low with `pinctrl`: does the display blank? | Confirms that the header's RESET reaches the ILI9341 (unverified) |
| 33, 37 | GPIO13, 26 | Touch I²C | `i2cdetect -y 3` | The TSC2007 answers at 0x48. Touch works in the app. |
| 10, 38 | GPIO15, 20 | Spares | nothing to test | |

After a full boot with everything loaded, run
`for g in $(seq 2 27); do pinctrl get $g; done` once and keep the listing.
It records the real function of every pin, so you can see that no overlay took a pin it
should not have.

## 5. Audio test: Adafruit 3006 (MAX98357A) and speaker

**Before power:**

1. Read the amp board's silkscreen and confirm its header order matches J2:
   LRC, BCLK, DIN, GAIN, SD, GND, Vin.
2. Wire: Vin to Pi-Pin 2 or 4 (5 V), GND to any ground, LRC to Pi-Pin 35, BCLK to Pi-Pin 12,
   DIN to Pi-Pin 40, SD to Pi-Pin 8. Put 33 Ω in each signal wire, as on the board.
   Fit 100 kΩ from GAIN to Vin.
3. Speaker on the amp's terminal block. **Neither speaker wire may touch ground.**

**Tests:**

| # | Step | Passes when |
|---|---|---|
| 1 | Meter on SD during boot, before the overlay loads | Under 0.16 V (shut down: no hiss, no pop). The guide expects it near the threshold, so record the number. |
| 2 | `aplay -l` | A MAX98357A card is listed |
| 3 | Play a quiet two-channel 440 Hz tone (below) | Clear tone, no distortion |
| 4 | SD voltage while playing | Above 1.4 V (left-channel mode) |
| 5 | Same tone on the left channel only, then the right only | Left plays, right is silent. So the app must send its sound on both channels. |
| 6 | SD voltage and noise after playing stops | SD back below 0.16 V. No idle hiss. Note any pop at start or end. |
| 7 | Loudness at 3 dB gain with the app's beep | Loud enough. If not, try GAIN open (9 dB). Power-cycle the amp after each change. |
| 8 | Loudest beep while the display redraws and color LEDs are on | `vcgencmd get_throttled` stays `0x0`. No screen flicker. No clicks from SPI traffic. |
| 9 | Power LED during and after sounds (part of test T2) | The LED stays lit |

Test tone, at one tenth of full scale so the 1 W speaker is safe:

```bash
.venv/bin/python3 -c "
import wave, struct, math
w = wave.open('/tmp/tone.wav', 'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000)
L, R = 1, 1   # set R = 0 or L = 0 for test 5
w.writeframes(b''.join(struct.pack('<hh', int(L*3000*math.sin(2*math.pi*440*i/48000)), int(R*3000*math.sin(2*math.pi*440*i/48000))) for i in range(48000)))
w.close()"
aplay /tmp/tone.wav
```

## 6. Still to do in KiCad before the fab

1. **Change R49 (the /OE pull-up) from 470 Ω to 4.7 kΩ.** It is in place, U2-13 to 3.3 V.
2. Set D1 and D6 to uClamp3301H. Choose D7, D8, D9: uClamp3301H if Option M will never be used, otherwise a 5 V part.
3. Act on the T1 result (which SW1 jumper).
4. Optional: a ground pad near the LEDs for the copper strip; a second 3.3 V capacitor near J4; silkscreen pin 1 on J4.
