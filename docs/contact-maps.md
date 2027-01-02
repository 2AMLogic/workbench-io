# Contact maps

**Design only. Nothing has been built or tested.** A contact map follows one emulator program from its signals, through the
[next board](next-board.md), to numbered contacts on the connector that a target plugs into. There are maps for the eight drawn
adapters and the RJ45: 52 programs, and six more paths for the UART programs on RS-232. The other 102 programs wait for an
adapter drawing. [Planned maps](planned-maps.md) cover 38 of them as proposals.

[The maps](../hardware/next-board/contact-maps.json) (written by hand) · [One row per signal](../hardware/next-board/contact-maps.csv) (generated) ·
[Check](../hardware/next-board/contact_maps.py) · [Its tests](../hardware/test_contact_maps.py)

[What was found](#what-was-found) · [Results](#results) · [Format](#format) · [Check](#check) · [Evidence](#evidence)

## Results

Each path has three separate results. None of them implies another.

- **Contacts.** *Traced*: every signal reaches numbered contacts in the schematics. *Partial*: something is missing, and the map says what.
- **Loader.** The program fits in 256 words, or is refused. A refused program still has a map, as a proposal.
- **Electrical.** *Not established*: no result for this path. *Blocked*: a known limit stops it. No path is qualified.

A contact such as J2.3 is contact 3 of connector J2 on that adapter. "Inverted" after a contact means that it moves against the board pin.

<!-- maps -->
| Program | Path | Emulator signal, header contact, target contacts | Contacts | Loader | Electrical |
|---|---|---|---|---|---|
| `uart_tx.asm` | Labelled breakout | UO0 TXD → fast 17 → J3.1, J5.4 | traced | fits | not established |
| `uart_tx.asm` | RS-232 | UO0 TXD inverted → wide 5 → J2.3<br>high RTS → wide 9 → J2.7 | traced | fits | blocked |
| `uart_tx_115200.asm` | Labelled breakout | UO0 TXD → fast 17 → J3.1, J5.4 | traced | fits | not established |
| `uart_tx_115200.asm` | RS-232 | UO0 TXD inverted → wide 5 → J2.3<br>high RTS → wide 9 → J2.7 | traced | fits | not established |
| `uart_tx_9600.asm` | Labelled breakout | UO0 TXD → fast 17 → J3.1, J5.4 | traced | fits | not established |
| `uart_tx_9600.asm` | RS-232 | UO0 TXD inverted → wide 5 → J2.3<br>high RTS → wide 9 → J2.7 | traced | fits | not established |
| `uart_rx.asm` | Labelled breakout | UI1 RXD ← fast 30 ← J4.3 | traced | fits | not established |
| `uart_rx.asm` | RS-232 | UI1 RXD inverted ← wide 7 ← J2.2<br>high RTS → wide 9 → J2.7 | traced | fits | blocked |
| `uart_rx_115200.asm` | Labelled breakout | UI1 RXD ← fast 30 ← J4.3 | traced | fits | not established |
| `uart_rx_115200.asm` | RS-232 | UI1 RXD inverted ← wide 7 ← J2.2<br>high RTS → wide 9 → J2.7 | traced | fits | not established |
| `uart_rx_9600.asm` | Labelled breakout | UI1 RXD ← fast 30 ← J4.3 | traced | fits | not established |
| `uart_rx_9600.asm` | RS-232 | UI1 RXD inverted ← wide 7 ← J2.2<br>high RTS → wide 9 → J2.7 | traced | fits | not established |
| `spi_mode0.asm` | Pmod | UIO0 CS → fast 5 → J2.1<br>UIO1 MOSI → fast 6 → J2.2<br>UIO2 MISO ← fast 7 ← J2.3<br>UIO3 SCLK → fast 8 → J2.4 | traced | fits | not established |
| `spi_mode1.asm` | Pmod | UIO0 CS → fast 5 → J2.1<br>UIO1 MOSI → fast 6 → J2.2<br>UIO2 MISO ← fast 7 ← J2.3<br>UIO3 SCLK → fast 8 → J2.4 | traced | fits | not established |
| `spi_mode2.asm` | Pmod | UIO0 CS → fast 5 → J2.1<br>UIO1 MOSI → fast 6 → J2.2<br>UIO2 MISO ← fast 7 ← J2.3<br>UIO3 SCLK → fast 8 → J2.4 | traced | fits | not established |
| `spi_mode3.asm` | Pmod | UIO0 CS → fast 5 → J2.1<br>UIO1 MOSI → fast 6 → J2.2<br>UIO2 MISO ← fast 7 ← J2.3<br>UIO3 SCLK → fast 8 → J2.4 | traced | fits | not established |
| `spi_mode0_burst3.asm` | Pmod | UIO0 CS → fast 5 → J2.1<br>UIO1 MOSI → fast 6 → J2.2<br>UIO2 MISO ← fast 7 ← J2.3<br>UIO3 SCLK → fast 8 → J2.4 | traced | fits | not established |
| `i2c_std.asm` | Qwiic | UIO2 SCL → fast 7 → J2.4<br>UIO3 SDA ↔ fast 8 ↔ J2.3 | traced | fits | not established |
| `i2c_fast.asm` | Qwiic | UIO2 SCL → fast 7 → J2.4<br>UIO3 SDA ↔ fast 8 ↔ J2.3 | traced | fits | not established |
| `i2c_std_sr.asm` | Qwiic | UIO2 SCL → fast 7 → J2.4<br>UIO3 SDA ↔ fast 8 ↔ J2.3 | traced | fits | not established |
| `i2c_std_sr_poll.asm` | Qwiic | UIO2 SCL ↔ fast 7 ↔ J2.4<br>UIO3 SDA ↔ fast 8 ↔ J2.3 | traced | fits | not established |
| `i2c_fast_sr.asm` | Qwiic | UIO2 SCL → fast 7 → J2.4<br>UIO3 SDA ↔ fast 8 ↔ J2.3 | traced | fits | not established |
| `i2c_fast_sr_poll.asm` | Qwiic | UIO2 SCL ↔ fast 7 ↔ J2.4<br>UIO3 SDA ↔ fast 8 ↔ J2.3 | traced | fits | not established |
| `ws2812.asm` | Labelled breakout | UO7 DIN → fast 26 → J3.15 | traced | fits | not established |
| `swd_probe.asm` | Arm debug | UIO2 SWCLK → fast 12 → J2.4<br>UIO3 SWDIO ↔ fast 11 ↔ J2.2 | traced | fits | not established |
| `can_2a.asm` | CAN | UO0 TXD → fast 17 → J2.7 inverted, J2.2, J4.1 inverted, J4.3<br>UI0 RXD ← fast 29 ← J2.7 inverted, J2.2, J4.1 inverted, J4.3 | traced | fits | not established |
| `onewire_master.asm` | 1-Wire | UIO3 DQ ↔ fast 5 ↔ J2.3, J3.2 | traced | fits | not established |
| `modbus_rtu.asm` | RS-485 and RS-422 | UI1 RX ← fast 29 ← J4.1, J4.2 inverted<br>UO0 TX → fast 17 → J4.1, J4.2 inverted<br>UO1 DE → fast 18 → U1.3 | traced | fits | not established |
| `i2s_tx.asm` | Pmod | UO5 WS → fast 5 → J2.1<br>UO7 SD → fast 6 → J2.2<br>UO6 BCLK → fast 8 → J2.4 | traced | fits | not established |
| `jtag_probe.asm` | Arm debug | UIO0 TMS → fast 11 → J2.2<br>UIO1 TDI → fast 17 → J2.8<br>UIO2 TDO ← fast 29 ← J2.6<br>UIO3 TCK → fast 12 → J2.4 | traced | fits | not established |
| `eth_10bt_p.asm` | RJ45 | UO0 TD+ → TXP → J9.1<br>UIO0 TD- → TXN → J9.2 | traced | fits | not established |
| `eth_10bt_n.asm` | RJ45 | UO0 TD+ → TXP → J9.1<br>UIO0 TD- → TXN → J9.2 | traced | fits | not established |
| `sent` | Labelled breakout | UO0 signal → fast 17 → J3.1, J5.4 | traced | fits | not established |
| `dshot600` | Labelled breakout | UO0 signal → fast 17 → J3.1, J5.4 | traced | fits | not established |
| `wiegand26` | Labelled breakout | UIO0 D0 → fast 5 → J2.1, J5.2<br>UIO1 D1 → fast 6 → J2.3, J5.3 | traced | refused, 453 words | not established |
| `wiegand34` | Labelled breakout | UIO0 D0 → fast 5 → J2.1, J5.2<br>UIO1 D1 → fast 6 → J2.3, J5.3 | traced | refused, 598 words | not established |
| `ft12` | RS-232 | UO0 TXD inverted → wide 5 → J2.3<br>high RTS → wide 9 → J2.7 | traced | refused, 616 words | not established |
| `quadrature` | Labelled breakout | UI0 A ← fast 29 ← J4.1, J5.5<br>UI1 B ← fast 30 ← J4.3 | traced | fits | not established |
| `mdio` | Labelled breakout | UIO1 MDC → fast 6 → J2.3, J5.3<br>UIO0 MDIO ↔ fast 5 ↔ J2.1, J5.2 | traced | fits | not established |
| `ssi` | RS-485 and RS-422 | UIO1 CLK → fast 17 → J4.1, J4.2 inverted<br>high DE, pair 1 → fast 18 → U1.3<br>UIO0 DATA ← fast 30 ← J4.4, J4.5 inverted | traced | fits | not established |
| `biss_c` | RS-485 and RS-422 | UIO1 MA → fast 17 → J4.1, J4.2 inverted<br>high DE, pair 1 → fast 18 → U1.3<br>UIO0 SLO ← fast 30 ← J4.4, J4.5 inverted | traced | refused, 399 words | not established |
| `dht22` | Labelled breakout | UIO0 DATA ↔ fast 5 ↔ J2.1, J5.2 | traced | fits | not established |
| `sdi12` | Labelled breakout | UO0 DATA → fast 5 → J2.1, J5.2<br>UO1 enable<br>UI0 DATA monitor ← fast 5 ← J2.1, J5.2 | traced | fits | not established |
| `nmea0183` | RS-485 and RS-422 | UO0 data → fast 17 → J4.1, J4.2 inverted<br>UO1 DE → fast 18 → U1.3 | traced | refused, 991 words | not established |
| `endat` | RS-485 and RS-422 | UO0 CLOCK → fast 17 → J4.1, J4.2 inverted<br>high DE, pair 1 → fast 18 → U1.3<br>UO1 DATA → fast 19 → J4.4, J4.5 inverted<br>UO2 DE, pair 2 → fast 20 → U2.3 | traced | fits | not established |
| `teds` | 1-Wire | UIO0 DQ ↔ fast 5 ↔ J2.3, J3.2 | traced | fits | not established |
| `quad_decode` | Labelled breakout | UIO0 A ← fast 5 ← J2.1, J5.2<br>UIO1 B ← fast 6 ← J2.3, J5.3 | traced | fits | not established |
| `spi_monitor` | Labelled breakout | UIO0 SCK ← fast 5 ← J2.1, J5.2<br>UIO1 MOSI ← fast 6 ← J2.3, J5.3<br>UIO2 CS ← fast 7 ← J2.5 | traced | fits | not established |
| `ibutton` | 1-Wire | UIO0 DQ ↔ fast 5 ↔ J2.3, J3.2 | partial | fits | not established |
| `wwvb` | Labelled breakout | UO0 signal → fast 17 → J3.1, J5.4 | traced | fits | not established |
| `dcf77` | Labelled breakout | UO0 signal → fast 17 → J3.1, J5.4 | traced | fits | not established |
| `msf` | Labelled breakout | UO0 signal → fast 17 → J3.1, J5.4 | traced | fits | not established |
| `pocsag` | Labelled breakout | UO0 signal → fast 17 → J3.1, J5.4 | traced | fits | not established |
| `ax25` | Labelled breakout | UO0 signal → fast 17 → J3.1, J5.4 | traced | refused, 919 words | not established |
| `track2` | Labelled breakout | UO0 DATA → fast 17 → J3.1, J5.4<br>UO1 STROBE → fast 18 → J3.3 | traced | refused, 522 words | not established |
| `aiken` | Labelled breakout | UO0 signal → fast 17 → J3.1, J5.4 | traced | fits | not established |
| `bacnet` | RS-485 and RS-422 | UO0 TX → fast 17 → J4.1, J4.2 inverted | partial | refused, 299 words | not established |
| `microlan` | 1-Wire | UIO0 DQ ↔ fast 5 ↔ J2.3, J3.2 | traced | fits | not established |
<!-- end -->

## What was found

No drawing disagrees with the routes. These points limit or qualify a path:

| Path | Finding | Effect |
|---|---|---|
| `uart_tx.asm` and `uart_rx.asm` on RS-232 | 1 Mbaud. A wide pin drives up to about 160 kbit/s, and its 3.3 nF with a 300 Ω driver takes about 1 µs to settle (both calculated) | **Blocked.** Use 115200 or 9600 baud |
| All RS-232 | The wide header has no reference contact. The outputs turn on only if the peer holds contact 2 negative, **also for a program that only sends** | The peer must be connected and idle first |
| `ibutton` | The adapter list names an iButton probe. No probe part is chosen, and I found no maker's drawing of its plug. Socket J2 has data on 3 and ground on 2 and 4 | **Partial.** A button holder wired to terminals J3 works on paper |
| 1-Wire socket J2 | The numbers are footprint pads. Their order seen from the front was not checked against the maker's drawing | Check before wiring a plug. Terminals J3 are not affected |
| `bacnet` | The program has no driver enable. Holding it on would block a shared bus | **Partial**, and refused at 299 words |
| `modbus_rtu.asm` | The program's notes expect DE and /RE tied together. The adapter ties /RE to ground, so UI1 also hears the board's own reply | None expected: the program does not read UI1 while it sends, and the receiver reads high on an idle pair |
| CAN, DE-9 | The adapter has ground on contact 3. TI's table of the CANopen plug has a supply there and ground on 6. The CiA document itself was not read | Use terminal J4.2 for the return. Do not plug in a cable with a supply on contact 3 |
| RS-485 | Makers do not agree on which line is A. Here A (+) is above B (−) for a high | Match the lines by level, not by letter |
| `teds` | The DS2430A asks for a pull-up of 0.3 to 2.2 kΩ. The adapter has 4.7 kΩ | Switch in the board's 2.2 kΩ too |
| `spi_mode0.asm` to `spi_mode3.asm` | The first burst sends 0xA5 at 1/4 of the core clock and discards its MISO samples. The second sends 0x3C at 1/10 and echoes one received byte on emulator UO0–7 after CS rises | Only the second burst needs a reply within the [board's estimated read limit](next-board.md#the-two-pin-types). At a 10 MHz core clock it runs at 1 MHz |
| Both RJ45 programs | The jack supplies no reference to the guard. With both headers empty the buffers stay off | Provide an external reference on the fast header as described [below](#rj45-one-path-for-two-programs) |
| `swd_probe.asm` | The adapter has no pull-up on SWDIO | Switch in the board's pull-up on UIO4 |
| Breakout terminals J5 | They carry only UIO0, UIO1, UO0 and UI0 of the 24 signals | `uart_rx*`, `quadrature`, `spi_monitor`, `track2` and `ws2812.asm` need a pin bank |

### RS-232: levels and RTS

The adapter is wired as a computer (DTE). Contact 2 receives, 3 sends, 5 is ground, 7 is RTS out and 8 is CTS in.

| Signal | Emulator | Routing logic | Wide pin | Contact |
|---|---|---|---|---|
| Send, idle | UO0 high | inverted, low | SEL low picks the low supply, about −14 V | 3 negative, mark |
| Receive, idle | UI1 high | inverted | comparator low, below about −1.5 V | 2 negative, mark |
| RTS | none | constant 0, inverted to 1 | W2, header contact 9: SEL high picks the high supply | 7 positive, ON |

W2 is high so that a peer with hardware flow control sees a computer that is ready. It carries no data and is not inverted like the data
lines: for data a high is a space, and for a control line it means ON. It never changes during a run, so it is no handshake.
A half-duplex modem stops receiving while RTS is ON, so `uart_rx*` would get nothing from one. No program reads CTS.

The baud rates assume a 50 MHz core clock. The pinned send and receive programs specify 50, 434 or 5208 core cycles per bit.

### RS-485: two sets of numbers

The Modbus program listens on **emulator** UI1. The adapter's first receiver is on **board** UI0, header contact 29. The routing logic joins them.
Board UI1, contact 30, is the receiver of pair 2. Emulator UO1 goes to board UO1, contact 18, and turns on the driver of pair 1 (U1 pin 3).
A 10 kΩ resistor holds it off at rest. Jumper J2 puts 120 Ω across pair 1, and J3 across pair 2.

`ssi` and `biss_c` send their clock on pair 1 and read pair 2. `endat` sends its clock on pair 1 and data on pair 2, and then lets go of pair 2.

### Pmod: mating numbers and pads

Seen from the front, contact 1 is at the upper right and 7 is below it. The footprint counts from the other end, so contact *n* of the upper row is
pad 13 − 2*n*, and contact *n* of the lower row is pad 26 − 2*n*. Contact 1 is pad 11. The routed board agrees: pad 11 is at the right end of the row farther from the opening.

### RJ45: one path for two programs

UO0 goes to TXP, and UIO0 to TXN. Each drives two 5 V buffers in U109. Each output has its own 78.7 Ω resistor.
R363 and R364 meet at jack pad 1, R365 and R366 at pad 2.
The jack's drawing takes TD+ on pad 1 to cable contact 1, and TD− on pad 2 to contact 2, through a 1:1 transformer. Cable contacts 3 and 6 lead to an unused winding.

`eth_10bt_p.asm` and `eth_10bt_n.asm` each fit the loader. They must run together on two engines at 60 MHz.
Board firmware does not yet set that clock. There is no receiver and there are no link pulses.

**The jack alone cannot enable transmission.** J9 has no VREF. With both adapter IDs zero the [guard](../hardware/next-board/gateware/adapters.vh)
allows no target supplies, so neither VCC_IO nor the divided VCC_HV is available. The Ethernet settings leave the router's ALT_REF off.
That leaves the external input of the [reference selector](../hardware/next-board/generate.py#L478-L485).

The proposed setup uses an external 3.3 V reference on fast header J7 contact 39 with its return on 40 (target-side ground).
Leave the ID contacts open and request no target supplies. With VREF_A1 and VREF_A0 low, U49 selects VREF through R131.
U50 checks the voltage window. A cable contact cannot supply this return through the transformer.

At DC, R131 (10 kΩ) feeds three dividers in parallel (269 kΩ, 1.31 MΩ and 200 kΩ total). With nominal resistances,
an ideal source and switch, and negligible input currents, 3.3 V gives 3.01 V at VREF_SEL. U50 then sees 1.12 V at
UV_IN and 0.23 V at OV_IN, on the required sides of its [roughly 0.4 V thresholds](../hardware/next-board/design.py#L87).

Latch TX_EN high before arming. The [guard](../hardware/next-board/gateware/guard.v) requires both GO and WINDOW_OK.
Only then can a fresh arm assert OUT_EN and enable the U36 latch outputs. TX_EN turns on Q12, pulling TX_EN_N low
at U109 pins 1, 4, 10 and 13. Losing the reference disables the latch outputs. R361 pulls TX_EN low and R362 pulls
TX_EN_N high, so all four buffers float.

### FT1.2: two proposals

| | This map | [Two-wire bus card](protocols.md#card-designs), older |
|---|---|---|
| Physical line | RS-232 on the DE-9: UO0 inverted to contact 3, ground on 5 | Isolated RS-485 pair, A to contact 1 and B to 2, no common wire |
| Levels | One line against ground, about −14 V and the high supply | Two lines against each other |
| Peer | One RS-232 port, which also holds contact 2 negative | An isolated receiver with its own supply, 120 Ω at the far end |
| Isolation | The board's barrier only | A separate isolated supply for the line |
| Status | Adapter drawn. Refused at 616 words | Not drawn. Refused at 616 words |

FT1.2 sets the framing, not the line, so either can be right. It depends on the peer. They are not interchangeable: an RS-485 pair must not go to the DE-9.
The adapter list assigns RS-232, and this map follows it.

## Format

`contact-maps.json` has these parts. Free text is for a person. Programs, lengths, pins, contacts, directions and parts are checked.

| Part | Contents |
|---|---|
| `inventory` | The emulator commit, as in [protocols.txt](protocols.txt) |
| `methods` | How each kind of evidence was made |
| `sources` | Each document once, with `title`, `revision`, `where` (section or page) and `url` |
| `adapters` | What is the same for every program on an adapter |
| `bindings` | Named lists of signals that several programs share |
| `programs` | One entry for each program |

**A program** is keyed by its exact name in the inventory. The ending `.asm` may be left out. It has one `primary` path, and `alternatives` only where `routes.ALSO` declares them.

| Field of a path | Meaning |
|---|---|
| `adapter`, `words` | As in the adapter list and the inventory |
| `disposition` | `available`, or `refused` if the program is too long |
| `contacts`, `missing` | `traced`, or `partial` with what is missing |
| `electrical` | `not established` or `blocked` |
| `reason` | Why a path is refused or blocked |
| `signals` | A list of signals, or the name of a binding |
| `extent` | What the program really sends and reads |
| `equipment` | What has to be connected, and how to set the board |
| `sources` | Names from `sources` |
| `with` | RJ45 only. Each program names the other one, with or without `.asm` |

| Field of a signal | Meaning |
|---|---|
| `signal`, `name` | Emulator pin and its role. `1` is a pin held high |
| `direction` | `out`, `in` or `both`, seen from the emulator |
| `drive` | `push-pull`, `open-drain` or `input`, at the board pin |
| `pin`, `inverted` | Board pin, and whether the routing logic inverts. `null`: the signal only enables another one |
| `while` | The signal that must be high for the pin to drive |
| `polarity`, `release` | What a level means, and what makes the pin let go |
| `extra` | The signal is not in the program's row of [protocols.md](protocols.md) |

| Field of an adapter | Meaning |
|---|---|
| `connectors` | Name and mating `view`. `pads` maps contacts to footprint pads where they differ |
| `channels` | For each board pin: header `contact`, `direction`, `conversion`, and `targets`. `+` follows the board pin, `-` is the inverse. `controls` names the part pin that it switches, and `enable` the pin that turns its driver on |
| `rails`, `returns`, `open` | Supplies and reference, ground, and unused contacts. Include all header rails and their contact numbers, even for unused rails. Mark each permitted supply with `supply: true` |
| `pulls`, `termination`, `jumpers`, `parts` | Every resistor, jumper and converter on the adapter |
| `reference`, `pull_ups`, `release` | Notes that hold for the whole adapter |

J2.1 is mating contact 1. J2:1 is footprint pad 1. Signal targets use mating numbers. Where a connector has a `pads`
table, every mating number needs an explicit entry. For example, J9:8 is a grounded pad on the board. J9.8 would mean cable contact 8.

For an adapter without a drawing, use a [planned map](planned-maps.md#format).

To add an adapter: draw it, set `set` in `adapters.csv`, add its `adapters` entry, and add a path for each of its programs. The check then asks for what is missing.

## Check

```sh
python3 hardware/next-board/contact_maps.py --check   # needs KiCad 10: exit 1 on any problem
python3 hardware/next-board/contact_maps.py           # write the CSV file and the table above
python3 hardware/test_contact_maps.py                 # the same, with faults put in on purpose
```

The check exports netlists from the saved schematics each time, so a changed drawing is found. It compares:

- program names, lengths and signal directions with the inventory and [protocols.md](protocols.md), and routing with [routes.py](../hardware/next-board/routes.py)
- each channel with the netlists: from the routing chip to the header, across to the adapter, and through resistors and converters to every connector contact, with its sense
- the drive modes of proposed paths with the settings the router would use, even when the loader refuses the program
- the fast and wide output enables, the TX_EN latch and inverter, all four buffer enables and both 78.7 Ω branches per Ethernet leg
- the supply permissions with the adapter list, the rail contacts with the headers and the RS-485 data and enable pairs with each transceiver
- every contact, resistor, jumper and converter on an adapter with an entry in the map
- the adapter schematics with their generator, where KiCad's Python and `KICAD_SYMBOL_DIR` are set. Otherwise it says that it skipped this
- the two written files with the maps

It does not follow signals between the emulator slot and the routing chip. `check.py` covers safety rules there, not each signal. It cannot judge the text fields.

## Evidence

| Question | Method | Result |
|---|---|---|
| Which contact is a signal on? | Schematic netlists, compared by program | Checked for all 58 paths |
| Which way round is a connector or a converter? | Makers' documents, listed in `sources` with page numbers | Read for this page, except the three 1-Wire device sheets, which are cited from [protocols.md](protocols.md#voltage-references) |
| Does the routing logic pass each signal? | Logic simulation, `routes.py --check` | Passes for the 50 available paths. The 8 refused ones are checked for valid settings only |
| Can the guard enable the Ethernet buffers? | DC calculation above, then [guard and router logic simulation](../hardware/next-board/gateware/test_guard.v) with both IDs zero, no supplies requested and WINDOW_OK supplied by the test | With the route sealed, GO alone leaves OUT_EN low. A valid window and a fresh arm enable the latch. The analog reference circuit is outside this simulation |
| Do levels and edges work on a path? | No simulation of any adapter. The board's pin circuits have simple models in [next_pins.py](../hardware/sim/next_pins.py) | Not established |
| Does it work? | No measurement | Nothing has been built |

The jack's drawing is a scan, read from an archived copy. Its labels were read by text recognition and agree with the pin names of KiCad's symbol.
