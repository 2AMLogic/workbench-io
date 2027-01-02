# A programmable front end for the next board

**Future design proposal, 2027-01-01. No hardware has been built or tested.** The [first version](concept.md) shares USB
and target ground. Its [controller](../firmware/README.md#how-a-program-starts) selects I2C, SPI, SWD, JTAG or UART
before starting the emulator. The [present receivers](parts.md#how-a-line-works) use fixed-supply thresholds. This
proposal changes no first-board circuit, firmware or emulator. It is independent of [the first-board pull-up
work](https://github.com/2AMLogic/workbench-io/issues/62).

**[#75](https://github.com/2AMLogic/workbench-io/issues/75) changes the barrier position** (Robb, 2027-01-01). It moves
the isolation from USB to between the emulator and the pin cells. This version still isolates at USB, and its power and
speed figures are for that position.

**One pin circuit, repeated for all 24 emulator signals** (Robb, 2027-01-01). An I/O controller gives each pin a few
bits: direction, pull-up, supply up to 24 V, receiver and destination. Buses that need other circuits, such as CAN,
RS-485 or GPIB, go on modules. **CAN is the first module.** It exercises a differential pair, termination and
arbitration, and the emulator's shipped CAN program can use it unchanged.

Values called budgets, windows or targets are design requirements. Apart from cited part and bus limits, the numbers are
calculations or assumptions. The two-way pin circuit has a [simplified
simulation](#two-way-pins-without-a-direction-signal).

## What connects to what

```text
computer      USB isolation      instrument and target
D+ D−  ◄──── [ ISOUSB111  ] ───► main RP2350B ── load, clock, reset ──► emulator
VBUS   ───── [ THM 3-0510 ] ───► 3V3_I
GND_USB      [    gap     ]      GND_I
24 V DC input (optional) ─────► I/O supplies, 3V3_I and module power, all on GND_I

direct   emulator, 24 signals ◄─┬─► 24 pin cells ◄──► L1 logic contacts ◄──► target
                                └─► 24 switches  ◄──► M1 module connector ◄─► CAN module ◄──► CAN bus

setup    emulator (requesting runs only) ──► I/O controller ──► pin settings, module setup
policy   main controller ────► I/O controller (permissions)
status   main controller ◄──── I/O controller (settings read back, faults)
safety   voltage, reset, load, run, watchdogs ──► lock-out ──► every cell and module enable
```

The pin cells are **on the main board**, so logic buses avoid a second connector. Other circuits are **plug-in
modules**, because no single circuit covers their voltages. A second RP2350B is the I/O controller. Only it writes
settings. U41 keeps the lights. Omit the practice target, trigger and DAC from this prototype.

Pins are addressed by index: `UI0–7` are 0–7, `UO0–7` are 8–15 and `UIO0–7` are 16–23. L1 carries all 24 cells, two
target references `VTA` and `VTB`, the optional [target supply](#power-for-the-target), and `GND_I`. Two references let
one target have, for example, a 3.3 V and a 12 V supply. **All contacts share `GND_I`, even with outputs off. Only
connect targets with a common return.** There is no per-input isolation. Different grounds need a separate isolated
module for each domain.

## The pin cell

| Setting | Choices | Bits |
|---|---|---:|
| Mode | off, input, push-pull, open-drain | 2 |
| Pull-up | off, weak 47 kΩ, medium 4.7 kΩ, strong 2.2 kΩ. Only medium above 5 V | 2 |
| Supply | off, follow `VTA`, follow `VTB`, 1.2, 1.8, 2.5, 3.3, 5, 12 or 24 V. Other codes are invalid | 4 |
| Direction | fixed, automatic (open-drain), or follows direction signal A or B | 2 |
| Receiver | comparator, or fast Schmitt input (5 V and below). Both follow the pin's supply | 1 |
| Reference | `VTA` or `VTB`, the one that must be live for a board rail | 1 |
| Destination | logic contact, or module connector | 1 |
| Spare | must be zero | 3 |

That is 16 bits for each pin, 48 bytes for the board, sent as pin index then two bytes. All zeros means off. **Four more
bytes describe the run:** its type (00 fixed, 01 requesting), the emulator outputs used as direction signals A and B
(pin index 8–23, or FF for none), and the sources of the two high rails. The direction signals reach the cells through
gates, never through a controller. All 52 bytes are sent, held in the direct logic, read back from there and compared in
the same way.

```text
emulator pin ─┬─ direct logic ── SN74LXC1T45 ── 220 Ω ── series FET ──┬── contact
              │                  (supply VL)     └ clamp to 5.5 V     │
              ├─ low detector ── direct logic ── current-limited sink ┤
              ├─ 430 Ω weak low ◄─ direct logic ◄─ comparator ◄─ divider
              └─ 2.2 kΩ to 3V3_I                                      │
                 (two-way mode only)                                  │
  VL, up to 5.31 V ── N-channel pairs ── 47, 4.7 or 2.2 kΩ ───────────┤
  VH, 10.3–25.45 V ─┬─ P-channel drive ── 470 Ω ──┬── Schottky ───────┤
                    └─ P-channel ─────── 4.7 kΩ ──┘                   │
  HA, HB ── one P-channel FET and Schottky for each ──► VH            │
                                                                      └─ TVS to GND_I
```

- **Push-pull, 5 V and below.** One [SN74LXC1T45](https://www.ti.com/lit/ds/symlink/sn74lxc1t45.pdf) per pin runs from
  1.1 to 5.5 V on each side (TI SCES934A p5). Its direction input has a pull-down, and low makes the contact side an
  input (p1), so the unconfigured state does not drive. Worst short at 5.31 V through 220 Ω ±1% is 24.4 mA. TI allows 32
  mA at 4.5 V, 24 mA at 3 V, 12 mA at 2.3 V, 8 mA at 1.65 V and only 0.1 mA at 1.1 V (p5). A lower-voltage short is over
  the recommended current but below the 50 mA absolute limit (p4), so it must trip, not persist.
- **Open-drain, any supply.** The series FET stays off. A transistor sinks the contact, limited to 22–35 mA by a sense
  resistor and a second transistor. Budget 80 Ω total at low current, so 0.24 V at 3 mA. Add a controlled slew.
- **High above 5 V** comes from a P-channel drive through 470 Ω, or from the 4.7 kΩ pull-up alone in open-drain mode. In
  [Robb's simulation](https://github.com/2AMLogic/workbench-io/pull/64#issuecomment-8288882518) with simplified models, a
  contact took at most 0.2 µs to reach 70% with 200 pF, and 0.7 µs with 1 nF. It was not repeated here. Drive and sink
  must never be on together. That needs a break-before-make circuit, which is not designed. A short to ground takes up to
  54 mA and 1.4 W in the 470 Ω until the trip.
- **Receive.** A [TLV3202](https://www.ti.com/lit/ds/symlink/tlv3202.pdf) compares the contact with half the pin's
  supply, both divided by the same ratio. The fast path uses the SN74LXC1T45's Schmitt input for SPI and JTAG replies.
  At 1.65 V TI guarantees a low only below 0.35 V and a high above 1.13 V (p6). That misses the I2C low level, so I2C
  uses the comparator.
- **Direct logic.** Small programmable logic parts, one for eight cells, route each signal and hold its settings. Bus
  edges cross them without a clock. They must be non-volatile and keep outputs off until configured. Part not chosen.
  The lock-out also removes the gate supplies outside them, so a wrong logic state cannot drive a contact.

### Foreign voltage and shorts

A contact can meet 24 V by mistake while its cell is set for 5 V or less. Robb's [first
simulation](https://github.com/2AMLogic/workbench-io/pull/64#issuecomment-8288245603) of the push-pull path used a
simplified BSS138 model. Without a clamp the shifter pin reached about 10 V, over its 6.5 V absolute limit (SCES934A
p4). With a clamp to a 5.5 V rail it peaked at 5.9 V. With the shifter driving low, 25 mA and 0.45 W remained in the
FET, above the 300 mW rating (Diodes DS30144 Rev. 25-2 p2). So each cell needs the clamp **and** two fast trips:

1. **Wrong level.** The cell drives one level but its receiver reads the other for more than 10 µs. This also catches
   shorts on the sink and on push-pull outputs. It does not count a released open-drain line, which a target may hold
   low.
2. **Too high.** The contact stays more than 25% plus 0.3 V above the pin's supply for 2 µs. This catches 24 V arriving
   while the cell drives high, and a 5 V target on a 1.8 V pin. For supplies of 5 V and below, the limit is never above
   5.6 V ±1%, so a contact cannot slowly charge `VL` past the supply selector's rating.

Both trips act only while the contact is connected. Before that, every path that could conduct is open, and the too-high
comparator decides [whether the contact may connect](#connecting-a-contact).

Either trip turns off the whole front end within 20 µs, a target to measure. The worst sink case is 25.45 V at 35 mA, or
0.89 W and 18 µJ in that time. Choose a sink and series FET rated at least 50 V, with enough single-pulse capability and
a guaranteed on-resistance at the gate voltage used. BSS138 is a modelling choice only. Its on-resistance is guaranteed
at 10 V gate and its threshold can be 1.5 V (p2), so a 6.5–7 V gate does not guarantee a full 5 V level. The contact TVS
needs a stand-off above 25.5 V and a clamp voltage below the FET rating. Neither part is chosen.

## Supply for each pin

**Following the target is the default.** A reference contact is an input only, behind reverse blocking and a current
limit. Its feed switch stays open while the instrument is unpowered. Allow 1% drop under load. Hardware routes it to the
low selector from 1.14 to 5.26 V, and to the high selector from 10.9 to 25.2 V. Anything else is refused, including
5.3–10.8 V. With ±1% trip error the edges are 1.129–1.151, 5.207–5.313, 10.79–11.01 and 24.95–25.45 V. Admit 1.20–5.10 V
or 11.05–24.7 V at setup, after 50 ms stable, with the whole ADC uncertainty inside the band and the user's narrower
limits.

**A board rail is for signals below the target's supply, or to take pull-up current off it.** It can be at
most 0.2 V above a live target supply, and is refused without one:

| Code | Rail made, ±1% | Reference must exceed (nominal trip ±1%) |
|---|---:|---:|
| 1.2 V | 1.2 V | 1.14 V |
| 1.8 V | 1.8 V | 1.634 V |
| 2.5 V | 2.5 V | 2.348 V |
| 3.3 V | 3.3 V | 3.165 V |
| 5 V | 5.0 V | 4.899 V |
| 12 V | 11.5 V | 11.530 V |
| 24 V | 23.0 V | 23.263 V |

Except for the first row, each trip keeps the highest rail within 0.2 V of the lowest passing reference: `(1.01 × rail −
0.2 V) / 0.99`. The first row uses the 1.14 V floor, which leaves at most 0.083 V. The top two rails are made slightly
low so that ordinary 12 V and 24 V supplies qualify. These comparators need ±1% total error including hysteresis. The
[TLV6700](https://www.ti.com/lit/ds/symlink/tlv6700.pdf) falls at 387–400 mV (SNVSAV2B pp5–6), which is too wide, so use
a precision reference with separate comparators.

**Selecting a supply.** Each pin has two supply nodes that never join. `VL` feeds the shifter and the pull-ups for 5 V
and below. `VH` feeds a separate drive and pull-up for the higher supplies. So 12 V or 24 V has no path to a 5 V part.

- **`VL`: one [TMUX1208](https://www.ti.com/lit/ds/symlink/tmux1208.pdf) per pin** picks a reference or a board rail. It
  breaks before it makes (TI SCDS389C §8.1.5), with at most 9 Ω at a 5 V ±10% supply (p6) and 30 mA absolute (p5). Its
  signal pins are limited to its supply + 0.5 V (p5), so run it from 5.32–5.48 V, above the 5.313 V trip, and keep that
  supply up [until its pins are empty](#power-loss). For a higher supply it stays disabled and `VL` stays discharged.
  The shifter's outputs are off with `VL` below 0.1 V (SCES934A p1).
- **`VH`: two shared high rails, `HA` and `HB`** (Robb, 2027-01-01). Each is connected once per run to `VTA`, `VTB`, 11.5
  V or 23 V, through back-to-back P-channel FETs on the board. Any pin can use either, so at most two high voltages exist
  in a run, and all modes of a run share them. Each pin has one P-channel FET and one Schottky diode per rail. The diodes
  stop a pin, or the higher rail, feeding the other rail.
- **A third Schottky at the contact.** Without it, a 5 V signal would charge the unused `VH` through the body diode of
  the drive FET, and load the line. With it, no contact voltage reaches `VH`. The low path needs no extra pair, because
  its series FET and the `VL` pull-up pairs already block the contact.
- **Discharge.** `VH` has no added capacitor, so keep it below 1 nF. Its own reference divider, rated for the highest
  supply, always discharges it and takes 2.0 ms from 25.45 V. `HA` and `HB` each have a 2.2 kΩ, 0.5 W resistor and a 60
  V FET to `GND_I`. With at most 1.2 µF that takes 10.5 ms, at a peak of 0.30 W. Each `VL`, with at most 1.2 µF, has a 1
  kΩ resistor and an N-channel FET, separate from the selector, and takes 2.9 ms from 5.31 V. Allow 10 ms for a pin and
  20 ms for a rail. A discharge switch opens before a source closes.
- **Change supply only with the cell off.** Open every source, wait, and measure both nodes below 0.5 V. Then turn off
  the reference and rail feeds, close the new source and ramp the feeds over about 10 ms. The ramp keeps the charging
  current inside the 30 mA limit. Contacts stay isolated until the supply has settled. Check again before the final
  confirmation. A selection that changes while armed is a fault.
- A source that is not selected sees only leakage.
- The receiver has one reference divider on each node. The supply code selects one after division, below 3.6 V, so the
  threshold moves with the **selected** supply.

**Every supply switch has enough gate drive at both ends of its range.** Gate figures are calculated. Limits are at
25 °C.

| Switch | Passes | Blocks | Gate drive | Candidate |
|---|---:|---:|---|---|
| `VL` pull-ups, three N-channel pairs | 0–5.31 V | 25.45 V | Gate on a 12 V ±5% rail: 6.1–12.9 V | [DMN65D8L](https://www.diodes.com/assets/Datasheets/DMN65D8L.pdf): 60 V, ±20 V gate, 4 Ω at 5 V (Diodes DS35923 Rev. 7-2 p2) |
| `VH` rail selects, drive and pull-up, single P-channel | 10.3–25.45 V | 25.45 V | Gate at half the supply: 5.1–12.9 V | [BSS84DW](https://www.diodes.com/assets/Datasheets/ds30204.pdf), two in one package: 50 V, 20 V gate, 10 Ω at 5 V (Diodes DS30204 Rev. 21-2 p2) |
| `HA` and `HB` sources, P-channel pairs on the board | 10.79–25.45 V | 25.45 V | The same | [DMP6110SVT](https://www.diodes.com/assets/Datasheets/DMP6110SVT.pdf): 60 V, ±20 V gate, 0.13 Ω at 4.5 V (Diodes DS37594 Rev. 2-2 p2) |

Off, an N-channel gate is at `GND_I` and a P-channel gate is at its source. The `VL` path adds at most 17 Ω to a
pull-up, so a 0.1% 2.2 kΩ resistor stays within 1% at 25 °C. Check it hot. The high sink and the drive's gate transistor
are N-channel, driven from 3.15 V logic. [BSS138DW](https://www.diodes.com/assets/Datasheets/ds30203.pdf) is specified
only at 10 V (Diodes DS30203 Rev. 16-2 p2), so choose a 50 V dual that is specified at 3 V or less, or raise the gate
voltage.

A [TPIC6C595](https://www.ti.com/lit/ds/symlink/tpic6c595.pdf) shift register could switch the rail selects and pull-ups
and hold their settings. Its outputs withstand 33 V (TI SLIS061D p4) and are off while its enable pin is high (p1), so
pull that pin up and let only the lock-out lower it. It needs 5 V logic inputs, high from 0.85 of its supply (p4).

**A contact above its supply** pushes current back through a `VL` pull-up that is on, until the too-high trip opens it. At
25.45 V that is 9.2 mA through 2.2 kΩ into 5.31 V. With at least 0.8 µF on `VL`, it rises 0.23 V in 20 µs, which stays
inside the selector's limit. The reference feeds block this current from the target.

### Power loss

The charge on `VL` stays on the selector's drain even with every source open. If the selector's supply fell from 5.32 V
to zero in 1 ms, a 5 V pin would pass the limit after 0.23 ms, even with a 2.2 kΩ discharge working throughout, and
would still hold 3.44 V at the end. So the selectors run from a rail of their own, `V_SEL`:

- **Hold-up.** A reverse block feeds at least 30 µF, counted after tolerance, DC bias and ageing. Only the selectors
  (2.7 µA each, p6), the discharge gates and a supervisor load it, with at most 1 mA while it holds up. 5.32–5.48 V is
  measured after the block.
- **Everything opens.** When the feed falls below 5.2 V ±1%, the supervisor, which also runs from `V_SEL`, disables
  every selector and opens the reference and rail feeds within 20 µs. Pull-downs hold them off after that.
- **Independent discharge.** The discharge gates are pulled up to `V_SEL` and held low by open-drain logic only while a
  cell may have a supply. Losing that logic's own supply therefore starts the discharge. Each of the seven selector
  sources, the two references after their feeds and the five low rails, has the same circuit with 100 Ω, 0.5 W and at
  most 10 µF. It empties in 2.5 ms.

Calculated this way, no selector pin is more than 0.40 V above `V_SEL` at any time, against the 0.5 V limit. That holds
for a last input that is removed abruptly or fades over as long as 1 s, and includes the 0.23 V lift below. It assumes
ideal switches.

### Connecting a contact

A supply ramp must not look like a fault. A 3.3 V I2C bus with its own 4.7 kΩ pull-ups idles at 3.284 V against the 940
kΩ divider. During a 10 ms ramp to 3.3 V that is above the too-high limit for 7.23 ms. So the supply and the contact are
switched separately:

1. **Supply.** Arming ramps the pin supplies. The sink, the series FET, all pull-ups, the `VH` drive and the module
   switches stay off. Only the dividers touch the contact. Neither trip can latch a fault.
2. **Check.** From 15 ms after arming, a hardware timer lets the too-high comparators judge the contacts against the
   settled supply. Every contact in use must stay below its limit for 50 µs. A supply that failed to ramp makes the
   limit lower, so it refuses.
3. **Connect.** Only then does `connect` latch. Pull-ups and receivers turn on and the trips become active. If this has
   not happened 25 ms after arming, the main controller disarms, ends the run and reports the pin.
4. **Disconnect.** Stop, request or fault clears `connect` first, so a bus that idles high while `VL` discharges is not
   a fault either.

In the same calculation an idle bus at every supply connects after 15.05 ms without a fault. 24 V on a 3.3, 5 or 11.5 V
pin, and 5 V on a 1.8 V pin, never connect. 24 V that arrives later trips as before.

[`front_end_supply.py --check`](../hardware/sim/front_end_supply.py) repeats the arithmetic above, both of these
sequences and the power budget below. **No circuit simulation covers the supply switches yet.**

| Voltage | This proposal |
|---|---|
| 1.2–5 V logic | Any pin. Push-pull, open-drain or input |
| 12 V and 24 V single-wire or open-collector signals | Any pin. Open-drain, push-pull with edges of up to about 1 µs, or input, within the power limit. LIN and K-line also need their own pull-ups, slew and bus limits checked |
| Below 1.14 V, 5.3–10.8 V, above 25.2 V | Refused |
| Negative voltages, RS-232, RS-485, CAN | Module. Never on a pin cell |
| Fast 24 V push-pull, high-current drive such as GPIB, transformer and isolated interfaces | Module, later |

## Input thresholds and hysteresis

Fast-mode I2C needs input hysteresis of at least 0.05 × VDD, low levels up to 0.3 × VDD and high levels from 0.7 × VDD
([NXP UM10204 Rev 7.0](https://www.nxp.com/docs/en/user-guide/UM10204.pdf), Table 10). At 5.1 V that is 255 mV, and the
TLV3202's own 1.2 mV typical (TI SBOS561C pp5–6) is nowhere near it. A fixed feedback voltage would be too small at 5 V
or too large at 1.2 V.

**Move the reference, in proportion to the supply.** The comparator output switches one more resistor into the reference
divider, so the trip point is 0.54 of the supply while the input reads low and 0.46 while it reads high. With 470 kΩ
upper legs, the lower legs are 470 kΩ for the contact, 174 kΩ for the reference and 732 kΩ switched. Above 5 V they are
52.3, 26.7 and 150 kΩ. Use 0.1% resistors. Budget ±10 mV for the comparator: 6 mV maximum offset over temperature, about
2.5 mV from the 56 dB minimum common-mode rejection, and bias current (SBOS561C pp5–6).

Worst cases calculated by [`hardware/sim/pin_cell.py`](../hardware/sim/pin_cell.py):

| Pin supply | Lowest falling trip (≥ 0.3) | Highest rising trip (≤ 0.7) | Least hysteresis (≥ 0.05) |
|---|---:|---:|---:|
| 1.2 V | 0.531 V (0.443) | 0.670 V (0.558) | 0.096 V (0.080) |
| 1.8 V | 0.807 V (0.448) | 0.995 V (0.553) | 0.143 V (0.080) |
| 3.3 V | 1.496 V (0.453) | 1.808 V (0.548) | 0.263 V (0.080) |
| 5.0 V | 2.277 V (0.455) | 2.729 V (0.546) | 0.398 V (0.080) |
| 11.5 V | 5.164 V (0.449) | 6.296 V (0.548) | 0.885 V (0.077) |
| 23.0 V | 10.428 V (0.453) | 12.493 V (0.543) | 1.770 V (0.077) |

Figures in brackets are fractions of the pin's supply. The check also allows the 1% feed drop. It excludes noise and
dynamic error. Match the divider RC constants, counting input capacitance. The reference takes about 0.6 µs to settle
with 5 pF on its node, so confirm hysteresis at speed. Hold each divided node below 3.6 V with a low-leakage shunt clamp
to `GND_I`, and follow it with a [TMUX1511](https://www.ti.com/lit/ds/symlink/tmux1511.pdf), which allows 3.6 V
unpowered (SCDS390B pp4,6).

## Existing programs run unchanged

The user starts a run with a program and a **start setting** for the pins it uses. No program has to send a request.
SPI, JTAG and UART use fixed directions from the same [pin table](parts.md#every-signal-used-by-the-shipped-programs) as
the first board. I2C and SWDIO use the two-way mode below.

### Two-way pins without a direction signal

The emulator's output enable does not leave the chip, so the cell tells two kinds of low apart on the emulator pin:

- **The emulator pulls low.** Through an assumed 100 Ω, against 2.2 kΩ to `3V3_I`, the pin falls to about 0.15 V. The
  detector, set at 0.34 V ±40 mV, turns on the contact's sink.
- **The target pulls low.** The cell returns a weak low through 430 Ω, which puts 0.50–0.58 V on the emulator pin. The
  emulator reads a low, below the FPGA's 0.8 V limit (ECP5 p57), but the detector does not see a drive. So the cell
  cannot hold itself low.

TI's [TCA9517](https://www.ti.com/lit/ds/symlink/tca9517.pdf) I2C buffer uses the same idea, with a low of about 0.5 V
that it does not take as an input (SCPS242D §9.3.3). Here is the [pinned I2C
program](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/8095fecfdb23d6aa564e96ae9c09ef3f31c05885/firmware/templates/i2c_txn.asm#L58-L82),
which uses `UIO2` for SCL and `UIO3` for SDA:

1. The user authorizes I2C on pins 18 and 19 with a supply and pull-ups. The main controller loads the program and stops
   the clock before its first instruction, as today. It installs the settings, arms, connects the pulls, checks that
   both lines idle high and confirms.
2. It starts the clock. Both pins are released, so they read high through their 2.2 kΩ. The program's poll of
   `UIO_IN[2]` sees SCL high.
3. For START the program drives SDA low. The pin falls below the detector and the sink pulls SDA low. SCL follows in the
   same way.
4. **Stretching.** The program releases SCL while the target holds it low. The comparator still reads low, so the pin
   rises only to 0.50–0.58 V. The sink turns off and the program keeps polling a low. When the target lets go, the
   contact rises, the weak low opens and the program sees a high.
5. **ACK.** The program releases SDA. The target pulls it low, the cell returns the weak low, and the program samples 0.

[`pin_cell.py --check`](../hardware/sim/pin_cell.py) simulates these phases in ngspice at seven supplies from 1.2 to 23
V, with both ends of the `3V3_I` range, the detector threshold and resistor tolerance, and two comparator delays (112
cases). The returned low stayed between the detector threshold and 0.575 V, and no case locked up. A control case with a
150 Ω return locks the line low, as it should. **The model uses ideal switches and comparators.** Confirm the emulator
pin's real low level at 1.5 mA. After a release, the program sees the high about 140 ns after the contact passes its
threshold (55 ns maximum comparator delay plus 84 ns to reach 2.0 V with 46 pF, calculated).

The 2.2 kΩ has reverse blocking, so a self-powered Icepi Zero cannot feed `3V3_I`. Push-pull two-way buses, such as a
parallel data bus, use direction signal A or B from the emulator instead.

### Speed of each protocol

Some loss of speed is acceptable for easier bench use (Robb, 2027-01-01). The USB barrier adds no delay to bus signals,
because the emulator is on the target side of it. The pin cell does add delay:

| Pin supply | Reply round trip | SPI with replies | Emulator clock for JTAG | UART edge |
|---|---:|---:|---:|---:|
| 1.2 V | 167 ns | 2.7 MHz | 21.4 MHz | 86 ns |
| 1.8 V | 110 ns | 4.2 MHz | 30.0 MHz | 47 ns |
| 3.3 V | 102 ns | 4.2 MHz | 30.0 MHz | 42 ns |
| 5.0 V | 100 ns | 4.7 MHz | 37.5 MHz | 41 ns |

SWD runs at the same speed at all four supplies. It depends on how long a program holds SWDIO before it raises SWCLK:

| SWD program | SWDIO to SWCLK | Emulator clock | SWCLK in requests and writes | SWCLK peak, line reset |
|---|---:|---:|---:|---:|
| Fixed `swd_probe.asm` | 2 cycles | 6.52 MHz | 0.72 MHz | 1.63 MHz |
| Built by `host_txn.py` | 1 cycle | 3.33 MHz | 0.21 MHz | 0.83 MHz |

These are [estimates](../hardware/sim/front_end_supply.py), with 5% of each limit kept free. They use the shifter's
largest delays at 85 °C (SCES934A p13), 70 pF on the contact, and the [first board's allowances](parts.md#speed) for the
target, capture and flight. **The 10 ns for each pass through the direct logic is an assumption,** because that part is
not chosen. The first board reaches 6.25 MHz for SPI and 1.5–1.9 MHz for the fixed SWD probe. Programs stay unchanged
and the emulator clock is set lower.

- **SWD** is limited by SWDIO rising through 2.2 kΩ. With detection, logic and 20 ns of target setup it needs 282 ns
  before SWCLK rises. A falling SWDIO is no slower if the sink's edge stays within 100 ns. A new program could use a
  direction signal and push-pull instead.
- **Programs from `host_txn.py` need the slower SWD clock.** Their
  [template](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/8095fecfdb23d6aa564e96ae9c09ef3f31c05885/firmware/templates/swd_txn.asm#L143-L147)
  sets a write's parity bit one cycle before the clock. Writing address 0x20000000 raises SWDIO there. At the fixed
  probe's clock the bit would reach a 3.3 V target about 67 ns *after* SWCLK. Use the slower clock for every SWD program
  except the fixed probe.
- **Check the target's highest SWCLK against the line-reset peak,** not the request rate.
- **I2C at 400 kHz** is limited by its rise time, checked below. The return delay of about 140 ns fits in the 600 ns
  minimum high time, a figure to confirm in UM10204.
- **UART at 1 Mbaud** has 1000 ns for each bit, so a delay under 100 ns is acceptable.
- **CAN at 125 kbit/s** has 8 µs for each bit. Keep the loop through the module under 1 µs, and measure it.

### I2C pull-ups

Use `VL`, the selected pin supply, for the pull-ups and threshold. Allow 10 mA from a followed reference, including both
lows.

- **Pull-ups off** opens all three resistor branches, each with a back-to-back FET pair. There is no path to the
  emulator's pull-ups. The line still sees the 940 kΩ divider (5.6 µA at 5.31 V), switch and FET leakage, ESD parts and
  capacitance. Budget 10 µA total instrument current per line and 35 pF including routing. Check both over voltage and
  temperature.
- **Sink edges.** Without slew control, 80 Ω into 100 pF would fall in about 7 ns (0.8473 RC), too fast at 5 V. Target
  30–100 ns and check against the Fast-mode limits of 20 × (VDD / 5.5 V) ns to 250 ns across the declared loads (UM10204
  Table 10).

The user supplies bounds on each existing pull-up to the same rail, including tolerance, bus capacitance and device sink
capability. Explicitly declare an absent pull-up as open. Refuse unknown loads or foreign pull-up rails. A high idle
line alone gives no resistance estimate. For **auto**, test off, medium, then strong separately on each wire, taking the
weakest passing choice that the user permits. Budget ±1% including switch resistance. Apply the same checks to a fixed
choice. Never probe with an extra pull-up before permission.

1. Combine the existing and selected resistances in parallel. At the lowest resistance require `Vmax / Rmin + 20 µA`
   within the weakest sink rating. Cap this at 2 mA through 2 V and 3 mA above. Allow 20 µA total leakage in either
   direction, including the target. Reject off with no pull-up.
2. With the highest resistance and total capacitance check the rise from 30% to 70%. The ideal time is `0.8473 R C`.
   With leakage use `x = 0.99 − 20 µA × R / Vmin` for the final high as a fraction of the rail. Require `x > 0.7` and `R
   C ln((x − 0.3)/(x − 0.7)) ≤ 300 ns`. Check the 20 ns minimum rise at minimum R and C with leakage aiding the pull-up.
   Verify both edges, spike filtering and sample timing on the fitted bus.
3. Example with conservative 1.70–5.40 V corners and 100 pF total, no external resistors. At 4,747 Ω the estimate is 473
   ns. At 2,222 Ω it is 205 ns. The latter draws at most 2.50 mA at 5.4 V and 0.94 mA at 2 V with 2,178 Ω. Select 2.2
   kΩ. With existing 4.7 kΩ ±1% and 60 pF, off gives 284 ns. Adding 2.2 kΩ would exceed 3 mA at the high corner.

[NXP UM10204 Rev 7.0](https://www.nxp.com/docs/en/user-guide/UM10204.pdf), Tables 10–11 and §7.1, gives the Fast-mode
levels, 0.4 V at 3 mA above 2 V or 0.2 × supply at 2 mA below or at 2 V, and the rise-time model. This is a per-bus
estimate. The whole probe's capacitance includes more than a single I2C pin.

## Module connector

M1 carries **all 24 emulator signals**, so a wide interface such as GPIB is not ruled out. Its signals are 3.3 V logic
only. A module's bus voltages stay on the module and its own target contacts. The [adapter cards](cards/README.md#mating-faces) now number these
positions and add the M2 companion for interlocks and target power. The [48-position
estimate](protocols.md#module-connector) in the program table was a first sizing. This version has 60, mainly for the
5 V and 24 V supplies, more ground returns and a separate setup link.

| Contacts | Count | Use |
|---|---:|---|
| `UI0–7`, `UO0–7`, `UIO0–7` | 24 | Direct, through one FET switch for each signal |
| `GND_I` | 16 | One beside every two signals, and four for the supplies |
| `3V3_I` | 2 | 100 mA total, current limited |
| `5V_M` | 2 | 5 V ±5%, 0.5 A total. Needs the DC input |
| `24V_M` | 2 | From the DC input, 0.25 A total |
| `MOD_CS`, `SCK`, `MOSI`, `MISO` | 4 | Setup from the I/O controller. Idle while armed |
| `ID_SDA`, `ID_SCL` | 2 | Identity memory |
| `PRESENT` loop | 2 | One contact at each end, so a tilted module reads absent |
| `EN` | 1 | The lock-out's `connect`. Low turns the module off |
| `DRIVE` | 1 | High only after final confirmation |
| `MOD_OK` | 1 | High while the module's own voltage and current checks pass. Pulled low on the board |
| `MOD_V` | 1 | A module voltage, scaled and buffered to stay below 3 V. The main controller measures it |
| Reserved | 2 | Open, between `24V_M` and the rest |
| **Total** | **60** | |

[SN74CBTLV3125](https://www.ti.com/lit/ds/symlink/sn74cbtlv3125.pdf) switches have four separate enables, pass both
directions without a direction signal, and at a 3 V supply are at most 7 Ω near ground and 15 Ω at 2.4 V (TI SCDS037K
p5, −40 to 85 °C). Unpowered they leak at most 10 µA (p5). A pin's destination bit closes its module switch and keeps
its cell off, or the reverse. The lock-out opens all of them.

- **Identity.** The write-protected memory holds module type, revision, signal map and a CRC. A hard-wired code on each
  fitted block is checked against it. Continuity-test the module at assembly, because neither record proves the right
  part was soldered. Check both at boot and before each selection. Reject unknown revisions, mismatches and missing
  modules.
- **Module supplies.** `5V_M` and `24V_M` each have a switch and a current limit. Both are off until the identity is
  checked and the user grants that supply. They power the card. A card that passes power to a target, such as USB-A,
  must follow the [target power rules](#power-for-the-target).
- **No live insertion.** Loss of `PRESENT` is a fault.
- **Signals used inside a transfer stay direct,** including a data bus's direction. Slow ones, such as interface clear,
  may be module settings, changed only while disarmed. The [GPIB card](cards/gpib.md) uses 12 of 24
  signals for the addressed talker. It needs DC for relay coils on `5V_M` and local 5 V from `24V_M` for drivers.

### Who owns each signal

| Phase | `UI0–7` | `UO0–7` and `UIO7` | `UIO0–6` | Request decoder |
|---|---|---|---|---|
| Reset and load | Main controller only | Checksums to the main controller. Cells and module off | Cells and module off | Held in reset |
| Stopped, being set up | Main controller, held low | Cells and module off | Cells and module off | Held in reset |
| **Fixed run** | Cell or module for each pin. Unused ones low | Cell, module or results | Cell or module | **Held in reset for the whole run** |
| **Requesting run,** transfer | The same, except `UI4` READY and `UI3` ERROR | The same | `UIO4–6` are the request port, with their cells and module switches forced off. The rest as before | Listens to `UIO4–6` only |
| **Requesting run,** request | READY low, all bus inputs held | All drive blocked | Port only | Decodes one frame |

The grant chooses fixed or requesting. INSTALL sends it as the run type, the main controller reads it back, and hardware
latches it with the grant until the next reset. So **the request port and a bus never share a pin in the same run,** and
bus activity cannot start a setup. Existing programs and modules that need all 24 signals use a fixed run. To change
their settings, stop and start a new run. Only a new program that changes buses on its own gives up `UIO4–6`, `UI3` and
`UI4`.

A bus can hold `UI7` high during a run. Once the program runs, the emulator ignores program mode until the next reset
([`protocol_program_memory.v`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/8095fecfdb23d6aa564e96ae9c09ef3f31c05885/src/protocol_program_memory.v#L28-L30)).
The lock-out therefore takes "loading" from the main controller's side of the input switch. `UO0–7` and `UIO7` cannot
carry results while a module uses them, so the grant turns result capture off for such a run.

## The first module: Classic CAN

The [updated CAN sheet](cards/can.md) supersedes the single bank and 3 V coil example
below with two independent signal banks, a termination relay and switched 5 V coils.

The shipped
[`can_2a.asm`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/8095fecfdb23d6aa564e96ae9c09ef3f31c05885/firmware/asm/can_2a.asm)
sends on `UO0` (low is dominant), reads `UI0` and runs at 125 kbit/s from 50 MHz. It needs a fixed run with `UO0` and
`UI0` sent to the module and every other cell off. It also uses the `UIO` direction register as a counter, so its `UIO`
pins move and must stay disconnected.

`UO0` resets low, which would hold the bus dominant. On the module, a latch keeps TXD recessive until it has seen `UO0`
high after `DRIVE`. The program sets `UO0` high in its second instruction.

C1 contacts are 1 target 5 V, 2 `GND_I`, 3 CANH, 4 CANL, in a keyed connector that does not fit L1. Never route CANH or
CANL to a logic part.

Power a [TCAN1042H](https://www.ti.com/lit/ds/symlink/tcan1042h.pdf) (5 V only) from C1's protected rail `VC`. The
module sends half of `VC` to `MOD_V`, and the main controller admits 4.85–5.15 V at setup. Require a 100 mA target
allowance including sensing and pull-ups. TI SLLSES7D pp8–9 specifies 4.5–5.5 V operation and at most 80 mA dominant
into 50 Ω under the stated test. The budget excludes shorts. Trip the feed on overcurrent.

- Pull STB and TXD up to `VC` locally. Separate open-drain gates must actively pull STB low for normal mode and TXD low
  for dominant. Idle is recessive. Their low/high input limits are 0.8/2 V. RXD gives ≤0.4 V low or ≥4 V high at 2 mA.
  Divide by two with 10 kΩ per leg, disconnect through a TMUX1511 and compare against 1.1 V on the instrument side to
  drive `UI0`. See pp9–10, Tables 9-4 and 9-5.
- Define `d = CANH − CANL`. Restrict each bus pin to −5…+10 V relative to GND_I on this bench. Within ±20 V common mode
  the normal receiver reports recessive for d ≤0.5 V and dominant for d ≥0.9 V. Treat the gap as indeterminate (p11). At
  the driver, dominant d is 1.5–3 V into 50–65 Ω, CANH 2.75–4.5 V and CANL 0.5–2.25 V. Recessive d is −120…+12 mV into
  60 Ω (p10, DC test loads).
- One normally open two-pole relay separates **both** bus wires. A second adds 120 Ω ±1% across the pair behind it only
  for an explicitly permitted end node. Use off at a tap, two end resistors total (60 Ω nominal in parallel, p27). No
  external pulls or idle bias. Use a private, quiescent test bus that tolerates losing the termination on a fault.
  Confirm termination count with power off before granting the mode.
- Candidate [Omron G6K-2F DC3](https://components.omron.com/us-en/system/files/2026-05/datasheet_pdf/K106-E1.pdf)
  non-latching relays (K106-E1-16 p3) have 100 mΩ initial contact resistance maximum and 3 ms maximum operate and
  release times under test conditions. Even 0.2 Ω total in series with 60 Ω costs about 5 mV at 1.5 V. Budget 10 ms per
  change including bounce and coil clamp effects. Verify with the actual drivers. Drop TXD drive and force standby
  electronically on a fault, before waiting for contacts to open.
- A [TLV6700](https://www.ti.com/lit/ds/symlink/tlv6700.pdf) on the module checks `VC` and feeds `MOD_OK`. With UV and
  OV ratios of 11.75 and 13.50, its lowest falling trip is 4.533 V and its highest rising trip 5.471 V (thresholds from
  SNVSAV2B pp5–6, ±0.3% ratio error, rounded outwards). Sense overvoltage before the feed drop and undervoltage after
  it.

## USB and power

**The instrument should plug straight into a small computer, with an optional 24 V DC input** (Robb, 2027-01-01). **It
starts from a USB port that offers 1.5 A, or from any USB port with the DC input fitted.** An ordinary port at default
current cannot yet [start it alone](#starting-on-default-current). Board rails at higher power and the 5 V and 24 V
module supplies need the DC input.

Keep J1 shield, CC, USB protection, VBUS, the input fuse and converter primary on `GND_USB`. Only three parts cross: the
data isolator, the isolated converter and a two-channel isolator that reports the port. Keep copper, mounting hardware
and cable shields from joining the grounds. The secondary makes `3V3_I` referenced to `GND_I` for both controllers,
flash, lights, logic, slot, module connector and board rails. The DC input is on `GND_I` too. The target references
`VTA`, `VTB` and `VC` share that return and are inputs only. No board rail connects to a target supply contact.

- [RP2350
  RP-008373-DS-4](https://pip-assets.raspberrypi.com/categories/1214-rp2350/documents/RP-008373-DS-4-rp2350-datasheet.pdf?disposition=inline)
  Table 2 specifies a full-speed device. The [ISOUSB111](https://www.ti.com/lit/ds/symlink/isousb111.pdf) supports the
  [12 Mbps link](parts.md#controller-pins) directly (TI SLLSFC6E pp1,5,9 and Fig 8-3). Use VBUS1 at 4.25–5.5 V and its
  internal regulator upstream. Tie VBUS2 and V3P3V2 to `3V3_I` (allowed 3.0–3.6 V including ripple). Budget 16 mA each
  side, rounding up the larger full-speed active maximum of 15.3 mA with 50 pF.
- **Read what the port offers.** Use a host-side 3.3 V regulator and
  [TUSB320LAI](https://www.ti.com/lit/ds/symlink/tusb320lai.pdf) in sink GPIO mode (TI SLLSEQ8D p4). OUT1 is low when the
  port offers 1.5 A or 3 A, and high for default current (Table 3, p12). Default means at most 500 mA on USB 2.0 or 900
  mA on USB 3.1 (p11). The part cannot tell which, and a USB-A to C cable also reports default, so plan for 500 mA. Do
  not use USB Power Delivery.
- **Limit the load to it in hardware.** Replace the [first board's F1](parts.md) with a fused, soft-start input switch
  for the converter. OUT1 closes it only when the port offers 1.5 A or 3 A, with a limit of 1.0–1.25 A. At default
  current it stays open. Reserve 25 mA more for upstream electronics, so the totals stay within 1.275 A and 25 mA. That
  25 mA includes a light on the USB side that asks for a 1.5 A port or the DC input. Drawing the offered current before
  configuration is a USB-C rule. Confirm it in the USB-C specification, which was not opened.
- **Report it across the barrier.** An [ISO6720FB](https://www.ti.com/lit/ds/symlink/iso6721.pdf) carries "1.5 A
  available" and "VBUS present". Its outputs default low (TI SLLSFJ0F p1), which means default current. Its input side
  takes at most 4.6 mA at DC (p12), inside the 25 mA with the data isolator. Losing the 1.5 A offer opens the
  input switch. Without the DC input the board then loses power, with every output off.
- **Still to check before claiming USB compliance:** VBUS capacitance below 10 µF at attach including reflected load
  (SLLSFC6E p19, USB 2.0 §7.2.4.1 p177), inrush, suspend, disconnect and re-enumeration.
- [Traco Power THM 3-0510](https://www.tracopower.com/sites/default/files/products/datasheets/thm3_datasheet.pdf), rev
  October 8, 2026 pp1–3, lists isolated 4.5–9 V in, 3.3 V at 1 A out and **81% typical** efficiency. Use the lower 3 W
  series rating. Require 4.5–5.5 V after input losses, supervise `3V3_I` at 3.15–3.45 V including transients and assume
  70% efficiency for planning. At 1.5 A the available output is the least of 4.5 V × 1 A × 0.70, 3.15 V × 1 A and 3 W,
  hence **3 W**. Measure the voltage after the switch and keep the converter off below 4.5 V. A port at its 4.75 V
  minimum leaves 4.50 V after 0.25 V in the cable (USB 2.0 §7.2.2 p175), and nothing for the switch.

| Secondary load including local conversion losses | Assumed current at `3V3_I` |
|---|---:|
| Main RP2350B, core converter, flash and clock | 100 mA |
| I/O RP2350B, core converter and flash | 60 mA |
| U41 and current-limited lights | 90 mA |
| Isolator side 2 | 16 mA |
| 24 pin cells: 72 comparators at up to 60 µA (4.3 mA), direct logic, gate supply, clamp rail | 110 mA |
| Watchdogs, interlock, port report and misc. | 24 mA |
| Module connector. The CAN module's two relay coils take up to 73 mA of it (33 mA each ±10% at 23 °C, K106-E1-16 p3) | 100 mA |
| Unknown daughterboard, including its own regulators | 300 mA |
| **Total before the board rails** | **800 mA** |

### What runs on each input

| Input | Power for `3V3_I` | Runs | Refused |
|---|---:|---|---|
| USB, default current, no DC | None | The USB side only, with its light on | Everything else |
| USB, 1.5 A or 3 A | 3 W | All 800 mA above (2.760 W), plus 0.200 W for board rails. Reserve **0.040 W** | `5V_M`, `24V_M`, more board-rail load |
| 24 V DC, with any USB port | From the DC input | Everything above, all 24 pins on a board rail, both module supplies and the target supply at 0.5 A | Anything over the limits below |

The 300 mA for the daughterboard is an allowance for a board that does not exist yet. An FPGA board may well need more.
Measure it first. The slot and module connector each have a current limit set from the grant.

At 1.5 A the converter takes 4.23 W (1.27 W loss), or 0.940 A at 4.5 V, and 0.965 A with the upstream 25 mA. Board rails
may then take **0.200 W from `3V3_I`**. At an assumed 75% conversion efficiency that is 27 mA at 5 or 3.3 V, 58 mA at
2.5 V or less, 13 mA at 11.5 V or 6.5 mA at 23 V, for all pins together. On the board's 23 V rail a pin takes 0.124 W
held low through 4.7 kΩ or 0.129 W driven high, before any load, so one pin fits in the 0.150 W. Following the target
avoids this cost, because the target supplies its own pull-ups.

### Starting on default current

Until the computer has configured it, a device may draw 100 mA, and it must enumerate with 4.40 V at the connector ([USB
2.0](https://www.usb.org/document-library/usb-20-specification) §7.2.1.4 p174 and Table 7-7 p178). Treat default current
on USB-C the same way. The parts above do not fit:

| Before configuration | Available | Needed |
|---|---|---|
| Current at `3V3_I` | 75 mA into the converter at 4.5 V and 70%, or **68.5 mA** at 3.45 V | Main controller and isolator, **116 mA** |
| Converter input | 4.40 V, less the input switch | 4.5 V. The THM 3-0510 may also lock out up to 4.4 V (p2) |

Its 20 mA typical input at no load (p2) makes 70% optimistic at this power. **So this version needs a 1.5 A port or the
DC input to start.** With the DC input, USB supplies only the 25 mA upstream, which is allowed before configuration. A
staged start could lift the limit:

1. **Attach.** The input switch limits the converter to 75 mA. A load switch powers only the main controller, at a
   reduced clock, and the isolator. An RP2350 typically takes about 16 mA at 3.3 V in Raspberry Pi's USB example
   (RP-008373-DS-4 p1344), so the 100 mA allowance can shrink. Measure its peak with flash.
2. **Configured for 500 mA.** The main controller says so through one more isolator channel that defaults low. The input
   limit rises to 0.43–0.475 A. Only then does the load switch close, with a soft start.
3. **Suspend, reset or loss of configuration** turns the outputs off, opens the load switch and restores the 75 mA
   limit.

After step 2 the plan is 1.355 W, 393 mA at 3.45 V. That runs the controllers, isolators, all 24 cells following the
target and watchdogs (310 mA), with lights dimmed to 20 mA. **62 mA is left** for a daughterboard and module together,
and board rails stay off. It needs an isolated converter that works below 4.40 V and is efficient at light load. None is
chosen, so do not offer this until a measured start passes at 4.40 V and 100 mA.

### Board rails and the DC input

```text
USB ── isolated converter ── reverse block ──┬── 3V3_I ── boost (off with DC) ── ideal diode ──┐
DC ─┬─ 3.3 V buck ────────── reverse block ──┘                                                 ├── 24 V bus
    └─ ideal diode ────────────────────────────────────────────────────────────────────────────┘
24 V bus ─┬─ buck-boost ── 23.0 V
          ├─ buck ──────── 11.5 V
          ├─ buck ──────── 5.6 V ── linear ── 5.0 V, 3.3 V and 5V_M
          └─ buck ──────── 3.3 or 5 V ── switch, limit, reverse block ── target supply (off by default)
3V3_I ──── linear ──────── 2.5 V, 1.8 V and 1.2 V
```

- **Switching converters do the large steps.** Linear regulators make only the last drop, which also gives the 1%
  accuracy. The three lowest rails start from `3V3_I`, because from 5.6 V a 1.2 V regulator would waste 79%.
- **DC input.** 24 V ±5% on a barrel jack on the `GND_I` side, so this power never crosses the barrier. In order: fuse,
  reverse-polarity FET, overvoltage cut-off and a 1.1–1.3 A limiter. Use an adapter rated 1.5 A or more.
- **Neither input feeds the other.** The barrier and a reverse block protect USB. The ideal diode keeps the boost's 24 V
  out of the DC jack. The 3.3 V buck connects before that diode, so the boost can never supply its own source.
- **The 23 V rail is regulated, not passed straight through.** A 25.2 V adapter would lift pins up to 2.2 V above the
  lowest target supply that passes the 23.263 V trip. An adapter at 22.8 V could not reach 23 V without the boost stage.
- **Limits with DC.** 3.5 W for the 11.5 and 23 V rails together, 0.2 A for the 5.0 and 3.3 V rails, 0.5 A for `5V_M`,
  0.25 A for `24V_M` and 0.5 A for the target supply. All 24 pins driven high at 23 V take 3.09 W before any load. With
  `3V3_I` fully loaded and an assumed 80% efficiency the input needs 22.3 W, of 25.1 W at 22.8 V and 1.1 A.
- **DC alone** powers the board, but nothing can be granted without the computer.
- [Power over Ethernet](poe.md) would need its own isolated supply, a branch before the limiter and a larger adapter. It
  is not in this budget.

### Power for the target

**The next board may power a target, off by default** (Robb, 2027-01-01). The first board keeps safety rule 5. The
[target supply proposal](target-power.md) covers the circuit, sequence and tests. Its power budget is for the barrier
position in #75, so its figures differ from the ones here. This proposal only reserves the power and sets the
boundaries:

- The output is 3.3 or 5 V on `GND_I`, the target side of the barrier, with its own contact. It is never joined to a
  reference contact on the board.
- With the DC input it may supply 0.5 A. On a 1.5 A USB port it shares the 0.200 W for board rails, which is about 43 mA
  at 3.3 V or 28 mA at 5 V. At default USB current it stays off.
- It turns on only for a run the user grants it for, and only after the target measures as unpowered. Signals still wait
  until `VTA` or `VTB` measures the powered target, so rule 2 is unchanged. A trip sets `FAULT_SEEN`.
- 12 and 24 V target supplies are not in this budget.

### Checking the budget

The main controller measures the DC input and reads the port report. It adds up the worst case for the whole grant and
refuses one that is over. The host names what is missing: "needs a 1.5 A USB port or the 24 V input". Each rail also has
a hardware current limit, and a trip is a fault. Measure peak and sustained currents, efficiency and temperature on each
input, including startup.

**This is functional isolation on a low-voltage bench.** A USB logic analyzer clipped to target ground can close the
path back to the computer. So can the [Icepi Zero](daughterboard.md#icepi-zero-stand-in) through its own USB and the
adapter ground, even with header power pins 1, 2, 4 and 17 open. Disconnect each bypass or separately isolate its data
and power. **An earthed DC adapter is a bypass too:** it joins target ground to mains earth, and so to an earthed
computer. Use an adapter whose output is not connected to earth, and say so beside the jack. Check debug leads and
grounded scopes as well. Verify ground separation with all cables fitted. No system working-voltage or personnel
protection rating is implied.

## Request and reply

The main RP owns USB, loading, permission and the arm pulse. The first board's buffer selects disappear, which frees
[main GPIO27–41](../firmware/core/pins.h). Use GPIO27–30 for a private PIO SPI link (CS, clock, MOSI, MISO, main as
master), 31 for final confirmation, 32 to read `FAULT_SEEN`, 33 to read `RUN_VALID` and 34 for the grant pulse. Keep
GPIO42/43 for latch and lock-out readback and 46/47 for ARM and ARM_CLK. Four analog inputs measure the two references
(GPIO41 and 44), `MOD_V` (40) and the DC input (45). GPIO22 and 23 read the port report. The status light moves from 45
to 24, which the omitted DAC frees.

**Permission lasts one run.** Default deny. While stopped the user specifies the start setting, any modes the program
may ask for, target profiles, allowed pull-ups and the highest supply for each pin. After loading, with ARM low, the
main RP computes the safe pull-ups and power above, intersects them with the grant and installs the result. The I/O RP
reads the settings back from the cells, and the main RP compares all 52 bytes with its own copy. A change or revocation
first disarms. The emulator cannot write this link or issue individual switch commands. The mode describes a timing
budget. The program and clock still determine the waveform, so use only programs trusted to meet that budget.

A requesting run asks for a named mode. The grant holds the complete pin and module settings for each one:

| Mode byte (hex) | Requested operation |
|---|---|
| 10 | I2C 400 kHz, automatic within the approved choices per wire |
| 11, 12, 13 | I2C 400 kHz, both pulls off, both 4.7 kΩ, or both 2.2 kΩ respectively, subject to both wire masks |
| 20, 21 | Classic CAN 125 kbit/s, tap or terminated end respectively |

- **Program to I/O RP, requesting runs only.** `UIO4` is request (high), `UIO5` clock and `UIO6` data, with external
  pull-downs. Start all low. Raise request, clock exactly four bytes MSB first, sample rising edges, change data on
  falling edges, then return all low. Use 100 kHz, at least 2 µs setup and hold. Bytes are `A6 sequence mode CRC`, hex.
  CRC-8 covers preceding bytes, polynomial 07, initial 00, no reflection or final XOR. Start at sequence 1, increment on
  success, stop before wrap. No overlap or retry. Allow 1 ms total and 50 µs between edges, then 100 ms for setup. An
  unexpected clock, wrong length, extra frame while busy or wrong sequence fails the run. The I/O RP validates the
  entire frame and checks the installed modes before staging anything.
- **I/O RP to program, requesting runs only.** `UI4` is READY and `UI3` ERROR. Both low means idle or busy, 10 means
  this request succeeded, 01 a latched failure. Treat 11 or no answer as failure. Starting a request asynchronously
  drops READY and blocks drive. Release every bus pin and observe READY low before accepting a fresh high. Hold the
  answer until the next request or disarm. Hardware gates READY with actual drive permission. A program must stop on
  ERROR, loss of READY during a transfer or timeout.
- **Unchanged programs** get no READY. The main RP confirms the start setting before it starts their clock, and stops
  the clock on any fault.
- **Main to I/O RP and back.** Use SPI mode 0 at 1 MHz. Each packet is `type run sequence length`, up to 80 data bytes,
  then CRC-16. INSTALL sends one mode: its number, 48 bytes of pin settings, the 4 run bytes and up to 12 bytes of
  module settings, 65 bytes in all. All modes of a run must carry the same run bytes. POLL returns state (idle,
  checking, staged, connected, ready or error), mode, settings read back or fault code, tagged with the run, sequence
  and echoed poll counter on the next exchange. The largest reply is 68 bytes: state, mode, fault code, counter and 64
  bytes of settings. Main checks the proposal against its own grant before raising ARM. Poll every 5 ms with a fresh
  counter. Reject corrupt, stale or mismatched replies immediately. Trip independent hardware watchdogs after 20 ms
  without valid exchanges. Drop ARM on USB stop, close, suspend or lost host keepalive (250 ms budget). CRC detects
  errors. Authority comes from the separate link.

### Why other traffic is safe

Use a hardware switch for all eight `UI` lines. Reset or load selects the main RP, holds the request decoder in reset,
clears partial frames and disconnects replies, cells and module. This preserves `UI0` data, `UI1` checksum selection,
`UI2/3` bank, `UI5/6` straps and `UI7` load. At run, break before connecting the receivers, module and any status pins.
In a requesting run, only start decoding after all three request wires have been low for 50 µs. Time out if they fail to
idle within 1 ms. In a fixed run the decoder never leaves reset, so no traffic on any of the 24 signals can become a
request.

The [result path](schematics.md#results-from-the-emulator) only listens to `UO0–7` and the `UIO7` strobe. The [light
stream](../firmware/README.md#light-frame) on `UO3` cannot select a mode. Neither the decoder nor a reply drives those
nine lines. Programs must preserve the reserved bits when writing a whole port.

With the Icepi adapter use header 18 (run) and 22 (reset) as mandatory hardware interlocks with the bypass jumpers
removed. Its USB host must release through `host_mask` every `UI` bit that a cell, module or reply uses while running.
Before switching those lines over, use the main RP's input drivers to send test patterns with ARM low. Check the
program's echo on the result port and refuse a failed or missing echo. An unchanged program has no echo, so do not use
one that needs a `UI` line through the adapter until its released bits can be checked another way. Keep the main loader
disconnected in adapter mode. The Icepi has its own loader and clock.

## Hardware interlock

Retain the [asynchronous lock-out](parts.md#the-lock-out). Freeze the settings while armed. Hardware, not the I/O RP's
firmware, decides `settings valid`: legal supply codes, zero spare bits, a legal run type, direction signals that are
outputs or FF, one destination per pin, only the medium pull-up and no shifter path or fast receiver above 5 V, a high
supply only if `HA` or `HB` carries it, request-port pins off in a requesting run, and a passing reference for every
board rail. A setting that changes while live is a fault.

```text
FAULT      = power bad OR a controller unhealthy OR watchdog OR granted rail or reference out of range
             OR cell trip while connect is on OR rail or target supply overcurrent
             OR MOD_OK low or PRESENT lost (module granted)
             OR setting changed while armed OR an input the grant needs is lost
FAULT_SEEN = preset by FAULT at any time. Cleared only by the next emulator reset, and only if FAULT has gone
RUN_VALID  = set only by the main RP's grant pulse while ARM is low and the load has finished.
             Cleared by FAULT_SEEN, reset or loading
OUT_OK     = RUN_VALID AND ARM AND NOT loading AND NOT requesting AND settings valid
OUT_EN     = set only by a new main ARM_CLK edge. Cleared by loss of OUT_OK
SUPPLY     = OUT_OK AND OUT_EN. Ramps the pin supplies, with every contact isolated
connect    = set when, 15 ms or more after SUPPLY, every contact in use has been below its too-high limit for 50 µs.
             Cleared by loss of SUPPLY
drive      = connect AND final confirmation
```

Use external off-state pulls, a supervisor and five [SN74LVC1G74](https://www.ti.com/lit/ds/symlink/sn74lvc1g74.pdf)
flip-flops. A low preset or clear overrides the clock (TI SCES794G Table 8-1):

- **`FAULT_SEEN`** has FAULT on its preset and a fixed zero on its data input. Its clock is the start of emulator reset.
  While FAULT persists the preset wins, so a reset cannot clear it. It powers up set, because the supervisor holds FAULT
  until power is good. Stretch every fault to at least 1 µs so that a short one is not lost.
- **`RUN_VALID`**, **`OUT_EN`** and **`connect`** have their presets tied inactive.
- **Final confirmation** takes a fresh pulse from the main RP with all bus pins released, and clears on loss of connect.

The I/O RP can set none of them. Use `SUPPLY` to gate the pin supplies and connect to gate pulls, the
series FETs, module `EN` and receive. Only drive can pass a
sink, push-pull or module drive, or assert READY. Buffer all monitors one way. The list of monitored rails, references
and module is latched with the grant and covers all of its modes. It stays in force during requests and empties only
after `FAULT_SEEN` or a reset has ended the run. Measure cutoff time at each real rail, and bound supply slew and
transients before relying on these margins.

**A request and a fault look different.** A request clears `OUT_EN` and confirmation. It has no connection to
`FAULT_SEEN` or `RUN_VALID`. For example, with polls every 5 ms:

| Time | Event | `FAULT_SEEN` | `RUN_VALID` | `OUT_EN` |
|---:|---|:---:|:---:|:---:|
| 0 | Transfer under way | 0 | 1 | 1 |
| 0.1 ms | A granted rail trips | **1** | **0** | 0 |
| 0.4 ms | The rail recovers | 1 | 0 | 0 |
| 0.9 ms | The program starts a request | 1 | 0 | 0 |
| 5 ms | Main polls, sees the fault, drops ARM and deletes the grant | 1 | 0 | 0 |
| later | Any ARM_CLK or grant pulse without an emulator reset | 1 | 0 | 0 |
| later | User starts a new run: reset, load, grant, arm | 0 | 1 | 1 |

With no fault, the same request leaves `FAULT_SEEN` at 0 and `RUN_VALID` at 1, and the grant continues. If both happen
together, the fault wins, because the two act on different flip-flops. The main RP stops on `FAULT_SEEN` or on loss of
`RUN_VALID`, whatever the I/O RP reports. Seeing `OUT_EN` low without a request or a fault also ends the run. A
stuck-high command, a queued request or a recovered supply cannot restart a bus.

### One permitted change

A new program reads a sensor by I2C, then sends the reading by CAN in one requesting run. I2C is on `UIO2` and `UIO3`,
CAN on `UO0` and `UI0`.

1. Grant auto I2C and CAN tap for the same run. After `A6 01 10 50` succeeds, finish the I2C STOP, release both lines,
   set `UO0` high, then send `A6 02 20 FF`. The request edge clears `OUT_EN` even if the packet never finishes.
2. Main sees a request with `FAULT_SEEN` at 0 and drops ARM. The I/O RP changes nothing until ARM is low. Verify READY,
   `OUT_EN` and old switch enables low, pulls open and pin supplies below 0.5 V. Keep all bus pins released throughout
   setup. Reject a stuck line or failed readback.
3. Check frame, grant, fitted module and stable `VC`. Set pins 18 and 19 off, and send pins 0 and 8 to the module. Stage
   CAN with termination open, TXD recessive and standby asserted. Main compares all settings, the matching run,
   sequence, mode and voltage.
4. Main raises ARM, verifies OUT_OK, pulses ARM_CLK once and waits for `connect`. Connect the pair, keep TXD gated, wait
   for relay settling, leave standby and check loaded VC, idle RXD and actual enable levels. Sense driver outputs and
   relay coil current independently of the requested settings. Check for welded contacts in the fixture. For I2C this
   phase connects the approved pulls and requires both lines idle high.
5. Only after those checks does the main RP pulse GPIO31 to raise READY and allow direct pin traffic. If VC falls
   through the hardware threshold during a dominant bit, `MOD_OK` falls and sets `FAULT_SEEN`. Hardware masks TXD,
   asserts standby, drops both coils, opens the module switches and clears READY and OUT_EN, even with `UO0` low and the
   I/O RP's settings stuck.

### Faults and recovery

**Off** in every row means all sinks, push-pull paths, pull-ups, pin supplies and module switches off, module `EN` and
`DRIVE` low, CAN TXD recessive, standby asserted, both CAN relays de-energized and READY low. Only passive protection,
sense and status remain. Cancel the run and invalidate permissions. Report ERROR when the replies are connected and
retain the reason for the host. Reset or loss of power can destroy that reason, so report RESET on the next boot.

| Event | Host status, all paths off | Required before a new grant |
|---|---|---|
| Unknown mode / known but disallowed, including termination or supply | UNKNOWN / DENIED | Use a defined mode / obtain user permission |
| Missing module, wrong revision, bad record or strap | NO_HW / WRONG_HW | Fit and verify the matching hardware |
| Bad frame, CRC, order, duplicate, command before release | BAD_REQUEST | Correct sender and start from idle |
| Incomplete message, setup deadline, watchdog, host gone | TIMEOUT | Restore links and check both controllers |
| Power-up, brownout, reset, load, run lost or stop | RESET / LOADING / STOPPED | Finish reset and verified load, check run and input ownership |
| Missing reference, undervoltage or overvoltage, including under load | NO_TARGET / RANGE | Restore supply, measure again for 50 ms |
| Board rail above its reference | RAIL | Follow the target or pick a lower rail |
| Grant needs more power than is present, or that input is lost | POWER, with the missing input | Use a 1.5 A port, connect the DC input, or use weaker pulls |
| Wrong level or foreign voltage on a contact, before or after it connects | PIN, with its index | Correct wiring and recheck idle |
| Unsafe pull combination, bus busy, failed enable feedback or overcurrent | LOAD / BUSY / FAULT | Correct wiring, loading or hardware and recheck idle |

Every recovery requires a new user-authorized run, which resets and reloads the emulator, and another main arm pulse.

## Safety review before layout

| [First-version rule](concept.md#safety-rules) | Hardware to keep or add |
|---|---|
| 1. Off at startup, reset and load | `FAULT_SEEN` powers up set. Reset and load clear `RUN_VALID`. Pulls keep gates, supplies and module switches off even if the emulator drives zeros. |
| 2. Measure before drive | Reference trips veto both connection and drive. A contact connects only after its supply has settled and its own voltage has passed the too-high check. Main checks the ADC before arming. A fault consumes the grant. |
| 3. No back-power through signals | The default supply is the target's own. A board rail needs a live reference no more than 0.2 V below it. Loss of the reference is a fault. Open selectors, pull-up pairs and the `VH` diodes block reverse current, and the reference feeds always do. C1 supplies its transceiver. Verify leakage and rail decay in both power orders. |
| 4. Current limit and ESD on every line | 220 Ω or the sink limiter, pull-up resistors, both fast trips, clamp and TVS in each cell. Reverse blocking and current trips on each reference, rail and module feed. Return each clamp to its own side of the barrier. |
| 5. Target powers itself (the first board's rule; [concept.md](concept.md#safety-rules) has a separate rule 5 for this board) | `VTA`, `VTB` and `VC` contacts are inputs only. No connection to board rails, to one another, to VBUS or to the DC input. The separate target supply is off unless granted, current limited and blocks reverse current. |

Use [ESD2CAN24-Q1](https://www.ti.com/lit/ds/symlink/esd2can24-q1.pdf) on CANH/L (TI SLVSFW5D p6, ±24 V stand-off).
TCAN1042H limits dominant steady-state short current to 100 mA magnitude per pin in the p10 single-pin tests. Protect
the separate termination branch with a fusible resistor and thermal cutoff. Check clamp voltages, contact faults and
thermal limits on the bench. Part protection figures give no complete-board ESD or short-circuit guarantee.

Before enabling real targets, check on a fixture:

1. Replay load checksums, all result bytes, light frames and random traffic on all 24 signals of a fixed run, with a
   scope on READY and the connectors. Expect no selections.
2. Run the unchanged I2C and CAN programs. Stretch SCL, return ACK and NACK, and measure both trip points at 1.8, 3.3
   and 5 V.
3. Replay the two requests above, measuring the dead interval and both bus levels.
4. **Trip a granted rail at 0.1 ms, restore it at 0.4 ms, and start a request at 0.9 ms.** Require `RUN_VALID` low at
   the 5 ms poll, and no restart after further requests, ARM_CLK or grant pulses. Repeat with the fault during the
   request frame, on its first edge, during setup, and as a pulse shorter than a poll.
5. Change each pin through every supply. Require the old source open and both supply nodes below 0.5 V before the
   new one closes. Time the discharge from 25.2 V. Measure each switch's drop at 1.2 V and at 24 V.
   Lower each reference below its rail and remove it in both power orders. With pins at 5 V, remove the last input
   abruptly and over 1 ms, 100 ms and 1 s. Require every selector pin within 0.5 V of `V_SEL` throughout.
6. Arm onto a 3.3 V bus that idles high through 4.7 kΩ, with the pulls off. Require `connect` without a fault. Arm onto
   24 V. Require no `connect` and no current beyond the divider. Then apply 24 V to a contact while its cell drives low,
   drives high, sinks and is off. Measure cutoff time and shifter voltage.
7. Interrupt each bit, revoke permission, remove either supply, unplug the module, reset each controller and hold drive
   low or high through a voltage dip. Require the fault table outcomes, including no restart after recovery. Repeat with
   the analyzer and stand-in connections checked for isolation bypasses.
8. Start from a 1.5 A port, DC alone and both, and from a default-current port with and without DC, and remove each
   input during a run. Measure the current from the port, and confirm that no voltage reaches the unused input. Reverse
   the DC input.

## Decisions for Robb

All three questions were answered on 2027-01-01. A later review finding changes the second.

1. **Two high voltages at a time: accepted.** Shared rails cut the high part of each pin to four P-channel FETs (two
   duals), two N-channel FETs (one dual) and three Schottky diodes. For 24 pins that is 96, 48 and 72, plus 16 P-channel
   FETs on the board. The `VL` pull-ups need another 144 N-channel FETs, and
   discharging `VL` and the selector sources 31.
2. **Ordinary USB ports: accepted, but they cannot yet start the board alone.** The answer assumed 62 mA left for the
   daughterboard at default current. That holds only after the computer has configured the device, and the parts here
   need more than USB allows [before that](#starting-on-default-current). Until a staged start with another converter is
   shown, this version needs a 1.5 A port or the DC input.
3. **Signals above every target supply: decided in [#75](https://github.com/2AMLogic/workbench-io/issues/75).** The user
   will set pin levels, and the tool will measure, advise and ask for confirmation instead of refusing. **This version
   still refuses them,** because they could power the target through its pins. #75 covers the change.

Parts still to choose: sink and series FETs, contact TVS, direct logic, rail, DC input and USB converters, ideal diodes, the
input switch and the reference comparators.
