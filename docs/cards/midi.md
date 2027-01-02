# MIDI card · 7 · unbuilt

[Common hardware and relay banks](README.md) · [Budget](power.md)

One DIN-5 OUT, molded 4 loop source, 5 loop sink, 2 shield grounded at transmitter
to GND_I, 1 and 3 open. One isolated input only. No through, receive or shared
ground conductor to the receiving logic.

```text
5V_M → reverse-blocked 15 mA switch → 220 Ω → A → B → TVS → 4
GND_I ← NMOS, gate GO & seen_idle & !UO0 ← 220 Ω ← A ← B ← TVS ← 5
```

Use ground TVS and separate [NO banks](README.md#common-parts) on both legs.
Enable the source only on GO with qualified 5V_M (4.75–5.25 V, half to MOD_V).
Latch off on rail or loop fault. Require the isolated optocoupler load and peer
witness before enabling. First observed high after GO releases the reset inhibit.
A high turns current off. No line termination or idle current.

[MMA CA-033, August 2014 pp2–4, figs 1–3](https://midi.org/wp-content/uploads/wpforo/default_attachments/1709416667-ca33-MIDI-10-Electrical-Specification-Update.pdf)
gives 220 Ω ±5% 0.25 W each at 5 V. Fit 1%. With a third 220 Ω in the receiver,
1.5 V assumed LED and 0.2 V driver loss, (5−1.7)/660 = 5 mA nominal. A short
between contacts draws ≤12.1 mA, about 32 mW per resistor. Pin 4 to ground needs
the active limit. Verify LED threshold, cable loss and isolation on the selected input.

[`midi_tx.asm`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/asm/midi_tx.asm)
drives UO0 (M1.15), 1600 cycles at 50 MHz = 32 µs/bit, 8N1.
Require rise and fall through the optical receiver within 3 µs and decode the three
messages independently. No optical transmitter connector or synthesizer on this card.
