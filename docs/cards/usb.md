# USB card · 6 · unbuilt

[Common hardware](README.md) · [Power branch](power.md#target-branch) · [Pin source](../ports.md#card-contacts)

One Standard-A receptacle, 1 VBUS out, 2 D− out, 3 D+ out, 4 GND_I. Label
**TX test load only** and shroud for the matching analyzer fixture. No host, device
enumeration, receiver, attach negotiation or second computer. Refuse live VBUS.

```text
M2 protected P → limited reverse block → local 3.3 V LDO → dual gated drivers
UO0 (M1.15), UO1 (16) → Ioff buffers → 220 Ω each → TMUX A → B → TVS → 3, 2
```

* Use two [LVC125](README.md#common-parts) on the local 3.3 V ±3% supply.
  Qualify both OEs together with GO, regulator good, verified VBUS and a first-J latch.
  Gate the inputs when unpowered. Bias low with switched 15 kΩ on each data line behind
  both banks, no device pull-up. The bench receiver is high impedance. MOD_V buffers
  VBUS/2. No active SE0 before J, no SE1. Trip on loss of either bank or rail.
* [`usb_ls_tx.asm`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/asm/usb_ls_tx.asm#L1-L46)
  sends J (D− high), K (D+ high) and SE0. At 50 MHz, 33 cycles/bit = 660 ns,
  1.515 Mbit/s. Capture the token, stuffed data packet and two-bit SE0 ends on
  an independent decoder. Preserve the initial five-bit J. No response slot claimed.
* At 80–120 pF total and 220 + 30 Ω, estimate 44–66 ns 10–90% edges. Require
  ≤10 ns pair skew, low ≤0.3 V and high ≥2.8 V at the fixture. Check the
  chosen receiver and actual line shape. These are test targets only. Limit a
  ground short to 3.399/217.8 = 15.61 mA per line and trip on overload.
  Reserve 20 mA including switching loss in **either** 50/100 mA grant, leaving
  30/80 mA for the bench load. Keep initial load within the separate rise limit.
  An ordinary USB cable or active peripheral is outside this design.
