# Card power and release · unbuilt

## Module reservations

Worst-case **design allocations**, in mA unless marked W. These are ceilings to qualify at
the connector including inrush and bias, not measured currents or guaranteed IC maxima.
Use the greater of the allocation and verified peak for each check. Refuse if a peak is
unknown in service, a declared load is smaller, or any rail, contact or distribution limit
fails. Separate current limiters and default-off opposed FETs for 5V_M and 24V_M require DC,
correct identity, good inputs and the corresponding locked grant. Never derive permission
from a live rail. Limit 3V3_I too. Only ID and off monitoring may run before that grant.

| Type | Build | 3V3_I | Coils | Other 5 V | 5V_M total | 24V_M | Card W | DC input W |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | CAN | 42 | 3 | 0 | 78 | 0 | 0.582 | 3.727 |
| 2 | Terminals, both pairs | 65 | 6 | 160 | 316 | 0 | 1.994 | 5.492 |
| 3 | DMX TX | 50 | 3 | 80 | 158 | 0 | 1.058 | 4.322 |
| 4 | DMX RX | 50 | 3 | 80 | 158 | 0 | 1.058 | 4.322 |
| 5 | PS/2 | 55 | 0 | 0 | 0 | 35 | 1.072 | 5.600 |
| 6 | USB-A | 50 | 0 | 0 | 0 | 35 | 1.055 | 5.578 |
| 7 | MIDI | 40 | 2 | 30 | 82 | 0 | 0.598 | 3.746 |
| 8 | Audio | 45 | 2 | 25 | 77 | 0 | 0.587 | 3.733 |
| 9 | RS-232 | 75 | 2 | 40 | 92 | 0 | 0.774 | 3.967 |
| 10 | DALI | 50 | 2 | 0 | 52 | 40 | 1.472 | 4.840 |
| 11 | M-Bus | 50 | 2 | 0 | 52 | 40 | 1.472 | 4.840 |
| 12 | KNX | 50 | 2 | 0 | 52 | 40 | 1.472 | 4.840 |
| 13 | FT1.2 | 50 | 3 | 0 | 78 | 40 | 1.618 | 5.022 |
| 14 | GPIB | 85 | 16 | 0 | 416 | 180 | 7.159 | 11.949 |
| 15 | Blank, maximum example | 90 | 14 | 100 | 464 | 200 | 7.949 | 12.936 |

* **100/500/250 mA total**, never per contact. Rate each positive contact and its return for
  the whole rail even if its mate opens. Require ≥1 A per contact after derating, and ≥1 A on
  M2 13/14. Check return voltage, aggregate thermal and simultaneous loading. Keep bus returns
  local at the face. Verify no load can lift a disabled rail through a signal or sense input.
* Reserve 30 mA on 3V3_I across all builds (3 ID and pulls, 12 monitor/feedback, 15 static
  control). The balance covers local logic including transitions, sensing, witness and bias,
  including up to 45 mA for the RS-232 pump and 60 mA user circuitry on the blank.
* [G6K](README.md#common-parts) at 23 °C gives 5.25 V/(237 Ω × 0.9) = 24.62 mA.
  Allocate **26 mA** per coil including clamp losses, bench 20–30 °C only pending cold
  resistance and hot pickup checks. Count both banks and every optional termination.
  RS-485 reserves 80 mA per LDO including line current, 3 mA quiescent allowance and
  linear loss (at 5.25 to 3.20 V, up to 164 mW heat each). Check dynamic load.
  MIDI includes loop faults, audio includes amplifier and bias, RS-232 allows 40 mA for switch bias. CAN's independent
  [100 mA input](can.md) never enters M1.
* Assume ≥22 V at 24V_M and ≥75% local conversion. PS/2 and USB reserve 35 mA for
  12 V at 40 mA plus 97 mW spare, including blocked feeds and gate sinks. Field builds
  reserve 40 mA for isolated **interface bias only** (≤0.66 W delivered). GPIB reserves
  180 mA for local 5 V at 350 mA and 12 V at 50 mA plus losses. No M1 connection to a
  powered bus supply. Blank allowance includes all user conversion losses.

## Supply decisions

Follow the [input bounds](../ports.md#power-inputs) and [loss model](../target-power.md#power-budget).
Use measured lower bounds after protection. One slot, no PoE or active cell rails.
Idle cells are included in the [board base](../front-end.md#what-runs-on-each-input).

* **USB only** after a ≥1.5 A offer guarantees 1.0 A through the limiter. Even the
  Limited base plus 100 mA logic reservation needs 1.43 + (1.96 + 0.345)/0.70 =
  4.723 W, over the 4.5 W minimum. **No card run** even at higher USB voltage.
  Each build needs DC for coils or switch bias. **DC only** has no host authorization.
* **USB plus DC** reserves 2.72 W on USB for Full, requiring a ≥1.5 A offer.
  At default current after authorization only Limited (1.43 W) can run, subject
  to its activity limit. For Full, DC must cover (2.40 + card + T)/0.80 within
  22.8 V × 1.10 A = 25.08 W. Card watts use 3.45, 5.6 and 25.2 times amperes
  (conservative distribution reservations, **not** jack settings), rounded up to 1 mW.
  The DC column uses Full and unrounded inputs, rounded to nearest mW. Substitute
  1.96 W for 2.40 W in Limited. T = 7.2 × worst target
  clamp amperes, zero except 0.576 W at 50 or 1.008 W at 100 mA. Table uses 100.
  Self-powered PS/2 uses 4.340 W DC in Full. All single builds fit arithmetically.
* **Refuse** a blank with 16 coils and 100 mA more 5 V load (516 >500), or GPIB
  with both 110 mA transceiver allocations moved directly onto 5V_M (636 >500).
  No software override, live source change or silent downshift.

## Target branch

Only types 5 and 6. Use the [protected common source and feedback](../target-power.md#where-the-power-goes)
and its [tolerance calculations](../target-power.md#voltage-and-current). M1 powers controls only.

```text
7 V preregulator → 200 mΩ → CC/CV → K → X → M2.13 → A pair → B pair → diode → P
                                     │       15 → A gate    16 → B gate     │
                           100 kΩ + switched 1 kΩ      17/18 ← actual gates  │
GND_I ← M2.14 ─────────────────────────────────────────────── socket return  │
M2.19/20 ← protected buffer ← 10k/10k + Kelvin ──────────────────────────────┤
M2.21/22 ← separate ADC chain ← separate 10k/10k + Kelvin ───────────────────┘
```

P goes to PS/2 pin 4 **or** USB pin 1. Put a ground TVS there. Use separate gate drivers
and common-source back-to-back pairs with active turn-off, passive pull-downs and local
clamps. The diode blocks a powered target even with gates on. Limit X to 10 nF.
23/24 check separate sense tracks at the pad with balanced continuity test, zero net
injection. Reject opens, saturation or missing readback. ADC sense = 0.1 V + P/3.
Both measurement paths and interlocks remain active while driving.

| Card | Reserved inside the grade | External maximum at 50 / 100 mA |
|---|---|---|
| PS/2 | 8 mA (0.6 sense, 2.4 pulls, 5 comparators, gates and feed loss) | 42 / 92 mA |
| USB-A | 20 mA (0.6 sense, 4.4 bias and regulator, 15 output switching) | 30 / 80 mA |

Power all contact-side signal sources and pulls from P through a limited, reverse-blocked
feed with no return into M1. Switch them in only after power verification. Measure the
sum at the shunt. Prove short limits including local capacitors. Sequence in hardware:

1. **Self-powered PS/2** keeps K, converter, A/B power pairs and bleed off. Require stable
   external 5 V through both windows. No automatic takeover. USB-A rejects self-power.
2. **Source** only with competing supplies physically absent. Require 1 ms of fresh readings
   on both paths and X in [0,150 mV), starting on the accepted power arm edge. Require
   all-off feedback through closure. Veto live, negative or
   stale readings and reverse flow. Port >X+100 mV or shunt <−10 mA nominal trips even
   during rise. The diode blocks sustained backfeed. Never discharge a live socket.
3. Disable bleed, check open, close just the selected path. Start at 25 mA CC (22–28).
   Require ≤4 mA total initial load including dividers, ≤100 µF, both windows and <10 mA
   within 40 ms. At 18 mA net, 5.05 V takes 28.1 ms. Defer the run load. Switch grade
   (trip 60/115 mA nominal, clamp reserve 80/140 mA respectively). Verify again for 1 ms
   including a new ADC sample. Require 4.825–5.175 V measured, ±1% regulation and
   agreement within the [error bounds](../target-power.md#voltage-and-current). Sample at
   least every 100 µs plus continuous analog veto.

   Keep MOD_OK low through verification. Require it to rise within **1 ms** afterwards,
   a proposed timeout to verify on both builds. Early assertion, timeout or any subsequent
   loss trips the power latch. Require **50 ms** continuously high with good references
   before signal arm. Keep EN, DRIVE and both signal banks off throughout this wait.
   Both bank returns must read off until `connect` requests them, then pass the
   [settling check](../front-end.md#hardware-interlock) before drive can be confirmed.
   Presence, locked identity, required bias, sense and power faults remain active from
   the grant onward, independent of MOD_OK.

   Use M1.47 itself for this handshake. On a sourcing build, drive local readiness through
   2.2 kΩ ±1% from 3V3_I. Retain the board's 10 kΩ pull-down. A board open-drain gate
   holds the line low until the sequencer finishes verification. Releasing it lets a
   healthy card assert MOD_OK without needing a new contact or EN. Budget up to
   3.45 V / 2178 Ω = 1.59 mA within the card's static control allowance. Check actual
   logic levels, rise time and a stuck gate on the fixture before use.

4. **Signals first** on stop or trip. Use the [two TMUX7412F stages and blocked supplies](../ports.md#losing-the-switch-bias)
   for each signal, S toward the socket. Hold control and switch bias ≥120 µs. For example
   40 mA from an effective local 100 µF loses 48 mV in 120 µs. Start at ≥11.4 V,
   trip by 11.30 V, limit ESR step to 30 mV. After a 410 mV diode drop, at least
   10.812 V must remain. Verify the 12 mV margin before use.
   [SCDS404B pp13–14](https://www.ti.com/lit/ds/symlink/tmux7412f.pdf) gives 210 ns off
   at test load. Both commands low within 150 ns, either healthy bank open by **360 ns**.
   Require verified open by 500 ns including tolerances. Do not use slow relays here.
5. Drop the independently held power latch only after ≥500 ns and off acknowledgements.
   Force the command at 5.6 µs even without them, reserving 400 ns for detection
   and remote loss. Open K and both pairs in parallel within
   4 µs more, **10 µs hard limit**. Confirm isolation, bleed X only at 20 µs for 1 ms,
   verify <150 mV within 100 µs of isolation. Failed feedback or discharge locks out rearm.
   Total energy loss can interrupt sooner. Prove loaded timing, bias hold-up and one
   shorted switch cases before permitting either grade.
