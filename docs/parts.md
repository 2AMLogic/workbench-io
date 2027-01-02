# Main board and adapter parts

**Design only as of 2027-01-02. No hardware has been built or tested.** Speeds are calculated or simulated.
The parts tables cite datasheet revisions and PDF page numbers. Emulator facts are from commit
[`267ac84`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/tree/267ac84e199e9c166766bb65046255d6f75231f1).
`T_VT` is the target supply at J3 pin 1. `VT` is the rail on this board after resettable fuse F2.

## Choices

| Job | Part | Fallback |
|---|---|---|
| Level shifters, sending and receiving | 7 × SN74LV4T125, four buffers each with its own enable | SN74LXC1T45, one per line. It has no enable pin, so the lock-out would need redesigning |
| SWDIO | PCA9306 | LSF0102 |
| I2C | TCA9517A and G6K relays | Requires separate sink-current budgets on each side |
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
              └─◄► PCA9306 ── 221 Ω ───────────────────────┘   UIO2 and UIO3 only
```

- **Sending and receiving are separate buffers, both off by default.** The controller turns on one of them per line
  before a program runs, so the emulator does not have to give a direction signal.
- **One buffer type works both ways.** SN74LV4T125 runs from 1.6 to 5.5 V and accepts inputs up to 5.5 V at any supply
  (p5). Powered by 3.3 V it reads anything above 1.35 V as high (p6), so a 1.8 V target can drive it. Powered by `VT` it
  accepts the emulator's 3.3 V signals.
- **SWDIO goes through the PCA9306,** a switch that passes both ways without a direction signal. An amplifier sets
  its reference to `VT` or 3.3 V, whichever is lower, so the higher side is not passed to the lower one (simulated for `VT`
  falls no faster than 10 µs). The enable pin
  is biased from 5 V through 200 kΩ, which keeps the 0.6 V margin the part needs (p5). Pull-ups are 2.2 kΩ on the
  emulator side, through a diode, and 2.49 kΩ on the target side. On the target side they are fed by two spare sending buffers, so they are locked out with everything else. For
  SWD the controller switches in another 5.6 kΩ on the emulator side of `UIO3`.
- **I2C takes a separate path.** K1 and K2 transfer both lines to U46 for [pull qualification and operation](#selectable-i2c-pull-ups).
- **One path at a time on `UIO3`, and never a receiver together with the two-way path.** Only the controller's software
  prevents that. In SWD, `UIO2` (SWCLK) uses its sending buffer while `UIO3` uses the two-way path. That is safe, because
  both paths then carry the same signal.
- **The sending buffer's output is less tolerant than its input.** While off, it is rated for 0 V up to its own supply
  (p5) and 4.6 V absolute (p4). That page allows more if the current stays within its limit, which the 220 Ω resistor
  ensures. This matters on 5 V targets, and when a target pin is live while `VT` is off.

### Every signal used by the shipped programs

This table covers target signals for the five first-board settings. See the [program table](protocols.md)
for other images, result pins and proposed modules.

| Signal | SPI | JTAG | SWD | I2C | UART | Direction comes from |
|---|---|---|---|---|---|---|
| `UIO0` | CS, send | TMS, send | | | | controller |
| `UIO1` | MOSI, send | TDI, send | | | | controller |
| `UIO2` | MISO, receive | TDO, receive | SWCLK, send | SCL, two-way | | controller or U46 |
| `UIO3` | SCLK, send | TCK, send | SWDIO, two-way | SDA, two-way | | controller, PCA9306 or U46 |
| `UIO4`-`UIO7` | | | | | | controller, as one group |
| `UO0` | | | | | TX, send | fixed |
| `UI1` | | | | | RX, receive | fixed |

`UO1` and `UI2` are a spare output and input, `UO2` is trigger out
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
| 4. Current limit and ESD protection on every line | 220 Ω in each buffered line, 221 Ω at U29, 120 Ω at U46, 270 Ω in each analog output, plus the ESD arrays |
| 5. The target supplies its own power | `VT` is an input only. The buffers take a few mA from it, through a resettable fuse |

| Which side has power | Result |
|---|---|
| This board only | `VT` is zero, so `OUT_OK` is low. Leakage as in rule 3 |
| Target only | Enables are pulled up to `VT`, so sending buffers are off. Receiving buffers accept 5.5 V with no supply (p6). The PCA9306 has no bias. The analog switch runs from `VT` with its select pins low, so it is off |

**Worst short circuit:** a 220 Ω line shorted to 5 V or ground carries at most 23 mA, inside the buffer's 35 mA absolute
limit (p4) but above its recommended 16 mA (p5). The recommended limit falls with the supply: 8 mA at 3.3 V and 3 mA at
1.8 V, against 15 and 8 mA in a short. So a short is survivable, not something to run with.

**SWD contention.** At 5.42 V the 221 Ω series resistors at −1% limit each external short to
24.8 mA (135 mW), below U29's 64 mA limit ([TI SCPS113O p5](https://www.ti.com/lit/ds/symlink/pca9306.pdf#page=5)).
That exceeds the FPGA's 16 mA drive setting. Two such paths total 49.6 mA before local pulls.
With two 2.2 kΩ pulls and R25 at −1% from 3.375 V, allow another 3.71 mA. At 10 mA average per
used bank pin (ECP5 pp57–58), that needs at least six pins in use in the bank, with the other pins unloaded.
Neither this bank limit nor the emulator's [30 mA pad type](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/main/docs/data/silicon_assurance_summary.json)
establishes a safe per-pin fault rating.

**I2C faults.** A grounded line draws at most 5.42 V / (1818.18 + 118.8) Ω = 2.80 mA from the
strong pull, plus leakage and the target's own pull. The 330 Ω hold against a hard high draws at most
5.42 V / (326.7 + 118.8) Ω = 12.17 mA, under the 25 mA switch limit ([SCDS390B p4](https://www.ti.com/lit/ds/symlink/tmux1511.pdf#page=4)).
Its resistor dissipates under 49 mW. U34 remains on the connector side of K1.

**Use open-drain targets only.** A push-pull high appearing after qualification against U46 low
is outside the fault envelope. At 5.42 V, R210/R213 at 118.8 Ω would pass 45.63 mA and dissipate
247.3 mW each, above 100 mW continuous. Adding a strong pull and 25 µA leakage gives 48.64 mA
per pin. Two such faults plus up to 1 + 5 mA of supply current can exceed the 100 mA ground rating
(103.3 mA calculated). U46 specifies 6 mA in operation and 50 mA absolute per output
([SCPS245E pp5,7](https://www.ti.com/lit/ds/symlink/tca9517a.pdf#page=5)).
F2 cannot limit an external drive through J3. The startup check rejects a hard high but cannot
bound a subsequent short's duration. Do not rely on software or a resistor pulse rating to protect
against that fault. Test faults only with current-limited sources.

**Open decision, to settle before routing.** A larger R210/R213 lowers the fault current but raises the low
level a target sees while the board sends. The `off` setting has only 2 mV to spare there at 120 Ω. Calculated at 5.42 V
with the terms above and the equations of [`i2c_pullups.py`](../hardware/sim/i2c_pullups.py), not simulated in ngspice:

| R210, R213 (±1%) | Each resistor, shorted | U46 per pin, 50 mA absolute | U46 ground with both shorted, 100 mA absolute | Lowest external pull for `off` at 3.6 V |
|---|---:|---:|---:|---:|
| 120 Ω, fitted | 247 mW | 48.6 mA | 103.3 mA | 1.98 kΩ |
| 127 Ω | 234 mW | 46.1 mA | 98.2 mA | 2.10 kΩ |
| 130 Ω | 228 mW | 45.1 mA | 96.2 mA | 2.15 kΩ |
| 140 Ω | 212 mW | 42.1 mA | 90.2 mA | 2.32 kΩ |

Every row needs resistors rated above 250 mW in place of the 100 mW parts. From 127 Ω up the 2.0 kΩ end of the `off` band no
longer passes at 3.6 V, so the band, the controller's limits and both sweeps would have to change with the value.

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
| SWD, switch / request / write | 1.67 MHz | 1.85 MHz | 1.52 MHz | 9 emulator cycles per SWCLK period. At most 35 pF of cable and target |
| SWD, line reset / idle (peak SWCLK) | 3.75 MHz | 4.17 MHz | 3.41 MHz | 4 emulator cycles per period. Use this rate to check the target's maximum SWCLK |
| I2C, initial ceiling | 100 kHz | 100 kHz | 100 kHz | 269.53 ns simulated rise at 60 pF external. Check repeater propagation before raising the clock |
| UART, 1 Mbaud | yes | yes | yes | |

- **SPI replies.** The round trip is SCLK's sending buffer (p7 at 30 pF), 220 Ω into 62 pF (16 ns to 70%), 20 ns for the target,
  2 ns into the receiver, the receiving buffer, 10 ns for capture and 5.0 ns of flight over board, cable and adapter. The receiver
  drives `UIO2`, which has 46 pF on it, more than the 30 pF its delay is given for. Continuing the step from 15 to 30 pF
  (p7) gives 7.5 ns instead of 6.5 ns, an estimate. The 62 pF are 35 pF outside, 19 pF of this board and 8 pF of the two-way path, which
  is off but attached. The target must drive as much on `UIO2` within its 20 ns. SPI runs at 6.25 MHz in this firmware, half a clock of 80 ns.
- **The fastest shipped SPI program (12.5 MHz) is too fast for replies.** The controller supplies the emulator's clock,
  so a slower clock fixes it without changing a program: 25 MHz gives 6.25 MHz SPI.
- **SWD clock selection.** The controller divides 150 MHz by 10 below 1.9 V measured (15 MHz core), by 9 from
  1.9 through 3.8 V (16.67 MHz) and by 11 above 3.8 V (13.64 MHz). With the assumed ±4% measurement error and
  up to 90 mV across F2, the fastest range can cover `T_VT` from `1.9 / 1.04` to `3.8 / 0.96 + 0.090` V.
  The simulation checks divide-by-9 out to 1.82 and 4.05 V to bracket both transitions. The [firmware cap](../firmware/README.md#choosing-a-clock-cap)
  can slow any range further. For example, a 2 MHz SWCLK maximum requires at most 8 MHz even during reset.
- **The first ACK bit sets the reply deadline.** The target can drive it on the turnaround rise. The probe issues
  the falling SWCLK `OUT` one cycle later and samples with `IN` on the next cycle. At the original 50 MHz that is
  only 40 ns, even though the request/write rate is 5.56 MHz and reset/idle reach 12.5 MHz.
  [Pinned SWD program](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/267ac84e199e9c166766bb65046255d6f75231f1/firmware/asm/swd_probe.asm#L195-L206)
- **Reply timing estimate.** SWCLK charges towards `VT` through the 220 Ω clock resistor at +1% and
  K1 at 0.5 Ω into 65.1 pF including 4 pF for K1 and 35 pF outside. Reaching 70% of `T_VT` takes
  `−RC × ln(1 − 0.7 × T_VT / VT)`. Allow another 13 ns for the buffer, the largest SN74LV4T125 delay at
  30 pF (1.8 V, p7). Extrapolating to this load and other rails is an assumption. Subtract those delays,
  20 ns for the target, 10 ns for capture and 5.0 ns for flight over board, 200 mm cable and adapter both
  ways from two core cycles. The table includes the 5% reserve on the time left.
- **Slower than first planned.** An earlier version divided by 7 and 9. That left out the flight time and used
  25 pF for the emulator's side, a figure without a source. With the itemised 46 pF the reply no longer fits in divide-by-7.
- **Sending SWDIO** has two core cycles from the data change to the rising SWCLK output. The simulation reserves
  20 ns of those cycles for target setup and takes no credit for delay on SWCLK. Compare the time left after the
  slower data edge with the target's own setup requirement. The PSoC 4200 requires a quarter of the SWCLK period
  (SID215, PDF p33). The shipped request/write loop gives at most two ninths of a period, so this target needs
  a different instruction sequence even at a slower clock.
- **Icepi Zero.** The [stand-in](daughterboard.md#icepi-zero-stand-in) supplies its own I/O power and clock.
  For SWD, set its FPGA core to **10 MHz or less** with the [supply assumptions below](#voltage-drop-across-f2).
  That gives 1.11 MHz during requests and at most 2.5 MHz during reset. It also needs a slower SPI program for replies.
  The FPGA's SWDIO thresholds are 2.0 V high and 0.8 V low (ECP5 p57). The chip's thresholds still need verification.

### Two-way path simulation

[`two_way_path.py --check`](../hardware/sim/two_way_path.py) uses the fitted SWD path through U29,
221 Ω R123/R124, 2.49 kΩ ±0.1% R89/R90 and the extra 5.6 kΩ R25. K1 and K2 add 0.5 Ω and 4 pF
per side. The target switches at `T_VT`, while U30 tracks the lower of `VT` after F2 and U3's output.
U3 feeds the emulator pulls through D4 and the controller. Allow 35 pF externally on each SWD line.

The [wider sweep](i2c-pullups.md#swd) in [`pullup_study.py --check`](../hardware/sim/pullup_study.py)
covers 21,600 cases including ±1% series resistance independent of the pulls, five U3 voltages,
ten target voltages, three thresholds and three gains. It adds 2 mA to the loaded F2 cases for a
maximum drop of 60 mV through 1.82 V and 90 mV above. Each deadline below includes the 5% reserve.
Send thresholds are 70% and 30% of `T_VT`, reply thresholds 2.0 and 0.8 V (ECP5 p57).

| Supply and core | Send rise / fall (ns) | Send budget (ns) | Reply rise / fall (ns) | Reply budget (ns) |
|---|---:|---:|---:|---:|
| Shared 15 MHz | 23.82 / 33.10 | 107.67 | 53.81 / 49.31 | 63.25 |
| Shared 16.67 MHz | 38.26 / 32.51 | 95.00 | 49.26 / 47.05 | 50.10 |
| Shared 13.64 MHz | 111.18 / 26.89 | 120.33 | 9.86 / 42.26 | 76.53 |
| Icepi 10 MHz | 130.45 / 33.04 | 171.00 | 53.81 / 49.31 | 126.10 |

The simulated emulator peak is 3.384 V against 3.465 V and the highest reply low 0.569 V against
0.8 V. Target peaks stay below `T_VT` + 0.3 V. I2C uses U46 instead. With 60 pF external, the
slowest rise in 3,680 transients is 269.53 ns against 285 ns allowed with the reserve.
These are design budgets. Verify the complete split paths and contacts before using these limits.

**Capacitance on the emulator's side of one line, 46 pF before K2**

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
| Track | 11.6 pF | 122 mm budget including the K2 to U29 branch, at 0.095 pF/mm (calculated for 0.15 mm track 0.2 mm above its plane) |

Datasheet maximums are used where one is given. **Typical and assumed values make up 15 pF, so the total can be higher.**

**Capacitance budget on the target side before K1**

| Part | `UIO2` | `UIO3` | From |
|---|---:|---:|---|
| Sending buffer U10, output off | 4.8 pF | 4.8 pF | SN74LV4T125, typical (p6) |
| Receiving buffer U26, input | 1.6 pF | 1.6 pF | SN74LV4T125, typical (p6) |
| ESD array U34 | 0.5 pF | 0.5 pF | TPD4E05U06, typical (p7) |
| Connector J3 and pads | 2.0 pF | 2.0 pF | assumed |
| Track to the connector | 5.9 pF | 7.5 pF | 62 and 79 mm at 0.095 pF/mm |
| Tracks to the two buffers | 3.8 pF | 2.9 pF | 40 and 31 mm. They sit behind 220 Ω but are counted in full |
| **Total** | **18.6 pF** | **19.4 pF** | The simulation uses 19.4 pF for both |

The other half of the PCA9306 and 15 mm of track, 8 pF together, sit between the switch and its 221 Ω resistor. Earlier versions left this
board's own load out and allowed 50 pF for SWD and 80 pF for I2C, so those figures were too high.

A target has to sink about 2.9 mA at 5.42 V (calculated). Check the target's own rating and any extra
pull-ups against the [I2C low-level and rise-time limits](protocols.md#first-board-logic).

The switch is a simple transistor fitted to the PCA9306 on-resistance table (p6). The model keeps the nominal
rail's estimated buffer resistance after the drop. For the extra samples it uses the 1.8 V estimate through
1.9 V and the 5 V estimate from 4 V up (SN74LV4T125 p6).

### Selectable I2C pull-ups

Fitted 2027-01-02 in [#71](https://github.com/2AMLogic/workbench-io/issues/71) from [the pull-up study](i2c-pullups.md). Design and
simulation only: not routed, built or measured. In I2C the controller moves both lines from the path above to a separate branch:
relays K1-K3 (G6K-2F DC5), repeater U46 (TCA9517A), pulls and probes on TMUX1511 U63-U65, ADC U61 (ADS1115) and expander U62
(TCA9539) on GPIO31 and GPIO35. Each line can be **off**, **weak** (2.32 kΩ) or **strong** (1.82 kΩ) to `VT_P`, which is `VT`
through K3. The other buses keep the old path through K1's NC contacts. The interlocks are in [schematics.md](schematics.md).

**Electrical ranges.** The whole estimated supply interval and the whole estimated external resistance interval must fit one
setting. Between the gaps the controller refuses. From the study's calculations and simulations (ngspice), not measurements:

| Actual T at J3 | Off, external kΩ | Weak, external kΩ | Strong, external kΩ |
|---|---:|---:|---:|
| 1.71–2 V | 1.5–2.3 | 3.3–13 | ≥15 including open |
| >2–3 V | 1.8–2.3 | 3.3–13 | ≥15 including open |
| >3–3.6 V | 2–2.45 | 3.3–13 | ≥15 including open |
| >3.6–5.36 V | Refuse | 6–13 | ≥15 including open |

The controller also refuses an indicated T whose uncertainty interval reaches below 1.71 V (that is, below 1.7301 V indicated) or
above 5.42 V. U5 already keeps the outputs off above 5.36 V. A line held low is refused by name. The SWD path's 2.49 kΩ and 2.2 kΩ
pulls are behind K1 and K2 in I2C, so they no longer count.

**Current.** The bound is `25 µA + (T − V) / Rext + (T − V) / (0.999 × Rpull + 118.8 Ω)`, with the last term left out for off.
It is compared with 3 mA at 0.4 V, and at or below 2 V also with 2 mA at 0.2 × T ([NXP UM10204 Rev 7.0 pp43–45](https://www.nxp.com/docs/en/user-guide/UM10204.pdf#page=43)):

| Setting | Worst mA at 0.4 V | Worst mA at 0.2 T for T ≤2 V | Highest J3 low on send | Highest A low on reply |
|---|---:|---:|---:|---:|
| Off | 1.625 | 1.092 | 0.398 V | 0.403 V |
| Weak | 2.922 | 1.167 | 0.324 V | 0.654 V |
| Strong | 2.951 | 0.958 | 0.245 V | 0.718 V |

The strong setting crosses 3 mA between 13.095 and 13.096 kΩ at 5.42 V; that is why its band starts at 15 kΩ. At 5.42 V with
10 kΩ the weak setting gives 2.587 mA and strong 3.119 mA, so only weak is safe there. `hardware/test_i2c_pullups.py` tests both
sides of the 3 mA point and of every band edge.

**Timing.** With the fitted loads the study's simulated worst 30–70% rise is 269.53 ns (off), 256.96 ns (weak) and 246.92 ns (strong)
at 60 pF external against 285 ns with the 5% reserve, and the SWDIO reply at 1.82 V passes with 4 pF added per side and fails at
6 pF. `two_way_path.py` runs SWD with the fitted 221 Ω, 2.49 kΩ and 5.6 kΩ and the relay
contacts, and I2C through the repeater with the transients of `pullup_study.py`. Propagation delay through the repeater is not in the behavioural model, so no 400 kHz claim
is made; start at 100 kHz or slower.

### Host supply and relay release

These are design allocations and room-temperature calculations. Measure the actual consumption,
inrush, rail transients and U3 temperature with the selected emulator before use.

| Load on J1 | Budget | Basis |
|---|---:|---|
| Existing 3.3 V loads | 300 mA | Allocate 100 mA each to controller and flash, emulator, and lights plus remaining logic |
| Added 3.3 V loads | 20 mA | 5 mA U46 B supply (SCPS245E p7), 15 mA allowance for U61, U62, gates, pulls and supervisor |
| Direct 5 V loads excluding coils | 20 mA | Allowance for U3 ground current, DAC, reference circuit, LEDs, supervisors and H |
| K1–K3 | 78 mA | 3 × 5.5 V / (237 Ω × 0.90) at 23 °C, nominal 63.3 mA at 5 V ([Omron K106-E1-11 p3](https://omronfs.omron.com/en_US/ecb/products/pdf/en-g6k.pdf#page=3)) |
| Total with all coils | 418 mA | Require a host allocation of at least this much in steady operation. Verify USB enumeration and start-up separately |

U3 is linear. At 320 mA, 5.5 V input and 3.225 V out it dissipates about 0.73 W plus ground current
([Diodes DS37274 rev 5-2 pp4–5](https://www.diodes.com/datasheet/download/AP7361C.pdf#page=5)).
F1's 0.40 Ω R1max drops 167.2 mV at 418 mA, including 31.2 mV for the coils, and dissipates 70 mW.
This is below its 750 mA hold current at 23 °C ([Bourns MF-NSMF AF pp1,3](https://www.bourns.com/docs/product-datasheets/mfnsmf.pdf)).
U60's 4.65 V ±2% falling threshold and up to 2.5% hysteresis
([TI SBVS050N pp3,6–7](https://www.ti.com/lit/ds/symlink/tps3808.pdf#page=6)) require over
4.911 V at J1 to stay above the worst falling threshold at that load, plus copper drop.
Budget over 5.030 V plus copper drop to clear hysteresis at full load. The coils are off at startup.
A weak source can therefore block **all** buses or stop a run when Q rises. Both latches clear
and a new start is required.

H supplies the three TMUX1511s. C77 and C93 are in parallel because **one 10 µF part falls short**
under bias. At the first [Samsung v5.0 p1](https://weblib.samsungsem.com/mlcc/mlcc-ec-data-sheet.do?partNumber=CL21A106KAYNNN)
point above 5.5 V (5.606 V, 25 °C, 1 kHz, 1 V AC), loss is 55.69% rounded up. Subtracting
56% and 10% tolerance gives 2 × 10 × 0.34 = **6.8 µF estimated**. Require ≥5 µF effective
over temperature and ageing on the bench. The curve gives no guaranteed minimum.

With 0.35 mA discharge including three 70 µA switches ([SCDS390B p6](https://www.ti.com/lit/ds/symlink/tmux1511.pdf#page=6)),
0.4 V diode drop ([DS11005 rev 35-2 p2](https://www.diodes.com/assets/Datasheets/ds11005.pdf#page=2))
and 33.33 Ω, H starts at or above 4.55 − 0.40 − 0.0117 = 4.138 V in the study.
Even at 5 µF it takes 19.8 ms to reach 2.75 V. Verify NO release within 10 ms
including supervisor, diode and bounce. At power-on an empty H can draw up to
5.5 / 32.67 = 169 mA initially. With 22.33 µF including bypass and +10% tolerance,
R218 must absorb up to 0.338 mJ per step. Verify pulse and restart limits and USB inrush before ordering.

### Voltage drop across F2

The selected F2 allows **7.5 Ω** one hour after reflow at 25 °C (Littelfuse GD 2026-06-18 p2). The earlier
MF-NSMF010/30X allows 15 Ω at 23 °C (Bourns MF-NSMF AF p1), or 90 mV at just 6 mA. Budget 6 mA
through F2 plus 2 mA per analog output where enabled. Through 1.82 V the firmware keeps analog off
([rule 8](schematics.md#rules-for-the-controllers-firmware)), so the sweep uses a 45 mV drop there and 75 mV above it.

U3's initial accuracy is ±1% at 4.3 V input, 100 mA and 25 °C, or 3.267–3.333 V. The sweep includes both limits and 3.3 V.
It also tests 3.225 and 3.375 V. Those are estimates at 25 °C, rounding outwards from 1% initial accuracy,
1% load regulation from 1 mA to 1 A and 0.1%/V line regulation over 4.3–5.5 V input
([Diodes DS37274 Rev. 5-2 p5](https://www.diodes.com/datasheet/download/AP7361C.pdf#page=5)).
Temperature, dropout, reference tracking error and supply transients need separate checks.

**Clock limits.** At `T_VT` = 5.42 V the high threshold remains 3.794 V with the loaded pull-up rail
as low as 5.330 V. The 111.18 ns send rise exceeds the divide-by-10 budget of 107.67 ns. At the
low end the 53.81 ns reply rise needs the larger divide-by-10 budget. Keep the voltage-dependent
limits in [Speed](#speed). The Icepi result assumes an independent 3.3 V driver. Measure both
supplies under load and rerun the sweep at the actual FPGA voltage using `ICEPI_V` before enabling SWD.

The original 6 mA is a load estimate for SWD, with the trigger off. At 5.42 V allow 1.6 mA for U32 (two amplifiers,
SBOS839N p14), 0.8 mA for the bleed and dividers, 0.5 mA for the two selected 22 kΩ enables and 0.2 mA
for buffer and switch supply current (SCLS749C p6, SCDS390B p6). The remaining 2.9 mA covers the two pull-ups
and clock switching. A separate ngspice check used 7.5 Ω feeding 1.6 µF on `VT`, both analog channels sourcing
2 mA each and [SWCLK low for two of nine cycles](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/267ac84e199e9c166766bb65046255d6f75231f1/firmware/asm/swd_probe.asm#L79-L90).
It used 2 mA through the clock pull-up when low and 55 µA when high, plus 0.71 mA to charge 61 pF and
16 pF internal (SCLS749C p8) at the previous 1.67 MHz request rate. After 200 µs the simulated
fuse current peaked at 9.27 mA with data alternating every 600 ns and 9.95 mA after holding data low.

These estimates leave little room for variation. The comparator and controller measure `VT` downstream of F2.
They cannot enforce the simulated 5.42 V ceiling at J3. Check the target voltage, loaded drop and both edges
on the first build, including temperature, recovery after a trip and any extra trigger load. For operation
outside these assumptions, recheck timing and use the [firmware clock cap](../firmware/README.md#choosing-a-clock-cap) as needed.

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
| Blue, green, red and amber lights | Kingbright APT1608LVBC/D, LZGCK, LSECK/J3-PRV and SYCK | 20 mA or more each. Red drops 1.5 to 2.1 V at 2 mA; blue and green 2.2 to 3.0 V (p2) |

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
   (5.25 V) is inside the board's voltage window. The upper trip is 5.30–5.42 V at `VT`, after F2. The timing
   simulation covers targets up to 5.42 V at J3. It does not cover a 5.5 V target.
4. Measuring the PCA9306 path on the first board. The tracking reference is our own arrangement, not a circuit from its
   datasheet.
5. Finish [routing and fabrication checks](layout.md#i2c-placement) for the I2C branch of
   [#71](https://github.com/2AMLogic/workbench-io/issues/71). Before enabling I2C on hardware,
   write a calibration record for each board, measure relay
   release with the flyback diodes; check the TMUX1511 logic high level against H at the lowest host 5 V; and run the probe
   sequence on a bench with 2.2 kΩ, 10 kΩ and 22 kΩ pulls at 1.8 V, 3.3 V and 5 V.

## Ordering parts

The [main board BOM](../hardware/main-board/bom.csv) covers 424 parts and the
[adapter BOM](../hardware/icepi-adapter/bom.csv) covers 13. Both omit `J2`. The main board's lands and the adapter's edge
contacts are made with the boards. The BOM includes test headers and jumper headers. Jumper caps, optional sockets, cables
and housing hardware are separate. Robb approves any order.

### Checks before ordering

- **Stock on 2027-01-01.** The tables give the LCSC code and reported pieces from the JLCPCB catalogue via
  `kct parts search` (kicad-tools 0.39.0, live inventory). Counts are for one matching manufacturer and MPN.
  They can change and do not guarantee assembly availability. Only U1 showed zero stock in that snapshot. The lowest positive
  counts were 19 for adapter J1, 20 for U31 and 50 for U43.
- **2027-01-02 update.** New rows for #71 and the three changed SWD values use the exact MPN
  matches from `kct parts search` 0.41.1 on this date. Confirm the manufacturer before ordering.
  **R123/R124 had zero stock**, R220/R228 had 12 and D33–D36 had 13. Recheck before release.
- **Controller.** The BOM specifies Raspberry Pi `SC1510-A4` for the RP2350B A4. The [ordering listing](https://jlcpcb.com/partdetail/C50090805)
  and [RP2350B A4 pack](https://shop.pimoroni.com/products/rp2350) distinguish it from the A2.
  C42415655 had 323 RP2350B parts without a specified stepping. Those are excluded from the A4 count.
- **U3.** DS37274 r5-2 p2 gives pin 1 IN (+5V), pin 2 GND (also the tab) and pin 3 OUT (+3V3) for SOT223.
  The E code on p13 selects that pinout. ER selects SOT223R with 1 GND, 2 OUT, 3 IN and would put OUT on ground.
  Check the [SWD clock limits](#voltage-drop-across-f2) against both supplies before ordering. Plan for the
  stand-in's independent clock and qualify its I/O voltage separately.
- **C54.** TI SBAS793A p21 calls for at least 150 nF on the DAC's 2.5 V reference for noise filtering. The drawing
  specifies 150 nF nominal. At −10% that is 135 nF before DC bias. The selected part matches the drawing.
  Qualify the effective capacitance at 2.5 V or review a larger value before relying on that filtering.
- **F1.** Bourns marks MF-NSMF075 as not recommended for new designs (MF-NSMF AF p1). Review continued supply
  or qualify an alternative before ordering. Check hold-current derating on both fuses (each datasheet, p3).
- **F2.** The [catalogue code](https://jlcpcb.com/partdetail/C7245747) maps to Littelfuse
  [RF5029-000](https://www.digikey.com/en/products/detail/littelfuse-inc/RF5029-000/18716784).
  Keep the [voltage drop](#voltage-drop-across-f2) within the timing budget. Review fault protection for the
  0.30 A trip rating and 5 s maximum at 0.50 A (p2). Check assembly on the existing 1.25 × 1.75 mm pads with
  a 1.55 mm gap against the suggested 1.00 × 2.00 mm pads with a 1.60 mm gap (p9).
- **TSW headers on both boards.** Samtec F-226 p1 specifies leaded wave soldering only for TSW-102, TSW-103
  and TSW-104. Confirm the assembly process or qualify a lead-free alternative before ordering.

### Resistor power and tolerance

Calculations use the voltage across one resistor, including the short to the opposite rail. Take the low end
of resistance for power, `P = V² / (0.99 × R)` for 1% parts. At 5 V the 220 Ω and 221 Ω paths dissipate up to
115 mW each. At 5.42 V each can reach 135 mW. Both 0402 line parts are rated 200 mW at 70 °C ambient.
Derate above that. Check the terminal and case limits for the Panasonic PA2 (pp2–3) and keep the Vishay
CRCW-HP film at or below 155 °C (20043 p1). Board cooling still needs checking under load.
R132 and R133 use the 250 mW 270 Ω 1206 part for up to 110 mW at 5.42 V. This covers the resistors only. The [pin current limits](#safety-rules)
still apply. The seven window resistors and the SWD pulls, I2C dividers, bleeds, probes and operating pulls have separate 0.1% rows in the BOM.

For the other resistors the table uses a conservative 5.5 V across each part of 330 Ω or more, including
the window resistors and target pull-ups at 99.9% of nominal. For R210 and R213 see [I2C faults](#safety-rules). For the other 100–150 Ω parts it uses 3.63 V on the local logic side, including the
150 Ω in series with the red light’s 120 Ω. R6 has at most 0.495 V across it with both rails in regulation
(RP2350 r9 pp1341–1342). R11, R12 and R15 are series terminations. The RP guide uses 33 Ω in the filter and
27 Ω at USB (r3 pp8,16). For a switching load, assume 100 pF and assign the entire charging loss to the resistor.
At 3.63 V and 50 MHz that gives 66 mW for R15 (`C × V² × f`). At 12 MHz it gives 16 mW per USB line. These estimates exclude faults on internal rails.

### Capacitance on +3V3

`check_safety.py` uses half the marked capacitance for the practice-switch reset calculation. The following
estimates subtract the full 10 percentage points of initial tolerance **and** the loss on Samsung's 25 °C
DC bias graph (Component Library v5.0, p1, 1 kHz, 1 V AC). Use the first plotted voltage at or above
3.3 V and round the loss up. The links in the parts table omit the last packing letter
([Samsung MLCC catalogue, November 2015, p4](https://datasheet.lcsc.com/datasheet/pdf/02336ea48ea44ca18c72517dd3cb7b47.pdf?productCode=C15850)).

| Nominal | Bias point | Loss used | Estimated remaining | Required |
|---|---:|---:|---:|---:|
| 10 µF | 3.34 V | 31% | 5.90 µF | 5 µF |
| 4.7 µF | 3.30 V | 31% | 2.773 µF | 2.35 µF |
| 100 nF | 3.34 V | 5% | 85 nF | 50 nF |

All three estimates exceed 50%. The curves are typical. They give no production minimum under bias.
Check actual parts and the rail fall time on the first build. The calculation does not cover ageing or
temperature drift. A voltage rating alone cannot select a replacement. For example, the 10 V
[CL10A475KP8NNN](https://weblib.samsungsem.com/mlcc/mlcc-ec-data-sheet.do?partNumber=CL10A475KP8NNN)
loses 55% at 3.3 V before tolerance (v5.0 p1).

### Parts and availability

References are on the main board unless marked **adapter**. Quantities cover one of each board.
The stock column uses the catalogue snapshot above. Page numbers count from the first page of the PDF.
For the undated C&K drawing the date identifies the PDF edition. RP guide means
[Hardware design with RP2350](https://datasheets.raspberrypi.com/rp2350/hardware-design-with-rp2350.pdf), release 3.

#### Capacitors

| MPN | References | Required | Part rating | Datasheet | Qty | LCSC | Stock |
|---|---|---|---|---|---:|---|---:|
| `CL21A106KAYNNNE` | C1, C3, C4, C29, C77, C93 | 10 µF on +5V, +3V3 and H, use two on H for ≥5 µF effective | 0805 X5R 25 V ±10%, see bias estimates above | [Samsung v5.0 p1](https://weblib.samsungsem.com/mlcc/mlcc-ec-data-sheet.do?partNumber=CL21A106KAYNNN) | 6 | C15850 | 9,243,982 |
| `CL05B104KO5NNNC` | C2, C5, C7, C8, C12-C26, C30, C33-C47, C50, C51, C53, C55-C57, C59-C63, C70-C76, C78-C92 | 100 nF on logic, +5V, VT, VT_P and H | 0402 X7R 16 V ±10%, est. 85 nF | [Samsung v5.0 p1](https://weblib.samsungsem.com/mlcc/mlcc-ec-data-sheet.do?partNumber=CL05B104KO5NNN) | 68 | C1525 | 38,293,701 |
| `CL05A105KA5NQNC` | C6 | 1 µF nominal, VT to 5.42 V | 0402 X5R 25 V ±10% | [Samsung v5.0 p1](https://weblib.samsungsem.com/mlcc/mlcc-ec-data-sheet.do?partNumber=CL05A105KA5NQN) | 1 | C52923 | 12,947,193 |
| `CL10A475KO8NNNC` | C9-C11, C58 | 4.7 µF on DVDD, VREG_AVDD, +3V3, ≥2.35 µF at 3.3 V | 0603 X5R 16 V ±10%, est. 2.77 µF | [Samsung v5.0 p1](https://weblib.samsungsem.com/mlcc/mlcc-ec-data-sheet.do?partNumber=CL10A475KO8NNN) | 4 | C19666 | 3,744,324 |
| `CL05C150JB5NNNC` | C27, C28 | 15 pF crystal load, 3.3 V domain | 0402 C0G 50 V ±5% | [Samsung v5.0 p1](https://weblib.samsungsem.com/mlcc/mlcc-ec-data-sheet.do?partNumber=CL05C150JB5NNN) | 2 | C86285 | 73,333 |
| `CL05B102KB5NNNC` | C31, C32 | 1 nF comparator filters, below VT | 0402 X7R 50 V ±10% | [Samsung v5.0 p1](https://weblib.samsungsem.com/mlcc/mlcc-ec-data-sheet.do?partNumber=CL05B102KB5NNN) | 2 | C14442 | 691,649 |
| `CL05C101JB5NNNC` | C48, C49 | 100 pF on TW_EN and TW_REF, ≤5 V nominal | 0402 C0G 50 V ±5% | [Samsung v5.0 p1](https://weblib.samsungsem.com/mlcc/mlcc-ec-data-sheet.do?partNumber=CL05C101JB5NNN) | 2 | C26409 | 447,257 |
| `CL05C221JB5NNNC` | C52 | 220 pF across VT sense resistor, ≤5.42 V step | 0402 C0G 50 V ±5% | [Samsung v5.0 p1](https://weblib.samsungsem.com/mlcc/mlcc-ec-data-sheet.do?partNumber=CL05C221JB5NNN) | 1 | C307445 | 74,071 |
| `GRM155R71C154KA12D` | C54 | 150 nF minimum at DAC_REF, 2.5 V | 0402 X7R 16 V ±10%, nominal only, see C54 | [Murata C02E Nov 2017 pp9,104, SBAS793A p21](https://datasheet.lcsc.com/datasheet/pdf/a4d1e2744bd5d44ba57842651a3fd598.pdf?productCode=C162182) | 1 | C162182 | 8,346 |

#### Resistors

| MPN | References | Required | Part rating | Datasheet | Qty | LCSC | Stock |
|---|---|---|---|---|---:|---|---:|
| `ERJ2RKF5101X` | R1, R2 | 5.1 kΩ ±1%, 6 mW | 0402 ±1%, 100 mW | [Panasonic ERJ2RK May 2025 pp2–3](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf) | 2 | C278598 | 22,220 |
| `ERJ2RKF1002X` | R3, R7, R9, R50, R53, R54, R93, R96, R99, R102, R105, R117, R126, R128, R154-R156, R170-R172, R200, R201, R206 | 10 kΩ ±1%, 3.1 mW | 0402 ±1%, 100 mW | [Panasonic ERJ2RK May 2025 pp2–3](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf) | 23 | C191123 | 1,658,622 |
| `ERJ2RKF1003X` | R4, R5, R33-R37, R39-R41, R92, R95, R98, R101, R104, R107, R110, R113, R116, R119, R121, R125, R129, R130, R173, R184, R205 | 100 kΩ ±1%, 0.4 mW | 0402 ±1%, 100 mW | [Panasonic ERJ2RK May 2025 pp2–3](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf) | 27 | C192169 | 733,223 |
| `ERJ2RKF33R0X` | R6, R15, R218 | 33 Ω ±1%, R6 and clock filter, R218 H inrush (see above) | 0402 ±1%, 100 mW | [Panasonic ERJ2RK May 2025 pp2–3](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf) | 3 | C278594 | 8,714 |
| `ERJ2RKF1001X` | R8, R10, R17, R18, R20, R142-R146, R166, R168, R174-R177, R180-R183, R185-R190, adapter R1-R11 | 1 kΩ ±1%, 30.6 mW | 0402 ±1%, 100 mW | [Panasonic ERJ2RK May 2025 pp2–3](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf) | 37 | C242161 | 1,894,822 |
| `ERJ2RKF27R0X` | R11, R12 | 27 Ω ±1%, USB series, est. 16 mW | 0402 ±1%, 100 mW | [Panasonic ERJ2RK May 2025 pp2–3](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf) | 2 | C413051 | 7,186 |
| `ERJ2RKF1500X` | R13, R157-R164, R167, R169 | 150 Ω ±1%, 89 mW | 0402 ±1%, 100 mW | [Panasonic ERJ2RK May 2025 pp2–3](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf) | 11 | C413067 | 12,472 |
| `ERJ2RKF5600X` | R14 | 560 Ω ±1%, 54.6 mW | 0402 ±1%, 100 mW | [Panasonic ERJ2RK May 2025 pp2–3](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf) | 1 | C278600 | 8,194 |
| `ERJPA2F1000X` | R16, R19, R21-R23, R147, R148, R178, R179 | 100 Ω ±1%, 134 mW | 0402 ±1%, 200 mW | [Panasonic PA2 Sep 2023 pp1–3](https://datasheet.lcsc.com/datasheet/pdf/3694598bef8f46f8e50ce38954aee850.pdf?productCode=C427236) | 9 | C427235 | 66,462 |
| `ERJ2RKF4700X` | R24, R134-R141 | 470 Ω ±1%, 65.1 mW | 0402 ±1%, 100 mW | [Panasonic ERJ2RK May 2025 pp2–3](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf) | 9 | C413076 | 14,103 |
| `ERJ2RKF5601X` | R25 | 5.6 kΩ ±1%, 5.5 mW | 0402 ±1%, 100 mW | [Panasonic ERJ2RK May 2025 pp2–3](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf) | 1 | C409920 | 27,471 |
| `ERJ2RKF2201X` | R26, R27, R194, R195, R247, R248 | 2.2 kΩ ±1%, 13.9 mW | 0402 ±1%, 100 mW | [Panasonic ERJ2RK May 2025 pp2–3](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf) | 6 | C413087 | 168,289 |
| `ERJ2RKF8201X` | R28-R32, R47-R49, R56, R59, R62, R65, R68, R80, R83, R86, R131, R149, R202-R204, R237-R246 | 8.2 kΩ ±1%, 3.8 mW | 0402 ±1%, 100 mW | [Panasonic ERJ2RK May 2025 pp2–3](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf) | 31 | C413094 | 85,695 |
| `ERJ2RKF4701X` | R38, R46, R209, R223-R226, R231-R234, R236, R249, R250 | 4.7 kΩ ±1%, 6.6 mW | 0402 ±1%, 100 mW | [Panasonic ERJ2RK May 2025 pp2–3](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf) | 14 | C400631 | 916,203 |
| `RT0402BRD0731K6L` | R42 | 31.6 kΩ ±0.1%, 1 mW | 0402 ±0.1%, 62.5 mW | [Yageo RT v16 pp2,5–6](https://datasheet.lcsc.com/datasheet/pdf/46d7760c582640714d605308a25a220a.pdf?productCode=C852505) | 1 | C852720 | 159 |
| `RT0402BRD0710KL` | R43, R45, R193 | 10 kΩ ±0.1%, 3.1 mW | 0402 ±0.1%, 62.5 mW | [Yageo RT v16 pp2,5–6](https://datasheet.lcsc.com/datasheet/pdf/46d7760c582640714d605308a25a220a.pdf?productCode=C852505) | 3 | C190095 | 1,459,195 |
| `ARG02BTC1243` | R44 | 124 kΩ ±0.1%, 0.3 mW | 0402 ±0.1%, 62.5 mW | [Viking ARG A3 pp2–3](https://datasheet.lcsc.com/datasheet/pdf/ec3e308e963624b453a77b63220f4bbf.pdf?productCode=C1509601) | 1 | C1509601 | 9,424 |
| `ERJ2RKF4702X` | R51, R52 | 47 kΩ ±1%, 0.7 mW | 0402 ±1%, 100 mW | [Panasonic ERJ2RK May 2025 pp2–3](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf) | 2 | C413103 | 333,790 |
| `ERJ2RKF2202X` | R55, R58, R61, R64, R67, R70, R73, R76, R79, R82, R85, R88 | 22 kΩ ±1%, 1.4 mW | 0402 ±1%, 100 mW | [Panasonic ERJ2RK May 2025 pp2–3](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf) | 12 | C413100 | 18,930 |
| `ERJPA2F2200X` | R57, R60, R63, R66, R69, R72, R75, R78, R81, R84, R87, R91, R94, R97, R100, R103, R106, R109, R112, R115, R118, R120, R150-R153 | 220 Ω ±1%, 135 mW short | 0402 ±1%, 200 mW | [Panasonic PA2 Sep 2023 pp1–3](https://datasheet.lcsc.com/datasheet/pdf/3694598bef8f46f8e50ce38954aee850.pdf?productCode=C427236) | 26 | C427236 | 17,653 |
| `RT0402BRD072K49L` | R89, R90 | 2.49 kΩ ±0.1%, 12.2 mW | 0402 ±0.1%, 62.5 mW | [Yageo RT v16 pp2,5–6](https://datasheet.lcsc.com/datasheet/pdf/46d7760c582640714d605308a25a220a.pdf?productCode=C852505) | 2 | C852700 | 4,399 |
| `ERJ2RKF2003X` | R122 | 200 kΩ ±1%, 0.2 mW | 0402 ±1%, 100 mW | [Panasonic ERJ2RK May 2025 pp2–3](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf) | 1 | C413111 | 94,525 |
| `CRCW0402221RFKEDHP` | R123, R124 | 221 Ω ±1%, 135 mW short | 0402 ±1%, 200 mW | [Vishay 20043 Mar 2026 pp1–3](https://www.vishay.com/docs/20043/crcwhpe3.pdf) | 2 | C4266104 | 0 |
| `ERJPA2F3300X` | R127, R235 | 330 Ω ±1%, 92.6 mW | 0402 ±1%, 200 mW | [Panasonic PA2 Sep 2023 pp1–3](https://datasheet.lcsc.com/datasheet/pdf/3694598bef8f46f8e50ce38954aee850.pdf?productCode=C427236) | 2 | C427237 | 8,125 |
| `RC1206FR-07270RL` | R132, R133 | 270 Ω ±1%, 110 mW short | 1206 ±1%, 250 mW | [Yageo RC_L v12 pp2,6–7](https://datasheet.lcsc.com/datasheet/pdf/b426be3ce22c6de3e0c3a2248e49159e.pdf?productCode=C137341) | 2 | C137341 | 40,841 |
| `ERJ2RKF1200X` | R165, R210, R213 | 120 Ω ±1%, R165 at 23 mW, R210/R213 open-drain only | 0402 ±1%, 100 mW | [Panasonic ERJ2RK May 2025 pp2–3](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf) | 3 | C413065 | 135,455 |
| `RT0402BRD0782KL` | R207, R208 | 82 kΩ ±0.1%, 0.4 mW | 0402 ±0.1%, 62.5 mW | [Yageo RT v16 pp2,5–6](https://datasheet.lcsc.com/datasheet/pdf/46d7760c582640714d605308a25a220a.pdf?productCode=C852505) | 2 | C852929 | 3,978 |
| `RT0402BRD0749K9L` | R211, R214, R216, R217 | 49.9 kΩ ±0.1%, 0.7 mW | 0402 ±0.1%, 62.5 mW | [Yageo RT v16 pp2,5–6](https://datasheet.lcsc.com/datasheet/pdf/46d7760c582640714d605308a25a220a.pdf?productCode=C852505) | 4 | C852808 | 14,935 |
| `RT0402BRD0724K9L` | R212, R215 | 24.9 kΩ ±0.1%, 1.3 mW | 0402 ±0.1%, 62.5 mW | [Yageo RT v16 pp2,5–6](https://datasheet.lcsc.com/datasheet/pdf/46d7760c582640714d605308a25a220a.pdf?productCode=C852505) | 2 | C852664 | 5,100 |
| `RT0402BRD072K32L` | R219, R227 | 2.32 kΩ ±0.1%, 13.1 mW | 0402 ±0.1%, 62.5 mW | [Yageo RT v16 pp2,5–6](https://datasheet.lcsc.com/datasheet/pdf/46d7760c582640714d605308a25a220a.pdf?productCode=C852505) | 2 | C852698 | 6,309 |
| `RT0402BRD071K82L` | R220, R228 | 1.82 kΩ ±0.1%, 16.7 mW | 0402 ±0.1%, 62.5 mW | [Yageo RT v16 pp2,5–6](https://datasheet.lcsc.com/datasheet/pdf/46d7760c582640714d605308a25a220a.pdf?productCode=C852505) | 2 | C852619 | 12 |
| `RT0402BRD072K21L` | R221, R229 | 2.21 kΩ ±0.1%, 13.8 mW | 0402 ±0.1%, 62.5 mW | [Yageo RT v16 pp2,5–6](https://datasheet.lcsc.com/datasheet/pdf/46d7760c582640714d605308a25a220a.pdf?productCode=C852505) | 2 | C852696 | 28,605 |
| `RT0402BRD078K2L` | R222, R230 | 8.2 kΩ ±0.1%, 3.7 mW | 0402 ±0.1%, 62.5 mW | [Yageo RT v16 pp2,5–6](https://datasheet.lcsc.com/datasheet/pdf/46d7760c582640714d605308a25a220a.pdf?productCode=C852505) | 2 | C852943 | 1,224 |
| `RT0402BRD07102KL` | R191 | 102 kΩ ±0.1%, 0.3 mW | 0402 ±0.1%, 62.5 mW | [Yageo RT v16 pp2,5–6](https://datasheet.lcsc.com/datasheet/pdf/46d7760c582640714d605308a25a220a.pdf?productCode=C852505) | 1 | C852473 | 54,639 |
| `RT0402BRD0722K1L` | R192 | 22.1 kΩ ±0.1%, 1.4 mW | 0402 ±0.1%, 62.5 mW | [Yageo RT v16 pp2,5–6](https://datasheet.lcsc.com/datasheet/pdf/46d7760c582640714d605308a25a220a.pdf?productCode=C852505) | 1 | C852648 | 17,762 |

#### Controllers, logic and analog parts

| MPN | References | Required | Part rating | Datasheet | Qty | LCSC | Stock |
|---|---|---|---|---|---:|---|---:|
| `SC1510-A4` | U1 | RP2350B, 48 GPIO, 3.3 V I/O | A4, QFN-80, 48 GPIO, IOVDD up to 3.63 V | [Raspberry Pi RP2350 r9 pp14,1329,1341](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf) | 1 | C50090805 | 0 |
| `USBLC6-2SC6` | U2 | USB pair and 5 V VBUS | SOT23-6L, leakage specified at 5.25 V | [ST DS4260 r7 pp1–2,18](https://www.st.com/resource/en/datasheet/usblc6-2.pdf) | 1 | C7519 | 36,445 |
| `AP7361C-33E-13` | U3 | 5 V to 3.3 V, 1 A, pin 2/tab ground | 2.2–6 V input, 3.3 V ±1% at 100 mA and 25 °C, 1 A, SOT223 E | [Diodes DS37274 r5-2 pp1–2,4–5,13](https://www.diodes.com/datasheet/download/AP7361C.pdf) | 1 | C500795 | 1,614 |
| `W25Q32JVSSIQ` | U4 | 32 Mbit quad SPI, 3.3 V | 2.7–3.6 V, SOIC-8 208 mil, industrial | [Winbond W25Q32JV G pp60,77–78](https://datasheet.lcsc.com/datasheet/pdf/5e9d1528bd9ff612cdac1a3e34dc8d43.pdf?productCode=C179173) | 1 | C179173 | 15,080 |
| `TLV6700DDCR` | U5, U45 | 3.3 V, 400 mV window, open drain | 1.8–18 V, rising 396–404 mV | [TI SNVSAV2B pp3–5](https://www.ti.com/lit/ds/symlink/tlv6700.pdf) | 2 | C2868382 | 401 |
| `SN74LVC07APWR` | U6, U48 | 3.3 V open drain, TW_EN pulled to 5 V | 1.65–5.5 V, output to 5.5 V | [TI SCAS595W p5](https://www.ti.com/lit/ds/symlink/sn74lvc07a.pdf) | 2 | C7809 | 13,224 |
| `SN74LVC1G38DBVR` | U7, U11-U14, U16-U19, U21-U24 | 3.3 V NAND, open drain to VT | 1.65–5.5 V, output to 5.5 V | [TI SCES538H p5](https://www.ti.com/lit/ds/symlink/sn74lvc1g38.pdf) | 13 | C2867613 | 13,586 |
| `SN74LVC1G17DBVT` | U8 | 3.3 V Schmitt buffer | 1.65–5.5 V | [TI SCES351Y pp5,15](https://www.ti.com/lit/ds/symlink/sn74lvc1g17.pdf) | 1 | C2862344 | 62 |
| `SN74LVC1G74DCUR` | U9, U47 | 3.3 V latch, override controller through 2.2 kΩ | 1.65–5.5 V, low ≤0.55 V at 24 mA | [TI SCES794G pp6–7](https://www.ti.com/lit/ds/symlink/sn74lvc1g74.pdf) | 2 | C70285 | 16,003 |
| `SN74LV4T125PWR` | U10, U15, U20, U25-U28 | Send on VT and receive on 3.3 V, short <25 mA | 1.6–5.5 V, 5.5 V inputs, 35 mA absolute per output | [TI SCLS749C pp4–6](https://www.ti.com/lit/ds/symlink/sn74lv4t125.pdf) | 7 | C90755 | 6,229 |
| `PCA9306DCUR` | U29 | Two-way bus to 5.42 V, 5 V bias via 200 kΩ | Bus to 5.5 V, VREF2 ≥ VREF1 + 0.6 V | [TI SCPS113O p5](https://www.ti.com/lit/ds/symlink/pca9306.pdf) | 1 | C33196 | 24,507 |
| `TLV9062IDR` | U30, U32 | Dual buffer on 5 V or VT from 1.8 V | 1.8–5.5 V | [TI SBOS839N p10](https://www.ti.com/lit/ds/symlink/tlv9062.pdf) | 2 | C398355 | 116,437 |
| `DAC80502DRXR` | U31 | Dual 16-bit on 5 V, 3.3 V logic | 2.7–5.5 V, high from 1.62 V | [TI SBAS793A pp1,4](https://www.ti.com/lit/ds/symlink/dac80502.pdf) | 1 | C1880990 | 20 |
| `TMUX1511PWR` | U33, U39, U63-U65 | Analog, sense and I2C switches, ≤20.4 mA | 1.5–5.5 V, 25 mA continuous absolute | [TI SCDS390B p4](https://www.ti.com/lit/ds/symlink/tmux1511.pdf) | 5 | C2866750 | 26,065 |
| `TPD4E05U06DQAR` | U34-U38 | Four lines per array, 5.42 V working | 5.5 V stand-off | [TI SLVSBO7O p7](https://www.ti.com/lit/ds/symlink/tpd4e05u06.pdf) | 5 | C138714 | 165,315 |
| `TPS3808G33DBVR` | U40, U59 | 5 V or 3.3 V supply, supervise 3.3 V | 1.7–6.5 V, 3.07 V threshold | [TI SBVS050N pp3,6](https://www.ti.com/lit/ds/symlink/tps3808.pdf) | 2 | C43698 | 26,668 |
| `STM32C031C6T6` | U41 | 3.3 V, 48 leads, 7.3 mA per column, 58 mA row | LQFP48, 2–3.6 V, 20 mA per pin, 80 mA total | [ST DS13867 r4 pp9,41,100](https://www.st.com/resource/en/datasheet/stm32c031c6.pdf) | 1 | C5456218 | 432 |
| `SN74AUP2G17DCKR` | U42 | 3.3 V low-load sense pair | 0.8–3.6 V, 1.5 pF typical | [TI SCES750A pp4–5](https://www.ti.com/lit/ds/symlink/sn74aup2g17.pdf) | 1 | C507231 | 1,182 |
| `SN74CB3Q3125PWR` | U43 | Practice isolation at 3.3 V down to 2.3 V | 2.3–3.6 V, ≤5 pF off | [TI SCDS143E pp4–5](https://www.ti.com/lit/ds/symlink/sn74cb3q3125.pdf) | 1 | C2653302 | 50 |
| `SN74LVC3G17DCUR` | U44, U58 | 3.3 V safety taps, isolate headers | 1.65–5.5 V, ≤10 µA unpowered | [TI SCES470F pp4–5](https://www.ti.com/lit/ds/symlink/sn74lvc3g17.pdf) | 2 | C68245 | 10,638 |
| `TCA9517ADGKR` | U46 | VT_P to 3.3 V I2C | A 0.9–5.5 V, B 2.7–5.5 V, 6 mA low | [TI SCPS245E pp4–5,7](https://www.ti.com/lit/ds/symlink/tca9517a.pdf) | 1 | C201698 | 11,746 |
| `SN74LV21APWR` | U49-U51, U66 | 3.3 V four-input AND | 2–5.5 V | [TI SCES340F pp3–4](https://www.ti.com/lit/ds/symlink/sn74lv21a.pdf) | 4 | C201541 | 334 |
| `SN74LVC11APWR` | U52, U53 | 3.3 V three-input AND | 1.1–3.6 V | [TI SCLS993A pp3–4](https://www.ti.com/lit/ds/symlink/sn74lvc11a.pdf) | 2 | C22445293 | 109 |
| `SN74LVC08APWR` | U54 | 3.3 V AND | 1.65–3.6 V | [TI SCAS283W pp4,6](https://www.ti.com/lit/ds/symlink/sn74lvc08a.pdf) | 1 | C465737 | 12,804 |
| `SN74LVC00APWR` | U55 | 3.3 V NAND | 1.65–3.6 V | [TI SCAS279U pp3,5](https://www.ti.com/lit/ds/symlink/sn74lvc00a.pdf) | 1 | C7803 | 12,597 |
| `SN74LVC02APWR` | U56 | 3.3 V NOR | 1.65–3.6 V | [TI SCAS280T pp3–4](https://www.ti.com/lit/ds/symlink/sn74lvc02a.pdf) | 1 | C75069 | 266 |
| `SN74LVC04APWR` | U57 | 3.3 V inverter | 1.65–3.6 V | [TI SCAS281T pp4–5](https://www.ti.com/lit/ds/symlink/sn74lvc04a.pdf) | 1 | C352968 | 199 |
| `TPS3808G50DBVR` | U60 | Supervise post-F1 5 V | 1.7–6.5 V, 4.65 V ±2% falling | [TI SBVS050N pp3–7](https://www.ti.com/lit/ds/symlink/tps3808.pdf) | 1 | C134123 | 2,590 |
| `ADS1115IDGSR` | U61 | 3.3 V, three inputs ≤2.76 V | 2–5.5 V, 16-bit, 860 samples/s | [TI SBAS444E pp1,4–5,26](https://www.ti.com/lit/ds/symlink/ads1115.pdf) | 1 | C37593 | 25,014 |
| `TCA9539PWR` | U62 | 3.3 V, 14 outputs and two inputs | 1.65–5.5 V, 16 ports, 100 kHz I2C | [TI SCPS202C pp1,3–5,21](https://www.ti.com/lit/ds/symlink/tca9539.pdf) | 1 | C131972 | 12,743 |

#### Diodes, transistors, fuses, inductor and crystal

| MPN | References | Required | Part rating | Datasheet | Qty | LCSC | Stock |
|---|---|---|---|---|---:|---|---:|
| `APT1608LVBC/D` | D1, D5-D26 | Blue 0603, ≤7.3 mA | 30 mA DC | [Kingbright DSAN8390 v7B p2](https://datasheet.lcsc.com/datasheet/pdf/a138464ebba601daad237a56e67512be.pdf?productCode=C5200747) | 23 | C5200747 | 3,519 |
| `APT1608SYCK` | D2 | Amber 0603, ≤7.3 mA | 30 mA DC | [Kingbright DSAD0931 v18B p2](https://datasheet.lcsc.com/datasheet/pdf/677c3982ab074e5b563973b5a7774388.pdf?productCode=C5875726) | 1 | C5875726 | 3,687 |
| `BAT54A-7-F` | D3, D4 | Common anode, ≤5.42 V reverse, pull-ups below 2 mA | SOT-23, 30 V, 200 mA average | [Diodes DS11005 r35-2 pp1–2](https://www.diodes.com/assets/Datasheets/ds11005.pdf) | 2 | C134401 | 25,780 |
| `APT1608LZGCK` | D27, D29, D30, D31, D32 | Green 0603, ≤7.3 mA | 25 mA DC | [Kingbright DSAN8392 v7B p2](https://datasheet.lcsc.com/datasheet/pdf/57829fdfabda08d324c798b735ee57df.pdf?productCode=C5246833) | 5 | C5246833 | 3,312 |
| `APT1608LSECK/J3-PRV` | D28 | Red 0603, ≤7.3 mA | 30 mA DC | [Kingbright DSAN8387 v6A p2](https://datasheet.lcsc.com/datasheet/pdf/d0a916550651140325163c412c380446.pdf?productCode=C5357909) | 1 | C5357909 | 2,115 |
| `BAT54-7-F` | D33-D36 | Flyback ≤26 mA or H inrush ≤169 mA | 30 V reverse, 200 mA average | [Diodes DS11005 rev 35-2 pp1–2](https://www.diodes.com/assets/Datasheets/ds11005.pdf) | 4 | C106920 | 13 |
| `G6K-2F DC5` | K1-K3 | 5 V coil, two changeover contacts | 237 Ω ±10%, 80% operate max, 0.1 Ω initial | [Omron K106-E1-11 pp2–3,6](https://omronfs.omron.com/en_US/ecb/products/pdf/en-g6k.pdf) | 3 | C397196 | 3,422 |
| `MF-NSMF075-2` | F1 | VBUS, 1206, 0.75 A hold, ≥6 V | 0.75 A hold at 23 °C, 6 V | [Bourns MF-NSMF AF pp1,7](https://www.bourns.com/docs/product-datasheets/mfnsmf.pdf) | 1 | C89653 | 8,113 |
| `NANOASMDCH010F-2` | F2 | VT, 1206, 0.10 A hold, ≥6 V, ≤75 mV at 10 mA | 0.10 A hold at 25 °C, 30 V, 7.5 Ω max one hour after reflow | [Littelfuse RF5029-000 GD 2026-06-18 pp2–3,7,9](https://www.littelfuse.com/assetdocs/littelfuse-ptc-auto-hightemp-smd-datasheet?assetguid=eb355431-c672-4f9e-aeb0-4d3e11a483c0) | 1 | C7245747 | 2,655 |
| `AOTA-B201610S3R3-101-T` | L1 | VREG_LX to DVDD, 3.3 µH, RP2350 design | 3.3 µH, 20 V, approved for RP235x | [Abracon A Sep 2024 p1, RP guide r3 p8](https://datasheet.lcsc.com/datasheet/pdf/0ca6a1bbc70fd13a89f7695ff7dd8558.pdf?productCode=C42411119) | 1 | C42411119 | 3,854 |
| `DMG2302UK-7` | Q1-Q6 | 3.3 V gate, sink 58 mA per row or 26 mA per coil | 20 V, 0.12 Ω max at 2.5 V gate | [Diodes DS38439 r2-2 pp1–2](https://www.diodes.com/assets/Datasheets/DMG2302UK.pdf) | 6 | C460977 | 10,116 |
| `ABM8-272-T3` | Y1 | 12 MHz, 3225, 15 pF pair plus stray | 12 MHz, 10 pF load | [Abracon 456603 B p1, RP guide r3 p14](https://abracon.com/datasheets/ABM8-272-T3.pdf) | 1 | C20625731 | 9,592 |

#### Connectors and switches

| MPN | References | Required | Part rating | Datasheet | Qty | LCSC | Stock |
|---|---|---|---|---|---:|---|---:|
| `USB4105-GF-A` | J1 | USB-C 16 contacts, 5 V, 0.75 A fuse | 20 V, 5 A aggregate VBUS | [GCT USB4105 B p1](https://datasheet.lcsc.com/datasheet/pdf/76718c6dacc0a6125953c12b5ebc82df.pdf?productCode=C3020560) | 1 | C3020560 | 1,097 |
| `DC3-2.54-26PAS` | J3 | Keyed 2×13 vertical, 2.54 mm, 0.1 A VT feed | 26 pins, 1.5 A | [Zhouri ZR20171018-178 A/0 p1](https://datasheet.lcsc.com/datasheet/pdf/7a6594c11169121e47d87da6597be7b2.pdf?productCode=C5156668) | 1 | C5156668 | 448 |
| `DC3-2.54-10PAS` | J4 | Keyed 2×5 vertical, 2.54 mm, ≤25 mA per signal | 10 pins, 1.5 A | [Zhouri ZR20171018-178 A/0 p1](https://datasheet.lcsc.com/datasheet/pdf/feaebf5c7611567c9fd2a83b6c1a941c.pdf?productCode=C2977596) | 1 | C2977596 | 11,908 |
| `TSW-103-07-G-S` | J5, J6, adapter J3 | 1×3 vertical, 2.54 mm, 3.3 V debug and run | 3 pins, 658 V DC with SSW | [Samtec TSW F-226 p1](https://suddendocs.samtec.com/catalog_english/tsw_th.pdf) | 3 | C3335811 | 2,105 |
| `TSW-102-07-G-S` | J7-J21, JP1, JP2 | 1×2 vertical, 2.54 mm, up to 5.5 V | 2 pins, 658 V DC with SSW | [Samtec TSW F-226 p1](https://suddendocs.samtec.com/catalog_english/tsw_th.pdf) | 17 | C7402729 | 7,201 |
| `TSW-104-07-G-S` | J22 | 1×4 vertical, 2.54 mm, 3.3 V debug | 4 pins, 658 V DC with SSW | [Samtec TSW F-226 p1](https://suddendocs.samtec.com/catalog_english/tsw_th.pdf) | 1 | C3335156 | 694 |
| `PTS810SJG250SMTRLFS` | SW1, SW2 | BOOT and RESET, normally open, 3.3 V, <4 mA | SPST, 16 V DC, 50 mA | [C&K PTS810 Dec 2017 B–31/32](https://datasheet.lcsc.com/datasheet/pdf/9ac992ed606e32e1a05ee92be38006dd.pdf?productCode=C221895) | 2 | C221895 | 30,009 |
| `SSW-120-01-G-D` | adapter J1 | 2×20 vertical socket, 2.54 mm, 3.3 V logic | 40 contacts, 655 V DC | [Samtec SSW F-226 p1](https://suddendocs.samtec.com/catalog_english/ssw_th.pdf) | 1 | C6302732 | 19 |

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
| Kingbright APT1608LVBC/D, APT1608LZGCK, APT1608LSECK/J3-PRV, APT1608SYCK | DSAN8390 V.7B, DSAN8392 V.8B, DSAN8387 V.6A, DSAD0931 V.19B |
| [TPS3808](https://www.ti.com/lit/ds/symlink/tps3808.pdf) | SBVS050N, August 2026 |
| [USBLC6-2](https://www.st.com/resource/en/datasheet/usblc6-2.pdf) | DS4260 Rev. 7, December 2021 |
| [USB4105](https://gct.co/files/drawings/usb4105.pdf) | GCT drawing USB4105 Rev. B, 18 December 2023 |
| [BAT54A](https://www.diodes.com/assets/Datasheets/ds11005.pdf) | DS11005 Rev. 35-2 |
| [ECP5](https://www.latticesemi.com/view_document?document_id=50461) | FPGA-DS-02012-3.4, September 2025 |
| [RP2350](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf) | as downloaded 2026-12-27 |
| [MSPM0H3216](https://www.ti.com/lit/ds/slasfb9b/slasfb9b.pdf#page=33) | SLASFB9B, March 2026. Recommended supply range, §7.3 (p33) |
| [PSoC 4200](https://www.infineon.com/assets/row/public/documents/30/49/infineon-psoc-4-psoc-4200-family-datasheet-programmable-system-on-chip-psoc-datasheet-datasheet-en.pdf?fileId=0a7fd5f7-20ab-4e92-aa59-dd986fb97a11#page=33) | 001-87197 Rev. \*L, March 2024. SWD input setup, Table 32, SID215 (printed p32, PDF p33) |
