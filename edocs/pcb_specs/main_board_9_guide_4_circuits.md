main board 9 guide 4 circuits.md   2026-12-14

# Main board 9 guide, part 4: wiring and circuit designs

**Status:** written 2026-12-07. **Updated 2026-12-14 to match KiCad `kicad/main_board_9v2/`** (last checked against the PCB saved 22:28: power LED on GPIO5, /OE pull-up R49).
Not built, not bench-tested. **UNVERIFIED** marks anything not confirmed from a source or a bench.

**This file holds every small analog circuit in one place.** The pin lists are in parts 2 and 3.

**Naming rules** are in part 1. In short:
- **Pi-Pin N** = position on the Pi's 40-pin header. **GPIO N** = the chip's signal number.
- **U1** = the Pi header. **U2-N** = pin N of the 74HC595 chip. It is **not** Pi-Pin N.
- **J10, J7, J9** = display sockets (formerly Ja, Jb, Jc). **J2** = amp socket. **J4** = 1-Wire screw terminal. **J5, J6** = light-board connectors.
- **Amp Vin, Amp GND, Amp SD** ... = pads on the Adafruit 3006 amplifier board, by name.
- Rn, Cn, Dn, Qn, JPn = KiCad part names, so each part can be found on the board.
- Since v2 there is no panel connector and no perf board: the buttons and panel LEDs are on the main board.

**How the diagrams are drawn.**
- Higher voltage at the top, ground at the bottom.
- The Pi pin or GPIO is on the left.
- A line joining other lines is marked with ┬ ┴ ┼ ├ ┤. A plain crossing is not a connection.

## Circuits in this file

| Section | Circuit |
|---|---|
| 4.1 | MOSFET LED controller (color LEDs, and option M for panel LEDs) |
| 4.2 | ESD protection and filter on button wires (power button and buttons 1 and 2) |
| 4.3 | Panel LEDs: resistor, ESD protection, copper strip |
| 4.4 | Pull-ups, pull-downs and bleeders |
| 4.5 | Noise filters and bypass capacitors |
| 4.6 | 1-Wire connector circuit |
| 4.7 | 5 V fuse and bulk capacitors |
| 4.8 | Passive parts summary |

---

## 4.1 MOSFET LED controller (color LEDs)

### Where it is used

- Seven channels, one for each color LED (Color LED 1 to 7).
- Each channel is driven by one output of the 74HC595 (U2), which the Pi talks to over SPI0 (part 3, section 3.5).
- The eighth output (U2-7) is spare and has no MOSFET.

| Color LED | U2 pin | Name here | Datasheet name |
|---|---|---|---|
| 1 | U2-15 | QA | Q0 |
| 2 | U2-1 | QB | Q1 |
| 3 | U2-2 | QC | Q2 |
| 4 | U2-3 | QD | Q3 |
| 5 | U2-4 | QE | Q4 |
| 6 | U2-5 | QF | Q5 |
| 7 | U2-6 | QG | Q6 |
| (spare) | U2-7 | QH | Q7 |

### Diagram: one channel (the same circuit seven times)

```text
                              +5 V (after the fuse, see 4.7)
                                │
                       [ color LED n ]        on the light board
                                │
                                │ wire "LED n"
                                │
                                │ drain  (SOT-23 pin 3)
                             ┌──┘
 U2 output ── 470 Ω ──┬──────┤ gate  (SOT-23 pin 1)        AO3400A
 (table above)        │      └──┐
                    10 kΩ       │ source (SOT-23 pin 2)
                      │         │
 GND ─────────────────┴─────────┘
```

### Connections, one by one

1. The U2 output pin goes to one end of the **470 Ω** resistor.
2. The other end of the 470 Ω goes to a node. Three things meet at that node:
   - the 470 Ω resistor,
   - the AO3400A **gate** (SOT-23 pin 1),
   - one end of the **10 kΩ** resistor.
3. The other end of the 10 kΩ goes to **ground**.
4. The AO3400A **source** (SOT-23 pin 2) goes to **ground**.
5. The AO3400A **drain** (SOT-23 pin 3) goes to the wire "LED n". On one side of that wire is the drain. On the other side is the color LED, on the light board.
6. The color LED's other end goes to **+5 V**, from the fused 5 V node (4.7).
7. The LED current therefore flows: +5 V, through the LED, into the drain, out of the source, to ground. The MOSFET switches the ground side ("low side"), as on cal8.

### Parts and choices

| Part | Value | Why |
|---|---|---|
| MOSFET | AO3400A (30 V N-channel, SOT-23, 5.7 A continuous). Datasheet: `PartDataSheets/AO3400A_ds_MOSFET.pdf`. The datasheet's top view shows the gate at the bottom left, the source at the bottom right and the drain at the top. That is SOT-23 pin 1 = gate, pin 2 = source, pin 3 = drain. | Same part as cal8. Gate threshold is 0.65 V minimum, 1.05 V typical, 1.45 V maximum (datasheet). It is fully on at 2.5 V (on-resistance under 48 mΩ), so 3.3 V logic is plenty. |
| Gate series resistor | **470 Ω** | As built on cal8, per the design file. Older notes (`Colorimeter As built components.txt`, `resume_prompt_2_tricky_bits.md`) say "500K", and one says 500 Ω. The design file says those notes probably need correcting. The notes do not say why the resistor is there. A series resistor at a gate usually limits the charging current and calms ringing. That is general practice, not from the source files. |
| Gate bleeder | **10 kΩ** to ground | Holds the gate low while the 595's /OE is high (outputs floating), so the LED stays off at power-up and during boot. |

- **Gate voltage when on:** the 595 output is about 3.3 V. The 470 Ω and 10 kΩ form a divider, which leaves about 3.15 V on the gate. That is well above the datasheet's 1.45 V maximum threshold.
- **LED current** (measured 2026-12-06, at 5.000 V): 0.07 A to 0.20 A per LED. Four are on at a time, so 0.28 A to 0.80 A total.
- **A 595 output cannot drive the LEDs itself:** it supplies only about 6 mA.

### KiCad v2 parts and connectors

| Color LED | Gate resistor (470 Ω) | Bleeder (10 kΩ) | MOSFET | Drain to |
|---|---|---|---|---|
| 1 | Rg1 | R61 | Q1 | J5-4, J6-4 |
| 2 | Rg2 | R62 | Q2 | J5-5, J6-5 |
| 3 | Rg3 | R63 | Q3 | J5-8, J6-8 |
| 4 | R54 | R64 | Q4 | J5-9, J6-9 |
| 5 | R55 (was Rg5) | R65 | Q5 | J5-10, J6-10 |
| 6 | R56 | R66 | Q6 | J5-11, J6-11 |
| 7 | R57 | R67 | Q7 | J5-12, J6-12 |

- J5 and J6 are the two light-board connectors, wired the same. +5 V is on pins 6 and 7 of each.
- The drain goes straight to the connector. Any current-limiting resistor for a color LED is on the light board, not the main board.

### Layout notes

- Source-file requirement: 5 V traces **0.75 mm or wider**, so the fuse opens before a trace does.
- General practice (not from the source files):
  - Put the 10 kΩ bleeder close to the gate.
  - Keep the loop +5 V, LED, drain, source, ground short, and connect each source to the ground plane close to the MOSFET.
  - Keep the gate wire short.

<br><br><br><br><br><br><br><br><br><br><br>

### Option M: indicator LEDs through MOSFETs from 5 V (on the board, chosen by jumpers)

This is the same MOSFET stage, used for **indicator LEDs 1 to 3** instead of the 595 outputs.
The **power LED (D10) has no Option M**: it is always driven directly (4.3).
In KiCad v2 both drives are on the board. Solder jumpers choose one per LED. The default is direct drive.

**Parts per LED:**

| LED | GPIO (Pi-Pin) | Direct resistor | Gate resistor (470 Ω) | Bleeder (10 kΩ) | MOSFET | Drain resistor | Anode jumper (to +5 V) | Cathode jumper (to ground) |
|---|---|---|---|---|---|---|---|---|
| Indicator LED 1 (D12) | GPIO23 (16) | R10, 330 Ω | R50 | R60 | Q8 | R2, 470 Ω | JP2 | JP3 |
| Indicator LED 2 (D13) | GPIO24 (18) | R11, 330 Ω | R58 | R68 | Q11 | R3, 1.5 kΩ | JP4 | JP5 |
| Indicator LED 3 (D14) | GPIO16 (36) | R12, 330 Ω | R59 | R69 | Q9 | R4, 470 Ω | JP6 | JP7 |

**Diagram: one indicator LED, both drives drawn**

```text
                     +5 V (fused)
                         │
                    anode jumper (JP2, JP4, JP6)
                         │
 GPIO ─── 330 Ω ─────────┼──── ESD diode (D7, D8, D9) ── GND
 (fit only for direct)   │
                    LED anode
                       LED (D12, D13, D14)
                    LED cathode
                         │
                         ├──── ESD diode (D11, D15, D16) ── GND
                         ├──── cathode jumper (JP3, JP5, JP7) ── GND
                         │
                  drain resistor (R2, R3, R4)
                         │ drain
                      ┌──┘
 GPIO ── 470 Ω ──┬────┤ gate        AO3400A (Q8, Q11, Q9)
                 │    └──┐
               10 kΩ     │ source
                 │       │
 GND ────────────┴───────┘
```

**How to build each drive** (all six jumpers are open as made):

| Drive | Close | Leave open | Fit | Leave off |
|---|---|---|---|---|
| **Direct** (default) | JP3, JP5, JP7 | JP2, JP4, JP6 | R10, R11, R12 | Q8, Q9, Q11 and their resistors (optional: fitting them does no harm) |
| **Option M** | JP2, JP4, JP6 | JP3, JP5, JP7 | Q8, Q9, Q11, R50, R58, R59, R60, R68, R69, R2, R3, R4 | **R10, R11, R12** |

- **Never close both jumpers of one LED.** Anode on 5 V and cathode on ground puts 5 V straight across the LED.
- **Option M: R10, R11, R12 must be off.** Otherwise the 330 Ω joins the 5 V anode to a 3.3 V GPIO and pushes about 5 mA into the pin.
- **Direct drive with the MOSFETs fitted:** the GPIO also switches the MOSFET on, but its drain only joins the grounded cathode to ground through the drain resistor. Harmless.
- **LED current in Option M:** (5 V − LED forward voltage) ÷ drain resistor. For a blue LED at about 2.8 V: about 4.7 mA with 470 Ω (LEDs 1 and 3), about 1.5 mA with 1.5 kΩ (LED 2). Check that LED 2's lower current is intended.
- **ESD diodes in Option M must be 5 V parts:** D7, D8, D9 sit at 5 V, and D11, D15, D16 rise toward 5 V while the LED is off. D11, D15, D16 are marked 5 V in KiCad; **D7, D8, D9 are not yet** (2026-12-14). See 4.3.
- **Boot:** the 10 kΩ bleeder holds each gate low, so the LEDs are off at boot, as with direct drive.
- **Fuse budget:** adds at most about 0.015 A to the 5 V node.

---

## 4.2 ESD protection and filter on button wires

### Where it is used

All three switches are on the main board (KiCad v2). Button 3 was dropped.

| Button | Switch | Pi-Pin | GPIO | 100 Ω | 100 nF | ESD diode |
|---|---|---|---|---|---|---|
| Power button | SW1 | 5 | GPIO3 | R43 | C5 | D2 |
| Button 1 | SW2 | 13 | GPIO27 | R37 | C6 | D3 |
| Button 2 | SW3 | 15 | GPIO22 | R36 | C7 | D4 |

The same parts are used on each button: a 100 Ω resistor, a 100 nF capacitor, an ESD diode, and the pull-up.
The switch cap pokes out through the case, so a person can touch it. That is why the ESD diode stays.

### Diagram: buttons 1 and 2

```text
 inside the Pi chip           main board

 3.3 V
   │
 pull-up (about 50 kΩ;
 software turns it on)
   │
   ├── Pi-Pin 13 ──┬──── R37 100 Ω ────┬──── SW2 ──┐
       (GPIO27)    │                   │           │
                 C6 100 nF         D3 ESD diode     │
                   │                   │           │
 GND ──────────────┴───────────────────┴───────────┘
```

### Diagram: the power button (Pi-Pin 5)

Two differences: the pull-up is a **1.8 kΩ resistor fixed on the Pi board**, always powered,
and SW1 is a **two-way** switch. Pad 2 is the common. Pads 1 and 3 are the two contacts,
each with its own solder jumper to ground.

```text
 3.3 V
   │
 1.8 kΩ (already on the Pi; do not add another)
   │
   ├── Pi-Pin 5 ───┬──── R43 100 Ω ────┬──── SW1 pad 2 (common)
       (GPIO3)     │                   │        │
                 C5 100 nF         D2 ESD      ├── pad 1 ── JP1 (closed as made) ── GND
                   │                   │        └── pad 3 ── JP8 (open as made) ─── GND
 GND ──────────────┴───────────────────┘
```

**Close exactly one of JP1 and JP8:** the one on the contact that touches the common while
the button is pressed. If both are closed, GPIO3 reads low all the time and the Pi never
sees a press. Decide on the bench (part 3, section 3.2).

### Connections, one by one (button 1 as the example)

1. Pi-Pin 13 (GPIO27) goes to a node. Three things meet there: the pin, C6 (100 nF), and R37 (100 Ω).
2. The other end of C6 goes to ground.
3. The other end of R37 goes to a second node. Three things meet there: R37, the ESD diode D3, and SW2.
4. D3's other end goes to ground, by the shortest trace.
5. SW2's other contact goes to ground.
6. The pull-up is not a part on the board. It is inside the Pi chip (buttons 1 and 2), or the 1.8 kΩ on the Pi board (power button).

**Order matters.** A spark from a finger meets the ESD diode first. The 100 Ω resistor then limits what current reaches the pin. The 100 nF capacitor sits at the pin, on the Pi side of the resistor.

### What the pin sees

- **Pressed:** the pin falls to about 0 V in about 10 µs. The capacitor discharges through the 100 Ω resistor.
- **Released:** the pull-up charges the capacitor, so the pin rises slowly.

| Item | Power button (Pi-Pin 5) | Buttons 1 and 2 | How it is worked out |
|---|---|---|---|
| Pull-up | 1.8 kΩ, on the Pi board | About 50 kΩ, inside the Pi chip (50 to 65 kΩ in the chip's datasheet) | |
| Pressed voltage | About 0.17 V | About 7 mV | 3.3 V × 100 Ω ÷ (pull-up + 100 Ω). Both are far below the 0.8 V "low" threshold. |
| Pressed current, steady | About 1.8 mA | About 66 µA | 3.3 V ÷ pull-up |
| Pressed current, first burst | About 33 mA for about 10 µs | Same | Capacitor discharging through 100 Ω |
| Fall time when pressed | About 10 µs | About 10 µs | 100 Ω × 100 nF |
| Rise time when released | About 0.18 ms per time constant | About 5 ms per time constant, about 2.5 ms to reach the 1.3 V "high" threshold | pull-up × 100 nF |
| Wakes a halted Pi | **Yes** | No | |
| Pull-up on at boot | Always | Only after software sets it | |

- These are calculated, not measured on a bench.
- **The filter does not debounce.** The 10 µs time constant blunts noise and sparks. Debounce in software, about 20 to 50 ms.
- **Why 100 Ω and not 1 kΩ at the power button:** with 1 kΩ, the 1.8 kΩ pull-up leaves about 1.2 V when pressed, which is not a clean low.
- **Diode leakage:** the uClamp3301H leaks at most 0.5 µA at 3.3 V, so the sag on a 50 kΩ pull-up is at most 0.025 V.

### Parts and choices

| Part | Value | Qty | Notes |
|---|---|---|---|
| Series resistor | 100 Ω, 0603 | 3 | R43, R37, R36. At the Pi end. |
| Capacitor | **100 nF** (0.1 µF, **not** µF), **X7R**, 0603, **16 V or more** | 3 | C5, C6, C7. Ceramic SMD. Not Y5V or Z5U. |
| ESD diode | **Semtech uClamp3301H** (Digi-Key UCLAMP3301HCT-ND), SOD-523 | 3 | D2, D3, D4. On the switch side of the 100 Ω. Ordered 2026-12-14. |

**The ESD diode chosen: uClamp3301H** (datasheet `PartDataSheets/uClamp3301H.pdf`):

| Property | Needed | uClamp3301H |
|---|---|---|
| Type | Single line, one direction | Yes |
| Working voltage | 3.3 V: must not conduct at the line's normal 3.3 V | 3.3 V stand-off. Starts to conduct at 3.5 V minimum (3.9 V typical, at 2 µA). |
| Leakage at 3.3 V | Under about 2 µA | 0.05 µA typical, 0.5 µA maximum |
| Spark rating (IEC 61000-4-2) | At least ±8 kV contact | ±30 kV contact, ±30 kV air |
| Capacitance | Under 300 pF (buttons); under 50 pF (1-Wire) | 14 pF at 3.3 V, 30 pF maximum at 0 V |
| Clamping voltage | Under about 10 V | 5.5 V at 1 A, 8 V at 5 A |
| Package | SOD-523 or SOD-323 | SOD-523 |

- **Use it on 3.3 V lines only:** the buttons, 1-Wire, and LED lines driven straight from a GPIO. **Not on any line that can sit at 5 V** (Option M LED lines, 4.1 and 4.3). It starts to conduct at 3.5 V.
- **Snap-back.** This kind of part, once it fires, drops to a lower "snap-back" voltage (2.8 V minimum at 50 mA in the datasheet) while current flows. On these lines the only steady source is a pull-up or a 330 Ω resistor from a 3.3 V pin, a few mA at most, so it should switch off again after the spark. The datasheet gives no holding current. **My inference, to confirm with the spark test** (line still reads correctly afterward).
- The diode holds a pulse to about 5.5 to 8 V, still above what the Pi pin is rated for. The 100 Ω resistor limits the current so the Pi's own built-in protection can absorb the rest. **Both are needed.**
- **Not needed:** a bigger "transient suppressor" (the 600 W kind). Static sparks carry little energy.

### Layout notes

- ESD diode **right at the switch**, shortest trace to ground.
- 100 nF capacitor **right at the Pi-Pin**, on the Pi side of the 100 Ω.

### Bench checks (full list: `main_board_9_spec.md` sections 3.2a and 3.7)

1. Pressed: under 0.2 V at the pin. Released: about 3.2 to 3.3 V.
2. `pinctrl get 27` and `pinctrl get 22` show `hi` released and `lo` pressed, once the pull-ups are set.
3. `pinctrl get 3` shows `hi` released and `lo` pressed (this checks the SW1 jumper choice).
4. No button event appears while booting.
5. On a scope, the rise after release reaches 1.3 V in about 2.5 ms (buttons 1 and 2).
6. With the diodes fitted, checks 1 to 3 still pass, and the power button still wakes a halted Pi.

---
<br><br><br><br><br>

## 4.3 Panel LEDs: resistor, ESD protection, copper strip

### Where it is used

All four panel LEDs are on the main board (KiCad v2), renumbered from earlier drafts.

| LED | Part | Pi-Pin | GPIO | 330 Ω | ESD on anode | ESD on cathode | Option M (4.1) |
|---|---|---|---|---|---|---|---|
| Power LED | D10 | 29 | GPIO5 | R9 | D6 | none (cathode on ground) | **No** |
| Indicator LED 1 | D12 | 16 | GPIO23 | R10 | D7 | D11 | Yes |
| Indicator LED 2 | D13 | 18 | GPIO24 | R11 | D8 | D15 | Yes |
| Indicator LED 3 | D14 | 36 | GPIO16 | R12 | D9 | D16 | Yes |

This section is **direct drive**: the GPIO drives the LED at 3.3 V, with no MOSFET.
For indicator LEDs 1 to 3 direct drive needs the cathode jumper closed (JP3, JP5, JP7). See 4.1 for the jumpers and Option M.

### Diagram: one panel LED, direct drive (power LED shown)

```text
 Pi-Pin 29 ────── R9 330 Ω ──────┬──── LED anode
 (GPIO5, high = on, 3.3 V)       │        │
                             D6 ESD      D10
                                 │        │
                                 │    LED cathode
 GND ────────────────────────────┴────────┘
```

For indicator LEDs 1 to 3, the cathode reaches ground through its jumper (JP3, JP5, JP7), and it has its own ESD diode (D11, D15, D16).

### Connections, one by one (power LED as the example)

1. Pi-Pin 29 (GPIO5) goes to one end of R9 (**330 Ω**).
2. The other end of R9 goes to a node. Three things meet there: R9, the anode of D10, and the ESD diode D6.
3. D6's other end goes to ground.
4. D10's cathode goes to ground.
5. **High = on.** When the GPIO is high, current flows from the pin, through the 330 Ω and the LED, to ground.

### Parts and choices

| Part | Value | Qty | Notes |
|---|---|---|---|
| Series resistor | **330 Ω** | 4 | R9, R10, R11, R12, next to the Pi pin. A short to ground then passes only 3.3 V ÷ 330 Ω = 10 mA. **Leave R10 to R12 off in Option M** (4.1). |
| ESD diode, anode side | uClamp3301H (3.3 V) for direct drive. **5 V part if Option M is used.** | 4 | D6 (power LED, always 3.3 V). D7, D8, D9 (indicator LEDs: 5 V in Option M). |
| ESD diode, cathode side | **5 V part** | 3 | D11, D15, D16. Marked 5 V in KiCad. With direct drive they sit at ground and do nothing. In Option M the cathode rises toward 5 V while the LED is off. |

**ESD diode voltage, line by line** (the uClamp3301H starts to conduct at 3.5 V, so it must never sit on a line that can reach 5 V):

| Diode | Line | Highest normal voltage | Part |
|---|---|---|---|
| D6 | Power LED anode | 3.3 V | uClamp3301H |
| D7, D8, D9 | Indicator LED anodes | 3.3 V direct; **5 V in Option M** | uClamp3301H if Option M will never be used; otherwise a 5 V part. **KiCad still says "ESD5Zxx"** (2026-12-14). |
| D11, D15, D16 | Indicator LED cathodes | 0 V direct; up to 5 V in Option M | 5 V part (as marked in KiCad) |

- **Why high = on:** the Pi's pins are pull-down at reset, so the LEDs stay off during boot. Wiring them low = on (LED anode to 3.3 V) would light them at boot, and leave the power LED lit on a halted Pi.
- **Current limit:** about 8 mA or less per LED. That is the Pi's default pin strength, so no setting is needed. Four LEDs at 8 mA is 32 mA, under the roughly 50 mA group limit.
- **Expected current at 330 Ω** (estimates, pin at about 3.2 V): blue about 2 mA, red about 4 mA. 2 to 5 mA is bright enough for an indicator.
- **Bench test (2026-12-07):** an Inland blue LED (rated 2.8 to 3.6 V, 20 mA) with a 200 Ω resistor drew 4 mA at 3.300 V, 2 mA at 3.001 V and 1 mA at 2.800 V. It lit reliably down to 2.9 V. Its forward voltage is about 2.5 to 2.6 V at these low currents, not the 3.0 V on its label. Direct drive from 3.3 V works for blue.
- **UNVERIFIED:** only that one LED type has been measured. Test each LED type you use.
- **Power LED on GPIO5** (moved from GPIO20, an I²S pin, on 2026-12-14). GPIO5 starts with a pull-up at reset, so before the kernel drives it about 25 µA flows through the pull-up, R9 and the LED: (3.3 − about 2) V ÷ 50 kΩ. The LED may glow faintly. Harmless. **UNVERIFIED** on a bench.

### Grounded copper strip around the lenses (first layer of protection)

The LEDs poke out through the case, so a person can touch the lens. A spark creeps along the plastic to the nearest metal. A grounded strip gives it a better place to land. **The ESD diodes are the second layer. They stay.**

- **Material:** copper foil tape (stained-glass type), **1/4 inch (6.35 mm)** wide. A measured 1/2 inch length reads 0.05 to 0.15 Ω. The adhesive only holds it in place. It does not carry current.
- **Layout:**
  1. **One continuous piece** for all four LEDs, on the **inside** of the case, in one line. No loop, no branches.
  2. At each hole, press the strip to the inside edge so it **touches the side of the lens**. The foil goes around the lens, not over its face. **(Open: hole size.)**
  3. The foil must be **closer to the outside of the case** than the LED leads and solder pads. Otherwise the spark prefers the leads.
  4. The strip must **not touch** any LED lead, solder pad, trace, 3.3 V or 5 V point, or any metal part of the case. Keep at least **2 mm** clearance (proposed). Cover any place it could touch with Kapton tape.
- **Ground it at one place only:** a ground pad on the main board, near the LEDs. **(Open: KiCad v2 has no pad for this yet. Before v2 it was the perf board's ground pin, which no longer exists.)**
  1. Use a **tail of the same foil**, **30 mm or less**, unfolded and not twisted. A wide strap handles a spark far better than a thin wire.
  2. **Solder** the tail to the ground pin or pad. Do not use the adhesive, a clip or a screw as the connection.
  3. Give the strip its own ground pad, close to the LEDs, so the tail stays short.
  4. **Do not connect the strip anywhere else.** A second connection makes a loop.
- **Checks** (meter on lowest ohms, before the case is closed and once a year):
  1. Each lens's foil to the main board ground pin: **under 1 Ω**.
  2. The foil has no continuity to any LED wire, 3.3 V, 5 V, or case metal.
  3. Rough spark test with a piezo grill lighter, with the system running. Look for a reset, frozen screen, wrong button reading or LED change. A pass does not prove it is safe.
- Full text: `main_board_9_spec.md` section 3.11.

---

## 4.4 Pull-ups, pull-downs and bleeders

A **pull-up** resistor holds a wire at 3.3 V when nothing else pushes it. A **pull-down** holds it at 0 V. A **bleeder** is a pull-down on a MOSFET gate.

### Every one on the board

| Where | Value | Pulls to | Lives where | Why |
|---|---|---|---|---|
| Pi-Pin 5 (GPIO3), power button | 1.8 kΩ | 3.3 V | On the Pi board. Fixed. Do not add another. | Strong, always on. Keeps the wake-from-halt pin high while halted. |
| Pi-Pin 3 (GPIO2), backlight | 1.8 kΩ | 3.3 V | On the Pi board. Fixed. | Side effect: the backlight pin reads high at boot. Backlight on = high (bench, 2026-12-15), so the backlight is on from power-up until software sets the pin. |
| Pi-Pins 13, 15 (GPIO27, GPIO22), buttons 1 and 2 | About 50 kΩ | 3.3 V | Inside the Pi chip. Software turns it on. | No extra parts. Must be turned on **early** (4.2). |
| U2-13 (/OE) | **4.7 kΩ** | 3.3 V | Main board, on the U2 side of R38: **R49**. **KiCad value is 470 Ω (2026-12-14, 22:28): change to 4.7 kΩ.** | Keeps all 595 outputs off from power-on until software is ready. Checked below. |
| 1-Wire DATA | **4.7 kΩ** (R1) | 3.3 V | Main board, on the far side of R28 (100 Ω) | Required by 1-Wire (4.6). |
| Touch SDA (J9-8) and SCL (J9-9) | 4.7 kΩ each | 3.3 V | **On the 1651 display shield.** None on the main board. | Required by I²C. Do not add more. |
| Each color LED MOSFET gate (7) | **10 kΩ** (R61 to R67) | **Ground** (a bleeder) | Main board | Holds the gate low while /OE is high (4.1). |
| Each Option M MOSFET gate (3) | 10 kΩ (R60, R68, R69) | Ground | Main board | Same (4.1). |
| Amp SD | 1 MΩ to Amp Vin, and an internal 100 kΩ to ground | Both | On the amp board | Sets the amp's channel mode. At 5 V that gives about 0.45 V, the mixed mode. A GPIO driving SD at 3.3 V overrides it and plays Left only. |
| U2-10 (/SRCLR) | none | Tied directly to 3.3 V | | A tie-off. Not a pull-up resistor. |

The SD-card CS pull-up pad on J7-3 (formerly Jb-3) of earlier drafts is not on the v2 board.

### Why the /OE pull-up is needed, and the check of its value (2026-12-14)

**It is not about the Pi taking time to set up an internal pull-up.** GPIO25 has no pull-up
at reset. It has a **pull-down**, which pulls /OE low, and low /OE means "outputs on".
Meanwhile the 595's latch holds random bits from the moment it gets power. So without an
outside pull-up:

1. Power on: the 595 wakes with random data, and the Pi's pull-down enables the outputs. Some color LEDs light.
2. That lasts through the whole boot, many seconds, until the app writes zeros and takes charge of GPIO25.
3. The same happens whenever the Pi reboots or halts with GPIO25 not driven.

A `config.txt` line could drive GPIO25 high early in boot, but not before the firmware runs,
and not while the Pi is halted. Only a resistor covers the whole time.

**The numbers:**

| Item | Value | Source |
|---|---|---|
| Pi pull-down on GPIO25 | 50 to 65 kΩ | BCM chip datasheet (as in 4.2) |
| /OE voltage at reset with 4.7 kΩ up, 50 kΩ down (worst case) | 3.3 V × 50 ÷ (50 + 4.7) = **3.02 V** | |
| 595 "high" input threshold at 3.3 V supply | 0.7 × 3.3 V = **2.31 V** (1.5 V at 2.0 V and 3.15 V at 4.5 V in the table, both 0.7 × VCC) | `PartDataSheets/74HC_HCT595.pdf`, VIH |
| Margin | 0.7 V | |
| With 10 kΩ instead | 2.69 V, margin 0.38 V | why 4.7 kΩ was chosen |
| Current when software drives GPIO25 low | 3.3 V ÷ 4.7 kΩ = 0.7 mA | well within the pin's 8 mA |
| R38 (33 Ω) in the wire | No effect at these currents | |

**Conclusion: 4.7 kΩ from U2-13 to 3.3 V is correct.** While /OE is high, the outputs float, and
the 10 kΩ gate bleeders hold every MOSFET off. The part must be a **74HC595**, not a 74HCT595:
the HCT part is rated only for a 4.5 to 5.5 V supply.

**R49 as drawn (2026-12-14, 22:28) is 470 Ω.** Both the schematic and the PCB give the value
`R470`. It would still work as logic: /OE sits near 3.3 V at reset, and 3.3 V × 33 ÷ (470 + 33) =
0.22 V when GPIO25 drives low. But GPIO25 would sink **6.6 mA** the whole time the LEDs are
enabled, close to the pin's default 8 mA, for no benefit. **Change R49 to 4.7 kΩ (`R4K7`).**

### What the Pi does by itself at reset

- The Pi's chip starts GPIO0 to GPIO8 as pull-up, and GPIO9 to GPIO27 as pull-down. (The docs confirm this for GPIO5, and for GPIO9 to GPIO27.)
- GPIO2 and GPIO3 also have the fixed 1.8 kΩ resistors above.

| GPIO | Starts as | Effect |
|---|---|---|
| GPIO5 | Pull-up | The power LED may glow faintly (about 25 µA) until the kernel drives it. **UNVERIFIED** on a bench. |
| GPIO22, GPIO27 | Pull-down | Buttons 2 and 1 read as pressed until software turns the pull-up on. |
| GPIO16, GPIO23, GPIO24 | Pull-down | The three indicator LEDs stay off (high = on). **UNVERIFIED** on a bench. |
| GPIO20 | Pull-down | Spare. Nothing connected. |
| GPIO25 | Pull-down | The 4.7 kΩ pull-up on /OE wins (3.02 V, above the 2.31 V threshold), so the outputs stay off. |
| GPIO14 | Pull-down | Amp SD sits near the 0.16 V shutdown threshold. The amp's boot state is **UNVERIFIED**. |
| GPIO7, GPIO8 | Pull-up | My inference, not in the source files: CE1 and CE0 idle high, so the 595 latch and the display select stay quiet. |
| GPIO12 | Pull-down | My inference: the display's active-low reset is held low until software drives it high. |

---

## 4.5 Noise filters and bypass capacitors

A **filter** slows a wire down so brief spikes do not get through. A **bypass capacitor** sits across a power supply, close to a chip, to supply quick bursts of current.

| Where | Value | Parts (KiCad v2) | Why |
|---|---|---|---|
| Button wires (3) | 100 Ω + 100 nF | R43 + C5, R37 + C6, R36 + C7 | Blunts noise and ESD. 10 µs time constant. Not a debounce. See 4.2. |
| Display shield signal lines (10) | **33 Ω** in series, at the Pi end | R45 (J10-4), R29 (J7-1), R18 (J7-2), R20 (J9-1), R35 (J9-2), R27 (J9-3), R26 (J9-4), R25 (J9-5), R22 (J9-8), R24 (J9-9) | "As on cal8." The reason is not stated in the source files. |
| Amp signal lines (4) | **33 Ω** in series, at the Pi end | R34 (LRC), R39 (BCLK), R42 (DIN), R44 (SD) | Damps ringing on the clock lines. |
| 595 control lines (2) | **33 Ω** in series | R40 (CE1 to U2-12), R38 (GPIO25 to U2-13) | |
| 595 power | 100 nF | C3, between 3.3 V and ground. Place it at U2-16. | Bypass for the 595. It is the only 3.3 V capacitor on the board. |
| Fused 5 V | 100 µF, 2 × 10 µF, 100 nF | C1, C2, C4, C9 | Supplies the amp's loud peaks and the color LEDs' switching. Put C1 and one 10 µF near J2. |
| Panel LED lenses | Copper strip | See 4.3 | First layer against static. |
| Speaker leads | None (twist them) | | Run as a twisted pair, away from the display and touch wires. |

- The 33 Ω on Pi-Pins 19 and 23 sits at the Pi end, so the 595's branch (U2-14, U2-11) is behind it as well.
- C1 is a radial (polarized) part. Its **+ side goes to 5 V**.
- **Do not add pull-ups to SDA and SCL.** The shield has them.
- The earlier 0.1 µF bypass at the 1-Wire connector is not on the v2 board. C3 is the only 3.3 V capacitor. Consider placing it between U2 and the sensors' 3.3 V, or adding a second one near J4.

---

## 4.6 1-Wire circuit

### Where it is used

- Pi-Pin 11 (GPIO17) to one 1-Wire node, which reaches:
  - U4, a DS18B20 sensor on the board,
  - J4, a 3-pin screw terminal for external sensors,
  - J5 and J6 pins 1 to 3, the light-board connectors.
- All sensors are powered from 3.3 V. No parasite power.
- The keyed GX12 connector of earlier drafts is gone.

### Diagram

```text
                       3.3 V
                         │
                      R1 4.7 kΩ
                         │
 Pi-Pin 11 ── R28 100 Ω ─┼────┬──────────┬──────────┬──────────┐
 (GPIO17)                │    │          │          │          │
                     D1 ESD   U4 pin 2   J4-2       J5-2       J6-2   (DATA)
                         │
 GND ────────────────────┴──── U4 pin 1, J4-1, J5-1, J6-1   (GND)

 3.3 V ──────────────────────── U4 pin 3, J4-3, J5-3, J6-3   (+3.3 V)
```

### Connections, one by one

1. Pi-Pin 11 goes to one end of R28 (**100 Ω**).
2. The other end of R28 is the 1-Wire node. These meet there: R28, R1 (**4.7 kΩ** to 3.3 V), D1 (ESD diode to ground), U4 pin 2, J4-2, J5-2, J6-2.
3. Pin 1 of U4, J4, J5 and J6 goes to ground. Pin 3 of each goes to 3.3 V.

### Parts and choices

| Part | Value | Notes |
|---|---|---|
| U4 | DS18B20, through-hole | On the board. Pin 1 GND, pin 2 DATA, pin 3 VDD. |
| J4 | 3-pin screw terminal, 5 mm pitch | **Not keyed.** A reversed wire can destroy a DS18B20. Mark pin 1 (GND) on the silkscreen. |
| Pull-up R1 | 4.7 kΩ to 3.3 V | On the far side of R28 |
| Series resistor R28 | 100 Ω | Limits current if a spark gets past the diode |
| ESD diode D1 | uClamp3301H suits it: 14 pF at 3.3 V (30 pF maximum), 0.5 µA maximum leakage, ±30 kV contact | Under the 50 pF and 2 µA limits for a long cable. KiCad still lists D1 as "ESD5Zxx" (2026-12-14). |

- D1 is the only ESD diode on the node. Place it near J4, the connector most likely to be touched.

---

## 4.7 5 V fuse and bulk capacitors

### Where it is used

The board takes 5 V from the Pi header, not from its own USB socket. Power enters the Pi's micro-USB port.
A Pi Zero has no fuse. A Pi 3 B's own fuse is bypassed by the header pins.
So a fault on the board's 5 V would be limited only by the wall supply. The board's fuse covers that.

### Diagram

```text
 Pi-Pin 2 (5 V) ───┐
                   ├──── F1 resettable fuse (PTC, 2 A hold) ───┬──── J10-2 (display shield 5 V)
 Pi-Pin 4 (5 V) ───┘                                           ├──── J2-7 Amp Vin, R8 (GAIN)
                                                               ├──── J5, J6 pins 6 and 7 (color LEDs)
                                                               ├──── JP2, JP4, JP6 (Option M only)
                                                               └──── C1, C2, C4, C9
```

### Connections, one by one

1. Pi-Pin 2 and Pi-Pin 4 are joined to each other **first**.
2. That joined node goes to F1 pad 1.
3. F1 pad 2 is the board's fused 5 V node. Everything on the board that needs 5 V is connected to it.
4. The Pi's own power is **not** behind this fuse. The Pi keeps running if the fuse trips.

### Worst-case load on the fused node

| Load | Current |
|---|---|
| Display shield and backlight (J10-2) | About 0.2 A |
| Amp, loud peaks | About 0.5 A |
| 4 color LEDs on, measured 2026-12-06 | 0.28 A (minimum) to 0.80 A (maximum) |
| **Total** | **About 1.5 A.** Typical continuous load is about 1.0 to 1.3 A. |
| If Option M is used, add | Up to about 0.015 A |

With direct drive the panel LEDs run from the GPIOs at 3.3 V, so they are **not** in the 5 V table.

### Parts and choices

| Part | Choice | Notes |
|---|---|---|
| Fuse F1 | Resettable PTC, **2 A hold**, trips at about 4 A, rated 6 V or more, 1206 footprint in KiCad v2 | A datasheet for a similar Bourns family (MF-NSMF) is on hand: `PartDataSheets/PTC_resettable_fuse_mf-nsmf.pdf`. **Check the part chosen for the 1206 footprint against the 2 A hold.** |
| Resistance | **Low**, about 0.03 to 0.08 Ω | Gives about 50 to 120 mV at 1.5 A. **UNVERIFIED**, from memory. Check the datasheet. |
| Bulk capacitors | C1 100 µF, C2 and C4 10 µF, C9 100 nF | See 4.5. |
| Traces | **0.75 mm (30 mils) or wider** | So the fuse opens before the trace does. See `main_board_9_pcb_layout.md`. |

### Warnings

- **Heat:** a PTC holds less current when warm. Inside a case at 40 to 60 °C, a 2 A part may hold only about 1.4 to 1.7 A. That is close to the 1.5 A worst case. If it trips in testing for no reason, use a **2.5 A hold** part. Check the derating curve.
- **A hard short may not trip it quickly.** A 2.5 A wall supply limits its own current before a 2 A part trips fast. That is still safe for the wiring. The fuse chiefly covers bigger supplies and power banks.
- **Aging:** a tripped PTC's resistance stays slightly higher afterward. If the drop at the Pi header looks high after a trip, replace the part.
- **What it does not cover:** the 3.3 V pins and the GPIO. The Pi limits those itself.
- **Wall supply and cable:** the Pi Zero draws 0.3 to 0.6 A through the same USB cable, so the total can exceed 2.3 A. Use a 2.5 A or better supply and a short, good cable.
- **Dropped option:** a one-shot fuse. You retested and chose the self-resetting part (`main_board_9_deprecated_options.md`, D7).

---

## 4.8 Parts summary (KiCad v2, 2026-12-14)

Counted from `kicad/main_board_9v2/main_board_9v2.kicad_pcb`. Option M parts are listed separately.

| Part | Value | Qty | KiCad parts | Where |
|---|---|---|---|---|
| Resistor | 100 Ω | 4 | R43, R37, R36, R28 | Power button, buttons 1 and 2, 1-Wire |
| Capacitor | 100 nF | 3 | C5, C6, C7 | Power button, buttons 1 and 2, at the pin |
| ESD diode | uClamp3301H | 3 | D2, D3, D4 | Power button, buttons 1 and 2 |
| ESD diode | uClamp3301H (proposed) | 2 | D1, D6 | 1-Wire, power LED anode. KiCad still says "ESD5Zxx". |
| ESD diode | 3.3 V for direct drive; **5 V if Option M** | 3 | D7, D8, D9 | Indicator LED anodes. KiCad still says "ESD5Zxx". |
| ESD diode | 5 V | 3 | D11, D15, D16 | Indicator LED cathodes (only matter in Option M) |
| Resistor | 330 Ω | 4 | R9, R10, R11, R12 | Panel LEDs. **R10 to R12 off in Option M.** |
| LED | 5 mm | 4 | D10, D12, D13, D14 | Power LED, indicator LEDs 1 to 3 |
| Switch | E-Switch LC1258 (two-way) | 1 | SW1 | Power button |
| Switch | SW_MEC_5G | 2 | SW2, SW3 | Buttons 1 and 2 |
| Solder jumper | closed as made | 1 | JP1 | SW1 pad 1 to ground |
| Solder jumper | open as made | 1 | JP8 | SW1 pad 3 to ground |
| Solder jumper | open as made | 3 | JP3, JP5, JP7 | Indicator LED cathodes to ground (close for direct drive) |
| IC | 74HC595 (not HCT), SOIC-16 | 1 | U2 | Color LED driver |
| Resistor | 4.7 kΩ | 1 | R49 (**KiCad value 470 Ω: fix**) | U2-13 (/OE) pull-up to 3.3 V |
| Resistor | 470 Ω | 7 | Rg1, Rg2, Rg3, R54, R55, R56, R57 | Color LED gates |
| Resistor | 10 kΩ | 7 | R61 to R67 | Color LED gate bleeders |
| MOSFET | AO3400A | 7 | Q1 to Q7 | Color LED switches |
| Resistor | 33 Ω | 16 | list in 4.5 | Display (10), amp (4), 595 (2) |
| Resistor | 4.7 kΩ | 1 | R1 | 1-Wire pull-up |
| Sensor | DS18B20 | 1 | U4 | On-board temperature |
| Fuse | PTC, 2 A hold | 1 | F1 | Fused 5 V |
| Capacitor | 100 µF radial | 1 | C1 | Fused 5 V |
| Capacitor | 10 µF | 2 | C2, C4 | Fused 5 V |
| Capacitor | 100 nF | 2 | C3, C9 | 3.3 V (595), fused 5 V |
| Resistor | 100 kΩ | 1 | R8 | Amp GAIN to 5 V (3 dB) |
| Socket | 2×20 | 1 | U1 | Pi header. **Pull sockets 27 and 28** (no holes). |
| Socket | 1×4, 1×3, 1×10 | 1 each | J10, J7, J9 | Display shield |
| Socket | 1×7 | 1 | J2 | Amp |
| Terminal | 3-pin screw | 1 | J4 | 1-Wire |
| Connector | Molex 12-pin | 2 | J5, J6 | Light boards |
| **Option M extras** | | | | |
| MOSFET | AO3400A | 3 | Q8, Q11, Q9 | Indicator LEDs 1, 2, 3 |
| Resistor | 470 Ω | 3 | R50, R58, R59 | Gates |
| Resistor | 10 kΩ | 3 | R60, R68, R69 | Gate bleeders |
| Resistor | 470 Ω, 1.5 kΩ, 470 Ω (1206) | 3 | R2, R3, R4 | Drain resistors (set the LED current) |
| Solder jumper | open as made | 3 | JP2, JP4, JP6 | Indicator LED anodes to 5 V |
