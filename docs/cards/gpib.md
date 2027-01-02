# GPIB card · 14 · unbuilt

[Shared interface](README.md) · [Plug and screws](fit.md#mating-sweep) · [Supply](power.md)

One IEEE-488 receptacle, molded numbers. 1–4 DIO1–4, 5 EOI, 6 DAV, 7 NRFD, 8 NDAC,
9 IFC, 10 SRQ, 11 ATN, 12 shield to case, 13–16 DIO5–8, 17 REN, 18–24 GND_I.
Private two-node fixture, already addressed, management inactive. No controller.

```text
16 signals ↔ TVS ↔ B (8 DPDT) ↔ A (8 DPDT) ↔ limited electronic breaks ↔ B ports
DIO ↔ SN75160B D terminals ↔ separate 3.3 V sends / 5 V tolerant returns ↔ M1
controls ↔ SN75161B terminals ↔ pull-down FETs / gated receivers ↔ M1
```

| Function | Existing `gpib` addressed talker | Proposed listener, **new image required** |
|---|---|---|
| DIO1–8 | UO0–7 → D1–8, active low, no further inversion | D1–8 → UI0–7. Disable all UO drivers |
| DAV, EOI | UIO0/1 OD low detectors → terminal sinks | Terminals → UIO2/3 as inputs, no forward paths |
| NRFD, NDAC | Terminals → UI0/1, bus polarity | UIO0/1 OD → terminal sinks. Disconnect both old UI returns |
| Straps | TE high on both, DC high, PE low | TE low on both, DC high, PE low |

Use [TI SN75160B SLLS004B pp1,3–5](https://www.ti.com/lit/ds/symlink/sn75160b.pdf)
and [SN75161B SLLS005B pp2,5–8](https://www.ti.com/lit/ds/symlink/sn75161b.pdf).
DC high receives ATN, IFC and REN. Tie SRQ terminal high to release passive output.
ATN must be high before enabling EOI send. With TE and DC high, ATN low changes EOI to
receive. Trip on ATN assertion, inhibit EOI sink directly and use a 1 kΩ series resistor
at that sink to bound turnaround contention (≤5.25 mA). Pull each OD **terminal** up
to 3.3 V through 10 kΩ with reverse block, only on send. At 100 µA terminal low load
plus pull, allow <0.5 V low. Budget 20 pF × 10 kΩ = 200 ns, check release before DAV.
Use 5 V tolerant LVC buffers on return and 3.3 V tristate buffers on outbound data
(220 Ω per terminal, ≥2 V high, ≤0.8 V low). No wired push-pull ties.

Set roles only with GO low, bus open and all terminal outputs disabled. Verify off,
change TE and read back, wait ≥1 µs (compare 160B p5 TE tests), enable only the selected
routes. Join with handshakes released. On GO close the extra series electronic breaks,
verify ready then start. Stop after final DAV release, peer back to idle, open breaks first,
wait for relay release and all-off, reload and regrant. No setup write inside a transfer.
A listener image must hold NDAC, signal readiness by releasing NRFD, capture byte and EOI
on DAV low, then inhibit NRFD, release NDAC and wait for DAV high before resetting NDAC.

* The [talker](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/examples/protocols/instruments.py#L10-L44)
  waits for NDAC low, sets complemented data, waits for NRFD high, sinks DAV, waits for
  NDAC high then releases DAV. Last LF asserts EOI. Test `*IDN?` plus LF with an
  independent listener stretching each phase. WAIT 17 gives 360 ns at 50 MHz after
  the first byte. Budget 34 ns forward + 20 ns buffers + 35 ns transceiver + 200 ns
  settling. Check DAV skew and the short final hold (WAIT 9 = 200 ns). No rate claim.
* Use [TMUX7412F](../ports.md#cells-and-ports) per line on held 12 V after both banks
  (S toward socket), hardware GO, plus bidirectional fault limiter ≤10 mA and ≤5 Ω
  normal. Trip before 10 mA, restrict normal sink to 8 mA. With 15 Ω switch, 0.2 Ω
  contacts and 0.5 V VOL, estimate ≤0.662 V low. Check rise at ≤75 pF per line.
  Limit active high loads to 5 mA. Verify disable within 500 ns and no rail injection.
* 4.75–5.25 V local 5 V from 24V_M, monitor half on MOD_V. Allow 110 mA **each at
  cited no-load conditions**, plus 130 mA for mode variation, local terminations, bias
  and active highs. Nominal per-line termination is 1.7 kΩ through diode and 4 kΩ down,
  ≤50 mA total local sourcer estimate ignoring diode drop. No end resistors. **48 mA
  sink rating** per bus output would mean 384 mA return on eight DIO alone and would
  fail the series-drop budget. Here allow ≤80 mA local return on ten sends in addition
  to rail checks. Require [peer witness](README.md#peers-without-a-supply-contact),
  verify ground shift, thermal and loaded levels before grant.
