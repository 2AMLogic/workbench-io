# PS/2 card · 5 · unbuilt

[Common hardware](README.md) · [Power branch](power.md#target-branch) · [Standard pin sources](../ports.md#card-contacts)

One mini-DIN-6 socket. 1 DATA, 2 open, 3 GND_I, 4 P (5 V), 5 CLK, 6 open.
Use a checked host or a keyed bench adapter for a keyboard. No USB connector.
Read P/2 on MOD_V through a separate buffer on the analog sense path.

```text
USB-side OD pad → low detector → barrier/router → UIO2/3 → GO & low → limited sink
         ↑ weak return ← barrier/router ← UI2/3 ← gated comparator ←┬─ 100 Ω
socket CLK/DATA ↔ TVS ↔ TMUX B ↔ TMUX A ↔────────────────────────────┘
                                            ↑ switched 4k7 to P per line
```

* The 100 Ω resistor is in the sink leg. Use a 5 mA limited open drain, ≤30 Ω on,
  no push-pull or direct 5 V logic. Take the comparator **before** the resistor,
  through a 10 kΩ/10 kΩ divider, [TLV3201](can.md) powered from protected P, 0.6 V
  threshold on half signal, 5 V tolerant gated return. Budget <0.8 V low and
  >2 V high at both ends. Disable sink, receiver, pulls and both supply paths on trip.
  Use the [pad-local weak return](../ports.md#two-way-signals-at-the-barrier) so a
  returned low cannot hold its own detector on. Verify clock inhibit and simultaneous release.
* Limit pulls including host to ≥2.35 kΩ effective and require ≥3 mA sink capability.
  Enable the local pair only with GO and when needed. At 5.25 V, 4.7 kΩ ±1% costs
  ≤1.13 mA per line. Even 2.3 mA through 160 Ω loses ≤0.37 V. With 200 pF total,
  4.747 kΩ and 20 kΩ sense load, high approaches 0.81 P. Allow 3 µs to settle
  including return. Check with deliberate host stretch against ~40 µs half clocks.
* [`ps2_device.asm`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/asm/ps2_device.asm)
  uses UIO2 CLK, UIO3 DATA for BAT and echo. M1.31/32 carry low requests,
  M1.7/8 return the sampled levels to the same pads, **not** UI inputs.
  Use self-powered host by default. Never source into it.
* [IBM](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/examples/protocols/keyboards.py#L257-L267)
  needs both routes swapped to UIO0 clock and UIO7 data. `ibm_xt` reads one
  two-start-bit code, sink paths locked out. `ibm_at` sends and reads at 12.5 kHz,
  **425 words, refused**. Preserve UO code and UIO1/2 flags locally. Verify actual
  keyboard plugs, pulls, timing, startup and grade first. For a bench-supplied peer
  allow 42/92 mA maximum after reserving 8 mA on the card.
