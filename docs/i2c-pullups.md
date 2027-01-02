# Checking the I2C lines before starting

**First-board design, 2027-01-01, fitted to the schematic 2027-01-02 in
[#71](https://github.com/2AMLogic/workbench-io/issues/71). Calculations and simulation only.** Nothing here is routed, built or
measured. The circuit below is now on the `pullups` sheet of [the main board](../hardware/main-board/pullups.kicad_sch),
[checked](../hardware/check_safety.py) net by net, and the controller runs the sequence in
[`core/sense.c`](../firmware/core/sense.c). [What #71 fitted](#what-71-fitted) lists where the schematic differs from this text and
what remains to be routed. This study for
[#70](https://github.com/2AMLogic/workbench-io/issues/70) gives [#71](https://github.com/2AMLogic/workbench-io/issues/71)
a circuit, startup policy and load budgets to verify. It assumes the same emulator signals as
[`8095fecf`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/tree/8095fecfdb23d6aa564e96ae9c09ef3f31c05885)
in `firmware/emulator.sha`.

Use a **separate bidirectional I2C buffer**. A pass transistor lets the emulator pull-up feed a low on the
target. A repeater senses the low and sinks current locally on the other side. Each target line can then
use its own pull alone, or add 2.32 kΩ or 1.82 kΩ. Qualify both lines before committing either setting.

## What #71 fitted

Sheet `pullups` of [the schematic](../hardware/generate_schematics.py), [exact nets](../hardware/exact_nets.txt) and
[`check_safety.py`](../hardware/check_safety.py), which works the interlocks out from the gates it finds (`i2c_branch`).

* **Relays.** K1 to K3 are Omron G6K-2F DC5, drawn with KiCad's IEC pin numbers: A1/A2 the coil, **11 and 21 the commons**
  (Omron terminals 3 and 6), 12 and 22 closed at rest (2 and 7), 14 and 24 closed with the coil on (4 and 5), from the top view in
  K106-E1-11 p6. K1: the commons are the connector pins `T_SCL` and `T_SDA`, at rest on the old path `T_UIO2` and `T_UIO3`, energized
  on the 120 Ω to the sense node. K2: the commons are the emulator lines, at rest on U29, energized on the repeater's B side. K3: 11 is
  `VT` and 14 `VT_P`; its second contact returns 3.3 V to `K3_SENSE`. The coils take host 5 V through Q4-Q6 (DMG2302UK) from `Q_OUT`
  with BAT54 flyback diodes (anode 1, cathode 3, DS11005 p1).
* **The gates.** The conditions of "Hardware interlocks and startup" are fitted as U49-U57 and U66: four SN74LV21A
  ([SCES340F](https://www.ti.com/lit/ds/symlink/sn74lv21a.pdf) p3; TI makes no LVC version), two 74LVC11, a 74LVC08, a 74LVC00, a
  74LVC02 and a 74LVC04. `check_safety.py` compares their truth table, worked from the netlist, with the rules over every combination
  of the requests, Q, OUT_EN and I2C mode. `EN_*_W/S = Q ∧ OUT_EN ∧ VALID ∧ request`,
  `EN_SCL_H = Q ∧ HOLD ∧ ¬LINK ∧ ¬(SCL_DOWN ∨ SCL_UP)`, `EN_SCL_D/U = Q ∧ ¬OUT_EN ∧ request ∧ no other probe request`,
  `EN_SDA_D/U = EN_SCL_H ∧ ¬OUT_EN ∧ request ∧ ¬the other SDA request`,
  `REP_EN = Q ∧ OUT_EN ∧ LINK ∧ VALID ∧ ¬TESTS ∧ ¬HOLD`, `U9_D = ¬I2C_MODE ∨ (Q ∧ VALID ∧ ¬TESTS)`,
  `TW_SEL = SEL_TW ∧ ¬I2C_MODE`, `~CLR_Q = OUT_OK ∧ I2C_MODE`. So one probe at most is on, and no request can put a load on SDA
  unless the SCL hold is switched on.
* **Q (U47, SN74LVC1G74)** is clocked by P01 and cleared unless OUT_OK and I2C mode are both high. HOST_OK comes from U59
  (TPS3808G33 on 3.3 V) and U60 (TPS3808G50 on host 5 V) with a 10 kΩ pull-up, and U48 (a second SN74LVC07A) lets HOST_OK or
  PRAC_OFF pull `OUT_OK` low. `OUT_EN_N` is U9's `~Q`.
* **Sensing.** U61 ADS1115 (0x48) and U62 TCA9539 (0x74) on GPIO31 and GPIO35 (`I2C_SCL`, `I2C_SDA`), 4.7 kΩ to 3.3 V.
  `SEL_UIO47` and `RXOE_UIO47` moved from U1 to P10 and P11. The T tap (49.9 kΩ over 49.9 kΩ) and the two A taps (49.9 kΩ
  over 24.9 kΩ) go through U39 channels 2 to 4. U63 and U64 hold each line's four loads, U65 the 330 Ω hold. U62's pins follow the
  PW drawing in SCPS202C pp3-4, which is **not** the TCA9535's.
* **Controller.** [`core/sense.c`](../firmware/core/sense.c) talks to both chips and holds `sense_line()`, this document's
  `resistance()`, `consistent()`, `bands()` and `classify()`, in C. [`core/session.c`](../firmware/core/session.c) runs the sequence:
  - It first requires a **calibration record** (gain and offset of T, SCL and SDA with a CRC) from the last flash sector, and refuses
    with `i2c_calibration` without one. **No tool writes the record yet**, so a real board refuses every I2C run until that is made.
  - `VT_SENSE` must agree with T (within 4% plus the 75 mV F2 can drop) before any probe. U5 keeps the outputs off above 5.36 V, so the
    5.42 V refusal cannot be reached: the top of the window is U5's.
  - SCL is probed twice and decided first. The hold must then give a valid low **at J3**, worked out from the reading at A and the
    lowest pull SCL may have. SCL stays held through both SDA passes and the commit.
  - Each line must get the same setting from both passes with the T read before and after them. A reading may take 3 ms and the whole
    sequence 100 ms from closing the relays to arming, both by elapsed time. A 200 ms watchdog resets the controller on a hang, which
    drops ARM.
  - `OUT_EN` and `OUT_OK` are read again immediately before the clock starts. During the run Q and T are checked every 10 ms: a
    setting that is no longer safe at the present T stops the run (`i2c_supply`), as does a lost latch or sensing bus (`i2c_sense`).

  The simulated board ([`test/board_model.c`](../firmware/test/board_model.c)) models both chips by register and by bus time, the
  gates, the relays and the divider equation. The bit-banged bus in [`core/i2c_bus.c`](../firmware/core/i2c_bus.c) has
  its own test, [`test/test_bus.c`](../firmware/test/test_bus.c), against slaves that follow each edge. It resets the controller at every
  pin change of a transfer and requires the next one to free SDA and clear the expander. Simulation only.
* **SWD values.** R123/R124 are 221 Ω, R89/R90 2.49 kΩ ±0.1% and R25 5.6 kΩ, as [proposed below](#swd). [`two_way_path.py`](../hardware/sim/two_way_path.py) uses
  them with the relay contacts, and takes its I2C rows from `pullup_study.py`.
* **Layout.** The [placement generator](layout.md#i2c-placement) includes the complete branch. The saved routing,
  board, DRC results and fabrication outputs still describe the previous circuit. Do not use them for fabrication.

## Repeat the experiment

From the repository root with Python 3 and ngspice (tested with 47), leave the environment overrides in
[`two_way_path.py`](../hardware/sim/two_way_path.py) unset. `JOBS` controls parallelism.

```sh
python3 -m unittest discover -s hardware -p test_i2c_pullups.py
JOBS=8 python3 hardware/sim/pullup_study.py --check
```

[The runner](../hardware/sim/pullup_study.py) checks the old DC results, then runs the proposed sensing
examples, [electrical bounds](../hardware/sim/i2c_pullups.py), I2C transients and SWD sweep. A missing or
non-finite measurement fails even if ngspice returns success.

### Why switching just the 2.7 kΩ pair fails

On `112ba02`, U24 enables R89/R90 with U29. Even if U24 is held off, each low still sees D4 and
R26/R27 through U29 and R123/R124. Use the present `od_reply` deck with its driver replaced by a
0.4 V clamp at J3, read the DC clamp current and retain the 100 kΩ shunt. Here `T_VT = VT = 5.42 V`,
U3 is 3.375 V, VTH is 0.4 V and β is 0.10 A/V². Use 267.3 Ω, 2178 Ω and 2697.3 Ω plus 112 Ω buffer resistance.

| Old sources | External pull to J3 pin 1 | mA per low line |
|---|---:|---:|
| Both | Open | 2.866 |
| Both | 39 kΩ | 2.995 |
| Both | 36 kΩ | 3.006 |
| Both | 10 kΩ | 3.368 |
| Emulator only | Open | 1.079 |

## Circuit for the next schematic

`T` below means `T_VT` at J3.1. Only `VT`, downstream of F2, feeds the target-side circuitry.
Retain the common ground and U34 at J3. The diagram shows one channel, repeated for SCL and SDA.

```
 J3.7 or .9 ──┬── K1 common ── NC ── old T_UIO2 or T_UIO3 including R98/R101, U10/U26,
              U34         │          R89/R90 and U29 through R123/R124
                          NO
                           └─ 120 Ω ─ A ─────── TCA9517A ────── B ── NO ─┐
                                      ├─ sense divider          └─ 82 kΩ to GND
                                      ├─ switched pulls                   K2 common ── UIO2 or UIO3
                                      └─ test loads             U29 ─ NC ─┘             D4, R26/R27 stay here
```

* **K1 and K2** are non-latching [G6K-2F DC5](https://omronfs.omron.com/en_US/ecb/products/pdf/en-g6k.pdf#page=6)
  relays (Omron K106-E1-11 pp2–3,6). Top view, SCL uses common 3, NC 2, NO 4. SDA uses common 6,
  NC 7, NO 5. K2 cuts only the U29.3/4 stubs. U43, U42, D4, the buffers and R25 stay on the emulator
  nets J2.30/31. Put the 82 kΩ ±1% bleeds on the repeater B pins. In I2C both ends of U29 are disconnected,
  `SEL_TW` is inhibited, the U20/U25 pulls are off, GPIO26 is high impedance and U10/U26 are disabled.
* **Repeater** [TCA9517A DGK](https://www.ti.com/lit/ds/symlink/tca9517a.pdf#page=4)
  (SCPS245E pp1,4–5,7,12,16,18). A supply pin 1 to VT, B supply 8 to U3, 100 nF at each, ground 4.
  A pins 2/3, B pins 7/6, SCL first. Both SCL and SDA work in both directions. Pin 5 is active high,
  with an internal pull-up. Drive it from the gated link signal with 4.7 kΩ to ground (30 µA gives
  0.141 V). The A range is 0.9–5.5 V, B 2.7–5.5 V. The part permits A above B. Keep other offset buffers
  off B. Its buffered low reaches 0.60 V. The emulator itself must pull B below 0.4 V.
* **Switches** use one [TMUX1511PW](https://www.ti.com/lit/ds/symlink/tmux1511.pdf#page=3)
  per line and one channel of a third for holding SCL (SCDS390B pp3–4,6–7). Connect S1–4 (2,5,9,12) to A.
  From D1–4 (3,6,8,11) go through separate 0.1% resistors to the destinations below. Selects
  1,4,10,13 are high true. Each has a 4.7 kΩ pull-down. Ground 7, supply 14 to H with 100 nF.
  Ground unused selects. Use 330 Ω ±1% to ground for SCL hold on the third switch's channel 1.

| Channel | Resistor | Other end | Allowed while |
|---|---:|---|---|
| 1 | 2.32 kΩ | `VT_P` | Armed, weak |
| 2 | 1.82 kΩ | `VT_P` | Armed, strong |
| 3 | 2.21 kΩ | Ground | Testing down |
| 4 | 8.20 kΩ | `VT_P` | Testing up |

**Power sequencing matters.** The TMUX passes up to twice its supply, at most 5.5 V, but with power
absent only 3.6 V is specified. Use a third G6K, K3, to connect VT to `VT_P` (3 to 4, NC open, 100 kΩ
bleed on `VT_P`). Use 6 to 5 to return 3.3 V to a contact indication with a 10 kΩ pull-down. This checks
actuation of K3 only. All three coils take host 5 V on 1, switched ground on 8. Give each a flyback diode
(cathode to 5 V) and a [DMG2302UK](https://www.diodes.com/assets/Datasheets/DMG2302UK.pdf)
low-side switch with 10 kΩ gate pull-down (DS38439 Rev 2-2 pp1–2). Allow about 63 mA total at nominal
5 V, up to 78 mA at 5.5 V and −10% coil resistance. Check the USB budget and relay fit in #71.

Feed H from host 5 V through 33 Ω and a BAT54 with a local reservoir of at least 5 µF **effective**.
C77 and C93 share this load. See the [bias and inrush estimates](parts.md#host-supply-and-relay-release).
The diode blocks discharge into the host. Budget 0.35 mA discharge including three switches at 70 µA
each. Starting at 4.55 V less 0.4 V and the resistor drop, H stays above 2.75 V for over 19 ms.
Require **all contacts open on the NO side within 10 ms** of losing power including supervisor, flyback
and bounce, leaving time to discharge A and `VT_P`. The relay's 3 ms initial release spec alone does
not prove this. Measure the interval, dry-contact resistance and bounce before relying on the design.
[Diodes DS11005 Rev 35-2 p2](https://www.diodes.com/assets/Datasheets/ds11005.pdf#page=2)
gives 0.4 V at 10 mA and 2 µA reverse leakage at 25 V, 25 °C. H powers switch logic only.

### How U1 gets the readings and controls

All 48 GPIOs are used. Keep GPIO44 and U39 channel 1 for slow `VT_SENSE`. U42's taps go to the
light controller on the wrong side for this measurement. Make GPIO31/35 (U1.39/44) a private software-driven open-drain
SDA/SCL pair at 100 kHz, with 4.7 kΩ to U3. Move **both** previous functions as shown below. The new
bus has no connection to J3's I2C. Power both devices from U3 and bypass each with 100 nF.

* [ADS1115 DGS](https://www.ti.com/lit/ds/symlink/ads1115.pdf#page=3), SBAS444E pp3–5,14,18,20.
  Pins 8/3 supply/ground, 9/10 SDA/SCL, ADDR 1 grounded (0x48), poll status, leave 2 open and ground 7.
  Use 0.1% dividers, 49.9 kΩ over 49.9 kΩ on T and **49.9 kΩ over 24.9 kΩ** on each A line.
  Route their midpoints through U39 S2/D2, S3/D3, S4/D4 to AIN0/1/2 (4/5/6), selects tied to U3.
  The T tap before F2 is sense only, at most 55 µA. Even at 5.5 V each midpoint is below 2.76 V.
  U39 isolates the ADC with U3 down
  (2 µA per switch powered off). Use the existing [U39 pinout](schematics.md#symbols-against-the-datasheets-2026-12-28).
* [TCA9539 PW](https://www.ti.com/lit/ds/symlink/tca9539.pdf#page=3), SCPS202C pp3–4,21–23.
  Pins 24/12 supply/ground, 23/22 SDA/SCL, A0/A1 (21/2) grounded (0x74), INT 1 unused.
  Reset 3 from the host supervisors below. Ports start as inputs. Use 8.2 kΩ pull-downs on requests,
  retain the existing 10 kΩ pull-up on RXOE. Write inactive output values before changing direction.

| Expander | Assignment |
|---|---|
| P00, P01, P02, P03 | I2C mode, qualification clock, link request, SCL hold |
| P04, P05, P06, P07 | SCL weak, SCL strong, SDA weak, SDA strong |
| P10, P11 | `SEL_UIO47` to U16–19, active low `RXOE_UIO47` to U27 |
| P12, P13, P14, P15 | SCL down, SCL up, SDA down, SDA up |
| P16, P17 | Buffered qualification latch Q and combined K3 / emulator idle indication, inputs only |

Feed P16 through a dedicated logic buffer and 2.2 kΩ so a misconfigured port cannot drive Q.
Feed P17 through 2.2 kΩ from the AND of K3 indication, U42.6 and U42.4. This reuses the buffered
emulator taps to check for release **before** enabling the repeater. P17 follows data once linked.
Keep it out of the enable logic.

### Hardware interlocks and startup

Keep [the existing lock-out](schematics.md#how-each-safety-rule-is-met), including R194/R195,
U40 and the direct U1 ARM and ARM_CLK pins. Add two [TPS3808](https://www.ti.com/lit/ds/symlink/tps3808.pdf)
supervisors G33 and G50 on 3.3 V sensing U3 and host 5 V (SBVS050N pp3–7, CT open). Wire their
open-drain resets together with 10 kΩ to U3 as HOST_OK. Thresholds are 3.07 V ±1.5% and 4.65 V ±2%.
This can refuse a marginal USB supply. Do not reuse U40's output, which also follows `TW_EN`.

Implement these conditions in 3.3 V logic. Q is a second [SN74LVC1G74](https://www.ti.com/lit/ds/symlink/sn74lvc1g74.pdf#page=4)
like U9 (SCES794G pp4,10), D and PRE high. Keep clock inputs pulled low. The port bits are requests only.

* Add two open-drain stages like U6 (another SN74LVC07APW, SCAS595W p4, supply 14, ground 7).
  Connect HOST_OK and PRAC_OFF to 1 and 3, outputs 2 and 4 to OUT_OK, ground unused inputs.
  Either low vetoes OUT_OK. U1 still sees the complete interlock on GPIO43 through R194.
* U9's active-low clear stays on OUT_OK_B. Drive Q's clear with `OUT_OK_B AND I2C_MODE`.
  P01 clocks Q. Q drives the relay gates. U9 still needs a separate rising edge on ARM_CLK.
  In I2C mode feed U9 D from Q AND valid settings AND all four test requests low.
  For other modes keep D high. Mask the original `SEL_TW` at **both** U6 and U24 with inverted I2C mode.
* Test channels require Q high, OUT_EN low, and exactly one of P12–15 high. SCL hold requires Q and P03 high,
  P02 low (link disconnected) and both SCL tests off. Operating channels require Q AND OUT_EN AND
  valid settings. Decode each pair as 00 off, 10 weak, 01 strong. Any 11 disables both pairs and link.
  Enable the repeater only with Q, OUT_EN and P02 high, valid settings and all hold and test requests low.
* U5 forces OUT_OK low on undervoltage or overvoltage, U6 on ARM low, reset or missing stand-in permission,
  U7 during loading. Asynchronous clear drops electronic enables immediately after detection, before relay
  release. Returning voltage cannot set either latch. [TLV6700 SNVSAV2B p6](https://www.ti.com/lit/ds/symlink/tlv6700.pdf#page=6)
  gives typical 18/29 µs delays. This is not instantaneous fault protection.

Use the following sequence on a **private, quiescent** bus. Testing can move a line. Exclude other
controllers, hot plugging, active pull-ups and targets that cannot tolerate these probes.

1. Lower ARM, clear requests, verify readback and wait for relay release. Keep GPIO26 floating and every
   transmitter, receiver and analog select inactive. End practice and load with UI7 high. Stop the engine
   before its first instruction with both I2C outputs released. Respect the 30 ms supervisor wait.
2. Raise ARM with ARM_CLK low. Require 50 ms continuous OUT_OK, HOST_OK and practice off. Read VT and T.
   Require the T uncertainty interval inside 1.71–5.42 V and VT consistent with F2 and the existing window.
   Pulse P01 in I2C mode, wait 10 ms for contact settling and require P16/P17 high with OUT_EN low.
3. Read both idles. Test SCL down and up one load at a time, opening each between readings. Repeat
   the SCL measurements and reject a bad result. Assert the 330 Ω SCL hold and verify low before
   moving SDA, so SDA testing cannot signal START. Test SDA twice with SCL held. Recheck T. Require
   stable readings within their error intervals and the same settings on both passes. On disagreement,
   timeout, bus error, stuck line, unsupported or ambiguous result, lower ARM and abandon **both**
   settings without clocking U9.
4. With SCL held low and probes open, write both selections, verify readback and pulse ARM_CLK. Require
   OUT_EN high. Let SDA rise first, remove hold, then require both A readings high and P17 high.
   Request link, wait 1 ms and recheck enables and levels before starting the clock. Observe at least
   100 ns on either side of a message when changing EN (SCPS245E p7). Never change selection mid-message.
5. Poll the rails, Q and both existing interlocks. Stop on drift outside the qualified range or any fault.
   At normal STOP drop link after idle, then lower ARM. On faults lower ARM first. Clear all requests,
   stop the clock, return pins to safe defaults and wait for relay release. Restart from step 1.

The sequence assumes U1 controls program loading and clock. The [Icepi adapter](daughterboard.md#icepi-zero-stand-in)
uses its own USB loader and clock. Remove JP1/JP2 and retain the J6 reset/run interlock. A stand-in test
requires a running program that waits with both pins released until explicitly started after step 4,
for example on a released UI bit driven by U1. Refuse if this handshake is unavailable. Icepi results
below cover the electrical path only. [The current firmware](../firmware/README.md) cannot start it.

### Trace to the [five safety rules](concept.md#safety-rules)

| Rule | Proposed enforcement |
|---|---|
| 1. Off at power-up, reset and load | Both clears above dominate clocks. Requests default inactive. In practice ARM stays low, PRAC_OFF low also clears both latches, K1–3 rest and U29 and all connector drivers stay off. U43 can connect the emulator to U41. |
| 2. Qualify voltage first | U5 remains independent of software. Even a test load needs Q after qualification. An out-of-window VT clears both latches, as do reset and loading. The new ADC narrows acceptance and cannot override U5. |
| 3. No power through signals | Host alone gives no VT, Q or link. Target alone leaves K1–3 at NC and the ADC behind U39. The repeater has high-impedance I/O with either supply absent. On loss during use, H keeps the switches within ratings while the contacts release. No host pull is wired to A. Retain D4, the tracking reference, U40 and the [existing independent-supply precautions](schematics.md#independent-supplies). |
| 4. Limit current and protect the pins | Keep U34 at J3 ahead of K1. Every A drive passes through 120 Ω ±1%. Test and operating branches add their own resistors. Keep 220 Ω at the unidirectional buffers. SWD series changes are below. |
| 5. Target powers itself | J3.1 is an input. All new pull-ups that reach J3 take power from VT through F2 and K3. U3 powers B, ADC and control. Host 5 V powers H and the coils. |

An accidental 5.42 V push-pull high against a hard low can put 45.7 mA through 118.8 Ω, plus up to
3.0 mA from a board pull into the A sink. The TCA9517A rating is 6 mA in use, 50 mA absolute per pin
(SCPS245E p5). **Do not operate into contention.** Check fault duration, resistor pulse ratings and package
current with both lines shorted before layout approval. As on the [original circuit](schematics.md#checks-2026-12-27),
do not assume protection against arbitrarily fast power collapse. The interlocks describe logic and supply paths.
Relay welding, power transients and power-down timing still need fault injection on hardware.

## Probe and decision

Assume one stationary equivalent pull per line to T (including its tolerance and any parallel pulls), or an
open circuit. A stuck low remains low under the up test. The bus must tolerate the diagnostic currents even
on a failed test. An active driver that imitates a resistor, a changing load or a pull to another rail is outside
this model. Do not scan a running bus.

Use single shots at ±4.096 V and 860 samples/s. After each change wait 200 µs (over 13 time constants
even at 100 kΩ and 145 pF including the ADC tap). Poll for a **fresh** conversion. With −10% in rate
the conversion takes 1.30 ms plus typically 25 µs to wake. Allow 3 ms per reading including register traffic,
abort on timeout and release each probe immediately. Budget 100 ms total for both passes including contact
settling, with a controller watchdog that drops ARM on a hang. Allow at most 0.662 mA sourced through
8.20 kΩ or 2.46 mA sunk through 2.21 kΩ at 5.42 V. A pre-existing short can already be overloaded.
Only use the stronger SCL hold **after** qualifying SCL. The least accepted resistance is 1.5 kΩ. Even
including an operating pull, the loaded divider with the 330 Ω hold gives under 0.25 T at J3.

Scale the calibrated ADC readings by 2 for T and by 74.8/24.9 for A. Require total indicated error
≤1% of actual plus 3 mV, including quantization, offset, settling, resistor ratio, switch leakage,
rail variation and input loading.
This is a **calibration requirement**. At ±4.096 V the ADS1115 has typical 6 MΩ common-mode and
15 MΩ differential input impedances (SBAS444E p5), significant against the divider source resistances
of 24.95 kΩ for T and 16.61 kΩ for A. Do not extrapolate the gain spec at ±2.048 V.
Refuse if calibration or load assumptions are unavailable.

For each line record idle with all four switches open, then `down` and `up` separately. With leakage
positive into A and the link off, the settled down reading obeys

```
(T - A) / (Rext + Rs) = A / Rdiv + A / (Rdown + Ron) - Ileak
Rs = 118.8…121.7 Ω including contact, Rdiv = 74.8 kΩ ±0.1%, Ron = 0…4.5 Ω
```

[`resistance()`](../hardware/sim/i2c_pullups.py) divides the smallest possible voltage difference by
the largest possible current and subtracts maximum Rs for the lower resistance bound. Reverse every
extreme for the upper bound. A nonpositive minimum current admits an open circuit. Use ±25 µA total
per segment, independently for each observation. On A budget 10 µA for the target, 10 µA for the repeater,
0.5 µA for five switches, 0.01 µA for U34 and 4.49 µA for the ADC tap, contacts and board. These extend
specified test points to the working range and require validation (SCPS245E p7, SCDS390B p6,
[SLVSBO7O p7](https://www.ti.com/lit/ds/symlink/tpd4e05u06.pdf#page=7)).
In off mode the 74.8 kΩ divider sinks at most 73 µA at 5.42 V. Residual board sourcing is budgeted
at **15 µA**, excluding the target. The repeater can still actively pull down during data.

### Voltage before the decision

K1 connects the line for 10 ms before the first reading. A floating line with +25 µA and a 99.8 kΩ
divider would reach 2.495 V, above the 2.1 V limit at T = 1.8 V. The smaller lower resistor bleeds
that current while keeping the same 49.9 kΩ between A and the tap capacitance.

For the entire probe sequence, let `M = max(T, 25 µA × 74.8 kΩ × 1.001)`. Neither the external pull
nor the up probe can source above T. At M the divider sinks at least 25 µA. Even if all leakage enters
at J3, its extra drop across Rs is at most 25 µA × 121.7 Ω. Thus [the peak bound](../hardware/sim/i2c_pullups.py)
is **M + 3.043 mV** at J3, below both T + 0.3 V and 5.5 V throughout 1.71–5.42 V. This covers open,
shorted and unsupported lines alike. It also bounds the passive RC transient starting discharged or
with each node below its limiting voltage. At A = M the tap cannot exceed its divided value of M,
so the divider draws at least its steady current. Switching in a load to ground can only lower the peak.
Check initial charge, contact bounce and switch charge injection on hardware.

[The runner](../hardware/sim/pullup_study.py) checks 68 startup transients across 17 rails with an
open circuit, 1.5 kΩ, 10 kΩ and a short with 4.7 kΩ. It starts discharged, puts +25 µA at J3 and
uses maximum divider and series resistances. After 10 ms settling it runs two passes of idle, down
and up with 3 ms per reading and 250 µs open after each probe. It checks peaks at J3 and A even
when startup would refuse the line.
At 1.8 V with no pull the simulated peak is 1.875 V.

### Checking the three readings together

Require the entire interval from each reading. A high starts at 0.7 T, a low ends at 0.3 T.
If even the highest possible up result is low, report that line held low. Otherwise require a definite
high on up. An idle low can qualify only if the resistance interval extends to infinity. A floating wire
at 1.71 V with VT at 1.635 V, 25 µA opposing leakage and worst up resistance reaches over 1.28 V.
A short at J3 stays within 0.09 V at A even with 0.662 mA and 25 µA entering Rs. Intermediate levels,
inconsistent idle or up readings and any interval crossing a setting boundary cause refusal. A floating
wire whose idle leakage gives an uncertain level may also be refused.

Require **one common path** `g = 1 / (Rext + Rs)` for idle, down and up. For probe conductance
`p` to voltage `V` (zero conductance at idle), the line voltage is

```
A = (T × g + V × p + Ileak) / (g + p + 1 / Rdiv)
```

[`consistent()`](../hardware/sim/i2c_pullups.py) fixes T at its indicated value and uses nominal resistors
and 2 Ω switches. Allow independent ±25 µA leakage and an up supply from loaded VT to T. For each
reading, require the highest modeled A to reach the bottom of its ADC interval and the lowest A to
stay below its top. These give two linear inequalities in g. Intersect all six with 0 ≤ g ≤ 1/Rs,
including g = 0 for open. An empty intersection vetoes **both** lines. Requiring a solution at nominal
values can reject a valid circuit near a tolerance limit. Use the full T and down-derived resistance
intervals for setting selection, even if the intersection is narrow.

For example, at 3.3 V an idle/down/up triplet of 3.200/0.581/2.860 V must fail. Even allowing the
full tolerance ranges, idle requires Rext + Rs below 9.90 kΩ while up requires more than 10.99 kΩ.
Each limit separately overlaps the range inferred from down.

### Simulated readings

Nominal resistors, 2 Ω switches, zero leakage and loaded F2. Voltages refer to A, before division.
The decision still includes all error bounds. Running either line through the table gives the same result.

| T (V) | External | Idle (V) | Down (V) | Up (V) | Inferred kΩ | Decision |
|---:|---|---:|---:|---:|---:|---|
| 1.8 | Absent | 0 | 0 | 1.555 | 67.124–∞ | Strong |
| 1.8 | 2 kΩ | 1.750 | 0.906 | 1.745 | 1.778–2.257 | Off |
| 3.3 | 22 kΩ | 2.547 | 0.292 | 2.969 | 17.962–28.130 | Strong |
| 3.3 | 10 kΩ | 2.907 | 0.578 | 3.045 | 8.845–11.441 | Weak |
| 3.3 | 2.2 kΩ | 3.201 | 1.587 | 3.195 | 2.022–2.396 | Off |
| 3.3 | 1.5 kΩ | 3.230 | 1.881 | 3.221 | 1.370–1.641 | Refuse |
| 3.3 | Short with 4.7 kΩ | 0 | 0 | 0.046 | Down alone admits open | Held low |
| 5.3 | 10 kΩ | 4.668 | 0.928 | 4.931 | 9.162–10.970 | Weak |
| 5.42 | 10 kΩ | 4.774 | 0.949 | 5.044 | 9.174–10.954 | Refuse at supply check |

At 3.3 V with 2.2 kΩ on SCL and 10 kΩ on SDA choose off/weak. Swap them and the selections swap.
Short SCL alone or SDA alone and neither setting commits. With the 2.2 kΩ idle/up readings above,
down readings of 1.560, 1.570, 1.590 and 1.600 V give refusal, off, off and refusal. With idle and down
both zero, 0.966 V on up is held low and 0.967 V is ambiguous. Both refuse.
At an indicated **5.42 V** the upper T bound exceeds 5.42 V. The last row shows hypothetical probe
values for comparison. Stop before probing in that case.

## Operating limits per wire

These are **electrical ranges**. To select a setting the **whole** estimated T and resistance intervals
must fit. The gaps allow refusal. The same rule applies to SCL and SDA independently.

| Actual T | Off, external kΩ | Weak, external kΩ | Strong, external kΩ |
|---|---:|---:|---:|
| 1.71–2 V | 1.5–2.3 | 3.3–13 | ≥15 including open |
| >2–3 V | 1.8–2.3 | 3.3–13 | ≥15 including open |
| >3–3.6 V | 2–2.45 | 3.3–13 | ≥15 including open |
| >3.6–5.42 V | Refuse | 6–13 | ≥15 including open |

Use [NXP UM10204 Rev 7.0 pp43–45](https://www.nxp.com/docs/en/user-guide/UM10204.pdf#page=43),
Fast-mode. Compare every line to 3 mA at 0.4 V. At T ≤2 V also require ≤2 mA at VOL = 0.2 T.
Above 2 V use VOL = 0.4 V. Receivers must see ≤0.3 of their supply for low and ≥0.7 for high.

```
Imax(V) = 25 µA + (T − V) / Rext + (T − V) / (0.999 × Rpull + 118.8 Ω)
```

Omit the last term for off. This gives no credit for the divider, switch resistance or fuse drop.
The current is greatest at the largest T and smallest Rext in each band. Even at **5.42 V with 10 kΩ**,
weak would give 2.587 mA. Strong gives 3.119 mA and crosses 3 mA between 13,095 and 13,096 Ω.

| Mode | Worst mA at 0.4 V | Worst mA at 0.2 T for T ≤2 V | Highest J3 low on send | Highest A low on reply |
|---|---:|---:|---:|---:|
| Off | 1.625 | 1.092 | 0.398 V | 0.403 V |
| Weak | 2.922 | 1.167 | 0.324 V | 0.654 V |
| Strong | 2.951 | 0.958 | 0.245 V | 0.718 V |

For send, start at A's 0.2 V maximum at 6 mA and add the external pull's divider rise through
121.7 Ω plus leakage. Even J3 stays within VOL. For reply add only the **board** current times 121.7 Ω
to the target's VOL and compare to 0.3 VT. The least margin is 49 mV just above 1.82 V. On B retain
D4 and 2.2 kΩ ±1%. Even ignoring D4 drop, 50 Ω drive plus contact gives under 0.080 V. On reply allow
0.60 V plus contact drop, below the 0.8 V FPGA limit ([ECP5 FPGA-DS-02012-3.4 p57](https://www.latticesemi.com/view_document?document_id=50461)).

## Timing with the added loads

Both studies keep the [current model's](../hardware/sim/two_way_path.py) five U3 voltages
(3.225, 3.267, 3.3, 3.333 and 3.375 V), shared supply or independent 3.3 V Icepi, and both directions.
Compare each case to `within_limits`, reserving 5% of `timing_limit_ns`. Use the same
[F2 and U3 assumptions](parts.md#voltage-drop-across-f2), including 7.5 Ω for F2. These are
room-temperature studies. The assumed load ceilings below must become routing and measurement checks.

### I2C

* Allow 115 pF for A and J3 together. The 70 pF at J3 includes 60 pF external, U34, connector and short
  traces. The other 45 pF includes 13 pF for the repeater, 22 pF for one on and four off switches
  (6 and 4 pF each, worst line SCL), 4 pF for K1 and 6 pF for pads and copper. Add 30 pF at the divider
  midpoint behind 49.9 kΩ. Use 70 pF on B, allowing the original 45.74 pF, 13 pF for the repeater,
  4 pF for K2 and 7.26 pF spare. See SCPS245E p7, SCDS390B p7 and the
  [original capacitance inventory](parts.md#two-way-path-simulation).
* Check ideal VT and loaded VT at 10 mA through 1.82 V and 17 mA above (75 and 127.5 mV drop).
  Allow 6 mA digital, 1 mA VCCA, two pulls up to 1.1 mA each at low voltage or 3 mA each at high voltage,
  and 4 mA analog above 1.82 V. Sweep the ten original voltages plus both sides of supply and setting
  transitions. A corner where U5 would already inhibit operation is still tested electrically.
* The first calculation places all capacitance behind the full series resistance from each source.
  Use maximum pull resistance and switch resistance, maximum opposing leakage, and load A as if the
  ADC midpoint were still at ground. On B take D4 drop as 0.45 V, R26/R27 at +1%, bleed at −1% and
  25 µA opposing leakage. For the upper voltage check, the bleed absorbs 25 µA before reaching U3.
  On A, even 25 µA sourcing into the pull network keeps the pin below 5.5 V and T + 0.3 V.
  For final voltage F, supply V and parallel resistance R, the rise estimate is
  `RC × ln((F − 0.3V)/(F − 0.7V))`. The slow end is the largest external resistance. Within each
  band the fixed losses take the greatest fraction of the swing at the lowest T.
* The ngspice check splits the load, models the tap, D4, lows and release in either direction, and times
  30–70% separately at J3, A and the emulator. The B-side offset can hold the line near 0.6 V until
  A passes 0.3 VT. The model implements that handoff for a single sender (SCPS245E p16).
  Check **all** these rises against 285 ns. There were 1,840 calculated cases and 3,680 transients.

| Setting | Calculated A worst (ns) | Calculated B worst (ns) | Simulated send worst (ns) | Simulated reply worst (ns) |
|---|---:|---:|---:|---:|
| Off | 282.95 | 241.13 | 269.53 | 269.05 |
| Weak | 269.86 | 241.13 | 256.96 | 256.08 |
| Strong | 261.53 | 241.13 | 246.92 | 246.03 |

This checks edge times. The behavioural model omits internal propagation delay. SCPS245E p8 gives
up to 350 ns for B-to-A release at different loads. Verify actual START, STOP, ACK, turnaround,
stretching and program timing with both loads before claiming 400 kHz throughput. Start bring-up at
100 kHz or slower. The emulator clock may need reducing in #71.

### SWD

On the NC paths retain U29, its bias network, D4, R26/R27 and 100 kΩ shunts. **Propose** 221 Ω
±1% at R123/R124, 2.49 kΩ ±0.1% at R89/R90 and 5.6 kΩ ±1% at R25. This reduces charging and
discharging time with the relay load. The lower series resistance raises the theoretical 5.42 V short
to 24.8 mA per channel. That is below the switch's 64 mA recommended limit
([PCA9306 SCPS113O p5](https://www.ti.com/lit/ds/symlink/pca9306.pdf#page=5)).
The emulator pad's damage limit is unknown. Recheck the [bank current and fault limits](parts.md#safety-rules)
before accepting this trade-off.

Budget **4 pF extra on each side** for contact, pad, stub and coupling to the unused throw, and ≤0.5 Ω
per contact. G6K's initial spec is 0.1 Ω at 10 mA. Capacitance and in-service resistance are design
assumptions. Keep the original routing and flight allowances. Count both contacts in the series path,
K1 in the target pull, and add K1's R and C to the SWCLK reply deduction with its 220 Ω resistor
at +1%. Use 35 pF external on both lines. A 1.82 V shared reply with VT = 1.76 V, U3 = 3.225 V,
VTH = 0.9 V, β = 0.035 A/V² and high resistances takes 49.26 ns against 50.66 ns. With **6 pF**
per side it takes 51.08 ns against 50.11 ns and fails.

The 21,600 runs cover ten target voltages, all nine threshold/gain pairs, both extremes of series
resistance independently of the two pull corners (all high with low shunt, all low with high shunt),
and ideal, original loaded and extra 2 mA F2 loads for VCCA and changed pulls. Maximum drops become
60 and 90 mV. The /9 upper transition is still covered at 4.05 V (`3.8/0.96 + 0.090`).
Keep the [existing clocks and receiver limits](parts.md#speed), including the independent Icepi cap.

| Supply and core | Send rise / fall (ns) | Smallest send budget (ns) | Reply rise / fall (ns) | Smallest reply budget (ns) |
|---|---:|---:|---:|---:|
| Shared 15 MHz | 23.82 / 33.10 | 107.67 | 53.81 / 49.31 | 63.25 |
| Shared 16.67 MHz | 38.26 / 32.51 | 95.00 | 49.26 / 47.05 | 50.10 |
| Shared 13.64 MHz | 111.18 / 26.89 | 120.33 | 9.86 / 42.26 | 76.53 |
| Icepi 10 MHz | 130.45 / 33.04 | 171.00 | 53.81 / 49.31 | 126.10 |

Budgets already include the reserve. All cases passed the individual voltage checks. Worst emulator
peak was 3.384 V against 3.465 V, worst reply low 0.569 V against 0.8 V. Each send low stayed below
0.3 T and each target peak below T + 0.3 V. The original PCA9306 transistor fit and assumed driver
impedance still apply. Repeat with actual routed lengths, contacts and stand-in I/O voltage before
accepting any of these numbers for a board.
