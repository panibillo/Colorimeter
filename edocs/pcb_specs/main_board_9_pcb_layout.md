# Main board 9: PCB layout rules (trace widths, spacing, vias)

**Status:** written 2026-12-08. Board: 2 layers, 1 oz copper, made by OSH Park.
All sizes are in **mils** (1 mil = 0.001 in = 0.0254 mm).
Loads and parts come from `main_board_9_design.md` (sections 4, 5 and 5A).
Not built, not bench-tested.

**Naming:** **Pi-Pin N** = position on the Pi's 40-pin header. **Ja, Jb, Jc** =
display connectors. **J10** = panel connector. **Amp Vin** = the Vin pad on the
Adafruit 3006 amplifier board.

**Terms used here:**
- **Via:** a plated hole that carries a trace from one side of the board to the other.
- **Annular ring:** the copper ring left around a hole, measured from the hole edge to the pad edge.
- **Pour:** a large area of copper (here, ground) filling the space between traces.
- **Stitching vias:** vias that join the top and bottom ground pours.
- **Square:** a piece of trace as long as it is wide. Every square of 1 oz copper has
  about 0.5 mΩ, whatever its size. A trace 20 mil wide and 2 in long is 100 squares, or 50 mΩ.

## 1. OSH Park limits (2-layer service)

From OSH Park's published design rules:

| Rule | Minimum |
|---|---|
| Trace width | 6 mil (0.1524 mm) |
| Trace clearance | 6 mil (0.1524 mm) |
| Drill size | 10 mil (0.254 mm). Smaller holes are rounded up. |
| Largest drilled hole | 260 mil (6.604 mm). Larger holes are milled. |
| Annular ring | 5 mil (0.127 mm) |
| Via plating thickness | 1 mil (0.0254 mm) |

Every rule below stays above these minimums with some margin.

## 2. How wide a trace must be to stay cool

These widths keep a trace on an outer layer within a 10 °C temperature rise, from the
IPC-2221 formula for 1 oz copper. On a 2-layer board every trace is on an outer layer.

| Current | Minimum width | What carries it on board 9 |
|---|---|---|
| 0.2 A | 2 mil | one color LED (0.07 to 0.20 A measured) |
| 0.4 A | 3.5 mil | 400 mA of LED current |
| 0.8 A | 9 mil | 4 color LEDs on at once, worst case |
| 1.5 A | 21 mil | the whole 5 V branch, worst case |
| 2.0 A | 31 mil | the fuse's hold rating |

**Heat does not set the widths on this board. Voltage drop does.** The color LEDs run
from 5 V through series resistors, so a drop on the LED supply lowers LED current and
light output. The drop also changes with how many LEDs are on. Example: 100 squares
(20 mil × 2 in) at 0.8 A loses 40 mV. Wide supply and return traces keep the light
steady, which matters for a colorimeter.

## 3. Trace widths to use

| Circuit | Width | Why |
|---|---|---|
| **5 V trunk**: Pi-Pin 2 and Pi-Pin 4 joined, then the fuse, then the bulk capacitor and the branch point | **40 mil** (30 mil at the least) | Carries the whole board's 5 V (1.5 A worst case). 30 mil or more lets the fuse trip before the trace overheats (design section 5A). |
| **5 V feed to the color LED connector** | **30 to 40 mil** | Up to 0.8 A. Low drop for steady light. |
| **Each color LED channel**: connector, MOSFET drain, MOSFET source, ground | **20 mil** | Heat needs only 2 mil. 20 mil keeps the drop small. |
| **Amp Vin and amp ground** | **30 mil** | Peaks near 0.5 A. |
| **Display 5 V (Ja2)**, which also feeds the backlight | **20 mil** | About 0.2 A. |
| **3.3 V logic power**: 74HC595 supply, 1-Wire supply, pull-ups | **15 mil** | Small currents. Wider gives a steadier supply. |
| **Logic signals**: SPI, I²C, I2S, GPIOs, buttons, LITE, /OE, MOSFET gates | **10 mil** | Fits between 100 mil header pads with room to spare. |

**Clearance between copper:** 8 mil everywhere. That is above OSH Park's 6 mil, and
plenty at 5 V.

## 4. Routing, circuit by circuit

### 4.1 Ground (the biggest gain on a 2-layer board)
- Make the **bottom layer** an almost solid ground pour, and route signals on the **top**.
- Keep bottom-layer traces short, so they do not cut the ground pour into islands.
  A fast signal crossing a cut in the pour sends its return current the long way around.
- Connect every Pi ground pin that the board uses to the pour.
- Pour ground on the top layer too, and join the two pours with stitching vias every 400 to 600 mil.

### 4.2 5 V power and the color LEDs
- Join Pi-Pin 2 and Pi-Pin 4 with a short, wide trace or a small pour, then the fuse,
  then the bulk capacitor. Branch to the loads after that (design section 5A).
- Give the LED feed, the amp and the display **separate branches** from the branch point.
  Do not chain one load off another.
- Run each 5 V feed alongside its own ground return, so the current loop stays small.
- Give each MOSFET source a short, direct path into the ground pour.
- Keep the 5 V trunk on the top layer if you can. That way it needs no vias (section 5).

### 4.3 Touch-screen display (Adafruit 1651 on Ja, Jb, Jc)
- **SPI SCLK** is the fastest signal on the board (the ILI9341 runs at tens of MHz), and
  the Pi's edges take only a few ns. Keep SCLK short, and run it over unbroken bottom ground.
- Put the **33 Ω series resistors at the Pi end**, within about 400 mil of the header.
  A resistor at the sending end softens the edges and damps ringing.
- Keep SCLK at least 20 mil from MISO and from the I2S lines where they run side by
  side for a long way. If they must run close, put a ground trace between them.
- The backlight current flows through **Ja2 (5 V)**. LITE (GPIO2, Pi-Pin 3) is only an
  on/off signal, so 10 mil is fine.
- The traces do not need to be matched in length at these speeds.

### 4.4 I2S amplifier (Adafruit 3006, MAX98357A, powered from 5 V)
- BCLK runs at about 3 MHz (48 kHz × 64), but its sharp edges are what make the noise.
  Add a **22 to 33 Ω series resistor footprint** on BCLK near the Pi. Fit 0 Ω if the
  resistor is not needed. The amp tolerates about 12 ns of clock jitter, which is generous.
- **Power is the bigger concern.** A Class-D amp draws current in pulses.
  - Feed **Amp Vin** from its own 5 V branch after the fuse. Do not share the LED feed.
  - Return the amp's ground straight to Pi-Pin 34, as planned.
  - Put a 10 µF and a 0.1 µF ceramic capacitor right at Amp Vin (section 4.6). The
    shared 100 µF bulk capacitor after the fuse sits close to the amp header.
- Keep the amp's power and ground away from the 1-Wire line and the 3.3 V supply.
- The speaker wires leave from the amp board's screw terminals, so the main board carries no speaker traces.

### 4.5 Panel, buttons, 1-Wire and the 74HC595
- Signal traces are 10 mil.
- **ESD diodes go at the connector**, with the shortest and widest path to ground you
  can make: a ground via right beside the diode pad. A diode with a long ground trace
  does little to stop a spark.
- **74HC595:** put a 100 nF capacitor right at its supply pin, with a ground via at the capacitor.

### 4.6 Capacitors on the power supplies (decided 2026-12-08)

| Where | Capacitors | Why |
|---|---|---|
| **5 V, after the fuse** | 100 µF electrolytic + 0.1 µF ceramic beside it | The one shared bulk capacitor. It sits close to the fuse, the amp header and the LED connectors, so one is enough. The ceramic handles fast spikes that the electrolytic (higher internal resistance) is too slow for. |
| **Amp Vin** | 10 µF ceramic + 0.1 µF ceramic | The amp switches at a few hundred kHz whenever it plays sound. It is the only fast, repeating load on 5 V. |
| **74HC595 supply pin (U1-16, 3.3 V)** | 0.1 µF ceramic | The usual bypass for a logic chip. Within about 100 mil of the pin, with a ground via at the capacitor. |
| **Near the LED ribbon connectors** | One **empty** 0805 footprint, 5 V to ground | Not fitted. A fallback in case a bench test ever shows a need. |

**Parts:**
- **0.1 µF:** ceramic, **X7R** (X5R acceptable), **0805**, 16 V or more. Use the same part
  as the button filters, so the parts list stays short. Avoid Y5V and Z5U, which lose
  most of their capacitance with temperature and voltage.
- **10 µF:** ceramic, X5R or X7R, 0805 or 1206, 16 V or more.
- **Not tantalum.** Its higher internal resistance makes it worse at fast spikes, and it
  tends to fail as a short.

**No capacitor at each MOSFET or LED connector.** The color LEDs use no PWM. They switch
on for about 2 seconds roughly once a minute. Each switch-on is a single current step of
0.2 to 0.8 A, which the 100 µF absorbs within microseconds. During the 2 seconds on, the
LED's light depends on the steady 5 V. That is set by the resistance of the traces, the
ribbon and the USB cable, which capacitors cannot fix. Wide traces (section 3) and enough
ribbon wires are what keep it steady. The LED's own warm-up drift is larger than any of
these, so allow a settling time before capture.

**LED ribbon (4 in, flat):**
- If one 5 V wire carries more than about 0.5 A, use two ribbon wires for 5 V and two for ground.
- Put a ground wire next to the 5 V wire and next to the LED wires where you can. That keeps
  each current loop small and cuts pickup into neighboring wires.
- The LED boards need no capacitor if they hold only LEDs and resistors. A board that
  carries an active part (a sensor or a chip) gives that part its own 0.1 µF at its supply pin.

## 5. Via sizes

### 5.1 Words and proportions
- **Via diameter** (KiCad "Via Size") is the outside diameter of the copper pad on the
  surface. It is the outer edge of the copper ring.
- **Hole** (KiCad "Via Hole" or drill) is the hole diameter. KiCad treats it as the
  finished hole. **UNVERIFIED:** whether OSH Park drills larger to allow for plating.
- **Annular ring** = (via diameter − hole) ÷ 2. OSH Park's minimum is 5 mil. Board 9 aims
  for **6 mil or more**, which means the hole is **at least 12 mil smaller than the pad**.
- **Usual proportion:** pad about twice the hole: 24 / 12, 32 / 16, 40 / 20 (rings of
  6, 8 and 10 mil).
- **Board thickness to hole:** keep under about 8 to 1. A 62 mil board with a 12 mil
  hole is about 5 to 1.
- **Track width:** no fixed rule ties it to via size. A 10 mil signal track into a 24 mil
  pad is normal. A wide power track can carry more than one via, so the via becomes the
  narrow point: use several (section 5.3).

### 5.2 How much current a via carries

OSH Park plates the hole wall with **1 mil (25 µm)** of copper, about 0.7 oz. The "1 oz"
of the board is the surface foil, not the hole wall.

The current-carrying copper is the ring of plating in the hole wall: about
π × (hole + plating) × plating.

| Hole | Copper in the wall | Current, 10 °C rise (cautious to outer-layer estimate, IPC-2221) | Resistance |
|---|---|---|---|
| 12 mil | about 41 square mil | about **1 A** to 2 A | about 1 mΩ |
| 13 mil | about 44 square mil | about 1 A to 2 A | about 1 mΩ |
| 16 mil | about 53 square mil | about 1.2 A to 2.4 A | under 1 mΩ |
| 18 mil | about 60 square mil | about 1.3 A to 2.6 A | under 1 mΩ |

Published figures for a 12 mil via range from about 0.8 A (IPC-2152, TI table) to about
1.9 A. Board 9 plans on about **1 A per via**. The resistance of a via is small next to
the traces, so the via count is set by current, not by voltage drop.

### 5.3 Vias to use, and how many

**Small vias in multiples are fine.** A larger via is not needed on the power nets as
long as there are enough of them.

| Use | Pad / hole | Annular ring |
|---|---|---|
| **Signal via and ground stitching** | 24 / 12 mil | 6 mil |
| **Power via (optional)** | 32 / 16 mil | 8 mil |

| Net | Current | Vias at each layer change (about 1 A each) |
|---|---|---|
| 5 V trunk | 1.5 A worst case | 3 or more. Better still, keep it on the top layer. |
| 5 V LED feed | 0.8 A | 2 or more |
| Each LED channel | 0.2 A | 2. One would carry the current, but two halve the resistance. |
| Amp Vin and amp ground | 0.5 A peaks | 2 |

**On the board (checked 2026-12-09):** +5V has 10 vias at 24 / 12 plus 4 at 30 / 18,
and each of LED1 to LED7 has 8 vias at 24 / 12. That is ample.

**The 24 / 12 via is really 23.6 / 11.8 mil** (0.6 / 0.3 mm). Its ring is 5.9 mil, a
hair under the 6 mil aim and above OSH Park's 5 mil. Left as is.

**Hole sizes changed 2026-12-09.** Two via sizes left only 2.5 mil of ring, half of OSH
Park's minimum. Their pads were kept and their holes made smaller:

| Pad | Old hole | New hole | Ring | Count |
|---|---|---|---|---|
| 25 mil (0.635 mm) | 20 mil | **13 mil** (0.3302 mm) | 6 mil | 64 (mostly GND stitching) |
| 30 mil (0.762 mm) | 25 mil | **18 mil** (0.4572 mm) | 6 mil | 32 (+5V, +3.3V, signals) |

**KiCad rule to match.** The custom rule "power via size" in `main_board_9v1.kicad_dru`
asked for a 32 / 16 via on +5V and LED1 to LED7, so DRC flagged the 24 / 12 vias.
KiCad cannot count vias, so no rule can check "enough of them". On 2026-12-09 its
minimums were lowered to `via_diameter (min 23.62mil)` and `hole_size (min 11.8mil)`,
which pass the 0.6 / 0.3 mm via. Steps are in `../kicad_net_line_widths.md` section 7.

**Other via habits:**
- When SCLK or BCLK changes layers, put a ground via within about 40 mil of the signal
  via, so its return current can follow.
- Where a through-hole pin joins a pour (the Pi header, GX12, Ja, Jb, Jc), use
  thermal-relief spokes so the pin can be hand-soldered.

## 6. KiCad setup

Set the board's units to mils, then create these net classes. A net class only sets the
width the router starts with. The design-rule check (DRC) enforces a width only through
custom rules. The step-by-step procedure, the final class list (which splits these by net)
and the rules are in `../kicad_net_line_widths.md`.

Original class list:

| Net class | Track width | Clearance | Via drill / pad |
|---|---|---|---|
| Default (signals) | 10 | 8 | 12 / 24 |
| `3V3` | 15 | 8 | 12 / 24 |
| `5V_trunk` | 40 | 8 | 16 / 32 |
| `LED` (LED feed and channels) | 20 (30 to 40 on the shared feed) | 8 | 16 / 32 |
| `Amp5V` | 30 | 8 | 16 / 32 |
| `Display5V` | 20 | 8 | 16 / 32 |

Board-wide minimums (Board Setup, Constraints), set to OSH Park's limits: track 6 mil,
clearance 6 mil, hole 10 mil, annular ring 5 mil.

## Sources

- OSH Park design rules and drill specifications (quoted in section 1, supplied 2026-12-08).
- [Altium: PCB trace width vs. current table](https://resources.altium.com/pcb-design-blog/pcb-trace-width-vs-current-table-for-high-voltage-design)
- [Altium: IPC-2221 vs. IPC-2152](https://resources.altium.com/p/ipc-2221-vs-2152-truth-about-pcb-trace-current-ratings)
- [Qorvo: trace power handling calculator (IPC-2221 constants)](https://www.qorvo.com/design-hub/design-tools/pcb-trace-power-handling-calculator)
- [Circuit Digest: trace width calculator (2 A worked example)](https://circuitdigest.com/calculators/pcb-trace-width-calculator)
- [TI SLVA959B: via current table](https://www.ti.com/document-viewer/lit/html/SLVA959B/GUID-F81CF4B0-A8D1-4CFC-A514-446480F98089)
- [Altium: via current-carrying capacity](https://resources.altium.com/p/pcb-current-carrying-capacity-how-hot-too-hot)
- [Protoexpress: via current calculator](https://www.protoexpress.com/tools/via-current-capacity-temperature-rise-calculator/)
- [MAX98357A datasheet (Analog Devices)](https://www.analog.com/media/en/knowledge-bundles/max98357a-max98357b.md)
- [Adafruit MAX98357 guide](https://learn.adafruit.com/adafruit-max98357-i2s-class-d-mono-amp?view=all)
