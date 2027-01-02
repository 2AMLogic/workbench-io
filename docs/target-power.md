# Target power on the next main board

> **Superseded by [the next board](next-board.md)** (2027-01-02). Kept as background. Where the two differ, that page is right.

**Proposal and simulation only, 2027-01-02.** A self-powered board remains the default. For a target that needs
power, the user selects one port, voltage and current limit for one run. The proposed 500 mA load fits at both
3.3 V and 5 V on the DC input. USB alone has a smaller budget. No output or safety limit has been measured.

[Rule 5](concept.md#safety-rules) on the first board stays in force. J3 pin 1 feeds F2 and the voltage monitor.
A low `OUT_OK` can also mean overvoltage or reset. It cannot authorize a source. The circuit below needs a separate
dead-port measurement and two independent permissions for power and signals.

## Where the power goes

Use the [isolation direction for #63](https://github.com/2AMLogic/workbench-io/pull/64#issuecomment-8288721553)
and the [decision for #72](https://github.com/2AMLogic/workbench-io/pull/64#issuecomment-8288763890).
The host controller and emulator stay on USB ground. Only isolated power, 3.3 V logic channels, the grant and status
cross the barrier. Everything right of it, including the I/O controller and supply interlock, uses target ground.

```text
USB ground                                     ║ Target ground
USB-C ─ fuse, limiter, V/I ─┬─ host, emulator ─║─ isolators ── I/O, pin cells, lock-out
                            └─ isolated DC/DC ─║─ reverse block ──────────────────┐
                                               ║                                  ├─ secondary rails
                                               ║ 24 V jack ─ protection and buck ─┘

secondary ─ switcher ─ 5.3 or 7 V ─ Rs ─ pass FET ─ K ─ X ─ A[p] ─ B[p] ─ |>| ─ P[p] ─ target
                                    │       ▲           ├─ 100 kΩ to ground       │
                                    └─ CC ──┤           └─ 1 kΩ + bleed FET       │
                                            └─ CV ◄──── divided Kelvin sense ─────┘
```

- **Inputs.** Give each converter output a series rectifier or reverse-blocking switch and a normally open
  back-to-back FET pair. Select DC with USB conversion disabled, or the isolated USB secondary with DC disconnected.
  Break both paths before changing inputs. Provide the 24 V jack with a fuse, reverse-polarity
  FET, overvoltage cut-off, current limiter, voltage and current sense, and reverse block. Block return current
  even with a converter off. No input change during a grant. DC alone cannot authorize a run.
  Use a floating adapter. A grounded scope, analyzer or second USB lead can bridge the barrier. The ports share a
  return, so targets with different grounds need separate isolation. This is a low-voltage bench proposal.
- **Supply.** A switching converter takes the large step. Two compensated error amplifiers pull back the pass
  FET gate, one for connector voltage (CV), the other for shunt current (CC). The lower permitted current wins.
  Use a hard-wired reference ladder selected by the latched rail and limit, with a separate forced startup tap.
  Software can only request a setting. `K` is a series safety disconnect. Keep bulk energy upstream of
  the pass element. Limit capacitance at `X` to 10 nF including branches. Put the rectifier at each connector.
- **Selection.** Repeat the last branch for each power-capable port `p`. Two independent one-of-N decoders
  compare a locked grant with the port readback. One drives `A[p]`, the other `B[p]`. Each switch is a common-source
  pair of N-channel FETs with opposing body diodes, a gate-to-source pull-down and active turn-off. A single stuck
  select cannot connect a second branch. No match, multiple selections or wrong rail clears the common permit.
  Check actual gate voltages, card presence and all-off feedback before closing any path. Change ports only by
  stopping, opening every branch and signal switch, checking discharge and granting a new run.
- **Sensing.** At each connector take two independent 10 kΩ / 10 kΩ dividers to ground, one for the analog
  comparators and one for a separately referenced ADC. Buffer before selecting. Never multiplex raw supply
  contacts together. Gate divided nodes through powered-off protected switches, clamp to ground locally and
  inhibit when bias is bad. The dividers together draw 0.50 mA at 5 V. Check both paths with ground and reference
  before use. Reject broken Kelvin continuity, saturation, stale data or disagreement beyond the error budget.
  Route sense and return separately to the socket or terminal. Use a pair of sense traces joined only at
  the pad. Test loop continuity with the branch open, with zero net injection at the pad. A broken trace
  must veto the grant even if a pull-down would make it read zero.
- **Signals.** Use the same checked selection for both directions, pull-ups, termination, DAC and card drivers.
  Put normally open, bidirectionally blocking switches between cells and contacts, with powered-off isolation and
  ground-return ESD protection on the contact side. Limit current on each line. No pull or clamp to a permanent
  logic rail. In this mode power the contact-side drivers and pulls only from the protected, measured target
  reference through a reverse-blocked, current-limited feed. Isolate their logic inputs on power loss. Tie
  `DRIVE` to both hardware voltage checks. An unpowered target cannot get its supply from a signal.
  Include these loads in the selected current limit. Unselected contacts have only their local protection and sense.

### Port assumptions

These are proposed ceilings for [#66](https://github.com/2AMLogic/workbench-io/issues/66#issuecomment-8288763532)
and [#69](https://github.com/2AMLogic/workbench-io/issues/69). Qualify the actual connectors, wiring and attached
devices before enabling any grade. All ports start off. The budget below can reduce these choices further.

| Selected contact | Source voltage | Continuous load choices, mA | Restriction |
|---|---|---|---|
| Qwiic VCC | 3.3 V | 50, 100 | No 5 V select in this decoder |
| Pmod supply | 3.3 V | 50, 100, 250 | Both supply pins in one branch. Reject split rails |
| Keyed low-voltage screw terminal + | 3.3 or 5 V | 50, 100, 250, 500 | Separate plug from high-voltage buses |
| M1 PS/2 card | 5 V | 50, 100 | Reserve 8 mA inside the grade. At most 42 or 92 mA external |
| M1 USB card, USB-A VBUS | 5 V | 50, 100 | Reserve 20 mA inside the grade. At most 30 or 80 mA external. Bench only, no enumeration or host claim |
| Arm debug VTref, general header, other cards | None | 0 | Sense only |
| RJ45 | None here | 0 | Separate optional PoE path below |

The card's own switched `3V3_I`, `5V_M` and `24V_M` feed card electronics only. Do not wire them to VBUS, PS/2 or a
reference. Use the [M2 protected power, Kelvin, return and interlock contacts](ports.md#socket-interlock) on sourcing cards only. Put the two branch switches and diode for each
socket on the card. Check the hard-wired type against its ID and both presence loops continuously.
For a sourcing card [qualify `MOD_OK` after voltage verification](cards/power.md#target-branch). No live insertion. Cards
without the extra contacts cannot source a target. On a connector with one supply pin, sense that pin locally.
A separate target reference, where present, must independently qualify before drive. Never strap an output to VTref.

1.8 V is deferred. Future 12 and 24 V outputs would require DC, separate keyed contacts, dividers, ratings and a
new protection study. None of those codes can enable this low-voltage circuit.

## Hardware sequence

A target-side sequencer owns the switches. An asynchronous, dominant-clear latch interrupts the signal gates
directly. A separate latch releases the power switches. Supervisors, window comparators, a clock watchdog, both
controllers' heartbeats and isolated reset/load lines can all clear the permits. Loss of isolator bias means deny.
The emulator has no arm path. Freeze the port, voltage, limit, card identity, input set and available power in
hardware. A change or readback mismatch trips the latch. Require a low arm input followed by a fresh, single-use
user grant after all checks clear. Discard pulses while inhibited. Retain the first fault and every failed off
check until the next accepted grant. Check gate feedback (`STUCK`) and discharge (`DISCHARGE`) independently.
If both fail, record both lockouts beside the first fault. Each blocks grants until its check passes.

1. **Check with everything open.** Check the sample on the arm edge before accepting the grant and starting
   the 1 ms timer. A refused edge acknowledges nothing and starts no timer. Any veto consumes the edge and
   requires a new one. Require continuous all-off feedback through the sample that closes the branch.
   Require fresh, valid readings in [0, 150 mV) on both voltage paths from that edge through connection.
   Keep the independent comparator veto active throughout. Verify `X` below 150 mV too. No test current into
   the target. Residual charge and a live supply face the same thresholds. The polarity, reverse and startup
   overcurrent trips all veto connection before any power.
   With X at zero the reverse comparator can refuse a residual voltage as low as 40 mV. Wait for it to decay.
   Never infer an absent supply from a failed reading. A source that can start later or sit below the dead
   threshold must be physically disconnected before sourcing. Do not hot-plug another supply.
2. **Rise.** Open the bleed, confirm it is off, close just the selected path and start with 25 mA CC. Keep the
   polarity, reverse and startup overcurrent trips active and enable overvoltage from the first tick. Only
   a nonnegative reading below the operating window gets a grace period.
   Within 40 ms require both voltage paths in the selected window and current below 10 mA. Otherwise report
   `RISE` (possible short). The current check prevents stepping up the limit while still charging.
3. **Verify.** Switch to the user's limit. Require 1 ms continuously in range at the actual connector, including
   a fresh ADC reading after switching. Check the corresponding signal reference and pin profile independently.
   For M2, start the card's readiness timer only after this verification. Monitor shunt current
   and connector voltage for the whole run. Use continuous analog trips, a new ADC pair at
   least every 100 µs and a hardware stale-data timer. Require both windows and agreement within the sum of the
   two error bounds. No firmware debounce on a hardware trip.
4. **Drive.** The signal gates require final arm confirmation, valid measured references and hardware permission
   together. Self-powered mode skips sourcing entirely. Hardware holds the target converter,
   `K`, all branch gates and active bleed off, and qualifies the external supply in the requested signal profile
   before the same drive check. Losing it never selects supply mode.
5. **Stop or trip.** Drop drive, pulls and signal switches first. Target ≤1 µs from a hardware trip. Start opening
   the supply path independently after signal release, with a hard cut-off at 10 µs even without acknowledgement.
   Confirm isolation, then switch the 1 kΩ bleed onto `X` at 20 µs for 1 ms. No bleed switch on a connector.
   Require `X` below 150 mV within 100 µs of isolation. Loss of discharge feedback locks out the next grant.
   Permit program loading only after the off checks. Reset clears both requests asynchronously. Physical switches
   still have their turn-off delay.

Budget 100 mA of control and gate bias for the first 120 µs of an input failure. A diode-isolated 100 µF minimum
reservoir drops 0.12 V (`It/C`). Require at least this much supervisor headroom and check ESR. On total bias loss
gate pulls open everything and the passive bleed remains. A collapsing input can remove energy sooner than the
ordered command. Never depend on target power to release a switch.

| Condition | Hardware action and first status | Before a new user grant |
|---|---|---|
| Port reads at least 150 mV before connection | Veto connection. Report `LIVE` only if no earlier status is recorded. Leave any external supply alone | Select self-powered mode or disconnect the source and let the charge decay before arming again |
| Invalid, stale or inconsistent sense | Refuse or trip, `SENSE` | Repair sense and repeat self-test |
| Negative port reading | Independent polarity detector vetoes or trips immediately, `POLARITY`, even during rise with forward current | Correct the polarity and repeat the checks |
| Short or heavy startup load | Clamp, then `RISE` at deadline. A failed clamp trips `OVERLOAD` sooner | Remove short or reduce capacitance and initial load |
| Running overload or short | Analog CC and latched `OVERLOAD` or first window trip | Remove load fault, check temperature |
| Voltage too high, or too low after rise | Comparator clears drive, `VOLTAGE` | Correct rail, return or load |
| Port more than 100 mV above X, or shunt below −10 mA | Before power, veto connection. Running, series diode blocks sustained return. Independent differential or current trip latches `REVERSE` | Disconnect competing source |
| USB lost or grant reduced | Default-low isolated permit drops, `USB_LOSS` or `BUDGET`, even with DC | Reconnect, enumerate, measure and rebudget |
| DC lost during dual-input run | DC supervisor trips `DC_LOSS`. No live transfer to USB | Restore DC or request a new USB-only setup |
| X stays high after cut-off | Inhibit all grants, lockout `DISCHARGE` beside the first status | Check isolation and bleed, then verify X below threshold |
| Stuck request, enable or selector | Edge latch ignores held requests. Gate mismatch adds lockout `STUCK` beside the first status. Independent series switch opens | Keep locked out until all-off feedback passes and fault is repaired |
| Stop, reset, load, watchdog, card removal or illegal selection | Clear both permits, record `STOP`, `RESET`, `LOAD`, `WATCHDOG`, `CARD` or `SELECT` | Complete shutdown and recheck configuration |

All trips use step 5 if power was on. Loss of all bias also loses volatile diagnostics. Report a fresh power-on
reset on return. No fault clearance, input restoration, held enable or watchdog reset can restore a grant.

## Limits and tolerances

These are design allocations for a 0–50 °C bench. The cited component tests give starting bounds. Verify the complete
errors over bias, part spread, temperature, common mode, wiring and aging before enabling an output.

### Voltage and current

- Use a [REF5040 high grade](https://www.ti.com/lit/ds/symlink/ref50.pdf#page=7) at 5 V
  (TI SBOS410O pp7–8). 4.096 V, ±0.05% initial and 3 ppm/°C maximum drift. Even 165 °C of span contributes
  0.0495%. Allow 0.2% total including load, line and aging, 0.1% each for the matched sense and tap ratios
  including drift, and 0.1% spare. Buffer the taps.
- [TLV3201](https://www.ti.com/lit/ds/symlink/tlv3202.pdf#page=5) on 5 V (TI SBOS561C p5) has 4 mV maximum offset
  over temperature at mid-supply, ≥60 dB CMRR (allow 2.5 mV for 2.5 V), 5 nA maximum bias and 1.2 mV **typical**
  hysteresis. Allow 13 mV total at a comparator including hysteresis, switch, buffer and noise. Check actual
  hysteresis. Its 55 ns limit at the specified overdrive and load does not bound a slow ramp. A
  [TMUX1511](https://www.ti.com/lit/ds/symlink/tmux1511.pdf#page=4) passes the half-voltage sense node at 3.3 V
  and tolerates 3.6 V there when off (TI SCDS390B pp4,6). The 50 nA on-leakage bound at the stated test points
  contributes 0.25 mV into 5 kΩ. Check the whole range. Limit sense contacts here to 0–5.5 V.
- For the ADC path buffer and scale the half-voltage node to `0.1 V + P/3`. A grounded ADC input now fails
  the zero check. Use a separate REF5025 high grade (same reference table above) and an
  [ADS7953SB](https://www.ti.com/lit/ds/symlink/ads7953.pdf#page=12) in range 1, 0–2.5 V
  (TI SLAS605C pp12–13,28). At 12 bits, 7 counts including offset (3.5), gain (2), integral linearity (1)
  and rounding (0.5) cost 12.82 mV at the port. Allow the remaining 13.18 mV for buffer, level shift,
  settling and noise. Sample the shunt amplifier through a buffered divide-by-two on another channel.
  At 1 MS/s with 20 MHz clock, discard the invalid first conversion and check each returned channel ID.
- Require each channel, including the ADC chain, within **±(0.5% of port voltage + 26 mV)**.
  A 75 mV tap on half the port gives a 150 mV dead threshold, worst case (150 + 26)/0.995 = 177 mV rounded up.
  Treat 0.2 V and above as definitely live. Detect reverse polarity separately. For the reverse differential
  comparator divide both X and P by three. Allocate 39 mV offset plus ≤21 mV for ratio error and reference,
  hence a 40–160 mV reverse trip. The diode acts independently.
- Trip outside **96.5–103.5%** of nominal on either voltage path. Use 1.59225/1.70775 V and 2.4125/2.5875 V
  comparator taps. Even at error extremes, the passing port is inside **3.135–3.465 V** or **4.75–5.25 V**.
  For example the high 3.3 V limit is (3.4155 + 0.026)/0.995 = 3.459 V. Require ±1% CV regulation at the
  contact including ripple. This leaves room for both measurement errors. Cable drop beyond the contact is extra.
- Sense `Rs` (200 mΩ, four terminals, ±0.5% including temperature, ≥0.25 W) with an
  [INA240A1](https://www.ti.com/lit/ds/symlink/ina240.pdf#page=5) on 5 V (TI SBOS662C p5).
  Tie both reference pins to a buffered 0.5 V. The output is 0.5 V + 4 V/A, or 3.02 V at 630 mA.
  The −4 to 80 V common-mode range includes both preregulators. Allow 0.20% gain error plus 2.5 ppm/°C drift.
  Allocate 2% scale error total including shunt and reference. Offset plus full-span drift is under 67 µV
  input-referred (25 µV + 165 × 0.25 µV), or 0.34 mA. Allocate 2 mA total for the CC loop including CMRR,
  reference, buffer and bias. For an independent trip allow 5 mA total including comparator (13 mV / 4 V/A
  = 3.25 mA). Use separate low-offset error amps such as [OPA197](https://www.ti.com/lit/ds/symlink/opa197.pdf#page=7)
  on a 12 V bias (TI SBOS737C pp5,7, 100 µV maximum offset at the specified test conditions).
  Validate trip and loop dynamics separately. The INA's 9.6 µs settling to 0.5% is typical.

The user selects a continuous load grade. Show both the trip range and the higher, brief clamp current to the user.
Select a lower grade if the target cannot withstand those peaks. Set the run trip to `1.10 × grade + 5` mA,
the CC ceiling to `1.20 × grade + 15` mA. A reading equal to the nominal trip current trips. Include sensing and
any pull-up load in the grade.

| Stage or grade (mA) | Nominal analog trip (mA) | Trip range, ±(2% + 5 mA) | CC setpoint (mA) | Reserve through clamp, rounded up (mA) |
|---|---:|---:|---:|---:|
| Rise | 40 | 34.2–45.8 | 25 | 28 |
| 50 | 60 | 53.8–66.2 | 75 | 80 |
| 100 | 115 | 107.7–122.3 | 135 | 140 |
| 250 | 280 | 269.4–290.6 | 315 | 325 |
| 500 | 555 | 538.9–571.1 | 615 | 630 |

CC tolerance is ±(2% + 2 mA). Use 22–28 mA for startup. In run, even the lowest clamp exceeds the highest trip.
In startup the clamp is deliberately **below** the trip. A short must time out. With 4 mA initial load including
sense and 100 µF, charging to 5.05 V takes at most `100 µF × 5.05 V / 18 mA = 28.1 ms` rounded up in the ideal
model. Allow 40 ms for rise and current settling. A target drawing its run current immediately may fail this test.

### Path and timing

- The standard [TPS2553](https://www.ti.com/lit/ds/symlink/tps2553.pdf#page=15) can restart on overload and
  conduct backwards during detection (TI SLVS841G p1, Table 4-1 and §§8.3.1–2). Its typical 75 mA lower setting
  also misses the startup limit. Use the external CC loop, series rectifier and latch instead.
- A [UF4001](https://www.vishay.com/docs/88755/uf4001.pdf) in each branch blocks a sustained reverse feed
  (Vishay 88755, 06-Apr-2020 pp1–2, 50 V, 1 A with specified lead length at 55 °C). The maximum drop is 1.0 V
  in the 1 A pulse test. Budget 1.1 V and verify hot and cold. Blocking still allows leakage (10 µA maximum
  at rated voltage at 25 °C, 50 µA at 100 °C) and recovery charge (50 ns maximum under the stated test).
  Check the transient with both sources present on a current-limited fixture. Do not assume zero reverse charge.
- Candidate switches for K, A and B are [SiR472ADP](https://www.vishay.com/docs/62880/sir472adp.pdf)
  (Vishay 62880 Rev B pp1–2). Drive each pair 4.5 V above its common source. Six switches at 11.5 mΩ maximum
  each in the 25 °C test total 69 mΩ. Require ≤200 mΩ hot including routing and contacts. Budget 13.5 nC
  per gate at the datasheet test point. A 10 mA sink per pair removes 27 nC in 2.7 µs. Arrange a delayed
  cut-off after the signal kill, and verify the 10 µs total at actual charge and gate drive.
- With 5.3 or 7.0 V ±0.2 V before the pass stage, 630 mA costs ≤127 mV in Rs and 126 mV in switches.
  At 5 V the pass FET still has 6.8 − 5.05 − 1.1 − 0.127 − 0.126 = 0.397 V. At 3.3 V it has 0.414 V.
  Require ≤0.35 V dropout. At 500 mA allow up to 1.23 W for the linear path at the lowest accepted output,
  and check the pass device's DC and pulse safe operating areas including 7.2 V × 0.63 A transient faults.
  A startup short at 28 mA for 40 ms takes about 8.1 mJ. Choose the linear-rated FET and compensation after
  load-step, overshoot and thermal tests. The switch ratings above do not qualify a linear pass device.
- From 7.2 V, 10 nF through at most 1.1 kΩ reaches 0.12 V in 46 µs rounded up, using `RC ln(7.2/0.12)`.
  With only the passive path (≤110 kΩ) allow 5 ms. At 0.12 V even the high measurement error reads below
  0.15 V. Recheck before rearming. **Target capacitance can stay charged.** Even the sense dividers alone
  take 3.51 s to bring 100 µF from 5 V to 0.15 V. The target determines its own discharge time.

## Power budget

Use the [actual barrier split and staged startup](front-end.md#usb-and-power) for **all**
port decisions. These are reservations for an unbuilt design. USB input and converter output
are separate limits. The 1.25 A upper trip cannot guarantee 1.25 A delivery.

- Measure after protection. Take the smaller of authorized and guaranteed current, multiplying by
  the **lower** voltage bound with sense error deducted. At 4.5 V with 500 mA authorized the
  limiter guarantees 0.43 A (1.935 W). A 1.5 A or 3 A offer gives 1.0 A (4.500 W).
  Exclude the separate 25 mA upstream. No source while attaching, suspended or without permission.
- Limited and Full reserve respectively 1.43 and 2.72 W host input and 1.96 and 2.40 W
  secondary base, counting isolators on both sides, logic, cells, switches and control.
  Pin rails here reserve 0.15 W including local losses. Stress sums 3.50 W hypothetical
  high rails and 5.6 V × 0.20 A low. M1 reserves up to 0.345 + 2.8 + 6.30 = 9.445 W,
  separate from any load at the target. On M1 disable the cell feeds and reserve the
  [card load](cards/power.md#module-reservations), at least 1.072 W for PS/2 or 1.055 W for
  USB-A including switch bias. Only one port can run. No grant follows from a
  stress or PoE row.
- Target cost T includes CC and linear losses. Multiply maximum preregulator voltage
  (5.5 or 7.2 V) by worst clamp reservation (80, 140, 325 or 630 mA). The 28 mA startup
  corner fits inside each. Count the pin-feed current, dividers, card socket electronics
  and target together against the continuous grade and the <10 mA rise exit test.
- **USB alone.** Use Limited. Require `S = 1.96 + pins + T/0.80 ≤ 3 W` and
  `1.43 + S/0.70 ≤ USB budget`. Require DC for cards and RJ45. Full fails even without
  a target. With DC disconnected and at 4.5 V, refuse every target grade. Only at
  ≥5.23 V after losses could a measured 1 A budget cover 3.3 V 50 mA. At the 5.25 V
  ceiling just 20 mW remains. Withhold until verified. Never promise a grade on CC alone.
- **USB plus DC.** Disable the crossing. USB must independently meet the host reservation.
  Default permits Limited, higher current permits Full. Use Full for the DC rows below.
  Require `(2.40 + pins + card + T)/0.80 + PSE/0.75 ≤ 25.08 W` at 22.8 V and 1.10 A
  guaranteed. For Limited substitute 1.96. Use the measured lower bound if smaller.
  Check costs again before granting. Decrease a request only with fresh permission.
  A drop below the locked budget during a run trips immediately. DC alone cannot grant.

| Input | Output grade | Pins or TX | M1 | T | PSE | Input used | Spare |
|---|---|---:|---:|---:|---:|---:|---:|
| USB | 3.3 V × 50 mA | 0.15 | 0 | 0.440 | 0 | 5.230 | -0.730 |
| USB | 3.3 V × 100 mA | 0.15 | 0 | 0.770 | 0 | 5.819 | -1.319 |
| USB | 5 V × 50 mA | 0.15 | 0 | 0.576 | 0 | 5.473 | -0.973 |
| USB | 5 V × 100 mA | 0.15 | 0 | 1.008 | 0 | 6.244 | -1.744 |
| USB | 3.3 V × 500 mA | 0.15 | 0 | 3.465 | 0 | 10.632 | -6.132 |
| USB | 5 V × 500 mA | 0.15 | 0 | 4.536 | 0 | 12.544 | -8.044 |
| DC | 3.3 V × 500 mA | 0.15 | 0 | 3.465 | 0 | 7.519 | 17.561 |
| DC | 5 V × 500 mA | 0.15 | 0 | 4.536 | 0 | 8.857 | 16.223 |
| DC card | 5 V × 100 mA | 0 | 9.445 | 1.008 | 0 | 16.066 | 9.014 |
| DC stress | 3.3 V × 500 mA | 4.62 | 9.445 | 3.465 | 0 | 24.912 | 0.168 |
| DC stress | 5 V × 500 mA | 4.62 | 9.445 | 4.536 | 0 | 26.251 | -1.171 |
| DC RJ45 | 5 V × 0 mA | 0.81 | 0 | 0.000 | 15.4 | 24.546 | 0.534 |
| DC RJ45 | 5 V × 0 mA | 0.81 | 0 | 0.000 | 30 | 44.013 | -18.932 |

Negative spare refuses that combination. Even a positive result must pass branch, regulator,
temperature and port limits. The [PoE study](poe.md#power) uses a separate earlier stress
baseline. Its overload and reversed-source limitations still apply. Keep PoE unfitted.

For [#68](https://github.com/2AMLogic/workbench-io/issues/68) reserve a separate isolated DC-only source.
[TI SSZT530 Table 1, p2](https://www.ti.com/lit/ta/sszt530/sszt530.pdf#page=2) gives 12.95 and 25.5 W available
at the device respectively. Enforce the same exclusive grant and interlock. The PSE controller owns dead-line
checks, IEEE 802.3 detection, classification, startup, current and disconnect. Wait for its power-good before
transmission. On a fault inhibit transmission first, then cut power and discharge locally. Disable retries.
The emulator only transmits 10BASE-T frames. It has no receiver or link pulses, so a powered device may ignore them.
PoE isolation, compliance and testing remain with #68.

## Reproduce the checks

From the repository root with Python 3, standard library only, run

```sh
python3 hardware/sim/target_power.py --check
python3 -m unittest discover -s hardware -p 'test_target_power.py'
```

[The model](../hardware/sim/target_power.py) integrates the target capacitor in 10 µs steps for 50 ms. In each
step the ideal source supplies the lesser of the clamp and the current to reach the CV setpoint, floored at zero.
`ΔV = (Isource − Iload) Δt / C`. Use 100 µF, 4 mA through startup and then the full selected load, including
sensing. Lump small parasitic charging into the load, use a fixed 0.8 V forward drop, and model X separately
as a 10 nF RC on shutdown. With the switch open, the target capacitor discharges through the two sense dividers
(20 kΩ each, 10 kΩ together). This applies both to residual charge at startup (`initial`) and after cut-off.
A stiff supply (`external`) holds the connector voltage instead.

Here “drive” is the **supply permit** to start the separate signal sequence.
The [pin ramp and final confirmation](front-end.md#independent-power-and-signal-gates)
still have to complete. The [fast event checks](../hardware/sim/routed_front_end.py)
bound signal release and physical cut-off inside the 10 µs shutdown tick.

Reset and load inhibit the first 0.50 ms. Present a user edge at 1 ms and hold it high, requesting drive even
during startup. At 34 ms stop or inject a fault. Remove temporary faults at 36 ms, including restoring USB and DC
in separate runs. The reverse test keeps the external supply connected. The stuck-enable tests hold the pass
enable high after a stop or overload and check the independent cut-off, readback and retained first status. The
failed-rise cases run to timeout.

| Simulated case | Peak port V | Peak source mA | Power on–off, ms | Drive on–off, ms | Status |
|---|---:|---:|---|---|---|
| 3.3 V, DC present | 3.300 | 500 | 2.00–34.01 | 18.73–34.00 | STOP |
| 5 V, DC present | 5.000 | 500 | 2.00–34.01 | 26.82–34.00 | STOP |
| 3.3 V, USB only at 5.25 V | 3.300 | 50 | 2.00–34.01 | 18.73–34.00 | STOP |
| 5 V into short | 0 | 25 | 2.00–42.01 | off | RISE |
| 5 V into 2,200 µF, nominal clamp and load | 0.382 | 25 | 2.00–42.01 | off | RISE |
| 5 V into 2,200 µF, high clamp | 0.436 | 28 | 2.00–42.01 | off | RISE |
| 5 V into 2,200 µF, high clamp, no load | 0.509 | 28 | 2.00–42.01 | off | RISE |
| 5 V into 2,200 µF, high clamp, no load, 50 mV residual | 0.559 | 28 | 2.00–42.01 | off | RISE |
| 3.3 V already present | 3.300 | 0 | off | off | LIVE |
| 120 mV residual, X at zero | 0.120 | 0 | off | off | REVERSE |
| 5 V, 1 A demand | 5.000 | 615 | 2.00–34.02 | 26.82–34.01 | OVERLOAD |
| 5 V, 1 A demand, pass enable then stuck | 5.000 | 615 | 2.00–34.02 | 26.82–34.01 | OVERLOAD, lockout STUCK |
| 5 V, remove USB with DC present | 5.000 | 500 | 2.00–34.01 | 26.82–34.00 | USB_LOSS |
| 5 V, remove DC with USB present | 5.000 | 500 | 2.00–34.01 | 26.82–34.00 | DC_LOSS |

`--check` fails on an unsafe or missing 1 ms dead-port check, an invalid or negative reading during rise,
unexpected status, missing or extra enables, any drive outside ±5%, missing 1 ms in the
tighter window at the selected load, startup outside 22–28 mA peak, current above the reserved maximum or a first
status that changes. Check for a trip within one tick of the injected event, power off one tick later, bleed after
one more tick and X below 150 mV within 100 µs of isolation. The 22 and 28 mA startup corners give first drive at
30.79 and 23.85 ms on 5 V. The unit tests inject single-sample vetoes at the arm edge, midway through the check
and at connection. A −0.10 V reading at 2.01 ms with +25 mA trips `POLARITY` and cuts power at 2.02 ms even if
the reading recovers on the next tick. Other tests cover budget refusal, threshold arithmetic, exact trip currents,
simultaneous off failures and rearming. The hardware CI suite discovers them automatically.

A failed rise must never enable drive. A short must stay at 0 V. For an effective 2,200 µF, limit the **voltage
added** above the last unpowered sample, just before connection at 2.00 ms.

- **Nominal, 0.40 V.** 25 mA clamp and 4 mA load: `21 mA × 40.01 ms / 2,200 µF = 0.382 V`.
- **Worst case, 0.51 V.** 28 mA clamp and no load: `28 mA × 40.01 ms / 2,200 µF = 0.509 V`. This covers the
  clamp tolerance and any startup load.

The table reports absolute peaks. At the nominal reverse threshold, 50 mV initially on the capacitor passes the
dead-port check. Adding 0.509 V brings it to 0.559 V. The trip is still `RISE` and drive stays off. Even allowing
the full 150 mV dead threshold in this model, the peak stays below 0.66 V, far below the 3.135 V minimum for
drive. Limiting the worst-case increase to 0.40 V would need a deadline under 31.4 ms. That leaves too little
margin over the 28.1 ms charge time above.

If the capacitor still reads at least 150 mV on the next arm edge, the interlock refuses the retry and
keeps power off. The status stays `RISE` after a failed rise or `STOP` after a normal stop. Any lockouts
remain recorded. Disconnect any external source and wait for the charge to decay. Once all checks pass,
lower arm and raise it again. An accepted edge clears the record. If the port then reaches 150 mV during
the 1 ms check, the interlock reports `LIVE`.

This is a sequencing and charge calculation. It assumes accurate samples, ideal isolation, immediate CC response
and a working bias reservoir. It cannot establish sub-tick peaks, loop stability, input sag, switch leakage or
safe temperature. Before claiming support, scope both enables, X, connector voltage and shunt current on a
limited-energy fixture. Repeat the cases above over load, temperature and cable length, including open sense,
a competing source, a running short, cold starts and loss of bias. Verify fault timing, reverse charge and pass
device dissipation. Keep affected modes disabled until those tests pass. Ordering still needs Robb's approval.
