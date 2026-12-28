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
| Target voltage check | TLV6700 window comparator | Two comparators and a reference |
| Protection | Series resistors, and TPD4E05U06 arrays at the connector | Another array rated for 5.5 V working voltage |
| DAC and buffer | DAC80502, TLV9062 buffer, TMUX1511 switch | MCP4822 (12 bits). On 5 V it needs 3.5 V to read a high (p6), so its control lines would need shifting up from 3.3 V |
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
  is biased from 5 V through 200 kΩ, which keeps the 0.6 V margin the part needs (p5). Pull-ups are 3.3 kΩ on the
  emulator side, through a diode, and 2.7 kΩ on the target side. On the target side they are fed by two spare sending buffers, so they are locked out with everything else. For
  SWD the controller switches in another 2.7 kΩ on the emulator side of `UIO3`.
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

No emulator program has to change. `UO1` and `UI2` are a spare output and input, `UO2` is trigger out and `UI4` is trigger
in. While `UI1`, `UI2` or `UI4` is used from the target, the controller leaves its own pin on that line undriven.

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

`OUT_OK` does not enable anything by itself. It clears a latch, SN74LVC1G74, whose output is `OUT_EN`. The latch is set
only by a new arming pulse from the controller while `OUT_OK` is high.

Each sending buffer then needs `OUT_EN` **and** its own select. Its enable pin is pulled up to `VT`, which means off, and
an SN74LVC1G38 pulls it down only when both are high. Its output may sit at 5.5 V whatever its own supply (p5). The
PCA9306 and the analog outputs are locked out by the same signal.

**If `VT` leaves the range while running,** the comparator reacts in about 18 to 29 µs (p6) and every output turns off.
The latch stays cleared until the controller arms again, so outputs do not come back by themselves.

With 0.1% resistors, outputs are allowed once `VT` passes 1.64 to 1.68 V and stop before it falls below 1.60 V. The upper
limit is between 5.30 and 5.42 V, so a 5 V supply that is 5% high still works. These are calculated from the comparator's threshold range (p5). With 1% resistors the
upper limit could pass the buffers' 5.5 V rating, so do not substitute them.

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

Calculated with worst-case buffer delays (p7), a 30 pF target load, 20 ns for the target to answer and 10 ns for the
emulator to capture. The last two are assumptions. The SWD and I2C rows use the simulation below.

| Bus | 1.8 V | 3.3 V | 5 V | Limited by |
|---|---|---|---|---|
| SPI, send only | 12.5 MHz | 12.5 MHz | 12.5 MHz | the emulator |
| SPI, with replies | 9 MHz | 10 MHz | 10 MHz | round trip of 55, 49 and 47 ns in half a clock |
| JTAG, shipped program | yes | yes | yes | needs its reply within 80 ns |
| SWD, shipped program | 5.6 MHz, 7 ns spare | 5.6 MHz | 1.9 MHz, slower clock | above 4 V, sending SWDIO takes up to 96 ns. 40 are allowed at 50 MHz, 120 at a third of that |
| I2C, 400 kHz | yes | yes | yes | rise time up to 290 ns with 100 pF on the target, against a 300 ns limit |
| UART, 1 Mbaud | yes | yes | yes | |

- **The fastest shipped SPI program (12.5 MHz) is too fast for replies.** The controller supplies the emulator's clock,
  so a slower clock fixes it without changing a program: 25 MHz gives 6.25 MHz SPI.
- **SWD on targets above 4 V needs the emulator's clock at 16.7 MHz.** The controller makes it by dividing 150 MHz by
  nine instead of three, so the circuit and the program stay the same. The controller's firmware must choose the clock
  from the measured `VT` before it starts the program. Half speed is not enough: it allows 80 ns.
  Up to 4 V the full clock is fine, so a 3.3 V supply that is 10% high needs no change.
- **Some targets need more than a slower clock.** The PSoC 4200 datasheet asks for SWDIO a quarter of a clock before the
  edge (SID215). The shipped program gives two ninths at most, at any speed, so that part needs a changed program.
- The Icepi Zero stand-in uses its own 50 MHz clock, so it needs a slower SPI program for replies, and a slower clock in
  its FPGA design for SWD above 4 V.
- The FPGA reads 2.0 V as high (ECP5 p57). The chip's level is unverified. If it needs 70% of 3.3 V, SWD at 1.8 V would
  miss by about 3 ns and need a slightly slower clock.

### Two-way path simulation

[`hardware/sim/two_way_path.py`](../hardware/sim/two_way_path.py) runs 252 cases in ngspice: seven target voltages, sending
and replying, push-pull and pull-down only, with the switch's threshold and gain varied. The model includes the pull-up diode, the target pull-up buffer's
output resistance and the 100 kΩ pull-down on the receiving line. Worst results with 270 Ω, over all target voltages
unless stated:

| | Result | Limit |
|---|---|---|
| Highest voltage on the emulator side | 3.32 V | 3.465 V (ECP5 p57) |
| Highest voltage on the target side | `VT` | `VT` + 0.3 V |
| Low level reaching the emulator, SWD | 0.65 V | 0.8 V (ECP5 p57) |
| Sending SWDIO, up to 3.3 V targets | 21 ns | 40 ns |
| Sending SWDIO, 4 V target | 32 ns | 40 ns |
| Sending SWDIO, 5 V and 5.42 V targets | 77 and 96 ns | 120 ns, with the slower clock |
| Reply on SWDIO | 27 ns | 32 ns |
| I2C rise time | 290 ns | 300 ns |

TI publishes no model we could use, so the switch is a simple transistor fitted to the datasheet's on-resistance table
(p6). This supports the design. It does not replace measuring the first board.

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
| Select lines for 11 sending buffers: `UIO0`-`UIO7`, `UO0`-`UO2` | 11 |
| Extra SWD pull-up | 1 |
| Receiving buffer enables: `UIO0`-`UIO7`, and one for the rest | 9 |
| Arm, arming pulse, two-way path, analog on | 4 |
| Status light | 1 |
| DAC | 3 |
| Read back `OUT_OK` and `OUT_EN`, measure `VT`, listen to `UO0` | 4 |
| **Total** | **46** |

- 50 MHz comes from its clock output: the 150 MHz system clock divided by three.
- Its internal pull-downs have a known fault (RP2350-E9). Every line that must default low needs an external pull-down
  of 8.2 kΩ or less (p1358 onward).
- Its USB port runs at 12 Mbps, which is enough to load programs but not to stream captures.

## Still open

The circuits are in [schematics.md](schematics.md).

1. Whether the 1 A regulator is enough, once the daughterboard's current is known.
2. The chip's damage limit for current into `UIO2` and `UIO3`, and the voltage it reads as high.
3. SWD at 5 V has only been simulated. It matters because some chips run at nothing lower, such as TI's
   [MSPM0H3216](https://www.ti.com/lit/ds/symlink/mspm0h3216.pdf) (4.5 to 5.5 V).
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
| [TPS3808](https://www.ti.com/lit/ds/symlink/tps3808.pdf) | SBVS050N, August 2026 |
| [BAT54A](https://www.diodes.com/assets/Datasheets/ds11005.pdf) | DS11005 Rev. 35-2 |
| [ECP5](https://www.latticesemi.com/view_document?document_id=50461) | FPGA-DS-02012-3.4, September 2025 |
| [RP2350](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf) | as downloaded 2026-12-27 |
