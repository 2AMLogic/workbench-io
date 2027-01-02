# Plug-in cards for the next board

> **Superseded by [adapters](../next-board.md#adapters) on the next board** (2027-01-02). There is no M1/M2 card slot any more. The circuits on these sheets are still useful, but their connectors and pin numbers are not.

**Unbuilt proposal A, 2027-01-02.** No purchases, layout, physical tests or compliance claims.
Ordering needs Robb's approval. Only the design files and arithmetic have been checked.
The [first board](../concept.md#safety-rules), controller, host, emulator and contest entry are unchanged.
Neither a card nor a grant can add a missing firmware mode.

**[Print all ten design sheets](cards.pdf)** · [Rebuild the packet](bench.md#design-checks)

Start with [CAN](can.md) and [RS-485](rs485.md) and their [independent test plans](bench.md).
The other design sheets are [PS/2](ps2.md), [USB](usb.md), [MIDI](midi.md), [audio](audio.md),
[RS-232](rs232.md), [two-wire buses](two-wire.md), [GPIB](gpib.md) and the [blank](blank.md).
Use [power](power.md) and the [maker drawing](fit.md) with **every** sheet. Each type fits **one**
socket and has one cable exit. No live insertion or removal of a card, cable or supply.
Isolate the fixture from mains, earth and any second computer ground. No hazardous voltages.

## Route before numbering

Use the [front end's barrier](../front-end.md#what-connects-to-what). On a fixed run
the emulator and main controller are on the USB side. Pad detectors, weak return sinks and loading
switches stay there. Separate default-deny digital channels cross to and from the router, I/O controller,
interlock and card on `GND_I`. **Only 3.3 V signaling on M1**, never raw bus pins.
The printed sheets assume 18.5 ns per crossing, 10 ns per router pass and 5 ns per M1 path.
Use the [routed budget](../front-end.md#speed-of-each-protocol) for grants. Allow 34.4 ns
per crossing including distortion and routing, 10 ns per M1 path and 18.4 ns differential
uncertainty per loop. Add pad detection, card and cable delays separately. The CAN sheet's
832 ns becomes 872.2 ns. Requalify every other path before use.

The hardest fit is [GPIB](gpib.md). The existing talker needs UO0–7 out, UI0/1 in and UIO0/1
low detectors out, **not** eight reversing data pins. A new listener can instead return data to
UI0–7, return DAV/EOI to UIO2/3 and send NRFD/NDAC on UIO0/1. Never join both maps.
This leaves the full eight pins of each class useful. No in-flight direction bit on the setup bus.

All card maps are straight through except **PS/2** (split returns and IBM remapping) and the
**EPP** example (guarded turnaround). Those require the router. Identity routing still needs
the proper isolation direction, OD detectors where specified and hardware gating. Without a
fixed path for those functions, inhibit the image. Use the full delay allowance even if bypassed.
No requesting runs. Keep the request decoder reset, light link idle, other cells off, and
observation taps one-way. Disconnect controller load drivers before joining UI, including UI7.
Use the controller-side load indication, never UI7 bus data, to trip on load. Release all UIO
return drivers during reset. Do not capture UO/UIO7 as results where they are bus pins.

## Mating faces

Viewed **down into the main board** from the component side, rear edge at the top, M1 left of M2.
Both have odd pins in the rear row. The key and pin-one triangle are at the left of **each** block.
The tables run left to right by column. Looking into the loose card's underside with rear still
up, reverse the columns and the block order, keeping odd pins above even. Thus the outside ends
are M2 23/24 at left and M1 1/2 at right. See [coordinates and keep-outs](fit.md).

| M1 odd | Function | M1 even | Function |
|---:|---|---:|---|
| 1 | P_OUT | 2 | GND_I |
| 3 | UI0 | 4 | UI1 |
| 5 | GND_I | 6 | GND_I |
| 7 | UI2 | 8 | UI3 |
| 9 | UI4 | 10 | UI5 |
| 11 | GND_I | 12 | GND_I |
| 13 | UI6 | 14 | UI7 |
| 15 | UO0 | 16 | UO1 |
| 17 | GND_I | 18 | GND_I |
| 19 | UO2 | 20 | UO3 |
| 21 | UO4 | 22 | UO5 |
| 23 | GND_I | 24 | GND_I |
| 25 | UO6 | 26 | UO7 |
| 27 | UIO0 | 28 | UIO1 |
| 29 | GND_I | 30 | GND_I |
| 31 | UIO2 | 32 | UIO3 |
| 33 | UIO4 | 34 | UIO5 |
| 35 | GND_I | 36 | GND_I |
| 37 | UIO6 | 38 | UIO7 |
| 39 | ID_SDA | 40 | ID_SCL |
| 41 | MOD_CS | 42 | SCK |
| 43 | MOSI | 44 | MISO |
| 45 | EN | 46 | DRIVE |
| 47 | MOD_OK | 48 | MOD_V |
| 49 | 3V3_I | 50 | 3V3_I |
| 51 | 5V_M | 52 | 5V_M |
| 53 | GND_I | 54 | GND_I |
| 55 | OPEN | 56 | OPEN |
| 57 | 24V_M | 58 | 24V_M |
| 59 | GND_I | 60 | P_RET |

UI returns to the emulator, UO comes from it and UIO direction is profile-specific. The
[24 independent bus switches](../ports.md#cards) and receive gates open on inhibit. Ground
returns are common, 12 interleaved plus four at the ends and supplies. No copper beyond the
lands on 55/56, even on prototypes. Do not join unused supplies. `MOD_OK` is a live active-high
card veto release with a 10 kΩ board pull-down. `MOD_V` is its buffered diagnostic, 0–2.75 V,
isolated when off. Compare against the expected profile, never use it as the only trip.

| M2 odd | Function | M2 even | Function |
|---:|---|---:|---|
| 1 | SOCK_A | 2 | SOCK_B |
| 3 | FB_A | 4 | FB_B |
| 5 | P2_OUT | 6 | P2_RET |
| 7 | T0 | 8 | T1 |
| 9 | T2 | 10 | T3 |
| 11 | GND_I | 12 | GND_I |
| 13 | X | 14 | Power return |
| 15 | A[p] | 16 | B[p] |
| 17 | Gate A feedback | 18 | Gate B feedback |
| 19 | Analog half voltage | 20 | Analog Kelvin return |
| 21 | ADC sense | 22 | ADC Kelvin return |
| 23 | Sense loop out | 24 | Sense loop return |

Only types 5 and 6 populate M2 13–24. Others omit those contacts physically. Keep the full keyed
shell. Pins 1/2 and 15/16 are independent board-to-card permits, 3/4 and 17/18 are separate
readbacks to board. Keep 14 distinct from Kelvin tracks to the pad. See [branch circuit](power.md#target-branch).
Drive both presence loops with different alternating test patterns through 1 kΩ. Short 1 to 60 on M1
and 5 to 6 on M2 on the card. Pull both returns down, check highs and lows, trip on the first
missing transition (design ceiling 10 µs). A cover switch clears the latch before unseating.

## Identity and grant

Fit [ST M24C02-W DS9398 rev 8 pp2,18,20](https://www.st.com/resource/en/datasheet/m24c02-w.pdf),
2.5–5.5 V, 1 mA read maximum under Table 12 conditions. E0–2 low, WC tied high, address 0x50.
Board pull-ups 4.7 kΩ to 3V3_I, start at 100 kHz. Use little-endian fields in a fixed 256-byte record.

| Bytes | Meaning |
|---|---|
| 0–3, 4–7 | ASCII WBC1, then type, hardware revision, profile count (1–12), target mask (bits 0/1 for 5 V 50/100 mA) |
| 8–13, 14–15 | Three unsigned 16-bit peak mA reservations in M1 rail order, then signal-bank technology and connector revision |
| 16–207 | Twelve 16-byte slots. Profile ID, direction/termination flags, three 24-bit masks (from emulator, to emulator, OD), routing ID, maximum clock in kHz (16 bits), two zero bytes |
| 208–251, 252–255 | Zero, followed by CRC-32/ISO-HDLC over bytes 0–251 |

Mask order UI, UO, UIO, bit zero first. Zero unused slots. Each profile ID selects exactly one
reviewed pin map, connector, termination population, peer window and program revision in a local
allowlist. Flags name the used pairs, their directions and permitted termination. Require the
**whole** record to match the independently held template, including rail ceilings and return
routes. CRC detects errors only. Never interpret ID bytes as code or as an authorization.

Strap each T bit (T0 least significant) through 1 kΩ to ground or 3V3_I. Board 47 kΩ to each
rail makes open read midscale. Accept below 0.2 or above 0.8 of rail only, also while running.
A bit is never a floating default. Zero invalid. Check fitted straps, connector and routing by
continuity at assembly. Neither memory nor strap proves assembly correct.

| Code | Only permitted build | Code | Only permitted build |
|---:|---|---:|---|
| 1 | CAN card | 2 | RS-485 card, terminals |
| 3 | RS-485 card, XLR TX | 4 | RS-485 card, XLR RX |
| 5 | PS/2 card | 6 | USB card |
| 7 | MIDI card | 8 | Audio card |
| 9 | RS-232 card | 10 | Two-wire bus card, DALI |
| 11 | Two-wire bus card, M-Bus | 12 | Two-wire bus card, KNX |
| 13 | Two-wire bus card, isolated FT1.2 | 14 | GPIB card |
| 15 | Blank card, reviewed build only | 0 | Refuse |

Read twice at boot and before selection. Missing loop or no response gives `NO_HW`. Unknown,
corrupt, changed or wrong record, wiring code, revision or grant gives `WRONG_HW`. The grant
locks the measured input set, current and voltage budgets, slot 7, image, map, direction, power
mode and deadline. Hardware compares the actual registers with that locked copy. With everything
off, shift the selected 16 bytes plus a 16-byte bitwise inverse over mode-0 SPI, MSB first,
1 MHz proposed, MOD_CS active low. Read the latched pair back on MISO in a second frame.
Invalid length or inverse vetoes arm. Tri-state MISO outside read. Suppress both setup clocks
while locked. A write attempt trips, including during an ID change. The emulator cannot write.

## Hardware sequence

Use the [board latches](../front-end.md#hardware-interlock), [complementary decoders](../ports.md#one-active-port)
and [timed release](power.md#target-branch). The following requirements also define block X1 on
both drawings. Use hardwired comparisons and dominant asynchronous clear outside the routing logic.

1. **Off.** Reset, controller loss, load and bad bias hold all permits low by hardware. Pull down
   at receivers, pull active-low enables up to their local supplies. Power 3V3_I only for ID and
   supervision initially. Check all ports off, including references, termination, branch, discharge,
   gate feedback and both decoders, before loading or writing a new selection. No card installed
   permits only non-card runs after proving the socket empty and its board enables low.
2. **Prepare.** Load with contacts open. Verify ID, capture one grant with ARM low and read back
   the fixed map. Check supply margins and lock both port codes before allowing switched module
   rails. Check the peer independently. Source a target only by the separate procedure, with EN low.
   Require stable bias, both valid voltage paths where fitted and MOD_OK high for 50 ms before
   signal arm. MOD_OK is independent of the signal banks. For a sourcing card, start the
   [assertion deadline](power.md#target-branch) after target verification. For other runs
   check MOD_OK once the requested bias and peer are present, with the power branch open.
   Loss after assertion ends either run immediately.
3. **Connect.** After SUPPLY, allow ≥15 ms for JOIN and ≥50 µs of good contact checks.
   Hold the emulator clock stopped after reset release with UO low. The controller's load drivers
   are now disconnected. Use the [socket equations](../ports.md#socket-interlock) exactly. A and
   B separately qualify SOCK_A/B with connect and validity. Both selections are necessary for EN
   and SEL[M1]. Each coil gate needs its own bank permit and that path's locked use bit.
   X1 waits for both actual banks and a full settling interval before raising SETTLED.
   For types 5 and 6 that is 50 µs with both returns on, within 1 ms of `connect`. Relay
   builds allow 10 ms of motion. Both are proposed limits to qualify.
   `NORMAL = EN & SETTLED` admits receivers and only the requested termination. Allow another
   settling interval for termination. No output until both feedback channels confirm the profile.
4. **Run.** A separate final arm edge, later than SETTLED, allows DRIVE. Discard an earlier or
   simultaneous edge, and one held from before. `GO = NORMAL & DRIVE` is the last hardware
   qualification on every output, including fixed sends, OD, loop and pull sources. Require idle
   direction and driver readback before starting the clock. Gate transmitters with invalid reset
   data to their idle state until the first valid symbol. If the board cannot separate reset
   release, arming and clock start, **deny the run**. No setup writes or role reversals by software.
5. **Trip.** Loss of either presence loop, cover, supply, peer window, supervisor, hardware
   watchdog heartbeat, permit, monitor agreement or valid feedback clears drive, JOIN, connect,
   SETTLED, all receive and termination commands and both banks asynchronously. Clear the CAN
   latch too. Never wait for SPI or relay motion. A termination can remain connected
   until the first healthy relay opens. Block reselection through the entire release interval.
   Retain the first fault and additional stuck or discharge failures. Shutdown continues even if an acknowledgement is missing.
6. **Recover.** Keep the selection frozen. Check every actual enable low and wait the full release
   time after the last gate changes. Verify discharge before removing bias or changing ports.
   Repair a mismatch or stuck stage. Then require a clean reset, all-off check, ARM low, new
   single-use grant, revalidation and a fresh edge. No automatic retry on supply restoration.

### What the monitors prove

* Use independent window comparators on the last A and B gate pins, including the final
  termination and driver gates. For relays also measure each 4.7 Ω source shunt (on 65–140 mV,
  off <10 mV proposed). Compare DE and CAN gate levels against the independently decoded live
  request, allowing ≤100 ns propagation skew. A high gate with no permission kills immediately.
  Compare static gates continuously. In the drawings X1 includes these checks, timing and the
  two independent feedback encoders. Use separate A/B packages even where drawn as one function.
  Require fail-safe inputs on X1 and independent power domains on all X blocks. Hold
  supervisory bias through electronic shutdown. Prove the gates default off even for
  abrupt loss of either side, with no current path from live contacts into a dead rail.
* Return 0.6 V for all off, 2.5 V for selected and settled, 1.5 V for mismatch. Accept ±0.2 V
  windows on the first two only. Board 47 kΩ pull-down makes open invalid. Sense the actual
  branch gates the same way. During a commanded change allow the old valid code only up to
  its deadline, with drive blocked. Latch illegal levels, mixed final states, unexpected changes
  or timeout. Require valid off **before** an on transition. A missing off reply prevents rearm.
* A stuck bank still leaves a second independent series break on every signal. Coil current
  cannot detect a welded contact, nor can gate voltage detect a shorted switch. Verify actual
  open circuits on an isolated fixture between runs, especially after a trip. Never treat a
  timer or control echo as proof of contact continuity. Double faults remain unqualified.
* For a live C1 during Qwiic, both slot decodes are zero. Both CAN relays and termination are
  open, TXD and STB rise to VC, RXD is gated twice and SEL[M1] is false. VC can stay up with
  3V3_I absent. No rail-connected bus clamps, off-state pull to the target or alternate return
  to a UI pin is allowed. Only local ground clamps, protected high-impedance sense and the
  specified common returns remain. Test leakage as well as logic.

### Peers without a supply contact

Do not infer a live peer from idle data, a biased pair, cable presence or local power.
For such a powered peer require a **fixture voltage witness** (X2 on RS-485). A separate
floating bench monitor at the peer compares its supply to the approved window and sends light
to a shrouded card photoreceiver only while valid. No second electrical connector or protocol
output. Use a steady permit with immediate dark veto and a second pulsed channel with missing-edge
watchdog, self-test both off then on before selection. A 5 V fixture example uses the
[half-voltage windows](../target-power.md#voltage-and-current) on every peer. Combine by AND.
Monitor all participants, require unpowered high-impedance I/O and prove the peer stays valid
through release, or use only an isolated passive dummy load. **No monitor, unknown tolerance,
possible phantom power or lost light means no drive.** The witness and its loss delay still
need design verification. MOD_V reports the indicated local rail on these cards, never replaces
that check. For genuinely passive, isolated loads check the source rail and require a keyed,
verified fixture profile. A live signal line is never a substitute for peer power qualification.

## Common parts

* Relay builds use one non-latching [Omron G6K-2F DC5, K106-E1-11 pp3,6](https://omronfs.omron.com/en_US/ecb/products/pdf/en-g6k.pdf)
  per two wires **in each bank**. Pin 1 positive, 8 low-side NMOS, diode cathode to 1, anode
  to 8. NO paths 3–4 and 6–5, 2/7 open. Specify 30 V logic NMOS, ≤1 Ω at 2.5 V and ≥100 mA,
  47 kΩ gate pull-down and ≥100 mA flyback diode. At 26 mA the shunt and switch lose ≤0.15 V.
  Check pickup hot. 3 ms operate/release maxima under test, allow **10 ms** each including
  diode and bounce. 100 mΩ initial per contact, 1 A resistive at 30 V DC, 60 V maximum
  switching voltage separately, 750 VAC open-contact test. Restrict to low-energy bench loads,
  disconnect drivers electronically first and qualify low-current contact reliability and
  actual interruption. No reliance on a relay for sub-microsecond release.
* Use ground-return TVS at the face, before B then A. [TPD2E007 SLVS796I pp3–5](https://www.ti.com/lit/ds/symlink/tpd2e007.pdf)
  on both schematics and bipolar signals within ±12 V, ±13 V operating, 15 pF max at the
  specified bias. The 14 V minimum breakdown is **not** a clamp ceiling. No surge approval.
  For 0–5.25 V lines use [TPD4E05U06 SLVSBO7O p7](https://www.ti.com/lit/ds/symlink/tpd4e05u06.pdf)
  (5.5 V stand-off) or equivalent ground shunts.
  Verify residual stress, capacitance, shorts and rail injection with switches open and closed.
* Run the logic from 3V3_I. TI [1G08 SCES217AA](https://www.ti.com/lit/ds/symlink/sn74lvc1g08.pdf),
  [1G04 SCES214AF](https://www.ti.com/lit/ds/symlink/sn74lvc1g04.pdf) and
  [1G125 SCES223U](https://www.ti.com/lit/ds/symlink/sn74lvc1g125.pdf) pp3,5–6, DBV pinouts.
  Budget 10 ns per gate at ≤15 pF including skew, check actual loads. Use powered-off
  protection and default-deny isolated controls at every independently powered boundary.
  Give each IC 100 nF locally. Current limits, timing allocations, logic blocks, optical
  permits and unspecified parts are **design requirements** until qualified.

[Reproduce the electrical, mapping and budget checks](bench.md#design-checks).
