# Contact proposals: vehicle, lighting and building buses, and outside equipment

**Proposals only. No adapter on this page has a schematic, and nothing has been built or tested.** This page covers 20 of the 102
programs that wait for an adapter drawing. It says which contact each signal would reach, or why there is no such path yet.
The 52 programs with drawn adapters or a board port and the 31 planned peripheral programs are in [contact maps](contact-maps.md).

[The map](../hardware/next-board/planned/field.json) (written by hand, with the sources and their pages) · [One row per signal](../hardware/next-board/planned/field.csv) (generated) ·
[Check](../hardware/next-board/planned_maps.py) · [Its tests](../hardware/test_planned_maps.py)

[What was found](#what-was-found) · [Paths](#paths) · [Builds](#builds) · [What each path still needs](#what-each-path-still-needs) · [Hand-off](#hand-off-to-the-capacity-and-mating-check) · [Format](#format) · [Check](#check) · [Evidence](#evidence)

## What was found

- **15 of the 20 programs have a proposed path. Five do not:** `io_link`, `psi5`, `mbus`, `pwm` and `hpil`.
- **IO-Link and PSI5 are too fast for a wide pin.** It takes about 160 kbit/s, which is a pulse of 6.25 µs (calculated). One IO-Link bit at
  230.4 kbit/s lasts 4.34 µs, and half a PSI5 bit lasts 4 µs. A transceiver behind the wide pin does not help. Both have an
  alternative on the fast header, where the adapter does the level conversion. That needs a change to the adapter list.
- **The IO-Link alternative only transmits. It is not a working master.** The L6360 starts with its output off and needs an I2C write first. The program sends
  no wake-up pulse and reads no reply. It [cannot release C/Q and keep the device powered](#io-link-start-up-and-reply).
- **M-Bus needs 36 V.** The board's high-voltage supply ends at 24 V. No step-up converter on an adapter has been designed or checked against the safety rules.
- **J1850 PWM has no transceiver, and HP-IL has no numbered plug.** No part or document with the needed limits was found. SAE J1850 was not read.
- **The other four building buses do not need the wide header or VCC_HV.** Each bus brings its own supply, because the board's is at the wrong voltage,
  lacks the KNX choke or has too high a current limit. The fast header and VCC_IO are enough.
- **J2.3 on LIN, K-line and J1850 VPW can reach 24 V.** These builds require 12 V and ground-referenced 5 V logic.
  The guard can grant power with the wrong settings.
- **A wide pin alone is not a LIN or K-line driver.** In a simple simulation it pulls 12 V through 1 kΩ down to 0.86 V. But it has no series diode, which LIN requires, and it
  drives high as well as low.
- **The HART data enable must be inverted.** The program's enable is high to send, and the AD5700 sends while RTS is low. With the inversion it is also off at rest.
- **Seven programs do not fit in the emulator:** `lin`, `vpw`, `pwm`, `kline`, `opentherm`, `hart` and `x10`. A contact proposal does not change that.

### Vehicle power and start-up

The three wide-header builds need a [9 to 15 V USB-C charger](next-board.md#power) even when the peer supplies itself.
Select 12 V for VCC_HV (`HV_24=0`), set VWH to 5 V and select ground for the wide pins' low level (`VWL_NEG=0`).
The [guard](../hardware/next-board/gateware/guard.v) checks the charger and the adapter's permission for VCC_HV.
It accepts either value of both [selector bits](../hardware/next-board/design.py) and does not check VWH.

- J2.3 is wired straight to VCC_HV. The 5 V clamps on the logic inputs cannot protect the peer or the adapter's 12 V circuits.
  Before use, enforce the voltage selection or protect both against 24 V.
- The proposed series resistors and high clamps still need checking at a 24 V high. LIN and VPW need separate protection or an interlock against a negative low.
  The minimum absolute rating is −0.3 V for TXD and EN on the [TLIN1029-Q1, §7.1](https://www.ti.com/lit/ds/symlink/tlin1029-q1.pdf#page=5)
  and for TX and SLEEP on the [MC33390, Table 2](https://www.nxp.com/docs/en/data-sheet/MC33390.pdf#page=4).
  K-line uses the same ground setting. The [L9637, Table 5](https://www.st.com/resource/en/datasheet/l9637.pdf#page=5) allows TX lows down to −24 V.

For the two-node VPW proposal the adapter carries the secondary load and the peer carries the primary load
([MC33390, Figure 10](https://www.nxp.com/docs/en/data-sheet/MC33390.pdf#page=9)).
SLEEP must rise at least 80 µs before TX rises ([Table 4 and Figure 7](https://www.nxp.com/docs/en/data-sheet/MC33390.pdf#page=7)).
The [program generator](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/examples/protocols/industrial.py#L109-L121)
starts with an active pulse. W2 and W0 share OUT_EN, so holding W2 high during the run alone does not establish this delay.
The start sequence remains unresolved.

### IO-Link start-up and reply

The fast-header proposal uses three outputs: UO0 is data, UO1 is EN C/Q and UO2 is EN L+. UO1 and UO2 are both held high for the whole run.
They rise together and fall together with OUT_EN. That is enough to send and no more:

- In push-pull mode the L6360's receiver is off while EN C/Q is high ([Table 23, p22](https://www.st.com/resource/en/datasheet/l6360.pdf#page=22)).
  The reply needs EN C/Q low.
- L+ is on only while EN L+ is high ([p23](https://www.st.com/resource/en/datasheet/l6360.pdf#page=23)). Dropping OUT_EN to release C/Q also cuts the device's supply.
- After power-on a device may take up to 300 ms before it can detect a wake-up pulse
  ([IO-Link 1.1.4, Table 8, p49](https://io-link.com/fileadmin/user_upload/Downloads/Package_2024/IOL-Interface-Spec_10002_V114_Jun24.pdf#page=49)).

A master needs its program to control EN C/Q separately, with L+ on throughout. The order is: L+ on and C/Q released until the device is ready,
a wake-up pulse of 75 to 85 µs, C/Q released, request, C/Q released for the reply. It also needs a receive input from OUTC/Q.
None of this exists. The pinned program has one output and no such sequence.

### Never connect

- **Mains.** The X-10 and DALI programs are for low-voltage test equipment only.
- **A vehicle battery to J2.3** of the vehicle adapters. It is an output of the board. Battery tests need an input with
  protection, which these builds do not have.
- **VCC_HV to a KNX, DALI or eBUS line.**

## Paths

Three separate results. None of them implies another.

- **Contacts.** *Proposed*: every signal has a header contact, a converter and numbered contacts on paper. *Unavailable*: it does not, and the table below says why.
  *Traced* is not possible here, because it needs a schematic.
- **Loader.** The program fits in 256 words, or is refused.
- **Electrical.** *Not established*: no result. *Blocked*: a known limit stops it.

"Inverted" before the arrow is done in the board's routing logic. After a contact it means that the contact moves against the board pin.

<!-- paths -->
| Program | Path | Emulator signal, header contact, target contacts | Contacts | Loader | Electrical |
|---|---|---|---|---|---|
| `dmx512_tx.asm` | primary: DMX | UO0 TX → fast 17 → J2.3, J2.2 inverted<br>high driver enable → fast 18 → U1.3 | proposed | fits | not established |
| `dmx512_rx.asm` | primary: DMX | UI1 RX ← fast 29 ← J3.3, J3.2 inverted | proposed | fits | not established |
| `dali_master.asm` | primary: DALI | UIO0 TX → fast 17 → J2.1<br>UIO1 RX ← fast 29 ← J2.1 | proposed | fits | not established |
| `midi_tx.asm` | primary: MIDI | UO0 TX → fast 17 → J2.5 | proposed | fits | not established |
| `lin` | primary: LIN | UO0 TX → wide 5 → J2.1<br>high transceiver on → wide 9 → U1.2 | proposed | refused, 333 words | not established |
| `lin_sync` | primary: LIN | UIO0 RX ← wide 7 ← J2.1<br>high transceiver on → wide 9 → U1.2 | proposed | fits | not established |
| `hpil` | primary: HP-IL | UO0 positive → fast 17 → none<br>UO1 negative → fast 18 → none | unavailable | fits | not established |
| `spacewire` | primary: SpaceWire | UO0 data → fast 17 → J2.9, J2.5 inverted<br>UO1 strobe → fast 18 → J2.8, J2.4 inverted | proposed | fits | not established |
| `hart` | primary: Outside equipment | UO0 data → fast 17 → J2.1<br>UO1 enable inverted → fast 18 → J2.2 | proposed | refused, 282 words | not established |
| `x10` | primary: Outside equipment | UO0 gate → fast 17 → J2.1 | proposed | refused, 494 words | not established |
| `knx` | primary: KNX | UO0 pulses → fast 17 → J2.1 inverted | proposed | fits | not established |
| `profibus` | primary: Outside equipment | UO0 Manchester → fast 17 → J2.1 | proposed | fits | not established |
| `io_link` | primary: IO-Link | UO0 TX inverted → wide 5 → none | unavailable | fits | blocked |
| `io_link` | alternative: IO-Link, fast header | UO0 TX → fast 17 → J2.4 inverted<br>high C/Q driver on → fast 18 → U1.9<br>high L+ on → fast 19 → U1.13 | proposed | fits | not established |
| `mbus` | primary: Building buses | UO0 TX → fast 17 → none | unavailable | fits | blocked |
| `opentherm` | primary: OpenTherm | UO0 Manchester → fast 17 → J2.1 | proposed | refused, 567 words | not established |
| `ebus` | primary: eBUS | UO0 TX → fast 17 → J2.1 | proposed | fits | not established |
| `psi5` | primary: Vehicle buses | UO0 TX → wide 5 → none | unavailable | fits | blocked |
| `psi5` | alternative: PSI5 sensor, fast header | UO0 TX → fast 17 → J2.1 | proposed | fits | not established |
| `vpw` | primary: J1850 VPW | UO0 TX → wide 5 → J2.1<br>high transceiver on → wide 9 → U1.1 | proposed | refused, 455 words | not established |
| `pwm` | primary: Vehicle buses | UO0 TX → wide 5 → none | unavailable | refused, 499 words | not established |
| `kline` | primary: K-line | UO0 TX → wide 5 → J2.1 | proposed | refused, 275 words | not established |
<!-- end -->

## Builds

A build is one version of an adapter. J2.3 is contact 3 of connector J2. The converters, pin numbers and resistors are in [the map](../hardware/next-board/planned/field.json).

<!-- builds -->
| Build | Connector, and the view of its contacts | Supplies | Header ground; ID contacts | Pulls and termination | Isolation | Released |
|---|---|---|---|---|---|---|
| LIN | J2: 3 screw terminals. Wires enter from the front, numbered from the left. Contact 3 gives VCC_HV: 12 V required, 24 V possible. Contacts: 1 LIN, 2 GND, 3 VCC_HV | VCC_HV | wide 2 3 4 6 8 10 20; ID wide 18 | TXD 10 kΩ to 5 V, because U1 pulls it low inside. EN 10 kΩ to ground. LIN 1 kΩ and a series diode to the 12 V side, on a jumper. Termination: None beyond the 1 kΩ. Fit its jumper only if this board is the commander | None on the adapter. J2.2 is target-side ground | OUT_EN low: TXD rises, EN falls, and U1 lets go of the bus |
| K-line | J2: 3 screw terminals. Wires enter from the front, numbered from the left. Contact 3 gives VCC_HV: 12 V required, 24 V possible. Contacts: 1 K, 2 GND, 3 VCC_HV | VCC_HV | wide 2 3 4 6 8 10 20; ID wide 18 | TX has 10 to 40 kΩ to VCC inside U1. K 510 Ω to the 12 V side, for a tester. Termination: None beyond the 510 Ω | None on the adapter. J2.2 is target-side ground | OUT_EN low: TX rises, and U1 turns K off |
| J1850 VPW | J2: 3 screw terminals. Wires enter from the front, numbered from the left. Contact 3 gives VCC_HV: 12 V required, 24 V possible. Contacts: 1 BUS, 2 GND, 3 VCC_HV | VCC_HV | wide 2 3 4 6 8 10 20; ID wide 18 | TX has 40 kΩ to ground inside U1. SLEEP 10 kΩ to ground. 4X/LOOP (6) to ground. Termination: Two nodes. The MC33390 is the secondary with 10.6 kΩ from BUS (4) to LOAD (3) and 470 pF from BUS to ground. The primary peer needs 1.5 kΩ and 3.3 nF to ground. Resistors ±5%, capacitors ±10% | None on the adapter. J2.2 is target-side ground | OUT_EN low: TX and SLEEP fall, and the pull-down holds the bus passive |
| PSI5 sensor, fast header | J2: 2 screw terminals. Wires enter from the front, numbered from the left. Contacts: 1 sensor line, 2 GND | VCC_IO | fast 3 4 9 10 15 21 22 27 28 33 34 40 48; ID fast undecided | Q1 input 10 kΩ to ground. Termination: In the ECU | None. J2.2 joins the ECU's sensor return to target-side ground | OUT_EN low: only the steady current flows |
| DMX | J2: 5-pin XLR socket, sends. Facing the socket. Contact numbers are the moulded ones. Contacts: 1 GND, 2 Data 1 out-, 3 Data 1 out+, 4 open, 5 open<br>J3: 5-pin XLR plug, receives. Facing the plug's pins. Contact numbers are the moulded ones. Contacts: 1 GND, 2 Data 1 in-, 3 Data 1 in+, 4 open, 5 open | VCC_IO | fast 3 4 9 10 15 21 22 27 28 33 34 40 48; ID fast 41 42 43 | U1 DE 10 kΩ to ground. Termination: 120 Ω across J3.2 and J3.3 on a jumper, only at the end of the cable. None at J2 | None on the adapter. Both commons are target-side ground | OUT_EN low: DE falls and the J2 pair floats |
| MIDI | J2: 5-pin DIN socket, 180°, MIDI OUT. Facing the socket. Contact numbers are the moulded ones. Contacts: 1 open, 2 GND, 3 open, 4 5V_SW, 5 current sink | VCC_IO, 5V_SW | fast 3 4 9 10 15 21 22 27 28 33 34 40 48; ID fast 41 42 44 | U1 input 10 kΩ to VCC_IO. Termination: None. The peer has 220 Ω and an LED in series | In the peer's optocoupler. J2.2 is the cable shield, grounded at this end only | OUT_EN low: the input rises and the loop current stops |
| DALI | J2: 2 screw terminals. Wires enter from the front, numbered from the left. Either way round. Contacts: 1 DA, 2 return | VCC_IO | fast 3 4 9 10 15 21 22 27 28 33 34 40 48; ID fast 41 43 45 | U1 input 10 kΩ to VCC_IO. Termination: None | U1. J2.2 is the other wire of the pair, not target-side ground. The bus side is fed from the bus | OUT_EN low, or VCC_IO off: Q1 turns off |
| KNX | J2: 2 screw terminals. Wires enter from the front, numbered from the left. Contact 2 is KNX−. Contacts: 1 KNX+, 2 return | VCC_IO | fast 3 4 9 10 15 21 22 27 28 33 34 40 48; ID fast 41 43 45 | U1 input 10 kΩ to ground. Termination: None | U1. J2.2 is not target-side ground. U2 feeds itself and the bus side of U1 from the bus | OUT_EN low: KNX_TX is low and U2 is idle |
| OpenTherm | J2: 2 screw terminals. Wires enter from the front, numbered from the left. Either way round. Contacts: 1 OT, 2 return | VCC_IO | fast 3 4 9 10 15 21 22 27 28 33 34 40 48; ID fast 41 43 45 | U1 input 10 kΩ to ground. Termination: None | U1. J2.2 is not target-side ground. The boiler's 5 to 9 mA feeds the bus side | OUT_EN low: the pair goes to its idle level, low voltage |
| eBUS | J2: 2 screw terminals. Wires enter from the front, numbered from the left. Contact 2 is eBUS −. Contacts: 1 eBUS+, 2 return | VCC_IO | fast 3 4 9 10 15 21 22 27 28 33 34 40 48; ID fast 41 43 45 | U1 input 10 kΩ to VCC_IO. Termination: None | U1. J2.2 is not target-side ground. The bus side is fed from the bus | OUT_EN low: Q1 turns off and the bus supply holds the pair high |
| IO-Link, fast header | J2: M12 socket, 5-pin, A-coded, port class A. Facing the socket: 1 left, 2 top, 3 right, 4 bottom, 5 in the middle. Contacts: 1 L+, 2 open, 3 GND, 4 C/Q, 5 open<br>J3: 2 screw terminals for an external supply. Wires enter from the front, numbered from the left. Contact 1 takes +24 V, contact 2 is its 0 V. Contacts: 1 external, 2 GND | VCC_IO | fast 3 4 9 10 15 21 22 27 28 33 34 40 48; ID fast undecided | EN C/Q and EN L+ 10 kΩ to ground. Termination: None | None on the adapter. The external supply's 0 V joins target-side ground | OUT_EN low: both enables fall together, C/Q floats and L+ is off. Nothing here releases C/Q alone |
| SpaceWire | J2: 9-contact micro-D socket, type A. Facing the socket: 5 to 1 from left to right in the longer row, 9 to 6 below. Figure 5-3 shows it from behind. Contacts: 1 Din+, 2 Sin+, 3 GND, 4 Sout-, 5 Dout-, 6 Din-, 7 Sin-, 8 Sout+, 9 Dout+ | VCC_IO, 5V_SW | fast 3 4 9 10 15 21 22 27 28 33 34 40 48; ID fast 43 44 47 | U1 and U2 inputs 10 kΩ to ground. Termination: 100 Ω across J2.1 and J2.6 (Din), and across J2.2 and J2.7 (Sin). No receiver is fitted, because the program reads nothing. The far end terminates Dout and Sout | None on the adapter. J2.3 is target-side ground | OUT_EN low: both inputs fall, and the pairs hold a steady low. U1 and U2 have no enable |
| Outside equipment | J2: 5 screw terminals. Wires enter from the front, numbered from the left. Contacts: 1 DATA, 2 ENABLE, 3 GND, 4 VCC_IO, 5 5V_SW | VCC_IO, 5V_SW | fast 3 4 9 10 15 21 22 27 28 33 34 40 48; ID fast 43 45 47 | DATA 10 kΩ to ground. ENABLE 10 kΩ to VCC_IO. Termination: None | In the equipment. J2.3 is target-side ground | OUT_EN low: DATA is low and ENABLE is high, which is off for an active-low enable |
<!-- end -->

## What each path still needs

"Commander" is LIN's word for the master. Everything in the last column must exist before the path can be called usable.

<!-- needs -->
| Program | What it does | Equipment | Why not, or how it differs | Still missing |
|---|---|---|---|---|
| `dmx512_tx.asm` | Sends whole universes without end: break, mark, start code 0 and 512 slots of 8N2 at 250 kbaud. Levels follow a fixed pattern | A DMX512 receiver or analyser on J2, with 120 Ω at the end of the cable |  | A schematic and a simulation of the adapter<br>A rule for fitting one cable at a time, or a check that J2 and J3 on one adapter may share a common<br>Earth connection: E1.11 prefers a grounded sender, and the target side floats |
| `dmx512_rx.asm` | Receives without end. Shows channels 1 to 3 on emulator UO0-7 with strobes on UIO5-7, which stay on the board. Ignores packets with another start code | A DMX512 sender on J3. Fit the 120 Ω jumper if this is the end of the cable |  | A schematic and a simulation of the adapter<br>Isolation: E1.11 prefers an isolated receiver. The computer side is isolated here, but other target-side cables are not |
| `dali_master.asm` | One control gear at short address 0: sets level 0x54 once, then asks for the actual level without end. A valid answer appears on emulator UO0-7. No addressing, no other masters | One DALI gear and a separate DALI bus supply: 12 to 20.5 V at the output, limited to 250 mA. VCC_HV offers 12 or 24 V and cannot be that supply |  | A schematic and a simulation of the adapter<br>Switch and bridge rated for the supply's full 250 mA, with a low of 4.5 V or less at the bus<br>An insulation requirement: DALI wiring may run beside mains, and the board's barrier has no safety rating |
| `midi_tx.asm` | Sends three messages on channel 3: note on, modulation and note off, 31250 baud. Receives nothing | One MIDI IN with an optocoupler. 5V_SW and VCC_IO on |  | A schematic and a simulation of the adapter<br>Loop current with the lowest 5V_SW and the peer's largest LED voltage |
| `lin` | Sends one commander frame: break, sync, ID 0x12, two bytes and enhanced checksum, 19200 baud. Does not listen | A LIN responder with its own supply or powered from J2.3. Fit the 1 kΩ jumper. Never connect a vehicle battery to J2.3. A 9 to 15 V USB-C charger is required even for a self-powered peer. Select 12 V (HV_24=0), 5 V high and ground low (VWL_NEG=0) | 333 words, and the loader takes 256 | A schematic and a simulation of the adapter<br>Enforcement or protection at J2.3 and the 12 V circuits. The guard allows 24 V on VCC_HV<br>Logic input protection against a 24 V high and a negative low. The guard checks neither level<br>A shorter program |
| `lin_sync` | Reads one header: checks the break, measures the bit time from the sync byte and samples the ID. Shows the count, then the ID, on emulator UO0-7. Checks no parity, data or checksum | A LIN commander. Remove the 1 kΩ jumper if the commander has its own. Never connect a vehicle battery to J2.3. A 9 to 15 V USB-C charger is required even for a self-powered peer. Select 12 V (HV_24=0), 5 V high and ground low (VWL_NEG=0) |  | A schematic and a simulation of the adapter<br>Enforcement or protection at J2.3 and the 12 V circuits. The guard allows 24 V on VCC_HV<br>Logic input protection against a 24 V high and a negative low. The guard checks neither level<br>Bench proof that the board's reading threshold follows RXD at 19200 baud |
| `hpil` | Sends two frames once: Interface Clear and a data frame. Does not read the frames that come back round the loop | An HP-IL device with its IN on our OUT and its OUT back to our IN | No plug with numbered contacts has been identified, and no driver has been chosen for the three levels | A source and contact numbers for the HP-IL plugs: the manual shows HP's own two-wire connector and gives no part number or contact numbers<br>A pulse transformer and three-level driver that stay in the window of Figure 3-3: 1.35 to 2.2 V, edges of 30 to 120 ns, and the impedance of Figure 3-4<br>A receiver and a program for the returning frame. Every loop device passes frames on and expects the sender to take them back |
| `spacewire` | Sends NULLs at 10 Mbit/s until reset. Reads nothing, so no link can start | A SpaceWire analyser or receiver that reports NULLs. A cable of type A crosses the pairs: our contact 9 is the far contact 1 |  | A schematic and a simulation of the adapter<br>Skew between data and strobe through the isolators, routing logic, pins and drivers, against the 100 ns bit<br>A receiver and another program for a real link |
| `hart` | Sends one request for the unique ID to address 0, with five preambles, 8O1 at 1200 baud. Does not read the answer | An external HART modem such as the AD5700 (TXD on J2.1, RTS on J2.2, IOVCC on J2.4), its coupling, and a 4-20 mA loop with its own supply and 230 to 600 Ω | 282 words, and the loader takes 256 | A choice of modem. Without the inversion a modem with an active-high enable would send at rest<br>Coupling and isolation between modem and loop<br>A shorter program |
| `x10` | Sends the address A1 twice as 1 ms gates, timed from a made-up 60 Hz clock. Makes no carrier and does not see the mains | A test simulator with an isolated logic input, its own 120 kHz source and a low-voltage zero-crossing signal. **Never connect mains** | 494 words, and the loader takes 256 | A named simulator with input limits<br>A zero-crossing input in the program. Without one, a receiver on real mains timing will not decode it<br>A shorter program |
| `knx` | Sends one octet, 0xBC with even parity, 9600 bit/s. No telegram, no collision check and no acknowledge | A KNX power supply with its choke, and a bus monitor. VCC_HV must not feed the bus: it has no choke |  | A schematic and a simulation of the adapter<br>Voltage limits of every part against the equalization pulse: the chip allows 45 V at most |
| `profibus` | Sends a preamble and start delimiter once, 31.25 kbit/s. No frame follows, and the output stays low afterwards | An external fieldbus transceiver (MAU) such as the AMIS-49200 with TxS on J2.1, a PA supply or segment coupler, and 100 Ω with 1 µF at both ends of the pair |  | A send enable. The program has none, and a MAU that is always on would hold the pair after the last symbol. The test equipment must time it<br>The MAU's line circuit and its polarity<br>A jabber limit: the AMIS-49200 has none |
| `io_link` | Sends one TYPE_0 read request for the minimum cycle time, 230400 baud, 8E1. No wake-up pulse and no reply | An IO-Link device on an M12 cable | A wide pin takes pulses of 6.25 µs or more (the board's estimate of 160 kbit/s). One bit lasts 4.34 µs. A transceiver behind a wide pin has the same limit | A wide pin that is fast enough, or the alternative below<br>A driver for 100 mA steady and 500 mA for the 80 µs wake-up. At 24 V the wide pin's 352 Ω and more allow about 67 mA<br>A device supply of 200 mA, with 400 mA pulses. VCC_HV gives about 100 mA |
| `io_link`, alternative | Transmit only, as for the primary path. Without a wake-up pulse a device in its standard mode does not answer, and C/Q is never released for a reply | An IO-Link device on J2 and a 24 V supply of at least 400 mA on J3 | A fast pin carries the logic signal and an L6360 drives C/Q, so the wide pin's 160 kbit/s limit does not apply. The 24 V comes from outside. adapters.csv would also have to allow: fast header, VCC_IO | A schematic and a simulation of the adapter<br>Settings for the L6360. It starts with C/Q off and needs an I2C write, which neither the program nor the board does<br>Control of EN C/Q (UO1) by a new program, separate from EN L+ (UO2). Both are held high here and fall together with OUT_EN. EN C/Q high turns the receiver off, and dropping both cuts the device's supply<br>A start sequence with L+ held on throughout: C/Q released for up to 300 ms until the device is ready, a wake-up pulse of 75 to 85 µs, C/Q released again, then the request<br>A receive path from OUTC/Q (11), with C/Q released for each reply<br>An adapter-list change: fast header, VCC_IO allowed, and this adapter's ID on that header<br>Input levels of the L6360 against the board's level |
| `mbus` | Sends one short frame, SND_NKE to address 1, 2400 baud, 8E1. Does not read the acknowledge, which is a current | An M-Bus slave | The master's mark level is 36 V nominal. VCC_HV and the wide pins end at 24 V, and no step-up converter on an adapter has been designed or checked against the safety rules. From 24 V the space level would be 12 V at the source, the lowest level allowed anywhere on the cable | A supply of 36 V, or an external M-Bus level converter with its own supply<br>A converter that steps the bus by 12 V and measures 11 to 20 mA of answer current<br>A current path back to the emulator and a program that reads it |
| `opentherm` | Sends one request for the boiler temperature, 1 kbit/s, as the room unit. Does not read the answer, which is a current | A boiler simulator with the OpenTherm current source: 5 to 9 mA idle, 42 V at most when open. The board supplies nothing | 567 words, and the loader takes 256 | A schematic and a simulation of the adapter<br>A shunt regulator that holds both levels at 5 to 9 mA and survives 42 V<br>A shorter program |
| `ebus` | Sends one SYN symbol, 0xAA, 2400 baud. No arbitration, so do not use it on a bus that has a master | An eBUS supply of 15 to 24 V, limited to 50 to 100 mA, and a decoder. VCC_HV has a higher current limit and must not feed the bus |  | A schematic and a simulation of the adapter<br>A low level of 8 to 10 V at the largest bus current, and a falling edge within 10 µs |
| `psi5` | Sends one 10-bit sensor word with start bits and parity, 125 kbit/s. Does not watch for the ECU's sync pulse | A PSI5 receiver (ECU) that supplies the sensor line | A wide pin takes pulses of 6.25 µs or more (the board's estimate of 160 kbit/s). Half a bit lasts 4 µs. This adapter has only the wide header | The alternative below, or a wide pin that takes 4 µs pulses |
| `psi5`, alternative | As for the primary path | A PSI5 receiver that supplies the line with 5.5 to 11 V. VCC_IO on. No board supply may reach J2 | A fast pin switches the current sink, so the wide pin's limit does not apply. adapters.csv would also have to allow: fast header, VCC_IO | A schematic and a simulation of the adapter<br>A current sink of 22 to 30 mA that is accurate from 4 to 16.5 V, with controlled edges<br>An adapter-list change: fast header, VCC_IO allowed, and this adapter's ID on that header |
| `vpw` | Sends one diagnostic request with CRC, 10.4 kbit/s. Does not listen, so it cannot give way to another sender or read a reply | One primary J1850 VPW node with 1.5 kΩ and 3.3 nF on a private bus, powered separately or from J2.3. Never connect a vehicle battery to J2.3. A 9 to 15 V USB-C charger is required even for a self-powered peer. Select 12 V (HV_24=0), 5 V high and ground low (VWL_NEG=0) | 455 words, and the loader takes 256 | A schematic and a simulation of the adapter<br>Enforcement or protection at J2.3 and the 12 V circuits. The guard allows 24 V on VCC_HV<br>Logic input protection against a 24 V high and a negative low. The guard checks neither level<br>A start sequence that holds TX low while SLEEP (W2) is high for at least 80 µs before the first TX pulse. The program starts active and the router gives no setup delay<br>Confirmation that the MC33390 is available<br>A shorter program |
| `pwm` | Sends one diagnostic request with CRC, 41.6 kbit/s. Does not listen | A J1850 PWM node on a private bus | 499 words, and the loader takes 256; no transceiver or specification with limits for the two-wire bus has been identified. A wide pin alone cannot drive high and then let go | SAE J1850 itself, for the levels, edges and loads of the pair. It was not read<br>A transceiver, or a checked discrete circuit: BUS+ needs a switch to about 5 V that lets go when passive, and BUS− one to ground. The ELM327 data sheet shows a circuit but gives no limits for the bus<br>A check of the wide pin's heat budget: pulses of 8 µs are only 1.3 times the shortest it takes<br>A shorter program |
| `kline` | Sends one request for supported PIDs, 10400 baud, with 5.77 ms between bytes. It assumes that the link is already initialized. Does not read the answer | An ISO 9141-2 simulator powered separately or from J2.3. Never connect a vehicle battery to J2.3. A 9 to 15 V USB-C charger is required even for a self-powered peer. Select 12 V (HV_24=0), 5 V high and ground low (VWL_NEG=0) | 275 words, and the loader takes 256 | A schematic and a simulation of the adapter<br>Enforcement or protection at J2.3 and the 12 V circuits. The guard allows 24 V on VCC_HV<br>Check the clamp at a 24 V high and the input network at a negative low. L9637 TX itself accepts lows down to −24 V<br>The slow initialization and a receive path. A real control unit does not answer without them<br>A shorter program |
<!-- end -->

## Hand-off to the capacity and mating check

For [#103](https://github.com/2AMLogic/workbench-io/issues/103). Paths, contacts and sources are in the CSV and JSON files. These points need a decision or a check there:

| Point | Programs |
|---|---|
| Allow the fast header and VCC_IO for "Vehicle buses" and "IO-Link", and give each an ID that is free on the fast header. Or drop these programs | `psi5`, `io_link` |
| Count three fast outputs for the present transmit-only IO-Link proposal. UO0 sends data, UO1 enables C/Q and UO2 must hold L+ on at J2.1 from J3.1 | `io_link` |
| A working IO-Link master also needs a fast input, and [UO1 controlled by the program separately from UO2](#io-link-start-up-and-reply) | `io_link` |
| Choose the ID contacts marked "undecided" in the builds table. All other ID contacts come from adapters.csv | `psi5`, `io_link` |
| "Building buses" can go to the fast header alone, without VCC_HV, unless M-Bus finds a way to use them | `dali_master`, `knx`, `opentherm`, `ebus`, `mbus` |
| "Vehicle buses" needs three builds on the wide header, or one board with three transceivers. One ID covers them all, so the software cannot tell which is fitted | `lin`, `lin_sync`, `kline`, `vpw` |
| The four building-bus builds also share one ID | `dali_master`, `knx`, `opentherm`, `ebus` |
| The DMX adapter has two XLR connectors. Check that they fit on the adapter's edge | `dmx512_tx`, `dmx512_rx` |
| Current from VCC_HV for the transceiver, the regulator and the target on J2.3. VCC_HV gives about 100 mA | `lin`, `lin_sync`, `kline`, `vpw` |
| Require the charger, 12 V on J2.3 and 5 V high with ground low. Resolve the [missing enforcement or protection](#vehicle-power-and-start-up) against 24 V and negative drive | `lin`, `lin_sync`, `kline`, `vpw` |
| Check the two loads and how W2 can wake the transceiver at least 80 µs before the first W0 pulse | `vpw` |
| Programs longer than 256 words | `lin`, `vpw`, `pwm`, `kline`, `opentherm`, `hart`, `x10` |
| Programs that send a request and never read the reply | `lin`, `kline`, `vpw`, `pwm`, `opentherm`, `hart`, `mbus`, `io_link` |
| Equipment outside the board: modem, loop and supply; isolated simulator; fieldbus transceiver, supply and terminators | `hart`, `x10`, `profibus` |

**Reconciliation.** adapters.csv gives these eight adapters 20 programs. The map has 20 keys: none missing, extra or twice. 13 wait and 7 are refused, as in
[routes.csv](../hardware/next-board/routes.csv). The other 82 planned programs are not covered here.

## Format

`planned/field.json` has these parts. Free text is for a person.

- `builds`: connectors, `channels`, rails, returns, open contacts, pulls, termination, isolation and release.
- `connectors`: the mating view, its `source`, and `contacts` with the role of each contact in order. `GND` is target-side ground, `return` is the other wire of an isolated bus and
  `external` is a supply from outside. The source is "our choice" for screw terminals only. Every channel, rail, return, feed and switched output must match these roles.
- `ground` and `grounded`: the header's ground contacts, and the ID contacts that the adapter grounds. The ID is `undecided` on a header that adapters.csv does not give the adapter. On the fast header, 40 is the ground beside VREF.
- `channels`: board pin, header contact, converter, and either a `line` with target contacts (+ or −) or a part's `controls`. `names` lists the signals it may carry, and `inverts` those that the board must invert.
  A control must be held high. A line must carry a program signal under its name in [protocols.md](protocols.md).
- A contact in `shared` carries exactly one input and one output, as on LIN and DALI. Each pair in `terminated` has a termination only, as on SpaceWire's unused inputs.
- `feeds` lists external supply inputs. Each `switched` output names its role in `line`, its input in `from`, the board pin in `enable` and the switch input in `control`.
  Every path on this build must hold that board pin high. For IO-Link, UO2 drives EN L+ on [L6360 pin 13](https://www.st.com/resource/en/datasheet/l6360.pdf#page=3).
- `programs`: a key is the exact name in [protocols.txt](protocols.txt). Each has one `primary` path, and `alternatives` where the connector, converter or permissions differ.
- Each path: `disposition` (`waiting` or `refused`), `contacts` (`proposed` or `unavailable`), `electrical`, its signals, the shortest pulse in µs, `extent`, `equipment`, `missing` and `sources`.
- `permission`: the exact `headers` and `supplies` that an alternative needs beyond adapters.csv. A primary path cannot have one.
- `sources`: title, revision, pages and address of each document.

## Check

```sh
python3 hardware/next-board/planned_maps.py --check   # exit 1 on any problem
python3 hardware/next-board/planned_maps.py           # write the CSV file and the tables above
python3 hardware/test_planned_maps.py                 # the same, with faults put in on purpose
```

It fails when:

- a program is missing, extra, unknown or there twice, or another adapter or port also claims it
- the adapter, word count or loader result disagrees with the primary row in routes.py, the assignment in adapters.csv or the inventory in protocols.txt
- the shared contact-map check finds a missing, duplicate, inconsistent or nonempty route in routes.csv
- a path claims to be traced, available or routed, or has a field that belongs to a drawn adapter
- a signal's direction differs from [protocols.md](protocols.md), or the routing logic cannot make the path
- a header, ground or ID contact is wrong, or a connector contact has no role or two
- a channel, rail, return, feed or switched supply is on a contact with another role in the mating view
- a build uses a header or supply that neither adapters.csv nor the path's exact `permission` allows
- two signals use the same board pin, a program signal is there twice, or a switched supply lacks its enable
- a control follows data, a line is held high, or a signal is on the wrong channel or wrongly inverted
- a wide pin would have to send a pulse shorter than 6.25 µs, and the path is not blocked
- a reason, source or prerequisite is missing, or a written file is out of date

**A proposal cannot count as more.** `contact_maps.py` keeps these programs outside the drawn and peripheral maps. `routes.py` keeps them waiting or refused, with an empty route.
When an adapter gets a schematic, its programs move to the contact maps.

## Evidence

| Method | What it covers |
|---|---|
| Schematic | The next board's header only. None for these adapters |
| Connector documents | Contact numbers of XLR, DIN, M12 and micro-D, from the standards. The screw terminals are our own choice |
| Data sheets and specifications | Converter pins, levels and limits. Some are archived copies, and the M-Bus text is a web page "for information only" |
| Calculation | The 160 kbit/s limit, bit times and currents |
| Logic simulation | The proposed settings pass both levels in the right direction through `router.v`. No timing, no levels and no protocol |
| Electrical simulation | None for the adapters. [`next_pins.py`](../hardware/sim/next_pins.py) has the wide pin alone |
| Measurement | None |
