# A programmable front end for the next board

**Future design proposal, 2027-01-01. No hardware has been built or tested.** The
[first version](concept.md) shares USB and target ground. Its [controller](../firmware/README.md#how-a-program-starts)
selects I2C, SPI, SWD, JTAG or UART before starting the emulator. The [present receivers](parts.md#how-a-line-works)
use fixed-supply thresholds, and the two-way path can couple the emulator's pull-ups to the target. Here we
separate sensing, sinking and pulling up. This proposal changes no first-board circuit, firmware or emulator.
It is independent of [the first-board pull-up work](https://github.com/2AMLogic/workbench-io/issues/62).

A new program could read an I2C sensor, release the pins, ask for CAN, then send the reading on a bench network.
**Try Classic CAN next** because it exercises differential inputs, bus bias and termination on the same emulator pins
that just drove open drains. It also needs the emulator to see the bus while transmitting for arbitration.
The transceiver supplies the physical layer. Bit timing, stuffing, arbitration and error handling still need a program.

## What connects to what

```text
computer      USB isolation      instrument and target
D+ D−  ◄──── [ ISOUSB111  ] ───► main RP2350B ── load, clock, reset ──► emulator
VBUS   ───── [ THM 3-0510 ] ───► 3V3_I
GND_USB      [    gap     ]      GND_I
direct   emulator UIO2/3 ──► hardware gates ──► I2C sinks or CAN TXD ──► target
         emulator UI1/2  ◄── receive mux   ◄── comparators or CAN RXD ◄── target

setup    emulator UIO4/5/6 ──► I/O controller ──► path selects, pulls, termination
         emulator UI4/3    ◄── I/O controller (READY / ERROR)
policy   main controller ────► I/O controller (permissions)
status   main controller ◄──── I/O controller (selection, faults)
safety   voltage, reset, load, run, watchdogs ──► lock-out ──► every enable
```

Fit both circuits **on the main board**. Two short, fixed paths avoid a module connector's capacitance and
live insertion. Give each block a hard-wired presence code on its populated section, pulled to invalid when
absent. At assembly, continuity-test the paths and program a write-protected record with board revision, fitted
blocks and CRC. The new I/O microcontroller (a second RP2350B) checks that record, the straps and enable readback
at boot and before each selection. Reject unknown revisions, mismatches and missing blocks. A strap alone cannot
prove the right part was soldered. U41 keeps the lights. Omit practice, trigger, DAC and other bus paths from this
two-mode prototype.

Use differently keyed connectors. Never route CANH or CANL to a logic part, even through a disabled mux.

| Proposed contacts | Direct outputs | Direct inputs |
|---|---|---|
| L1 logic — 1 target rail, 2 GND_I, 3 SCL, 4 SDA | `UIO2` and `UIO3` high sink SCL and SDA respectively. Low or released lets go | `UI1` reads actual SCL, `UI2` actual SDA, including stretching and ACK |
| C1 CAN — 1 target 5 V, 2 GND_I, 3 CANH, 4 CANL | `UIO3` high pulls TXD low for dominant. Keep `UIO2` released | RXD to `UI2`, low for dominant. Hold `UI1` low |

Remove the old two-way switch and its local pull-ups. Use external pull-downs on both sink commands. Sense
and drive are independent. Releasing one line takes one pin change, with no setup traffic or software forwarding.
This split needs new programs using the existing pads.
Both connectors share `GND_I`, even with outputs off. **Only connect targets with a common return.** Neither mode
has per-input isolation. Different grounds would require a separate isolated receiver, driver and supply for each
domain. Exclude logic families below 1.8 V, 12 V and 24 V signalling, RS-232, RS-485 and negative logic inputs.
Allow negative common mode only within the CAN envelope below.

## Electrical choices

Values called budgets, windows or targets are design requirements. Other than the cited part and bus limits,
the numbers below are calculations or assumptions to check on prototypes.

### I2C Fast-mode, 400 kHz target

Use the L1 rail after reverse blocking and current limiting (`VI`) for the pull-ups and threshold reference.
Require 1.80–5.10 V at setup, lines between ground and the target rail, and at most 1% feed drop under load.
Limit the raw L1 rail to 5.40 V, including that drop.
Allow 10 mA from L1 including both lows, sensing and bleed. No termination or other bias.

- **Send.** One [Toshiba SSM3K15ACT](https://toshiba.semicon-storage.com/info/SSM3K15ACT_datasheet_en_20140301.pdf?did=5867&prodName=SSM3K15ACT)
  to ground through 100 Ω ±1% per line. The 2026-04-14 sheet pp1–2 gives 100 mA absolute DC at 25 °C,
  6 Ω maximum at 2.5 V gate and 10 mA pulsed, and 8 pF typical output capacitance at 3 V. Budget 120 Ω total
  hot with gate drive ≥2.5 V. At 3 mA that gives ≤0.36 V low. At 2 mA it gives ≤0.24 V. Release for high.
  Control the gate slew. An ideal switch sinking through 120 Ω into 100 pF would fall in about 10 ns
  (0.8473 RC), too fast at 5 V. Target 30–150 ns and check against the Fast-mode output limits of
  20 × (VDD / 5.5 V) ns to 250 ns across the declared loads (UM10204 Table 10).
- **Receive.** Compare half the line voltage to `VI/4` using a [TLV3202](https://www.ti.com/lit/ds/symlink/tlv3202.pdf)
  on `3V3_I`. The switching point tracks half the rail. Require low through 0.3 and high from 0.7 of the target rail.
  At 1.8 V those limits are 0.54 and 1.26 V. Budget ±50 mV total error at the comparator, including divider,
  hysteresis, offset and feed drop, against 180 mV nominal margin. TI SBOS561C pp4–6 gives 2.7–5.5 V supply
  and 6 mV maximum offset over temperature at mid-supply for the tabulated 2.7 and 5 V cases. Check the actual
  common mode and timing at 3.3 V.
- **Pull-ups off** opens both resistor branches on each wire with independent, normally open, reverse-blocking
  switches. There is no path to the emulator pull-ups. Each line still sees a compensated 470 kΩ / 470 kΩ sense
  divider (about 5.75 µA at 5.4 V), the idle drain, switch leakage, ESD and capacitance. Budget 10 µA total instrument
  input current per line including the divider and 35 pF including routing. Check both at voltage and temperature.
  Put [TMUX1511](https://www.ti.com/lit/ds/symlink/tmux1511.pdf) switches on the **divided** sense nodes to
  disconnect unpowered receivers and ADCs. Even 5.5 V halves to 2.75 V. TI SCDS390B pp4,6 allows 3.6 V off-supply
  and specifies up to 2 µA leakage with the far side grounded. Include divider compensation and switch capacitance
  in the timing test. Match the two divider RC constants, counting the input parasitics in the lower leg.

The user supplies bounds on each existing pull-up to the same rail, including tolerance, bus capacitance and
device sink capability. Explicitly declare an absent pull-up as open. Refuse unknown loads or foreign pull-up
rails. A high idle line alone gives no resistance estimate. For **auto**, test off, 4.7 kΩ, then 2.2 kΩ separately
on each wire, taking the weakest passing choice that the user permits. Budget ±1% including switch resistance.
Apply the same checks to a fixed choice. Never probe with an extra pull-up before permission.

1. Combine the existing and selected resistances in parallel. At the lowest resistance require
   `Vmax / Rmin + 20 µA` within the weakest sink rating. Cap this at 2 mA through 2 V and 3 mA above.
   Allow 20 µA total leakage in either direction, including the target. Reject off with no pull-up.
2. With the highest resistance and total capacitance check the rise from 30% to 70%. The ideal time is
   `0.8473 R C`. With leakage use `x = 0.99 − 20 µA × R / Vmin` for the final high as a fraction of the rail.
   Require `x > 0.7` and `R C ln((x − 0.3)/(x − 0.7)) ≤ 300 ns`. Check the 20 ns minimum rise at minimum
   R and C with leakage aiding the pull-up. Verify both edges, spike filtering and sample timing on the fitted bus.
3. Example with conservative 1.70–5.40 V corners and 100 pF total, no external resistors. At 4,747 Ω the
   estimate is 473 ns. At 2,222 Ω it is 205 ns. The latter draws at most 2.50 mA at 5.4 V and 0.94 mA at 2 V
   with 2,178 Ω. Select 2.2 kΩ. With existing 4.7 kΩ ±1% and 60 pF, off gives 284 ns. Adding 2.2 kΩ
   would exceed 3 mA at the high corner.

[NXP UM10204 Rev 7.0](https://www.nxp.com/docs/en/user-guide/UM10204.pdf), Tables 10–11 and §7.1, gives the
Fast-mode levels, 0.4 V at 3 mA above 2 V or 0.2 × supply at 2 mA below or at 2 V, and the rise-time model.
This is a per-bus estimate. The whole probe's capacitance includes more than a single I2C pin.

### Classic CAN, 125 kbit/s target

Power a [TCAN1042H](https://www.ti.com/lit/ds/symlink/tcan1042h.pdf) (5 V only) from C1's protected rail
`VC`. Admit 4.85–5.15 V at setup. Require a 100 mA target allowance including sensing and pull-ups.
TI SLLSES7D pp8–9 specifies 4.5–5.5 V operation and at most 80 mA dominant into 50 Ω under the stated test.
The budget excludes shorts. Trip the feed on overcurrent.

- Pull STB and TXD up to `VC` locally. Separate open-drain gates must actively pull STB low for normal mode
  and TXD low for dominant. Idle is recessive. Their low/high input limits are 0.8/2 V. RXD gives ≤0.4 V
  low or ≥4 V high at 2 mA. Divide by two and compare against 1.1 V on the instrument side through the same
  protected sense arrangement as L1. Use lower divider resistance for RXD (10 kΩ per leg). See pp9–10,
  Tables 9-4 and 9-5.
- Define `d = CANH − CANL`. Restrict each bus pin to −5…+10 V relative to GND_I on this bench. Within
  ±20 V common mode the normal receiver reports recessive for d ≤0.5 V and dominant for d ≥0.9 V. Treat
  the gap as indeterminate (p11). At the driver, dominant d is 1.5–3 V into 50–65 Ω, CANH 2.75–4.5 V
  and CANL 0.5–2.25 V. Recessive d is −120…+12 mV into 60 Ω (p10, DC test loads).
- One normally open two-pole relay separates **both** bus wires. A second adds 120 Ω ±1% across the pair
  behind it only for an explicitly permitted end node. Use off at a tap, two end resistors total (60 Ω nominal
  in parallel, p27). No external pulls or idle bias. Use a private, quiescent test bus that tolerates losing
  the termination on a fault. Confirm termination count with power off before granting the mode.
- Candidate [Omron G6K-2F DC3](https://components.omron.com/us-en/system/files/2026-05/datasheet_pdf/K106-E1.pdf)
  non-latching relays (K106-E1-16 p3) have 100 mΩ initial contact resistance maximum and 3 ms maximum
  operate and release times under test conditions. Even 0.2 Ω total in series with 60 Ω costs about 5 mV
  at 1.5 V. Budget 10 ms per change including bounce and coil clamp effects. Verify with the actual drivers.
  Drop TXD drive and force standby electronically on a fault, before waiting for contacts to open.

## USB and power

Keep J1 shield, CC, USB protection, VBUS, the input fuse and converter primary on `GND_USB`. The only
crossings are the data isolator and isolated converter. Keep copper, mounting hardware and cable shields
from joining the grounds. The secondary makes `3V3_I` referenced to `GND_I` for both controllers, flash,
lights, logic and slot. Derive the relay coils' regulated 3 V there too. `VI` and `VC` share that return
but come only from their respective targets. There is no secondary USB 5 V feed to either target.

- [RP2350 RP-008373-DS-4](https://pip-assets.raspberrypi.com/categories/1214-rp2350/documents/RP-008373-DS-4-rp2350-datasheet.pdf?disposition=inline)
  Table 2 specifies a full-speed device. The [ISOUSB111](https://www.ti.com/lit/ds/symlink/isousb111.pdf)
  supports the [12 Mbps link](parts.md#controller-pins) directly (TI SLLSFC6E pp1,5,9 and Fig 8-3).
  Use VBUS1 at 4.25–5.5 V and its internal regulator upstream. Tie VBUS2 and V3P3V2 to `3V3_I`
  (allowed 3.0–3.6 V including ripple). Budget 16 mA each side, rounding up the larger full-speed
  active maximum of 15.3 mA with 50 pF.
- Require a data-capable USB-C source advertising at least 1.5 A at 5 V. Use a host-side 3.3 V regulator
  and [TUSB320LAI](https://www.ti.com/lit/ds/symlink/tusb320lai.pdf) in sink GPIO mode (TI SLLSEQ8D
  p4 and Table 3). Only enable the converter for stable attached OUT1/OUT2 = LH or LL. Default current,
  detach or downgrade keeps it off or trips it. Replace the [first board's F1](parts.md) and qualify a
  fused, soft-start input switch limiting the converter branch to 1.0–1.25 A, with 25 mA separately
  reserved for upstream electronics including the isolator. Even the upper limit totals 1.275 A.
  Check effective VBUS capacitance below 10 µF at attach including reflected load (SLLSFC6E p19),
  inrush, suspend, disconnect and re-enumeration before claiming USB compliance.
- [Traco Power THM 3-0510](https://www.tracopower.com/sites/default/files/products/datasheets/thm3_datasheet.pdf),
  rev October 8, 2026 pp1–3, lists isolated 4.5–9 V in, 3.3 V at 1 A out and **81% typical** efficiency.
  Use the lower 3 W series rating. Require 4.5–5.5 V after input losses, supervise `3V3_I` at 3.15–3.45 V
  including transients and assume 70% efficiency for planning. Available output is the least of
  4.5 V × 1 A × 0.70, 3.15 V × 1 A and 3 W, hence **3 W**.

| Secondary load including local conversion losses | Assumed current at `3V3_I` |
|---|---:|
| Main RP2350B, core converter, flash and clock | 100 mA |
| I/O RP2350B, core converter and flash | 60 mA |
| U41 and current-limited lights | 90 mA |
| Two relay coils and linear regulator (33 mA each ±10% at 23 °C, K106-E1-16 p3) | 100 mA |
| Isolator side 2 | 16 mA |
| Comparators, switches, watchdogs, interlock and misc. | 44 mA |
| Unknown daughterboard, including its own regulators | 300 mA |
| **Total** | **710 mA** |

At 3.45 V the load is 2.450 W, leaving **0.550 W**. The converter would take 3.50 W (1.05 W loss),
or 0.778 A at 4.5 V. With the upstream 25 mA that is 0.803 A. Budget at most 45 mW of coil regulator loss inside
the relay row (0.45 V × 100 mA). Measure peak and sustained currents, efficiency and temperature, including
startup. Reject a daughterboard over its allowance until the supply is requalified.

**This is functional isolation on a low-voltage bench.** A USB logic analyzer clipped to target ground can
close the path back to the computer. So can the [Icepi Zero](daughterboard.md#icepi-zero-stand-in) through
its own USB and the adapter ground, even with header power pins 1, 2, 4 and 17 open. Disconnect each bypass
or separately isolate its data and power. Check debug leads and grounded scopes too. Verify ground separation
with all cables fitted. No system working-voltage or personnel protection rating is implied.

## Request and reply

The main RP owns USB, loading, permission and the arm pulse. Move the old per-line selects to the
I/O RP, freeing [main GPIO27–30](../firmware/core/pins.h) for a private PIO SPI link (CS, clock, MOSI,
MISO, main as master). Keep GPIO42/43 for buffered latch and lock-out readback and 46/47 for ARM and
ARM_CLK. Reuse the old group select GPIO31 for final confirmation and the old two-way select GPIO41
alongside GPIO44 to measure the two protected rails.
No spare main GPIO is assumed. Only the I/O RP configures the front end.

**Permission lasts one run.** Default deny. While stopped the user specifies exact allowed modes, target
profiles and allowed pull-ups per wire. After loading, with ARM low, the main RP computes the safe choices
above, intersects them with the grant and installs the result. The I/O RP echoes it before requests open.
Start the program with target paths off. A change or revocation first disarms. The emulator cannot write
this link or issue individual switch commands. The mode describes a timing budget. The program and clock
still determine the waveform, so use only programs trusted to meet that budget.

| Mode byte (hex) | Requested operation |
|---|---|
| 10 | I2C 400 kHz, automatic within the approved choices per wire |
| 11, 12, 13 | I2C 400 kHz, both pulls off, both 4.7 kΩ, or both 2.2 kΩ respectively, subject to both wire masks |
| 20, 21 | Classic CAN 125 kbit/s, tap or terminated end respectively |

- **Program to I/O RP.** Reserve `UIO4` (request high), `UIO5` (clock) and `UIO6` (data) for one
  engine, with external pull-downs, no target traces and no grouped enables. Start all low. Raise request,
  clock exactly four bytes MSB first, sample rising edges, change data on falling edges, then return all low.
  Use 100 kHz, at least 2 µs setup and hold. Bytes are `A6 sequence mode CRC`, hex. CRC-8 covers preceding
  bytes, polynomial 07, initial 00, no reflection or final XOR. Start at sequence 1, increment on success,
  stop before wrap. No overlap or retry. Allow 1 ms total and 50 µs between edges, then 100 ms for setup.
  An unexpected clock, wrong length, extra frame while busy or wrong sequence fails the run. The I/O RP
  validates the entire frame and checks the installed masks before staging anything.
- **I/O RP to program.** During run only, `UI4` is READY and `UI3` ERROR. Both low means idle or busy,
  10 means this request succeeded, 01 a latched failure. Treat 11 or no answer as failure. Starting a request
  asynchronously drops READY and blocks drive. Keep both sink commands released and observe READY low
  before accepting a fresh high. Hold the answer until the next request or disarm. Hardware gates READY
  with actual drive permission. A program must stop on ERROR, loss of READY during a transfer or timeout.
- **Main to I/O RP and back.** Use SPI mode 0 at 1 MHz, one eight-byte packet per select, MSB first,
  `type run sequence a b c counter CRC` with the same CRC. INSTALL carries a six-bit mode mask in table
  order from bit 0 and two three-bit pull masks (off, weak, strong). POLL returns state (idle, checking,
  staged, connected, ready or error), mode and selected pulls or fault code, tagged with the run, sequence
  and echoed poll counter on the next exchange. Main checks the proposal against its own grant before
  raising ARM. Poll every 5 ms with a fresh counter. Reject corrupt, stale or mismatched replies immediately.
  Trip independent hardware watchdogs after 20 ms without valid exchanges. Drop ARM on USB stop, close,
  suspend or lost host keepalive (250 ms budget). CRC detects errors. Authority comes from the separate link.

### Why other traffic is safe

Use a hardware mux for `UI1–4`. Reset or load selects the main RP, inhibits the request decoder, clears
partial frames and disconnects replies. This preserves `UI0` data, `UI1` checksum selection, `UI2/3` bank,
`UI5/6` straps and `UI7` load. At run, break before connecting the receivers and status pins. Only start
decoding after all three request wires have been low for 50 µs. Time out if they fail to idle within 1 ms.
Leave the [result path](schematics.md#results-from-the-emulator) untouched, including all eight
checksum/result bits on `UO0–7` and the `UIO7` strobe. The
[light stream](../firmware/README.md#light-frame) on `UO3` cannot select a mode. Neither the decoder nor a
reply touches those nine lines. Programs must preserve the reserved bits when writing a whole port.

With the Icepi adapter use header 18 (run) and 22 (reset) as mandatory hardware interlocks with the bypass
jumpers removed. Its USB host must release `UI1–4` through `host_mask` while running, including READY on
header 7 and ERROR on 5. Before switching the mux to status and bus inputs, use the main RP's input drivers
to send test patterns with ARM low. Check the program's echo on the result port and refuse a failed or missing echo.
Keep the main loader disconnected in adapter mode. The Icepi has its own loader and clock.

## Hardware interlock

Retain the [asynchronous lock-out](parts.md#the-lock-out). Freeze the selected path and settings while armed.
A hardware decoder accepts exactly one fitted path, checks the corresponding independent voltage window
and rejects conflicting enables. A change to the selection while live trips the latch. Feed the two controller
reset monitors, overcurrent trips and watchdogs directly into this logic. On the slot use `RST_N` and `UI7`
for reset and loading. Also require the adapter reset released and run high when fitted.

```text
OUT_OK = power good AND both controllers healthy AND ARM AND reset released
         AND run valid AND NOT loading AND NOT requesting AND valid selection AND selected voltage good
OUT_EN = latch set only by a new main ARM_CLK edge, asynchronously cleared by loss of OUT_OK
connect = OUT_OK AND OUT_EN AND decoded path
drive = connect AND final confirmation
```

Use external off-state pulls, a supervisor and two [SN74LVC1G74](https://www.ti.com/lit/ds/symlink/sn74lvc1g74.pdf)
flip-flops with presets tied inactive (TI SCES794G Table 8-1). The first holds OUT_EN. The second takes a
fresh confirmation pulse from the main RP with both commands released and clears asynchronously on loss of
connect. Use connect to gate pulls, relays, standby release and receive. Only drive can pass a sink command
or assert READY. Neither flip-flop can be set by the I/O RP. Buffer all monitors one way.
A normal request keeps the run's allowed modes. A fault invalidates the entire run.
Require ARM low and a fresh handshake before admitting another edge. A stuck-high command,
a queued request or a recovered supply cannot restart a bus.

Use a [TLV6700](https://www.ti.com/lit/ds/symlink/tlv6700.pdf) per protected rail with separate dividers
and a bleed so an open contact reads low. TI SNVSAV2B pp5–6 gives rising thresholds of 396–404 mV and
falling thresholds of 387–400 mV. Multiply by the divider ratios, allowing ±0.3% effective ratio error
including bias and tolerance. These are calculated static limits, rounded outwards.

| Rail | UV / OV ratios | Lowest falling UV trip | Highest rising OV trip | Setup band after 50 ms stable |
|---|---|---:|---:|---|
| VI | 4.42 / 13.25 | 1.705 V | 5.370 V | 1.80–5.10 V |
| VC | 11.75 / 13.50 | 4.533 V | 5.471 V | 4.85–5.15 V |

Require the entire calibrated ADC uncertainty interval to fit the setup band and the user's narrower limits.
This can exclude a nominal 1.8 V target near the lower edge.
Recheck under load and every poll, dropping ARM on any failure. Hardware cuts off independently at the window.
Sense L1 overvoltage before the feed drop, undervoltage after it. Protect VC against overvoltage even in standby.
The 18/29 µs comparator delays at 5 V with 10 mV overdrive are nominal. Measure cutoff time at the actual rail
and bound supply slew and transients before relying on these margins.

### One permitted change

1. Grant auto I2C and CAN tap for the same run. After `A6 01 10 50` succeeds, finish the I2C STOP, release
   both sinks, then send `A6 02 20 FF`. The request edge clears the latch even if the packet never finishes.
2. Main drops ARM. Verify READY, OUT_EN and old switch enables low, pulls open and relay release settled.
   Keep both commands low throughout setup. Reject a stuck command or failed readback.
3. Check frame, grant, fitted block and stable VC. Stage CAN with termination open, TXD recessive and standby
   asserted. Read back the selection. Main checks the matching run, sequence, mode, settings and voltage.
4. Main raises ARM, verifies OUT_OK and pulses ARM_CLK once. Connect the pair, keep TXD gated, wait for
   relay settling, leave standby and check loaded VC, idle RXD and actual enable levels. Sense driver outputs
   and relay coil current independently of the requested settings. Check for welded contacts in the fixture.
   For I2C this phase connects the approved pulls and requires both lines idle high.
5. Only after those checks does the main RP pulse GPIO31 to raise READY and allow direct pin traffic. If VC falls
   through the hardware threshold during a dominant bit, OUT_OK falls. Hardware masks TXD, asserts standby, drops both
   coils, disconnects receive and clears READY and OUT_EN, even with `UIO3` and the I/O RP's select stuck high.

### Faults and recovery

**Off** in every row means both sinks, both pull banks, all bus returns and TXD disabled, standby asserted,
CAN pair and termination relays de-energized, READY low. Only passive protection, sense and status remain.
Cancel the run and invalidate permissions. Report ERROR when the return mux is available and retain the
reason for the host. Reset or loss of power can destroy that reason, so report RESET on the next boot.

| Event | Host status, all paths off | Required before a new grant |
|---|---|---|
| Unknown mode / known but disallowed, including termination | UNKNOWN / DENIED | Use a defined mode / obtain user permission |
| Missing block, wrong revision, bad record or strap | NO_HW / WRONG_HW | Fit and verify the matching hardware |
| Bad frame, CRC, order, duplicate, command before release | BAD_REQUEST | Correct sender and start from idle |
| Incomplete message, setup deadline, watchdog, host gone | TIMEOUT | Restore links and check both controllers |
| Power-up, brownout, reset, load, run lost or stop | RESET / LOADING / STOPPED | Finish reset and verified load, check run and input ownership |
| Missing rail, undervoltage or overvoltage, including under load | NO_TARGET / RANGE | Restore supply, measure again for 50 ms |
| Unsafe pull combination, bus busy, failed enable feedback or overcurrent | LOAD / BUSY / FAULT | Correct wiring, loading or hardware and recheck idle |

Every recovery requires a new user-authorized run, a fresh request and another main arm pulse.

## Safety review before layout

| [First-version rule](concept.md#safety-rules) | Hardware to keep or add |
|---|---|
| 1. Off at startup, reset and load | Supervisor, reset and load directly clear the latch. Pulls keep gates off, STB high and relays open even if the emulator drives zeros. |
| 2. Measure before drive | Independent windows veto both connection and drive. Main checks the ADC before arming. A fault consumes the arm pulse. |
| 3. No back-power through signals | L1 has sinks only and pulls sourced solely from VI. C1 supplies the transceiver itself. Pull TXD and STB only to VC. Isolate divided inputs on power loss. Verify leakage and rail decay in both power orders. |
| 4. Current limit and ESD on every line | Protect both rail feeds with reverse blocking, current trips and TVS. Limit logic and CAN faults as below. Return each clamp to its own side of the barrier. |
| 5. Target powers itself | Both rail contacts are inputs only. No connection to instrument power, to one another or to VBUS. |

Use [TPD4E05U06](https://www.ti.com/lit/ds/symlink/tpd4e05u06.pdf) on logic and positive supply contacts
(TI SLVSBO7O p7, 5.5 V stand-off). The sense resistors limit input current. A logic sink shorted to 5.4 V
sees at most 5.4/99 = 55 mA, up to 0.295 W in the resistor. Specify 0.5 W after derating and trip on a
commanded low that stays high. Use [ESD2CAN24-Q1](https://www.ti.com/lit/ds/symlink/esd2can24-q1.pdf)
on CANH/L (TI SLVSFW5D p6, ±24 V stand-off). TCAN1042H limits dominant steady-state short current to
100 mA magnitude per pin in the p10 single-pin tests. Protect the separate termination branch with a
fusible resistor and thermal cutoff. Check clamp voltages, contact faults and thermal limits on the bench.
Part protection figures give no complete-board ESD or short-circuit guarantee.

Before enabling real targets, replay load checksums, all result bytes and light frames with a scope on
READY and the connectors. Expect no selections. Then replay the two requests above, measuring the dead
interval and both bus levels. Interrupt each bit, revoke permission, remove either supply, reset each
controller and hold drive high through a voltage dip. Require the fault table outcomes, including no restart
after recovery. Repeat with the analyzer and stand-in connections checked for isolation bypasses.
