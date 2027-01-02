# Blank card · 15 · unbuilt

[Maker drawing and board outline](fit.md) · [M1/M2](README.md#mating-faces) · [Allowance](power.md)

The blank is **inhibited as supplied**. Give the user an internal pad for each M1 signal
(numbered as M1), GND_I, and separately limited 3V3_I, 5V_M and 24V_M pads after local
reverse blocks. Never bring raw rails to the face. Fit one reviewed keyed J1, no M2 power
pins. Lock type 15, new reviewed hardware revision, complete ID, pin limits, voltage witness,
feedback and budget before enabling even one pin. A bare strap or wire cannot arm a card.

```text
M1 ↔ protected 3.3 V buffers ↔ 220 Ω ↔ bank A ↔ bank B ↔ ground TVS ↔ J1
        ↑ direction, NORMAL for receive, GO for drive, current trip
```

Example harnesses below use custom numbering, 3.3 V fixture logic only, even contacts
2…26 GND_I. No termination. Keep 0…3.45 V, no external pulls except as specified, ≤30 pF,
≤1 mA normal per line, check ≤0.8/≥2 V logic and peer supply. A 220 Ω ±1% short costs
≤15.9 mA. Use independently gated [LVC125](README.md#common-parts) paths with 20 mA
per-line trip and aggregate rail trip. Check multi-output package currents. MOD_V reads
half local 3V3_I, independent peer monitor mandatory. No direct 5 V panel.

| Example | Custom J1 odd numbers and direction | Interlock and timing |
|---|---|---|
| [`epp`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/examples/protocols/parallel.py#L65-L116) | 1–15 UIO0–7 reversible, 17 WAIT → UI0, 19/21/23 UO0–2 → nWrite/nAddrStrobe/nDataStrobe, 25 open. UO3 valid, UO4–7 nibbles stay local | Six DPDT per bank. Address write then read only. Init with strobes forced high until UO=7. Qualify data output by write phase. On nAddrStrobe rise disable the send path, delay nWrite release until off. Switch the router back only after the image releases UIO, nWrite rises and ≥200 ns dead time. Hold off the data strobe until ready, delay WAIT high toward UI0 until input data stable ≥200 ns. Verify address setup, hold and peripheral response with an emulator fixture. Without this hardware refuse |
| [`hub75`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/examples/protocols/interfaces.py#L385-L412) | 1–11 UO0–5 → RGB1/2, 13/15 UO6/7 → CLK/LAT, 17–23 UIO0–3 → A–D, 25 UIO4 → nOE | Seven DPDT per bank. External panel supply with 4.7 kΩ nOE pull-up at panel. Force blank before enabling and on any trip. Wait for initial blank before passing data. Single 32 × 32 bit plane only. 10 MHz clock, 40 ns nominal data setup. 2.2 × 220 Ω × 30 pF ≈15 ns rise. Require <10 ns relative skew and verify remaining setup with actual panel. Otherwise refuse |

Both examples require separate layouts in the available area. Logic analyzer and powered-off
backfeed tests required. Do not assume the full set of 24 wires fits the 14-coil reservation.
