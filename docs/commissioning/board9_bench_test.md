# Main board 9 (KiCad v2): bench pin tests on a Pi 3 B

**First draft, 2026-12-14.** Replaces the 2026-12-10 version, which used the pin plan from
before KiCad v2. Each test starts on a new page (page breaks are marked for printing).

| Item | Where |
|---|---|
| Pin plan being tested | `edocs/pcb_specs/main_board_9_guide_2_pin_list.md` (KiCad v2, PCB saved 2026-12-14 22:28) |
| Setup script (runs on the Pi) | `provisioning/bench/board9_setup.sh` |
| Test program (runs on the Pi) | `provisioning/bench/board9_bench_test.py` |
| Decisions and open items | `edocs/pcb_specs/main_board_9v2_pin_check.md` |

## Rules used in this plan

- **Test numbers match the program's menu:** test 7 is `--run 7`. Test W is menu item w.
- **Pi-Pin N** is a position on the Pi's 40-pin header. Every wire is given by Pi-Pin.
  The GPIO number follows in brackets only because the program prints it.
- On every other part, the pin is given as **number and name**, for example
  "595 pin 13 (/OE)" or "amp pad SD".
- Wire with the **Pi powered off**. Never put 5 V (Pi-Pins 2, 4) on a GPIO pin.
- The program asks a question after each step and records PASS, FAIL, CHECK or SKIP.
  The log file is `~/board9/board9_bench_<date-time>.log` on the Pi.
- The wiring **builds up**: leave each test's wires in place for the next test.
  The last test runs with everything connected, as on the real board.
- No 33 Ω series resistors, 100 nF capacitors or ESD diodes are used on the bench. They
  do not change whether a pin can do its job.

## Libraries

Only what the Colorimeter app already uses, all from apt: `python3-lgpio`,
`python3-spidev`, `python3-smbus2`. Plus the tools `i2c-tools` and `alsa-utils`
(`aplay`). `pinctrl` comes with the OS. **No pip, no venv, no RPi.GPIO, no pigpio.**
The program runs with the system `python3`, so the venv in `/home/mgwwg/Colorimeter/.venv`
is **not needed** for these tests.

<div style="page-break-after: always;"></div><br>

## Schedule for one morning

| Time | Test | What | Needs |
|---|---|---|---|
| 0:00 | A | Setup: copy, run the script, reboot | ssh |
| 0:20 | 1 | Pin states with nothing wired | nothing |
| 0:30 | 2 | Power button and power LED | button (or a jumper), LED, 330 Ω |
| 0:45 | 3 | Buttons 1 and 2 | 2 buttons (or jumpers) |
| 0:55 | 4 | Indicator LEDs 1 to 3 | 3 LEDs, 3 × 330 Ω |
| 1:10 | 5 | 1-Wire | DS18B20, 4.7 kΩ |
| 1:25 | 6 | Amp pins (bare bones) | Adafruit 3006, speaker |
| 1:45 | 7 | Display (the hard one) | Adafruit 1651 shield, 13 jumpers |
| 2:35 | 8 | Touch | (same wiring as 7) |
| 2:55 | 9 | 74HC595 and /OE (optional) | 74HC595, 4.7 kΩ, LEDs, 1 kΩ |
| 3:30 | W | Wake from halt | (all wired) |
| 3:40 | F | Everything at once, final record | (all wired) |
| 4:00 | | Done | |

Page A can be done the evening before. Test 9 can be skipped if time runs short.
Test S1 (the power switch's contacts) is at the end: it needs the LC1258 switch, which
has not arrived yet.

## Parts list

| Part | Quantity | Used in |
|---|---|---|
| Female-to-male jumpers (Pi header to breadboard) | about 25 | all |
| Female-to-female jumpers (Pi header to shield and amp pins) | about 18 | 6, 7 |
| Push buttons (or a loose jumper touched to ground) | 3 | 2, 3 |
| LEDs, any color | 4 (plus 8 for test 9) | 2, 4, 9 |
| 330 Ω resistors | 4 | 2, 4 |
| 4.7 kΩ resistors | 2 | 5, 9 |
| 1 kΩ resistors | 8 | 9 |
| DS18B20 (TO-92 or probe) | 1 | 5 |
| Adafruit 3006 amp (MAX98357A) and the speaker | 1 | 6 |
| Adafruit 1651 display shield | 1 | 7, 8 |
| 74HC595 in a DIP-16 package (**HC**, not HCT) | 1 | 9 |
| Multimeter | 1 | 7, S1 |

<div style="page-break-after: always;"></div><br>

## Map of the Pi 3 B header, with everything wired

**Finding Pi-Pin 1:** hold the Pi with the USB and Ethernet ports to your right and the
header along the top edge. Pi-Pin 1 is at the **left** end of the header, in the row
**nearer the middle** of the board. Its pad on the underside is square. Pi-Pin 2 is next
to it, on the board's edge. Odd numbers are the inner row, even numbers the outer row.

| Use | Pi-Pin | Pi-Pin | Use |
|---|---|---|---|
| 3.3 V to breadboard red rail | **1** | **2** | 5 V to shield pin 5V |
| Backlight, to shield pin 3 (LITE) | **3** | **4** | 5 V to amp pad Vin |
| Power button | **5** | **6** | Ground to breadboard blue rail |
| Touch interrupt, to shield pin 2 (TSIRQ) | **7** | **8** | Amp pad SD |
| Ground to shield GND | **9** | 10 | spare (GPIO15) |
| 1-Wire, DS18B20 DQ | **11** | **12** | Amp pad BCLK |
| Button 1 | **13** | 14 | ground (spare) |
| Button 2 | **15** | **16** | Indicator LED 1 |
| 3.3 V (not used) | 17 | **18** | Indicator LED 2 |
| MOSI row on the breadboard | **19** | 20 | ground (spare) |
| MISO, to shield pin 12 | **21** | **22** | 595 pin 13 (/OE) |
| SCLK row on the breadboard | **23** | **24** | Display chip select, to shield pin 10 |
| ground (spare) | 25 | **26** | 595 pin 12 (RCLK, latch) |
| **do not use** (ID chip) | 27 | 28 | **do not use** (ID chip) |
| Power LED | **29** | 30 | ground (spare) |
| Display DC, to shield pin 9 | **31** | **32** | Display reset, to shield pin RESET |
| Touch SDA, to shield pin SDA | **33** | **34** | Ground to amp pad GND |
| Amp pad LRC | **35** | **36** | Indicator LED 3 |
| Touch SCL, to shield pin SCL | **37** | 38 | spare (GPIO20) |
| ground (spare) | 39 | **40** | Amp pad DIN |

Ground pins: 6, 9, 14, 20, 25, 30, 34, 39. All are the same ground.

**Breadboard rails:** one red rail = 3.3 V (from Pi-Pin 1), one blue rail = ground (from
Pi-Pin 6). **Keep 5 V off the breadboard.** The two 5 V wires go straight from Pi-Pins 2
and 4 to the shield and the amp.

<div style="page-break-after: always;"></div><br>

## Page A. Setup (20 minutes; can be done the evening before)

**Goal:** the Pi has the board 9 settings, and nothing else holds a board 9 pin.

**Before you start:** if the Pi is still plugged into a cal8 main board, unplug it. The new
settings move the display, touch and 1-Wire pins, so cal8 hardware would not work and some
of its pins would be driven.

### On the desktop

Set the Pi's address once (replace the address with the Pi 3 B's):

```bash
export PI=mgwwg@192.168.0.XXX
cd ~/Projects/Colorimeter
ssh $PI mkdir -p board9
scp provisioning/bench/board9_setup.sh provisioning/bench/board9_bench_test.py $PI:board9/
ssh $PI
```

### On the Pi (in that ssh session)

```bash
sudo bash ~/board9/board9_setup.sh
```

It prints each step. It:

1. Installs `python3-lgpio python3-spidev python3-smbus2 i2c-tools alsa-utils`.
2. Saves the original `config.txt` and `cmdline.txt` in `/boot/firmware/board9_backup/`.
3. Comments out clashing lines (each marked `#board9#`), such as `dtparam=i2c_arm=on`,
   `dtoverlay=spi1-1cs` and `dtoverlay=w1-gpio,gpiopin=16`.
4. Adds the board 9 block at the end of `config.txt`.
5. Turns off the serial console (Pi-Pin 8 is the amp's SD pin).
6. Stops and disables `colorimeter.service` and `colorimeter-gpio-init.service` if they
   are installed. Both drive cal8 pins at boot.

Read the summary at the end. Then:

```bash
sudo reboot
```

### Check after the reboot

```bash
ssh $PI
sudo bash ~/board9/board9_setup.sh --check
ls /dev/spidev0.0 /dev/spidev0.1 /dev/i2c-3 /sys/class/leds/panel_led
aplay -l
```

**Pass when:** the board 9 lines are listed, the serial console is "off", all four paths
exist, and `aplay -l` lists a card with "MAX98357A" in its name. (The amp does not need to
be wired for the card to appear.)

### Putting the Pi back afterward

```bash
sudo bash ~/board9/board9_setup.sh --restore
sudo reboot
```

This copies back the original files and enables the app services it disabled.

<div style="page-break-after: always;"></div><br>

## Test 1. Pin states with nothing wired (10 minutes)

**Goal:** every pin starts in the state the board needs, before anything touches it.

**Wiring:** none. Power the Pi off, take every wire off the header, power on.

**Steps:**

1. Right after the boot, on the Pi:
   ```bash
   cd ~/board9
   sudo python3 board9_bench_test.py --run 1
   ```
2. The program checks the `config.txt` lines, the serial console, the device files, and
   then reads each pin with `pinctrl` (it changes nothing).

**Pass when:** every line says PASS. These are the important ones:

| Pi-Pin | GPIO | Job | Expected |
|---|---|---|---|
| 3 | GPIO2 | Backlight | input, high (the Pi's own 1.8 kΩ pull-up) |
| 5 | GPIO3 | Power button | input, high (the Pi's own 1.8 kΩ pull-up) |
| 7 | GPIO4 | Touch interrupt | plain input (not taken by the amp driver) |
| 8 | GPIO14 | Amp SD | output, low |
| 13, 15 | GPIO27,22 | Buttons 1, 2 | input, pull-up, high |
| 16, 18, 36 | GPIO23,24,16 | Indicator LEDs | input, pull-down, low |
| 29 | GPIO5 | Power LED | output, high |
| 38 | GPIO20 | Spare | recorded only. "a0" means the audio driver took it, which matters only if this spare is used later. |

**How to read the output.** Each pin prints two lines: the raw `pinctrl` line, then the
program's verdict.

```
    5: op -- -- | hi // GPIO5 = output
  [PASS ] 1 GPIO5 (Pi-Pin 29) power LED: output, on (gpio-led default-on)
```

| Part | Here | Meaning |
|---|---|---|
| `5:` | GPIO5 | The **GPIO number**, not the Pi-Pin. The verdict line gives the Pi-Pin (29). |
| `op` | output | Function: `ip` = input, `op` = output, `a0`…`a5` = taken by a driver (SPI, I2S). |
| `--` (first) | | Outputs only: the drive setting. Not reported on a Pi 3. Ignore it. |
| `--` (last before `\|`) | | The pull: `pu` = pull-up, `pd` = pull-down, `pn` = none, **`--` = unknown**. The Pi 3's chip cannot report its pulls, so on this Pi it is always `--`. |
| `\| hi` | high | The **level** the pin reads now: `hi` or `lo`. This is the reading to trust. |
| `// GPIO5 = output` | | The pin's name and function again, in words. |
| `[PASS ]` | | The verdict: PASS, CHECK (look at it), FAIL or SKIP. Text after the last colon says what was wrong, or a note. |

**Pulls on a Pi 3: judge by the level.** With nothing wired, an input reads `hi` only if
a pull-up holds it there, and `lo` if a pull-down does. So for the buttons, `ip -- | hi`
proves the pull-up from `config.txt` works: the reset default (pull-down) would read `lo`.

```
    27: ip    -- | hi // GPIO27 = input
  [PASS ] 1 GPIO27 (Pi-Pin 13) button 1: pull-up at boot (reset default is pull-down): pull not readable on this chip; level hi shows pu
```

An older copy of the program called this CHECK ("pull --, wanted pu"). That was the
program's mistake, not the board's: **`ip -- | hi` on Pi-Pins 13 and 15 is a pass.**
Likewise `ip -- | lo` on Pi-Pins 16, 18 and 36 is a pass.

**If it fails:** a wrong `config.txt` line is the usual cause. Run
`sudo bash ~/board9/board9_setup.sh --check` and compare with page A.

**Record:**

- [ ] All PASS
- Pi-Pin 38 (GPIO20) function: ______

<div style="page-break-after: always;"></div><br>

## Test 2. Power button (Pi-Pin 5) and power LED (Pi-Pin 29) (15 minutes)

**Goal:** the power LED follows the `gpio-led` driver, and the button on Pi-Pin 5 reads
presses of the right length.

**Wiring (Pi off):**

| From | To |
|---|---|
| Pi-Pin 1 (3.3 V) | breadboard red rail |
| Pi-Pin 6 (ground) | breadboard blue rail |
| Pi-Pin 29 | 330 Ω resistor, other end to the power LED's **anode** (long leg) |
| Power LED **cathode** (short leg, flat side) | blue rail |
| Pi-Pin 5 | one side of a push button |
| Other side of the button | blue rail |

No pull-up resistor on Pi-Pin 5: the Pi already has 1.8 kΩ. No button? Use a jumper from
Pi-Pin 5 and touch its free end to the blue rail.

**Steps:**

1. Power on. Watch the power LED during boot (see test W for the details).
2. `sudo python3 ~/board9/board9_bench_test.py --run 2`
3. The program shows the LED off, slow blink, fast blink and on. Answer each question.
4. Then press the button as it asks: a tap, a 2 s press, a 4 s press, a 9 s hold.

**Pass when:** the LED does each pattern; each press appears once with about the length
you held it.

**If it fails:**
- LED never lights: LED backwards, or the wire is on Pi-Pin 30 instead of 29.
- Button never seen: check `dtparam=i2c_arm=off` (page A), and that the wire is on Pi-Pin 5,
  not Pi-Pin 3.

**Record:**

- [ ] LED patterns  - [ ] Press timing

<div style="page-break-after: always;"></div><br>

## Test 3. Buttons 1 and 2 (Pi-Pins 13, 15) (10 minutes)

**Goal:** the pull-ups set by `config.txt` work, and each press counts once.

**Wiring (Pi off), added to test 2:**

| From | To |
|---|---|
| Pi-Pin 13 | button 1, other side to the blue rail |
| Pi-Pin 15 | button 2, other side to the blue rail |

No resistors: the Pi's internal pull-ups are used, set from early boot by
`gpio=22,27=ip,pu`.

**Steps:**

1. Power on.
2. `sudo python3 ~/board9/board9_bench_test.py --run 3`
3. It first shows each pin's state. Both should read `pu | hi`.
4. Press each button a few times, counting. Press Enter to stop.

**Pass when:** each count matches what you pressed.

**If it fails:** a count that is too high means contact bounce; note it, the board adds
100 nF on each line. A button that reads pressed all the time is wired to the wrong pin
or the pull-up line is missing.

**Record:**

- [ ] Button 1 (Pi-Pin 13)  - [ ] Button 2 (Pi-Pin 15)

<div style="page-break-after: always;"></div><br>

## Test 4. Indicator LEDs 1 to 3 (Pi-Pins 16, 18, 36) (15 minutes)

**Goal:** each pin drives its LED directly at 3.3 V (direct drive, no MOSFET).

**Wiring (Pi off), added to test 3:**

| LED | From | Through | To LED anode (long leg) | LED cathode (short leg) |
|---|---|---|---|---|
| 1 | Pi-Pin 16 | 330 Ω | yes | blue rail |
| 2 | Pi-Pin 18 | 330 Ω | yes | blue rail |
| 3 | Pi-Pin 36 | 330 Ω | yes | blue rail |

On the board, LED 2's Option M resistor is 1.5 kΩ, but this test is direct drive, so all
three use 330 Ω.

**Steps:**

1. Power on. **Watch the three LEDs during boot: they must stay dark.**
2. `sudo python3 ~/board9/board9_bench_test.py --run 4`
3. Each LED lights alone, then all three together.
4. Optional: meter in series with one LED. Expect 2 to 4 mA.

**Pass when:** the right LED lights each time, and none lit during boot.

**Record:**

- [ ] LED 1 (Pi-Pin 16)  - [ ] LED 2 (Pi-Pin 18)  - [ ] LED 3 (Pi-Pin 36)
- [ ] Dark during boot   Current of one LED: ______ mA

<div style="page-break-after: always;"></div><br>

## Test 5. 1-Wire on Pi-Pin 11 (15 minutes)

**Goal:** the `w1-gpio` driver finds and reads a DS18B20 on Pi-Pin 11.

**DS18B20 pins.** TO-92 package: hold the **flat face toward you**, legs down. From the
left: pin 1 **GND**, pin 2 **DQ** (data), pin 3 **VDD**. Waterproof probe: red = VDD,
black = GND, yellow (or white) = DQ.

**Wiring (Pi off), added to test 4:**

| From | To |
|---|---|
| DS18B20 pin 1 (GND) | blue rail |
| DS18B20 pin 3 (VDD) | red rail (3.3 V) |
| DS18B20 pin 2 (DQ) | Pi-Pin 11 |
| 4.7 kΩ resistor | from DS18B20 pin 2 (DQ) to the red rail |

**Steps:**

1. Power on.
2. `sudo python3 ~/board9/board9_bench_test.py --run 5`
3. Cross-check by hand: `cat /sys/bus/w1/devices/28-*/temperature` (thousandths of °C).
4. Hold the sensor in your fingers and repeat step 3: the number should rise.

**Pass when:** one `28-...` device is found and three reads are good.

**If it fails:** no device usually means the 4.7 kΩ is missing, or pins 1 and 3 are
swapped. **A swapped DS18B20 gets hot: touch it carefully and power off at once.**

**Record:**

- [ ] Found: 28-____________  - [ ] Reads good  Temperature: ______ °C

<div style="page-break-after: always;"></div><br>

## Test 6. Amp pins, bare bones (20 minutes)

**Goal:** prove the four amp wires work: the driver drives SD, and a quiet tone comes out.
Nothing about loudness or sound quality yet.

**Adafruit 3006 pads**, as printed on the board (check yours before wiring): LRC, BCLK,
DIN, GAIN, SD, GND, Vin. Speaker on the screw terminal, + and −.

**Wiring (Pi off), added to test 5:**

| Amp pad | From Pi-Pin | Signal |
|---|---|---|
| Vin | 4 | 5 V (straight from the Pi, not through the breadboard) |
| GND | 34 | ground |
| BCLK | 12 | bit clock (GPIO18) |
| LRC | 35 | left/right clock (GPIO19) |
| DIN | 40 | audio data (GPIO21) |
| SD | 8 | shutdown / mute (GPIO14) |
| GAIN | not connected | 9 dB. (The board uses 100 kΩ to Vin for 3 dB. Not needed for a pin test.) |

**Neither speaker wire may touch ground.** The amp's output is bridged.

**Steps:**

1. Power on.
2. `sudo python3 ~/board9/board9_bench_test.py --run 6`
   The program checks that the sound card exists, shows the pin states, and plays one
   2-second tone at one tenth of full scale.
3. It reads Pi-Pin 8 (SD) before, during and after the tone.

**Pass when:** the card is found, SD reads low, high, low, and you hear the tone.

**If it fails:**
- No card: page A check; `dtoverlay=max98357a,sdmode-pin=14`.
- Silent, SD goes high: check the BCLK, LRC and DIN wires (most often two are swapped).
- "Device busy": the desktop's sound server holds the card. Run, as `mgwwg` (no sudo),
  `systemctl --user stop pipewire pipewire-pulse wireplumber`, then repeat step 2.

**Record:**

- [ ] Card found  - [ ] SD low, high, low  - [ ] Tone heard

<div style="page-break-after: always;"></div><br>

## Test 7. Display (50 minutes). Part 1: check the shield and wire it

**Goal:** the ILI9341 display works on the board 9 pins: SPI0 with CE0, DC on Pi-Pin 31,
reset on Pi-Pin 32, backlight on Pi-Pin 3.

### 7a. Check the shield before wiring (power off)

The Adafruit 1651 shield has solder jumpers on its back. Look at each one:

| Jumper | Must be | Why |
|---|---|---|
| VddIO | **3V** (center pad joined to the 3V pad) | sets the shield's logic to 3.3 V. **5V would put 5 V on Pi pins.** |
| SI/11, SO/12, SCK/13 | closed | SPI on pins 11, 12, 13 (else it is only on the ICSP header) |
| TSIRQ/#2 | closed | touch interrupt on pin 2 |
| LITE/#3 | closed | backlight on/off from pin 3 |

If SI/11, SO/12 and SCK/13 are open, use the shield's 6-pin **ICSP** header instead:
ICSP pin 1 = MISO, pin 3 = SCK, pin 4 = MOSI (pin 1 is marked with a dot or "1").

### 7b. Wiring (Pi off), added to test 6

The shield's labels are Arduino pin names. Use female-to-female jumpers onto its pins.
**Pi-Pins 19 and 23 go through the breadboard**, because test 9 shares them with the 595.
Pick two empty breadboard rows and label them "MOSI row" and "SCLK row".

| Shield pin (label) | Board 9 socket | From | Signal |
|---|---|---|---|
| 5V | J10-2 | Pi-Pin 2 | 5 V power (straight from the Pi) |
| GND | J10-1 | Pi-Pin 9 | ground |
| RESET | J10-4 | Pi-Pin 32 | display reset (GPIO12) |
| 3V (3.3 V) | J10-3 | **not connected** | the shield makes its own |
| 2 | J7-1 | Pi-Pin 7 | touch interrupt TSIRQ (GPIO4) |
| 3 | J7-2 | Pi-Pin 3 | backlight LITE (GPIO2) |
| 4 | J7-3 | **not connected** | SD-card chip select. **No SD card in the shield.** |
| 9 | J9-1 | Pi-Pin 31 | display DC (GPIO6) |
| 10 | J9-2 | Pi-Pin 24 | display chip select CE0 (GPIO8) |
| 11 | J9-3 | MOSI row (from Pi-Pin 19) | MOSI (GPIO10) |
| 12 | J9-4 | Pi-Pin 21 | MISO (GPIO9) |
| 13 | J9-5 | SCLK row (from Pi-Pin 23) | SCLK (GPIO11) |
| SDA | J9-8 | Pi-Pin 33 | touch SDA (GPIO13), used in test 8 |
| SCL | J9-9 | Pi-Pin 37 | touch SCL (GPIO26), used in test 8 |

**Keep the SPI wires short** (shield pins 9 to 13, under about 15 cm), and bundle a ground
wire with them if you can.

### 7c. First power-on check (meter)

1. Power on. The backlight may come on at once: Pi-Pin 3 reads high at boot.
2. Meter, black lead on ground: VddIO jumper center pad = **3.3 V**. Shield 5V pin = 5 V.
3. If VddIO reads 5 V: **power off at once** and fix the jumper.

<div style="page-break-after: always;"></div><br>

## Test 7. Display. Part 2: run it

**Steps:**

1. `sudo python3 ~/board9/board9_bench_test.py --run 7`
2. **Backlight:** the program sets Pi-Pin 3 high for 2 s, then low for 2 s. Answer which
   one lit the backlight. This settles an open question (which level is "on").
3. **Colors:** the screen shows red, green, blue, white. The SPI clock is 8 MHz, slower
   than the app, because of the jumper wires.
4. **Reset:** the screen turns red, then Pi-Pin 32 is pulsed low. Does the red go away?
   This settles whether the shield's RESET pin reaches the display chip.
5. Then it re-starts the display and shows green.
6. **At the app's speed:** repeat with
   `sudo python3 ~/board9/board9_bench_test.py --run 7 --tft-hz 16000000`.
   Wrong colors at 16 MHz but not at 8 MHz mean the jumpers are too long, not a pin
   problem.

**Pass when:** the backlight follows Pi-Pin 3, the four colors are right, and the reset
pulse blanks the screen.

**If it fails:**

| What you see | Check first |
|---|---|
| White screen, never changes | DC (shield pin 9 to Pi-Pin 31), CE0 (shield pin 10 to Pi-Pin 24) |
| Nothing at all, backlight off | 5V and GND wires; LITE jumper; try the other backlight answer |
| Colors wrong or speckled | SCLK and MOSI wires short? Try `--tft-hz 4000000` |
| Reset does nothing | Meter: shield RESET pin to the display's reset pin. Record it as an open item; the board may need a wire change. |
| Program error on `/dev/spidev0.0` | page A check |

**Record:**

- [ ] Backlight on = high / low (circle one)
- [ ] Colors at 8 MHz  - [ ] Colors at 16 MHz
- [ ] Reset on Pi-Pin 32 blanks the screen

<div style="page-break-after: always;"></div><br>

## Test 8. Touch (20 minutes)

**Goal:** the TSC2007 answers on the software I²C bus 3 (Pi-Pins 33, 37), and its
interrupt reaches Pi-Pin 7.

**Wiring:** already done in test 7 (shield SDA, SCL and pin 2). No pull-up resistors: the
shield has them.

**Steps:**

1. Quick check by hand: `sudo i2cdetect -y 3`. The table should show **48**.
2. `sudo python3 ~/board9/board9_bench_test.py --run 8`
3. Touch the screen in several places, including near each corner. Each touch prints
   x, y and pressure. Press Enter to stop.

**Pass when:** 48 shows on bus 3, each touch is seen, and x and y change with position.

**If it fails:**
- No 48: SDA and SCL swapped (shield SDA must go to Pi-Pin 33)? Shield powered?
- 48 found but no touches: TSIRQ/#2 jumper; the wire from shield pin 2 to Pi-Pin 7.

**Record:**

- [ ] 0x48 on bus 3  - [ ] Touches seen  - [ ] Positions change

<div style="page-break-after: always;"></div><br>

## Test 9. 74HC595 on SPI0 CE1, and /OE (optional, 35 minutes)

**Goal:** the 595 shares SPI0 with the display: CE1 latches it, display traffic does not
change it, and /OE with its 4.7 kΩ pull-up keeps the outputs off at power-up.

**74HC595 pins** (DIP-16, notch at the top, pin 1 at top left, counting down the left side
and up the right side):

| 595 pin | Name | Connect to |
|---|---|---|
| 16 | VCC | red rail (3.3 V) |
| 8 | GND | blue rail |
| 10 | /SRCLR | red rail (3.3 V) |
| 14 | SER (data in) | MOSI row |
| 11 | SRCLK (shift clock) | SCLK row |
| 12 | RCLK (latch) | Pi-Pin 26 (CE1, GPIO7) |
| 13 | /OE | Pi-Pin 22 (GPIO25), **and** 4.7 kΩ to the red rail |
| 15 | QA (output 1) | 1 kΩ, then an LED anode; cathode to the blue rail |
| 1 to 7 | QB to QH (outputs 2 to 8) | same, one LED each |
| 9 | QH' | not connected |

A 100 nF capacitor from pin 16 to ground is good practice; fit it if you have one.

**Steps:**

1. **Power-up check (/OE pull-up).** Power the Pi on and off three times, watching the
   eight LEDs from the moment power is applied until the login prompt. **None may light.**
2. `sudo python3 ~/board9/board9_bench_test.py --run 9`
3. The program clears the 595, walks one LED from output 1 to output 8, shows every other
   LED, blanks them with /OE for 2 s, then writes to the display (on CE0) while you watch
   that the LEDs do not change.

**Pass when:** no LED lights during the power-ups, and every step in the program passes.

**If it fails:** LEDs flash at power-up: check the 4.7 kΩ to pin 13, and that the chip is
an HC, not an HCT. LEDs change during display writes: the shared-SPI plan fails; stop and
note it.

**Record:**

- [ ] Dark at 3 power-ups  - [ ] Walk in order  - [ ] /OE blanks  - [ ] Display writes leave the LEDs alone

<div style="page-break-after: always;"></div><br>

## Test W. Wake from halt, and what the LEDs do at boot (10 minutes)

**Goal:** the button on Pi-Pin 5 wakes a halted Pi, and the LEDs behave during halt and
boot.

**Wiring:** everything from tests 2 to 9 stays in place.

**Steps:**

1. `sudo python3 ~/board9/board9_bench_test.py`, then choose **w**. Type `yes`.
2. The Pi halts. Watch:
   - The power LED (Pi-Pin 29) goes dark, or to a faint glow.
   - Wait until the Pi's green ACT light stops flashing.
3. Press the power button once. The Pi should boot. Watch:
   - The power LED: a faint glow first is expected (GPIO5 starts with a pull-up), then
     fully on once the kernel starts.
   - The indicator LEDs and the 595 LEDs: dark the whole time.
   - The speaker: quiet, no hum or pop.
4. Log back in and run the program again. It asks what you saw and records it.

**Pass when:** the button wakes the Pi, the power LED comes on during boot, and nothing
else lights or makes a noise.

**Record:**

- [ ] Button woke the Pi
- Power LED at halt: dark / faint glow (circle one)
- Power LED before the kernel: dark / faint glow (circle one)
- [ ] Indicator and 595 LEDs dark during boot  - [ ] Speaker quiet

<div style="page-break-after: always;"></div><br>

## Test F. Everything at once, and the final record (20 minutes)

**Goal:** every pin still works with every driver loaded and every part connected, as on
the real board.

**Steps:**

1. Reboot with everything wired.
2. `sudo python3 ~/board9/board9_bench_test.py --run all`
   This runs tests 1 to 9 in a row (not the wake test). Answer as before.
3. Save the pin states:
   ```bash
   for g in $(seq 2 27); do pinctrl get $g; done > ~/board9/pinctrl_final.txt
   ```
4. Copy the results to the desktop:
   ```bash
   # on the desktop
   mkdir -p ~/Projects/Colorimeter/edocs/pcb_specs/board9_bench_logs
   scp $PI:board9/*.log $PI:board9/pinctrl_final.txt ~/Projects/Colorimeter/edocs/pcb_specs/board9_bench_logs/
   ```

**Pass when:** the summary at the end has no FAIL.

**Record:**

- [ ] No FAIL in the summary   Number of CHECK lines: ____

### After the tests

- Each FAIL or CHECK goes into `main_board_9v2_pin_check.md`, with what it means for the
  board.
- The two answers the board needs before the fab: **backlight level** (test 7) and
  **whether reset reaches the display** (test 7).
- To return the Pi to its old settings: page A, "Putting the Pi back afterward".

<div style="page-break-after: always;"></div><br>

## Test S1. The power switch's contacts (5 minutes, when the LC1258 arrives)

**Goal:** choose which solder jumper, JP1 or JP8, to close on the board.

The E-Switch LC1258 is a two-way switch. Pad 2 is the common. Pads 1 and 3 are the two
other contacts: one touches pad 2 when the button is released, the other when it is
pressed. Only the "pressed" one may go to ground.

**Steps (no Pi needed):** meter on continuity (beep).

| Meter between | Released | Pressed |
|---|---|---|
| pad 2 and pad 1 | ______ | ______ |
| pad 2 and pad 3 | ______ | ______ |

**Result:**

- If pad 1 beeps **only when pressed**: keep JP1 closed (as made), leave JP8 open.
- If pad 3 beeps **only when pressed**: cut JP1, close JP8.
- **Never close both:** that holds Pi-Pin 5 low all the time.

**Record:** close ______ (JP1 / JP8)
