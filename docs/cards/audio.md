# Audio card · 8 · unbuilt

[Common hardware and relay banks](README.md) · [Budget](power.md)

One 3.5 mm TRS jack. Our cable numbers 1 tip out, 2 ring open, 3 sleeve GND_I.
Mono high-impedance bench input only (≥10 kΩ, ≤1 nF). No headphones, telephone
line or DC tape logic. Ground TVS on tip, mechanical mute before plugging.

```text
M1.15 UO0 → GO gate → 10k/3k3 divider → follower → 3k3 + 10 nF to ground
           → follower → 3k3 + 10 nF → follower → preset → 2.2 µF nonpolar
           → 1k → bipolar mute switch → A → B → TVS → tip
```

Use [TLV9062 SBOS839N pp10,13–14](https://www.ti.com/lit/ds/symlink/tlv9062.pdf)
on 5V_M (1.8–5.5 V, nominal 10 MHz gain bandwidth, ≤0.8 mA idle per amplifier at
the stated corner). Two packages, spare as a grounded follower. Monitor rail/2 on
MOD_V. Set a 10 kΩ divider preset before arming at ¼, ½ or full. Put 100 kΩ from
the capacitor output to ground before the mute and wait ≥1.2 s after a level change.
Use an opposed-FET switch for ±1 V, ≤20 Ω, fail open without GO. Use one pole per
bank. Drop mute permission immediately on trip. Verify the [peer](README.md#peers-without-a-supply-contact)
and check startup clicks, DC and clipping before use.

* Estimated open-circuit 3.3 × 3.3/13.3 = 0.82 V peak-to-peak at full, ≤0.75 V
  into 10 kΩ at low audio frequencies. Set by scope for the actual peer.
  Short from the nominal waveform ≤0.9 mA. No bias to the socket. Each buffered pole
  is 4.82 kHz, combined gain about 0.80 at 2.4 kHz. AC coupling corner about 7 Hz
  into 10 kΩ at full. Pulse widths and zero crossings will shift.
* [Telegraph examples](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/examples/protocols/telegraph.py)
  use UO0 only. Start at ¼ for `bbc_tape` and `kansas` (1200/2400 Hz),
  `spectrum` pilot and byte, and `datasette` pulses into a scope. Half level for
  `bell103` (1070/1270 Hz), `bell202` (1200/2200 Hz) and `ltc` (2 kbit/s
  biphase). Check with an independent decoder, no record/playback guarantee.
  Datasette logic needs an external shaper. **Only bell202, bbc_tape and spectrum
  fit**. No S/PDIF, coax, optical, caller-ID line interfacing or modem receive.
