# Main board parts

**Design only, 2026-12-27: nothing has been built, simulated or tested.** Limits come from full datasheets, listed with
their revisions at the end; "p6" means page 6 of the PDF. Speeds are calculated. Emulator facts are from commit
[`267ac84`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/tree/267ac84e199e9c166766bb65046255d6f75231f1).
`VT` is the target board's own voltage, taken from the target connector.

## Choices

| Job | Part | Fallback |
|---|---|---|
| Level shifters, sending and receiving | 6 × SN74LV4T125, four buffers each with its own enable | SN74LXC1T45, one per line. It has no enable pin, so the lock-out would need redesigning |
| Lines that change direction mid-message (I2C, SWDIO) | PCA9306 | LSF0102 |
| Output enable | SN74LVC1G38 on each sending buffer, SN74LVC07A for the shared lock-out | SN74LVC2G38, if TI confirms its output may exceed its supply |
| Target voltage check | TLV6700 window comparator | Two comparators and a reference |
| Protection | Series resistors, and TPD4E05U06 arrays at the connector | Another array rated for 5.5 V working voltage |
| DAC and buffer | MCP4822, TLV9062 buffer, TMUX1511 switch | DAC80502 for 16 bits. Its outputs start at zero or mid-scale instead of disconnected |
| Controller | RP2350B (48 I/O pins) | RP2350A with a shift register for the enables |
| Target connector | 26-way keyed box header, 2 × 13 at 0.1 inch | Two smaller keyed headers |

The fallbacks have not been checked in the same depth. LSF0102, SN74LXC1T45 and DAC80502 datasheets were only skimmed.

## How a line works

```
emulator pin ─┬─► sending buffer (powered by VT) ── 220 Ω ─┬── ESD array ── target
              │                                            │
              ├─◄ receiving buffer (powered by 3.3 V) ◄────┤
              │                                            │
              └─◄► PCA9306 ── 150 Ω ───────────────────────┘   UIO2 and UIO3 only
```

- **Sending and receiving are separate buffers, both off by default.** The controller turns on one of them per line
  before a program runs, so the emulator does not have to give a direction signal.
- **One buffer type works both ways.** SN74LV4T125 runs from 1.6 to 5.5 V and accepts inputs up to 5.5 V at any supply
  (p5). Powered by 3.3 V it reads anything above 1.35 V as high (p6), so a 1.8 V target can drive it. Powered by `VT` it
  accepts the emulator's 3.3 V signals.
- **I2C and SWDIO go through the PCA9306,** a switch that passes both ways without a direction signal. An amplifier sets
  its reference to `VT` or 3.3 V, whichever is lower, so the higher side is never passed to the lower one. The enable pin
  is biased from 5 V through 200 kΩ, which keeps the 0.6 V margin the part needs (p5). Pull-ups are 4.7 kΩ on each side.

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
| `VT` below about 1.66 V or above 5.40 V | Target off, too low or too high |
| Controller not armed (default at power-up, by pull-down) | Nothing is sent until software asks |
| `RST_N` low | Emulator in reset |
| `UI7` (program mode) high | A program is loading, so `UI7` is kept for loading and never reaches the target |
| Run signal low | Icepi Zero stand-in only: its header pin 18 is low until a program runs |

Each sending buffer then needs `OUT_OK` **and** its own select. Its enable pin is pulled up to `VT`, which means off, and
an SN74LVC1G38 pulls it down only when both are high. Its output may sit at 5.5 V whatever its own supply (p5). The
PCA9306 and the analog outputs are locked out by the same signal.

**If `VT` leaves the range while running,** the comparator reacts in about 18 to 29 µs (p6) and every output turns off.
The controller must arm again, so outputs do not come back by themselves.

With 0.1% resistors, outputs are allowed once `VT` passes 1.64 to 1.68 V and stop before it falls below 1.60 V. The upper
limit is between 5.34 and 5.47 V. These are calculated from the comparator's threshold range (p5). With 1% resistors the
upper limit could pass the buffers' 5.5 V rating, so do not substitute them.

## Safety rules

| Rule in [concept.md](concept.md) | Met by |
|---|---|
| 1. Outputs off at power-up, in reset and while loading | `OUT_OK`, above. It also covers trigger out and the analog outputs |
| 2. Outputs wait for the target's voltage | TLV6700, above |
| 3. An unpowered target is not powered through its pins | The sending buffers and the analog buffer run from `VT`, so they have no supply. SN74LV4T125 leaks at most 5 µA per pin with no supply (p6). The PCA9306 is off because its reference follows `VT` to zero. The DAC reaches the analog buffer through 100 kΩ, which limits that path to about 40 µA per channel |
| 4. Current limit and ESD protection on every line | 220 Ω in each buffered line, 150 Ω in the two-way path, 100 Ω in each analog output, plus the ESD arrays |
| 5. The target supplies its own power | `VT` is an input only. The buffers take a few mA from it, through a resettable fuse |

| Which side has power | Result |
|---|---|
| This board only | `VT` is zero, so `OUT_OK` is low. Leakage as in rule 3 |
| Target only | Enables are pulled up to `VT`, so sending buffers are off. Receiving buffers accept 5.5 V with no supply (p6). The PCA9306 has no bias. The analog switch runs from `VT` with its select pins low, so it is off |

**Worst short circuit:** a 220 Ω line shorted to 5 V or ground carries at most 23 mA, inside the buffer's 35 mA absolute
limit (p4) but above its recommended 16 mA (p5). In the two-way path, up to 33 mA could reach the emulator pin. **That
has not been checked against an FPGA or chip limit,** so check it before the schematic is final.

## Speed

Calculated with worst-case buffer delays (p7), a 30 pF target load, 20 ns for the target to answer and 10 ns for the
emulator to capture. The last two are assumptions.

| Bus | 1.8 V | 3.3 V | 5 V | Limited by |
|---|---|---|---|---|
| SPI, send only | 12.5 MHz | 12.5 MHz | 12.5 MHz | the emulator |
| SPI, with replies | 9 MHz | 10 MHz | 10 MHz | round trip of 55, 49 and 47 ns in half a clock |
| JTAG, shipped program | yes | yes | yes | needs its reply within 80 ns |
| SWD, shipped program | yes, 9 ns spare | yes | **not confirmed** | at 5 V, SWDIO takes about 35 of the 40 ns allowed |
| I2C, 400 kHz | yes | yes | yes | rise time about 250 ns with 100 pF, against a 300 ns limit |
| UART, 1 Mbaud | yes | yes | yes | |

- **The fastest shipped SPI program (12.5 MHz) is too fast for replies.** The controller supplies the emulator's clock,
  so a slower clock fixes it without changing a program: 25 MHz gives 6.25 MHz SPI.
- The Icepi Zero stand-in uses its own 50 MHz clock, so it needs a slower SPI program for replies.
- Emulator inputs are assumed to read 2.0 V as high. That is unverified for both the FPGA and the chip.

## Analog outputs

| | Value |
|---|---|
| Channels | 2 |
| Range | 0 to 4.09 V, and never above `VT`, because the buffer runs from `VT` |
| Step | 1 mV (12 bits). The reference is only good to ±2% (p4), so calibrate each board |
| Current | up to 5 mA. The 100 Ω resistor drops 0.5 V at that current |
| Settling | about 4.5 µs for the DAC (p4) |
| At power-up | DAC disconnected, about 500 kΩ, until its first command (p19) |

The controller drives the DAC. This keeps the emulator's pins free, but analog steps are timed by the controller, not to
the emulator's exact clock. Two switches in series connect each output: one follows `OUT_OK`, the other is the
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
| Select lines for 12 sending buffers | 12 |
| Receiving buffer enables: `UIO0`-`UIO7`, and one for the rest | 9 |
| Arm, two-way path, analog on | 3 |
| DAC | 3 |
| Read back `OUT_OK`, measure `VT`, listen to `UO0` | 3 |
| **Total** | **43** |

- 50 MHz comes from its clock output: the 150 MHz system clock divided by three.
- Its internal pull-downs have a known fault (RP2350-E9). Every line that must default low needs an external pull-down
  of 8.2 kΩ or less (p1358 onward).
- Its USB port runs at 12 Mbps, which is enough to load programs but not to stream captures.

## Still open for the schematic (#4)

1. 3.3 V supply, sized once the daughterboard's current is known.
2. The current limit into the emulator's `UIO2` and `UIO3` pins, above.
3. Whether SWD at 5 V matters. If so, use stronger pull-ups or a slower program.
4. A simulation of the PCA9306 path at 1.8, 3.3 and 5 V. The tracking reference is our own arrangement, not a circuit
   from its datasheet.

## Datasheets

| Part | Revision |
|---|---|
| [SN74LV4T125](https://www.ti.com/lit/ds/symlink/sn74lv4t125.pdf) | SCLS749C, June 2022 |
| [PCA9306](https://www.ti.com/lit/ds/symlink/pca9306.pdf) | SCPS113O, September 2023 |
| [SN74LVC1G38](https://www.ti.com/lit/ds/symlink/sn74lvc1g38.pdf) | SCES538H, August 2026 |
| [SN74LVC07A](https://www.ti.com/lit/ds/symlink/sn74lvc07a.pdf) | SCAS595W, October 2016 |
| [TLV6700](https://www.ti.com/lit/ds/symlink/tlv6700.pdf) | SNVSAV2B, November 2019 |
| [TPD4E05U06](https://www.ti.com/lit/ds/symlink/tpd4e05u06.pdf) | SLVSBO7O, August 2024. Working voltage 5.5 V (p7) |
| [MCP4822](https://ww1.microchip.com/downloads/en/DeviceDoc/20002249B.pdf) | DS20002249B |
| [TLV9062](https://www.ti.com/lit/ds/symlink/tlv9062.pdf) | SBOS839N, July 2026. Runs from 1.8 to 5.5 V (p10) |
| [TMUX1511](https://www.ti.com/lit/ds/symlink/tmux1511.pdf) | SCDS390B, March 2025. Passes up to twice its supply, 5.5 V at most (p4) |
| [RP2350](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf) | as downloaded 2026-12-27 |
