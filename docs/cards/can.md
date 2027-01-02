# CAN card · 1 · unbuilt

[Editable sheet](../../hardware/cards/can.kicad_sch) · [common interlock](README.md#hardware-sequence) · [test](bench.md#can)

**One keyed, latching C1**, key up, 1 at left. No D-sub or logic header mate.
Use a short private trunk with common return. No live or automotive installation.

```text
1 target 5 V IN → X2 reverse block, current trip → VC → TCAN1042H pin 3
2 GND_I ────────────────────────────────────────────→ pin 2
3 CANH ↔ ground TVS ↔ K1 B ↔ K2 A ↔ P1 ↔ pin 7 ┐ K3 both NO poles
4 CANL ↔ ground TVS ↔ K1 B ↔ K2 A ↔ N1 ↔ pin 6 ┘ and 120 Ω in series
M1.15 UO0 → delayed first-high latch + direct data gate → Q5 pulls TXD low
M1.3  UI0 ← enabled buffer ← comparator ← switch ← RXD/2
```

* [TCAN1042H SLLSES7D pp5,8–12,27](https://www.ti.com/lit/ds/symlink/tcan1042h.pdf),
  **non-V**, pin 5 open. VC 4.5–5.5 V operating. Require 4.85–5.15 V on C1 and VC at setup,
  source good for 100 mA. Allow ≤0.10 V feed loss. X2 specifies opposed series FETs,
  0.5 Ω shunt with 47 ±1 mV trip (92–96 mA), hard 100 mA ceiling including inrush,
  latched open on overload. Sense PRE after reverse blocking, ahead of the limiter. X2 checks VIN before arm.
  Budget 80 mA dominant into 50 Ω under TI's test, ≤6.8 mA for 1 kΩ and 4.7 kΩ pulls,
  3 mA for sensing and feed. No short-current guarantee from that sum. Restrict to a
  separately current-limited source. Check X2 dynamics including local capacitor discharge.
* [TLV6700 SNVSAV2B pp3–6](https://www.ti.com/lit/ds/symlink/tlv6700.pdf) monitors
  VC falling (11.75 × 0.387 V × 0.997 ≥4.533 V) and input rising
  (13.5 × 0.404 V × 1.003 ≤5.471 V), including 0.3% total ratio/error allowance.
  Wired veto VC_OK into X1, X3 buffers VC/2 to MOD_V. Supervise source slew and reserve
  headroom for trip delay. The 18 µs typical falling delay cannot guarantee interruption
  of an abrupt collapse. Require fast upstream power-good veto or hold-up qualification.
* With EN and both banks settled, Q4 pulls STB low. Wait ≥50 µs (mode change ≤45 µs).
  TXD stays high despite reset-low UO0. GO releases asynchronous clear. Only a **subsequent**
  high clocks the one into U8. Confirm UO0 and RISE low before GO. The 2.2 kΩ/100 pF delay and Schmitt gate keep that edge
  behind the direct inverted data (target 0.1–0.5 µs, vs >5 µs program idle). Check slew
  and recovery at actual bias. [1G17 SCES351Y p6](https://www.ti.com/lit/ds/symlink/sn74lvc1g17.pdf)
  gives 1.48–1.92 V rising at 3 V. [1G74 SCES794G pp4,7, Table 8-1](https://www.ti.com/lit/ds/symlink/sn74lvc1g74.pdf)
  clears independently of CLK. Trip clears GO and NORMAL, releasing both drains **before**
  relay release. Require TXD ≥2 V off and ≤0.8 V on.
* RXD ≤0.4 or ≥4 V at 2 mA. The 10 kΩ/10 kΩ divider gives ≤0.21 or ≥1.98 V with the 1 MΩ bleed.
  [TMUX1511 SCDS390B pp3–7](https://www.ti.com/lit/ds/symlink/tmux1511.pdf) switches
  RXD/2 only during NORMAL and isolates both divided paths on bias loss (≤3.6 V off).
  Use a nominal 1.1 V reference and [TLV3201 SBOS561C pp3,5–6](https://www.ti.com/lit/ds/symlink/tlv3201.pdf)
  (55 ns at listed test corners and overdrive). The 3.3 V buffer and M1 switch gate UI0.
* Each wire −5…+10 V to GND_I. For H minus L, receive ≤0.5 V recessive, ≥0.9 V dominant.
  Require dominant 1.5–3 V at driver into 50–65 Ω. Two 120 Ω ends total, no bias,
  K3 open at a tap. Four series contacts lose about 20 mV at 50 mA initially.
* [`can_2a.asm`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/asm/can_2a.asm)
  uses 400 cycles/bit at 50 MHz, samples near 6 µs, and keeps status bit 0 recessive.
  Standard data demo, DLC 3 receive only. Leave **all UIO disconnected**, including scratch
  direction bits. Estimated loop in ns = 67 crossings/routes + 50 gates/FET + 85 TXD rise
  (≤35 pF) + 175 transceiver (60 Ω, 100 pF, 15 pF RXD) + 50 cable/contacts +
  300 divider (2.3 × 5.05 kΩ × 25 pF rounded up) + 55 comparator + 50 return/setup =
  **832 ns**, under 1 µs. Switch already on. Check actual RC, asynchronous sampling,
  clock drift and arbitration. No general CAN controller or error-confinement claim.
