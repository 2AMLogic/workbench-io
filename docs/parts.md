# Main board parts

**Design only, 2026-12-27: nothing has been built or tested, and only the two-way path has been simulated.** Limits come from full datasheets, listed with
their revisions at the end; "p6" means page 6 of the PDF. Speeds are calculated. Emulator facts are from commit
[`267ac84`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/tree/267ac84e199e9c166766bb65046255d6f75231f1).
`VT` is the target board's own voltage, taken from the target connector.

## Choices

| Job | Part | Fallback |
|---|---|---|
| Level shifters, sending and receiving | 7 × SN74LV4T125, four buffers each with its own enable | SN74LXC1T45, one per line. It has no enable pin, so the lock-out would need redesigning |
| Lines that change direction mid-message (I2C, SWDIO) | PCA9306 | LSF0102 |
| Output enable | SN74LVC1G38 on each sending buffer, SN74LVC07A for the shared lock-out | SN74LVC2G38, if TI confirms its output may exceed its supply |
| Target voltage check, and a second one for the light | TLV6700 window comparator | Two comparators and a reference |
| Protection | Series resistors, and TPD4E05U06 arrays at the connector | Another array rated for 5.5 V working voltage |
| DAC and buffer | DAC80502, TLV9062 buffer, TMUX1511 switch | MCP4822 (12 bits). On 5 V it needs 3.5 V to read a high (p6), so its control lines would need shifting up from 3.3 V |
| Lights and practice target | STM32C031C6T6, a Cortex-M0+ in LQFP-48 | Another 48-pin Cortex-M0+ with 5 V tolerant pins. The pin table would change |
| Controller | RP2350B (48 I/O pins) | RP2350A with a shift register for the enables |
| Target connector | 26-way keyed box header, 2 × 13 at 0.1 inch | Two smaller keyed headers |

The fallbacks have not been checked in the same depth. The LSF0102 and SN74LXC1T45 datasheets were only skimmed.

## How a line works

```
emulator pin ─┬─► sending buffer (powered by VT) ── 220 Ω ─┬── ESD array ── target
              │                                            │
              ├─◄ receiving buffer (powered by 3.3 V) ◄────┤
              │                                            │
              └─◄► PCA9306 ── 270 Ω ───────────────────────┘   UIO2 and UIO3 only
```

- **Sending and receiving are separate buffers, both off by default.** The controller turns on one of them per line
  before a program runs, so the emulator does not have to give a direction signal.
- **One buffer type works both ways.** SN74LV4T125 runs from 1.6 to 5.5 V and accepts inputs up to 5.5 V at any supply
  (p5). Powered by 3.3 V it reads anything above 1.35 V as high (p6), so a 1.8 V target can drive it. Powered by `VT` it
  accepts the emulator's 3.3 V signals.
- **I2C and SWDIO go through the PCA9306,** a switch that passes both ways without a direction signal. An amplifier sets
  its reference to `VT` or 3.3 V, whichever is lower, so the higher side is not passed to the lower one (simulated for `VT`
  falls no faster than 10 µs). The enable pin
  is biased from 5 V through 200 kΩ, which keeps the 0.6 V margin the part needs (p5). Pull-ups are 2.2 kΩ on the
  emulator side, through a diode, and 2.7 kΩ on the target side. On the target side they are fed by two spare sending buffers, so they are locked out with everything else. For
  SWD the controller switches in another 6.8 kΩ on the emulator side of `UIO3`.
- **One path at a time on `UIO3`, and never a receiver together with the two-way path.** Only the controller's software
  prevents that. In SWD, `UIO2` (SWCLK) uses its sending buffer while `UIO3` uses the two-way path. That is safe, because
  both paths then carry the same signal.
- **The sending buffer's output is less tolerant than its input.** While off, it is rated for 0 V up to its own supply
  (p5) and 4.6 V absolute (p4). That page allows more if the current stays within its limit, which the 220 Ω resistor
  ensures. This matters on 5 V targets, and when a target pin is live while `VT` is off.

### Every signal used by the shipped programs

| Signal | SPI | JTAG | SWD | I2C | UART | Direction comes from |
|---|---|---|---|---|---|---|
| `UIO0` | CS, send | TMS, send | | | | controller |
| `UIO1` | MOSI, send | TDI, send | | | | controller |
| `UIO2` | MISO, receive | TDO, receive | SWCLK, send | SCL, two-way | | controller, or PCA9306 |
| `UIO3` | SCLK, send | TCK, send | SWDIO, two-way | SDA, two-way | | controller, or PCA9306 |
| `UIO4`-`UIO7` | | | | | | controller |
| `UO0` | | | | | TX, send | fixed |
| `UI1` | | | | | RX, receive | fixed |

These pin assignments work with the shipped programs. `UO1` and `UI2` are a spare output and input, `UO2` is trigger out
and `UI4` is trigger in. While `UI1`, `UI2` or `UI4` is used from the target, the controller leaves its own pin on that line undriven.

## The lock-out

Sending buffers are enabled only while one shared signal, `OUT_OK`, is high. It is an open-drain line with a pull-up, and
**any one** of these pulls it low in hardware:

| Pulls it low | Why |
|---|---|
| `VT` below about 1.66 V or above 5.36 V | Target off, too low or too high |
| Controller not armed (default at power-up, by pull-down) | Nothing is sent until software asks |
| `RST_N` low | Emulator in reset |
| `UI7` (program mode) high | A program is loading, so `UI7` is kept for loading and never reaches the target |
| Run signal low | Icepi Zero stand-in only: its header pin 18 is low until a program runs |

**A firmware fault cannot override the voltage check.** The controller reads `OUT_OK` through 2.2 kΩ. If its firmware drove that pin
high by mistake, U5 would have to sink 2.4 mA with the pull-up included (calculated), and it holds 0.25 V at 3 mA (p5). Connected directly, the
pin could have beaten U5. `OUT_EN` has the same resistor against the latch, which holds 0.55 V at 24 mA (SCES794G p7).

`OUT_OK` does not enable anything by itself. It clears a latch, SN74LVC1G74, whose output is `OUT_EN`. The latch is set
only by a new arming pulse from the controller while `OUT_OK` is high.

Each sending buffer then needs `OUT_EN` **and** its own select. Its enable pin is pulled up to `VT`, which means off, and
an SN74LVC1G38 pulls it down only when both are high. Its output may sit at 5.5 V whatever its own supply (p5). The
PCA9306 and the analog outputs are locked out by the same signal.

**If `VT` leaves the range while running,** the comparator reacts in about 18 to 29 µs (p6) and every output turns off.
The latch stays cleared until the controller arms again, so outputs do not come back by themselves.

With 0.1% resistors, outputs are allowed once `VT` passes 1.64 to 1.68 V and stop before it falls below 1.60 V. The upper
limit is between 5.30 and 5.42 V, so a 5 V supply that is 5% high still works. These are calculated from the comparator's threshold range (p5). With 1% resistors the
upper limit could pass the buffers' 5.5 V rating, so do not substitute them. They are R42 to R45, and R191 to R193 for the `TARGET OK`
light. The parts list gives them rows of their own with `0.1%` under Tolerance. An empty cell means an ordinary 1% part.

## Safety rules

| Rule in [concept.md](concept.md) | Met by |
|---|---|
| 1. Outputs off at power-up, in reset and while loading | `OUT_OK`, above. It also covers trigger out and the analog outputs |
| 2. Outputs wait for the target's voltage | TLV6700, above |
| 3. An unpowered target is not powered through its pins | The sending buffers and the analog buffer run from `VT`, so they have no supply. SN74LV4T125 leaks at most 5 µA per pin with no supply (p6). The PCA9306 is off because its reference follows `VT` to zero. The DAC starts at zero and reaches the analog buffer through 100 kΩ, which limits that path to about 50 µA per channel |
| 4. Current limit and ESD protection on every line | 220 Ω in each buffered line, 270 Ω in the two-way path and in each analog output, plus the ESD arrays |
| 5. The target supplies its own power | `VT` is an input only. The buffers take a few mA from it, through a resettable fuse |

| Which side has power | Result |
|---|---|
| This board only | `VT` is zero, so `OUT_OK` is low. Leakage as in rule 3 |
| Target only | Enables are pulled up to `VT`, so sending buffers are off. Receiving buffers accept 5.5 V with no supply (p6). The PCA9306 has no bias. The analog switch runs from `VT` with its select pins low, so it is off |

**Worst short circuit:** a 220 Ω line shorted to 5 V or ground carries at most 23 mA, inside the buffer's 35 mA absolute
limit (p4) but above its recommended 16 mA (p5). The recommended limit falls with the supply: 8 mA at 3.3 V and 3 mA at
1.8 V, against 15 and 8 mA in a short. So a short is survivable, not something to run with.

**In the two-way path,** a short to 5 V puts about 18 mA into the emulator pin. The FPGA's strongest 3.3 V output setting
is 16 mA (ECP5 p57), and its datasheet gives no separate limit for one pin. It limits the average to 10 mA per pin in use
across a bank (p58), so both lines shorted (36 mA) is within that if at least four pins in the bank are used. The
chip's `UIO` pads are the 30 mA drive type, according to the emulator's
[pad audit](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/main/docs/data/silicon_assurance_summary.json).
That is a drive strength, not a damage limit, and we have not found a published limit.

## Speed

Calculated with worst-case buffer delays (p7), 20 ns for the target to answer and 10 ns for the emulator to capture. The last
two are assumptions. The SWD and I2C rows use the simulation below. **Every row holds only up to an external load: 35 pF on each line
for SPI, JTAG and SWD, 60 pF for I2C.** That is the target's pin, the cable and any adapter together. A 200 mm ribbon cable takes about
20 pF of it (assumed 100 pF/m). This board's own 19 pF is counted on top. At least 5% of each limit stays free.

| Bus | 1.8 V | 3.3 V | 5 V | Limited by |
|---|---|---|---|---|
| SPI, send only | 12.5 MHz | 12.5 MHz | 12.5 MHz | the emulator |
| SPI, with replies | 6.25 MHz | 7 MHz | 7 MHz | round trip of 74, 67 and 65 ns in half a clock, with at most 35 pF of cable and target |
| JTAG, shipped program | yes | yes | yes | needs its reply within 80 ns; the round trip takes 74 ns at 1.8 V, with at most 35 pF of cable and target |
| SWD, switch / request / write | 1.85 MHz | 1.85 MHz | 1.67 MHz | 9 emulator cycles per SWCLK period. At most 35 pF of cable and target |
| SWD, line reset / idle (peak SWCLK) | 4.17 MHz | 4.17 MHz | 3.75 MHz | 4 emulator cycles per period. Use this rate to check the target's maximum SWCLK |
| I2C, 400 kHz | yes | yes | yes | rise time up to 264 ns with at most 60 pF of cable and target, against a 300 ns limit |
| UART, 1 Mbaud | yes | yes | yes | |

- **SPI replies.** The round trip is SCLK's sending buffer (p7 at 30 pF), 220 Ω into 62 pF (16 ns to 70%), 20 ns for the target,
  2 ns into the receiver, the receiving buffer, 10 ns for capture and 5.0 ns of flight over board, cable and adapter. The receiver
  drives `UIO2`, which has 46 pF on it, more than the 30 pF its delay is given for. Continuing the step from 15 to 30 pF
  (p7) gives 7.5 ns instead of 6.5 ns, an estimate. The 62 pF are 35 pF outside, 19 pF of this board and 8 pF of the two-way path, which
  is off but attached. The target must drive as much on `UIO2` within its 20 ns. SPI runs at 6.25 MHz in this firmware, half a clock of 80 ns.
- **The fastest shipped SPI program (12.5 MHz) is too fast for replies.** The controller supplies the emulator's clock,
  so a slower clock fixes it without changing a program: 25 MHz gives 6.25 MHz SPI.
- **SWD clock selection.** For the simulated target voltages, use a 150 MHz controller clock divided by 9 through
  4 V (16.67 MHz core) and by 10 above 4 V (15 MHz core). The controller firmware must select the divider before
  starting SWD and slow it further for the target's clock or setup-time limits. For example, a 2 MHz SWCLK maximum
  requires a core clock of at most 8 MHz even during reset.
- **The first ACK bit sets the reply deadline.** The target can drive it on the turnaround rise. The probe issues
  the falling SWCLK `OUT` one cycle later and samples with `IN` on the next cycle. At the original 50 MHz that is
  only 40 ns, even though the request/write rate is 5.56 MHz and reset/idle reach 12.5 MHz.
  [Pinned SWD program](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/267ac84e199e9c166766bb65046255d6f75231f1/firmware/asm/swd_probe.asm#L195-L206)
- **Reply timing estimate.** Reserve 29 ns for outbound SWCLK at all rails. This uses the largest listed
  SN74LV4T125 delay at 30 pF (13 ns at 1.8 V, p7) plus 16 ns for 220 Ω into 61 pF to reach 70%.
  Applying the same allowance between and outside the listed rails is a design assumption. Add 20 ns for the
  target, 10 ns for capture and 5.0 ns of flight: SWCLK out and SWDIO back, each over the board, 200 mm of cable and the
  adapter. The simulated return path gets two core cycles minus 64.1 ns, which is 55.9 ns at divide-by-9 and 69.2 ns at
  divide-by-10. The worst reply takes 50.4 ns through 4 V, leaving 5.5 ns (10%), and 44.9 ns above it, leaving 24.3 ns.
  At 50 MHz the fixed allowances alone exceed the sample interval.
- **Slower than first planned.** An earlier version divided by 7 and 9. That left out the flight time and used
  25 pF for the emulator's side, a figure without a source. With the itemised 46 pF the reply no longer fits in divide-by-7.
- **Sending SWDIO** has two core cycles from the data change to the rising SWCLK output. The simulation reserves
  20 ns of those cycles for target setup and takes no credit for delay on SWCLK. Compare the time left after the
  slower data edge with the target's own setup requirement. The PSoC 4200 requires a quarter of the SWCLK period
  (SID215, PDF p33). The shipped request/write loop gives at most two ninths of a period, so this target needs
  a different instruction sequence even at a slower clock.
- The Icepi Zero stand-in needs a slower SPI program for replies and a slower core clock in its FPGA design for SWD.
  The FPGA's SWDIO thresholds are 2.0 V high and 0.8 V low (ECP5 p57). The chip's thresholds still need verification.

### Two-way path simulation

[`hardware/sim/two_way_path.py`](../hardware/sim/two_way_path.py) runs 252 cases in ngspice: seven target voltages, sending
and replying, push-pull and pull-down only, with the switch's threshold and gain varied. The model includes the pull-up diode, the target pull-up buffer's
output resistance, the 100 kΩ pull-down on the receiving line and the capacitance below. Outside the board it assumes 35 pF for SWD and 60 pF for I2C. Worst results
with 270 Ω, over all target voltages unless stated:

| | Result | Limit |
|---|---|---|
| Highest voltage on the emulator side | 3.32 V | 3.465 V (ECP5 p57) |
| Highest voltage on the target side | `VT` | `VT` + 0.3 V |
| Low level reaching the emulator, SWD | 0.585 V | 0.8 V (ECP5 p57) |
| SWDIO send at 1.71–4 V, worst rise / fall to 70% / 30% of `VT` | 35.5 / 34.6 ns | 100 ns each |
| SWDIO send at 5 V, rise / fall | 83.8 / 28.6 ns | 113.3 ns each |
| SWDIO send at 5.42 V, rise / fall | 104.2 / 28.5 ns | 113.3 ns each |
| SWDIO reply at 1.71–4 V, worst rise / fall to 2.0 / 0.8 V | 50.4 / 48.9 ns | 55.9 ns each |
| SWDIO reply at 5–5.42 V, worst rise / fall | 9.9 / 44.9 ns | 69.2 ns each |
| I2C rise time | 264 ns | 300 ns |

The slowest send edge at 5.42 V leaves 9.1 ns (8%) beyond the 20 ns design allowance for target setup.

**Capacitance on the emulator's side of one line, 46 pF:**

| Part | Used | From |
|---|---:|---|
| Emulator pin | 8.0 pF | ECP5 I/O, maximum (p54). The chip's own pads have no published figure |
| Emulator board | 5.0 pF | assumed, half of it the adapter's track |
| Sending buffer U10, input | 1.6 pF | SN74LV4T125, typical (p6) |
| Receiving buffer U26, output off | 4.8 pF | SN74LV4T125, typical (p6) |
| PCA9306, this side | 6.2 pF | half of its 12.5 pF maximum when on (p6). The other half is on the target side |
| Practice switch U43, off | 5.0 pF | SN74CB3Q3125, maximum (p5) |
| Light buffer U42, input | 1.5 pF | SN74AUP2G17, typical (p5) |
| Slot contact and pads | 2.0 pF | assumed |
| Track | 11.6 pF | 122 mm, the longer of `UIO2` and `UIO3` in [layout.md](layout.md), at 0.095 pF/mm (calculated for 0.15 mm track 0.2 mm above its plane) |

Datasheet maximums are used where one is given. **Typical and assumed values make up 15 pF, so the total can be higher.**

**Capacitance of this board on the target's side:**

| Part | `UIO2` | `UIO3` | From |
|---|---:|---:|---|
| Sending buffer U10, output off | 4.8 pF | 4.8 pF | SN74LV4T125, typical (p6) |
| Receiving buffer U26, input | 1.6 pF | 1.6 pF | SN74LV4T125, typical (p6) |
| ESD array U34 | 0.5 pF | 0.5 pF | TPD4E05U06, typical (p7) |
| Connector J3 and pads | 2.0 pF | 2.0 pF | assumed |
| Track to the connector | 5.9 pF | 7.5 pF | 62 and 79 mm at 0.095 pF/mm |
| Tracks to the two buffers | 3.8 pF | 2.9 pF | 40 and 31 mm. They sit behind 220 Ω but are counted in full |
| **Total** | **18.6 pF** | **19.4 pF** | The simulation uses 19.4 pF for both |

The other half of the PCA9306 and 15 mm of track, 8 pF together, sit between the switch and its 270 Ω resistor. Earlier versions left this
board's own load out and allowed 50 pF for SWD and 80 pF for I2C, so those figures were too high.

A target has to sink about 2.9 mA at 5.42 V (calculated), and I2C asks devices for 3 mA.

The switch is a simple transistor fitted to the PCA9306 on-resistance table (p6). The model uses the same 112 Ω
target pull-up buffer resistance at 4.0 V and 5.42 V as at 5 V. Both are estimates because the SN74LV4T125
datasheet (p6) gives no loaded high-output voltage at either rail. The path still needs measuring on the first board.

## Analog outputs

| | Value |
|---|---|
| Channels | 2 |
| Range | 0 to 5 V (DAC80502 p1), and never above `VT`, because the buffer runs from `VT`. The buffer needs at least 1.8 V (p10), so analog is not specified for a lower `VT` |
| Step | 0.08 mV (16 bits). DAC error is at most ±0.1% of full scale (p5), before the reference and buffer |
| Current | up to 2 mA. The 270 Ω resistor drops 0.55 V at that current |
| Short circuit | at most 20.3 mA from 5.42 V through 270 Ω at 1% low (0.11 W, so a 0.25 W resistor), inside the switch's 25 mA continuous limit (TMUX1511 p4) |
| Supply | 5 V from the host side. It reads 1.62 V as high (p4), so the controller drives it directly |
| At power-up | DAC at zero (`RSTSEL` tied to ground, p3) and both switches open |

The controller drives the DAC. This keeps the emulator's pins free, but analog steps are timed by the controller, not to
the emulator's exact clock. Two switches in series connect each output: one follows `OUT_EN`, the other is the
controller's own choice.

**The 5 V rail limits the range.** With its reference undivided, the DAC's recommended conditions need a supply of at least
twice the 2.5 V reference, so 5.0 V or more (DAC80502 p4). With less headroom a reference alarm takes its outputs to 0 V
(p21, p32). USB does not guarantee a 5.0 V rail, so the 0 to 5 V range is not certain on every host. The reference divider
gives 0 to 2.5 V from a 2.7 V supply, and the output stays up to 0.3 V below its supply at 10 mA (p6). The firmware uses
the undivided reference and cannot measure the rail ([firmware](../firmware/README.md)).

## Lights, practice target and test headers

For bring-up. What each light means is in [firmware/README.md](../firmware/README.md#lights). **Calculated from datasheets
and simulated. Nothing has been measured.**

| Job | Part | Limits used |
|---|---|---|
| Array of 24 lights, light frames, practice target | STM32C031C6T6 | 20 mA per pin and 80 mA in all (p41). Reads high from 0.7 × supply, 5 pF per pin (p65). 5 V tolerant pins accept up to 4 V above the supply (p41). Pins are analog inputs after reset (p31) |
| Buffer from `UIO2` and `UIO3` to the array and headers | SN74AUP2G17 | 1.5 pF input, no current without power (p5) |
| Buffer from `OUT_OK`, `OUT_EN` and `RST_N` to lights and headers | SN74LVC3G17 | At most 10 µA without power, 0.4 V low at 16 mA (p5) |
| Practice switch | SN74CB3Q3125, two switches in series per line | 2.3 to 3.6 V supply, reads high from 2 V, pins take -0.5 to 7 V whatever the supply (p4). 5 pF at most when off, at most 8 Ω each, 1 µA unpowered (p5) |
| Comparator behind `TARGET OK` | TLV6700, a second one | Inputs up to 6.5 V (p4), sinks 3 to 5 mA at 0.25 V (p5). It sinks 3.5 mA to hold the light off |
| Row transistors | DMG2302UK | 20 V, fully on at 2.5 V gate drive, 0.12 Ω (p2) |
| Blue, green, red and amber lights | Kingbright APT1608LVBC/D, LZGCK, LSECK-J3-PRV and SYCK | 20 mA or more each. Red drops 1.5 to 2.1 V at 2 mA; blue and green 2.2 to 3.0 V (p2) |

- **Light currents.** The array is scanned one row in three. A light takes 7.3 mA at most, a row 58 mA. The hardware lights
  take 1.7 to 7.3 mA each from this board's own rails. No light takes current from `VT`.
- **The fast lines.** `UIO2` and `UIO3` carry I2C and SWD and have little timing to spare. A 1 kΩ tap to the
  microcontroller plus a header with a jumper cap on it failed an earlier simulation. So a buffer with a 1.5 pF input sits between
  them. The light buffer and the practice switch add 6.5 pF, and the emulator-side pull-up went from 3.3 to 2.2 kΩ to pay for it.
- **The other lines** are seen through 1 kΩ, so the microcontroller's 5 pF pin hardly loads them. `UO0` to `UO7` and `UIO7`
  use the controller's existing 470 Ω monitor resistors. `UO3` has 1 kΩ more, since the controller can drive that line too.
- **Programming a blank microcontroller.** Its built-in loader drives `PA9` (AN2606 p65), which reaches `SWCLK` through 440 Ω. The probe
  comes in through 100 Ω, so its low arrives as 0.61 V and its high as 2.69 V, against limits of 0.99 and 2.31 V (p65).
  `RST` on `J22` allows connect-under-reset, which avoids the contest. The loader also pulls `PB6` and `PB7` up, so those two
  drive lights and watch no line.
- **Header `UIO2` and `UIO3` show the buffer's output:** the logic level, not the shape of the edge. Probe the slot for that.

### Test headers

Two pins at 0.1 inch: the signal, then `GND`. For a meter, a scope or a logic analyser, not to feed anything.

| Headers | Series resistor | Why |
|---|---|---|
| `+5V`, `+3V3`, `DVDD` | 10 kΩ | A jumper cap takes 0.55 mA at most. A 10 MΩ meter reads 0.1% low |
| `VT`, `AN1` | 100 kΩ | A voltage here must not look like a target. A 10 MΩ meter reads 1% low. `AN1` is the analog buffer's output, before the switches |
| `CLK`, `UIO7`, `UO0` | 1 kΩ | A jumper cap takes 3.5 mA at most from the line, which keeps its logic level |
| `UIO0`, `UIO1` | 100 Ω, after the light's 1 kΩ | One tap on the line serves the light and the header. A jumper cap turns the light off |
| `UIO2`, `UIO3`, `RST_N`, `OUT_OK`, `OUT_EN` | 1 kΩ, after a buffer | The header is on the buffer's output and cannot drive the line |

**No voltage from 0 to 5.5 V on a header can turn outputs on.** `OUT_OK`, `OUT_EN` and `RST_N` cannot be driven from
their headers, because each is behind a buffer that passes one way only. The other way in would be to fake a target voltage. With
5.5 V on every header at once, only `VT` and `AN1` feed `VT`, through 100 kΩ each, against its 10 kΩ bleed resistor:
0.93 V at most, with 1% resistors. Outputs need more than 1.61 V. `check_safety.py` works this out from the netlist. No header
reaches the analog-type pads `GPIO40` to `GPIO47`.

**A voltage on a header can damage parts while this board has no power.** Keep signal sources off the headers then. A resistor
limits current, but these pins draw almost none, so the whole voltage arrives:

| Header | Reaches | Highest voltage without power | With power |
|---|---|---:|---:|
| `CLK` | controller | 3.63 V | 5.5 V |
| `UIO7`, `UO0` | controller and `U41` | 3.63 V | 5.5 V |
| `UIO0`, `UIO1`, `UIO2`, `UIO3` | `U41` | 4.0 V | 5.5 V |
| `LIGHTS SWD` | `U41` | 4.0 V | 4.0 V |
| `DVDD` | the controller's 1.1 V core, through 10 kΩ | 1.21 V | 1.21 V |

- RP2350: 5.5 V with its 3.3 V supply present and 3.63 V with none. The core supply takes 1.21 V at most (p1336).
- STM32C031: supply plus 4.0 V (DS13867 p41), so 4.0 V when it is off. Pins with an internal pull resistor on
  take 4.0 V at any time (p41, note 2), and the programming pins have one.
- `check_safety.py` works out from the netlist which headers reach a microcontroller pin, and fails if that list changes.
  The other headers end at a buffer's output, a rail or the analog buffer.

### Practice switch

`U43` joins the microcontroller to `UIO2` and `UIO3` only when `OUT_EN` is low **and** the microcontroller drives
`PRAC_OFF` low. Each line passes two switches in series, one for each signal. `OUT_EN` is wired to the first, so firmware
cannot override it. An 8.2 kΩ resistor holds `PRAC_OFF` high until the firmware runs. Without 3.3 V the switch leaks at most
1 µA (p5), and its pins still accept 5.5 V, so an Icepi Zero that is powered first does no harm. An earlier choice, the TS3USB30E,
allows only its supply plus 0.3 V as soon as it has any supply (SCDS255H p4), which a powered Icepi Zero would exceed while 3.3 V rises.
A blank STM32C031 starts its own loader, which may drive `PA9`; the open switch and 220 Ω resistors cover that.

**If 3.3 V fails during a practice session,** `OUT_EN` is already low, so only `PRAC_OFF` can open the switch, and `U43` is specified down to
2.3 V. `U41`'s brown-out reset does it. Its firmware refuses practice unless that option is on
([how to set it](../firmware/README.md#programming-the-light-microcontroller)).

| Step | Value | From |
|---|---:|---|
| `U41` resets when its supply falls to | 2.70 V at the lowest, 2.81 V typical, 2.90 V at most | level 4, DS13867 p43. Level 3 may wait until 2.40 V, too close |
| Its pins let go | at reset | A brown-out reset sets every register to its reset value (RM0490 p118). `PC6` is then analog, without a pull resistor (p188, p189) |
| `R149` pulls `PRAC_OFF` high | 0.31 µs | 8.2 kΩ into 25 pF, up to 2.0 V, or 1.7 V below a 2.7 V supply (SCDS143E p4). 12 µA of leakage costs 0.1 V |
| The switch opens | 12 ns | SCDS143E p6 |
| Fastest fall assumed | 47 mV/µs | 1 A, the regulator's rating, from 21 µF. That is half of the 42.5 µF on the rail, for tolerance and DC bias |
| Time from 2.70 to 2.3 V | 8.5 µs | calculated |
| **Left for the reset to act** | **8.2 µs** | calculated |

When 3.3 V comes back, `U41` starts again at 3.00 V or below (p43), under the 3.23 V the rail has at its lowest. Practice is then off until the
controller asks again.

**ST gives no response time for this reset,** in neither the datasheet nor the manual, so the last row cannot be compared with a limit. The voltages
close with 0.40 V to spare. The time is a calculation with one unknown, to be measured on the first board. A short circuit on 3.3 V can fall faster than
this, and faster than the 10 µs/V that `U41` allows (p42). If the reset came late, no part would leave its ratings: with its supply at 0 V `U41` accepts 4.0 V
and the switch 7 V, while the emulator drives 3.3 V through 220 Ω.

If a measurement shows the reset is too slow, the smallest hardware fix is two parts: feed `U43` and `R149` through a Schottky diode with 10 µF of
their own. At the switch's 1 mA (p5) and `R149`'s 0.4 mA, that holds them above 2.3 V for about 2 ms instead of 8.5 µs.

## Target connector

26-way box header. Every even pin is `GND`, beside its signal in the ribbon cable.

| Pin | Signal | Pin | Signal |
|---:|---|---:|---|
| 1 | `VT` (input) | 15 | `UIO6` |
| 3 | `UIO0` | 17 | `UIO7` |
| 5 | `UIO1` | 19 | `UO0` (UART TX) |
| 7 | `UIO2` | 21 | `UI1` (UART RX) |
| 9 | `UIO3` | 23 | `UO1` (spare output) |
| 11 | `UIO4` | 25 | analog 1 |
| 13 | `UIO5` | | |

Analog 2, the spare input `UI2`, trigger in and trigger out go to a second small header. Trigger out is at `VT` level.

## Controller pins

RP2350B has 48 I/O pins (datasheet p539). They accept 5 V while it is powered and 3.3 V while it is not (p14).

| Use | Pins |
|---|---:|
| `UI0`-`UI7`, `CLK`, `RST_N`, `ENA`, `SEL_RST_N`, `SEL_INC` | 13 |
| Results from the emulator: `UO0`-`UO7`, and the strobe `UIO7`. `UO3` also carries [light frames](../firmware/README.md#light-frame) | 9 |
| Select lines for the sending buffers: `UIO0`-`UIO3`, `UIO4`-`UIO7` together, `UO0`-`UO2` | 8 |
| Extra SWD pull-up | 1 |
| Receiving buffer enables: `UIO0`-`UIO3`, `UIO4`-`UIO7` together, and one for the rest | 6 |
| Arm, arming pulse, two-way path, analog on | 4 |
| Status light | 1 |
| DAC | 3 |
| Read back `OUT_OK` and `OUT_EN`, measure `VT` | 3 |
| **Total** | **48** |

- **All 48 pins are used.** `UIO4`-`UIO7` can only be switched as a group, which no shipped SPI, I2C, SWD, JTAG or UART
  program minds.
- **Results:** a program puts a byte on `UO0`-`UO7` and pulses `UIO7` for one emulator clock, 20 ns at 50 MHz. Each line
  reaches the controller through 470 Ω. With about 10 pF behind it (an estimate) that is a 5 ns delay.

- 50 MHz comes from its clock output: the 150 MHz system clock divided by three.
- Its internal pull-downs have a known fault (RP2350-E9). Every line that must default low needs an external pull-down
  of 8.2 kΩ or less (p1358 onward).
- Its USB port runs at 12 Mbps, which is enough to load programs but not to stream captures.

## Still open

The circuits are in [schematics.md](schematics.md).

1. Whether the 1 A regulator is enough, once the daughterboard's current is known.
2. The chip's damage limit for current into `UIO2` and `UIO3`, and the voltage it reads as high.
3. Measure SWD on a nominal 5 V target. TI specifies 4.5 to 5.5 V for the MSPM0H3216 (p33). A 5 V supply at +5%
   (5.25 V) is inside the board's voltage window. The upper trip is 5.30–5.42 V, so the board cannot arm at 5.5 V.
4. Measuring the PCA9306 path on the first board. The tracking reference is our own arrangement, not a circuit from its
   datasheet.

## Datasheets

| Part | Revision |
|---|---|
| [SN74LV4T125](https://www.ti.com/lit/ds/symlink/sn74lv4t125.pdf) | SCLS749C, June 2022 |
| [PCA9306](https://www.ti.com/lit/ds/symlink/pca9306.pdf) | SCPS113O, September 2023 |
| [SN74LVC1G38](https://www.ti.com/lit/ds/symlink/sn74lvc1g38.pdf) | SCES538H, August 2026 |
| [SN74LVC1G74](https://www.ti.com/lit/ds/symlink/sn74lvc1g74.pdf) | SCES794G, September 2021 |
| [SN74LVC1G17](https://www.ti.com/lit/ds/symlink/sn74lvc1g17.pdf) | SCES351Y, October 2025 |
| [SN74LVC07A](https://www.ti.com/lit/ds/symlink/sn74lvc07a.pdf) | SCAS595W, October 2016 |
| [TLV6700](https://www.ti.com/lit/ds/symlink/tlv6700.pdf) | SNVSAV2B, November 2019 |
| [TPD4E05U06](https://www.ti.com/lit/ds/symlink/tpd4e05u06.pdf) | SLVSBO7O, August 2024. Working voltage 5.5 V (p7) |
| [DAC80502](https://www.ti.com/lit/ds/symlink/dac80502.pdf) | SBAS793A, April 2020 |
| [MCP4822](https://ww1.microchip.com/downloads/en/DeviceDoc/20002249B.pdf) | DS20002249B |
| [TLV9062](https://www.ti.com/lit/ds/symlink/tlv9062.pdf) | SBOS839N, July 2026. Runs from 1.8 to 5.5 V (p10) |
| [TMUX1511](https://www.ti.com/lit/ds/symlink/tmux1511.pdf) | SCDS390B, March 2025. Passes up to twice its supply, 5.5 V at most (p4) |
| [STM32C031C6](https://www.st.com/resource/en/datasheet/stm32c031c6.pdf) | DS13867 Rev 4. Reference manual RM0490 Rev 6. Loader: AN2606 Rev 71 |
| [SN74AUP2G17](https://www.ti.com/lit/ds/symlink/sn74aup2g17.pdf) | SCES750A, May 2010 |
| [SN74LVC3G17](https://www.ti.com/lit/ds/symlink/sn74lvc3g17.pdf) | SCES470F |
| [SN74CB3Q3125](https://www.ti.com/lit/ds/symlink/sn74cb3q3125.pdf) | SCDS143E, September 2026 |
| [DMG2302UK](https://www.diodes.com/assets/Datasheets/DMG2302UK.pdf) | DS38439 Rev. 2-2, January 2016 |
| Kingbright APT1608LVBC/D, APT1608LZGCK, APT1608LSECK-J3-PRV, APT1608SYCK | DSAN8390 V.7B, DSAN8392 V.8B, DSAN8387 V.6A, DSAD0931 V.19B |
| [TPS3808](https://www.ti.com/lit/ds/symlink/tps3808.pdf) | SBVS050N, August 2026 |
| [USBLC6-2](https://www.st.com/resource/en/datasheet/usblc6-2.pdf) | DS4260 Rev. 7, December 2021 |
| [USB4105](https://gct.co/files/drawings/usb4105.pdf) | GCT drawing USB4105 Rev. B, 18 December 2023 |
| [BAT54A](https://www.diodes.com/assets/Datasheets/ds11005.pdf) | DS11005 Rev. 35-2 |
| [ECP5](https://www.latticesemi.com/view_document?document_id=50461) | FPGA-DS-02012-3.4, September 2025 |
| [RP2350](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf) | as downloaded 2026-12-27 |
| [MSPM0H3216](https://www.ti.com/lit/ds/slasfb9b/slasfb9b.pdf#page=33) | SLASFB9B, March 2026. Recommended supply range, §7.3 (p33) |
| [PSoC 4200](https://www.infineon.com/assets/row/public/documents/30/49/infineon-psoc-4-psoc-4200-family-datasheet-programmable-system-on-chip-psoc-datasheet-datasheet-en.pdf?fileId=0a7fd5f7-20ab-4e92-aa59-dd986fb97a11#page=33) | 001-87197 Rev. \*L, March 2024. SWD input setup, Table 32, SID215 (printed p32, PDF p33) |
