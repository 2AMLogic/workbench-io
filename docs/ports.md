# Ports of the next board

**Design proposal, 2027-01-01. Nothing here has been built, ordered or tested.** Every figure is a datasheet value, a
calculation or a labelled estimate. The [first board](concept.md), its firmware, the emulator and the contest entry are
unchanged. Ordering parts or boards still needs Robb's approval.

The [first board](parts.md#target-connector) has one ribbon header and a small trigger header. This proposal gives the
next board familiar connectors so that common targets need fewer single wires (Robb, 2027-01-01):
[USB-C](#power-inputs), a 24 V [DC barrel jack](#power-inputs), an [RJ45](#rj45) for 10BASE-T transmit, a
[Qwiic](#qwiic) connector, the 10-pin [Arm debug](#arm-debug) connector, a [Pmod](#pmod), pluggable
[screw terminals](#terminals), a 26-way [header](#header) and one [card slot](#cards). Only one target port is ever
connected.

## Sources and assumptions

| Taken from | At | What |
|---|---|---|
| [PR #64](https://github.com/2AMLogic/workbench-io/pull/64) (issue #63) | head `5338ac7` | The [pin cell](#cells-and-ports), its 24 identical cells, the `M1` card connector, the DC input chain, the lock-out equations and the speed estimates. Unmerged, so an **assumption** here |
| [PR #73](https://github.com/2AMLogic/workbench-io/pull/73) (issue #72) | head `45c2064` | Which ports may supply a target, at what voltage and limit, the two switches in each power branch and the five-step sequence. Unmerged, so an **assumption** here |
| [Robb's barrier direction](https://github.com/2AMLogic/workbench-io/pull/64#issuecomment-8288721553), to be worked in #75 | comment of 2027-01-01 | USB, the main controller and the emulator on the computer side; the pin cells, I/O controller, logic chip, DC input, target supply and cards on the isolated side, ground `GND_I` |
| [Robb's logic-chip decision](https://github.com/2AMLogic/workbench-io/pull/64#issuecomment-8289177790) | comment of 2027-01-01 | A small programmable logic chip on the target side routes any emulator signal to any pin cell or card signal. It stays off until configured, and the hardware lock-out overrides it |
| [Robb's port-power decision](https://github.com/2AMLogic/workbench-io/issues/66#issuecomment-8288763532) | comment of 2027-01-01 | The next board may power targets under #72. The first board keeps safety rule 5 |
| [The PoE study](poe.md) | `main` at `53880e8` | The RJ45 power pairs, 44 to 57 V at a PoE source, and the unresolved reversed source |
| Emulator programs | commit [`c018ba5`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/tree/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a) | Pin assignments in [the program table](protocols.md), and [DR 0029](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/spec/decision-records/0029-10base-t-transmit-in-firmware.md) for 10BASE-T |

If #64 or #73 changes before it merges, the port table and the [conflicts](#conflicts) have to be read against the
merged text. **IEEE Std 802.3 was not read for this document either** (see [poe.md](poe.md#sources)). Nothing below
says what the standard requires.

## Cells and ports

```text
computer side, USB ground                 ║ barrier            target side, GND_I
emulator UI0–7, UO0–7, UIO0–7             ║ ISO776x isolators  32 channels, then the logic chip (routing, dead time)
main RP2350B ── grant, ARM, lock-out ═════╗║═╗══════════════════╗ I/O RP2350B (settings only)   hardware lock-out
                                          ║                    24 pin cells, each with its own off state
                                          ║                      └── port gates ──► Header (12)  Qwiic (2)  Arm debug (4)  Pmod (8)  Terminals (4)
                                          ║                      └── UO0, UIO0 ──► two isolator channels ──► RJ45 driver
                                          ║                      M1 (24 signals through 3.3 V FET switches) ──► one card
                                          ║                      24 V jack ─► rails ─► target supply (switched, off by default)
```

- **Cells.** Each of the 24 emulator signals has one [pin cell](https://github.com/2AMLogic/workbench-io/blob/5338ac792bb400cee713c6aaed0b7c9ea4bc8616/docs/front-end.md#the-pin-cell)
  on the main board (PR #64). A cell is named here by the emulator pin it serves when no logic chip is fitted: cell
  `UIO3` is the cell wired to `UIO3`. Every drive path into a cell's contact node passes through a transistor that is off
  unless the hardware lock-out lets it conduct: the push-pull series FET, the open-drain sink, the three pull-up pairs and
  the 12–24 V stage. The receiver divider (about 5.6 µA) stays attached. **These transistors are the second disconnect behind the port gates.**
- **Routing.** With the logic chip, the I/O controller may send any emulator signal to any cell, and return any cell's
  receiver to any emulator input. Without the chip, each cell serves the pin it is named after. The routing is written
  only while outputs are off, and is read back and compared with the grant before arming (PR #64, "Hardware interlock").
- **Ports.** A target port is a connector whose contacts reach cells through **port gates**: a back-to-back pair of
  N-channel FETs in series with each contact, the same `DMN65D8L` pair PR #64 uses for the pull-ups. A gate passes
  0 to 5.31 V and blocks ±25.45 V when off (PR #64 table "Every supply switch", Diodes DS35923 Rev. 7-2 p2). Its
  gates come from the 12 V rail through a driver that only the [port decoder](#one-active-port) enables. The cells'
  own transistors behind the gates are a second, independent disconnect. The RJ45 has its own [driver](#rj45), and
  `M1` its 3.3 V [FET switches](#cards).
- **Only one port is connected at a time**, by hardware. See [One active port](#one-active-port).

### What each candidate becomes

| Candidate | Where | Reason |
|---|---|---|
| USB-C | Main board, computer side | Host link and base power. Unchanged from the first board ([J1](parts.md#target-connector)) |
| 24 V DC barrel | Main board, target side | Required. More power than USB can give, next to the rails that use it ([Power inputs](#power-inputs)) |
| RJ45 | Main board, target side | Required. 10BASE-T transmit only, through its own driver and transformer ([RJ45](#rj45)) |
| 4-pin JST-SH, Qwiic | Main board | Two wires carry every I2C sensor. 3.3 V only ([Qwiic](#qwiic)) |
| 10-pin Arm debug | Main board | SWD and JTAG in the connector targets already have ([Arm debug](#arm-debug)) |
| 12-pin Pmod | Main board | SPI, JTAG and I²S on existing Pmod boards ([Pmod](#pmod)) |
| Pluggable screw terminals | Main board | 1-Wire, Wiegand, single-wire sends and slow inputs. 12 and 24 V modes stay [limited](#terminals) ([Terminals](#terminals)) |
| 26-way header | Main board | The twelve cells at 0.1 inch, for everything else within 1.2 to 5 V ([Header](#header)) |
| 9-pin D-sub | Plug-in card | CAN and RS-232 transceivers differ; one card each ([Cards](#cards)) |
| 5-pin XLR or terminals | Plug-in card | RS-485 and RS-422 need their own transceiver ([Cards](#cards)) |
| 5-pin DIN | Plug-in card | MIDI needs an isolated input and a current-loop output ([Cards](#cards)) |
| 6-pin mini-DIN and USB-A | Plug-in card | PS/2 and low-speed USB, with the USB resistor and power rules ([Cards](#cards)) |
| 3.5 mm jack and BNC | Plug-in card, later | Audio and tape need filtering and level setting. Coax and fast differential outputs are deferred by #69 ([Cards](#cards)) |
| 24-way GPIB | Plug-in card | 48 mA open-collector bus drivers and termination ([Cards](#cards)) |

Omitted from the main board: every connector whose bus needs a transceiver. Putting it on the main board would also
put CANH, RS-485, MIDI current loops and 48 mA GPIB drivers beside 5 V logic on one board.

<!-- ports:begin -->
### The kept ports

Program rows in [protocols.md](protocols.md) name a port by the first word of this table. `External` and `Unsupported`
in a row mean no port here can carry it; the row says why.

| Port | Board | Contacts with a signal | Voltage at the contact | May supply a target | Protection | Conversion | Programs |
|---|---|---|---:|---|---|---|---|
| `RJ45` | Main | 2 of 8 | Isolated by the transformer | Only through the optional PoE section (#68) | Transformer, 2 kV capacitor to `GND_I`, ESD array on the chip side | None: the emulator sends Manchester. A driver and a transformer | `eth_10bt_p`, `eth_10bt_n` |
| `Qwiic` | Main | 2 | 3.3 V logic, following the port supply | Yes, 3.3 V at 50 or 100 mA (#73) | ESD array at the connector, port gate, cell's 22–35 mA sink limit | None | `i2c_*`, `wii_nunchuk` |
| `Arm debug` | Main | 4 | 1.2 to 5 V, following pin 6 | No. Pin 6 is sense only (#73) | ESD array, port gate, 220 Ω in the cell | None | `swd_probe`, `jtag_probe` |
| `Pmod` | Main | 8 | 1.2 to 5 V, following the supply pins | Yes, 3.3 V at 50, 100 or 250 mA (#73) | ESD array, port gate, 220 Ω in the cell | None | `spi_mode*`, `jtag_probe`, `i2s_tx` |
| `Terminals` | Main | 4 | 1.2 to 5 V following pin 2. 12 and 24 V modes [limited](#terminals) | Yes, 3.3 or 5 V at 50 to 500 mA on a separate keyed plug (#73) | TVS at the connector, ESD array, port gate, 220 Ω in the cell | None in this proposal | `onewire_master`, `wiegand*`, `lin_sync`, `dht22`, `teds`, `ibutton` |
| `Header` | Main | 12 | 1.2 to 5 V following pin 1 | No. Pin 1 is sense only | ESD array at the connector, port gate, 220 Ω in the cell | None | `uart_*`, the `Logic` and `Drain` rows |
| `CAN card` | Card | 2 bus wires | CANH and CANL from the transceiver | 5 V at up to 100 mA from the card (PR #64) | Relay on both wires, TVS, isolated driver supply | TCAN1042H transceiver | `can_2a` |
| `RS-485 card` | Card | 1 pair, or 2 pairs for RS-422 | RS-485 levels from the transceiver | No in this proposal | TVS, current-limited drivers, optional termination | THVD1450 transceiver | `modbus_rtu`, `dmx512_*`, `ssi`, `biss_c`, `endat`, `nmea0183`, `bacnet` |
| `Keyboard/USB card` | Card | 2 for PS/2, 2 for USB | 5 V | Yes, 5 V at 50 or 100 mA on one socket (#73) | ESD array, 220 Ω in the cell, current-limited VBUS | None for PS/2. USB needs a line interface and a 1.5 kΩ pull-up (estimate) | `ps2_device`, `ibm_xt`, `ibm_at`, `usb_ls_tx` |
| `MIDI/audio card` | Card | 2 MIDI wires, 2 jacks | 5 V logic at the card, 5 mA current loop out | No in this proposal | Optocoupler in, current-limited loop out, RC filters | Optocoupler, filters, level setting | `midi_tx`, `bell103`, `bell202`, `kansas`, `bbc_tape`, `spectrum`, `datasette`, `ltc`, `spdif` |
| `RS-232 card` | Card | TX, RX and handshakes | RS-232 levels | No | ESD array at the connector, ±15 V bus terminals | TRS3232E transceiver | `uart_*` at RS-232 levels, `lk201` (RS-423, to check) |
| `Two-wire bus card` | Card | 2 bus wires | DALI 10 to 22.5 V; M-Bus and KNX later | No. Isolated and separately supplied | Isolation, bus current limit up to 250 mA | Driver to choose (#69) | `dali_master`, `mbus`, `knx`, `ft12` |
| `GPIB card` | Card | 16 of 24 | 4.75 to 5.25 V bus levels | No | Bus transceivers, termination on the card | SN75160B and SN75161B | `gpib` |
| `Blank card` | Card | Any of 24 | Set by the user's circuit, within `M1` limits | No | The `M1` switches and the user's own limits | The user's | `epp`, `hub75` as a wide port |
| `USB-C` | Main | Host link | 5 V in | Not a target port | First-board circuit | None | none |
| `DC barrel` | Main | 24 V in | 22.8 to 25.2 V | Not a target port | Fuse, reverse-polarity FET, cut-off, limiter | Bucks and linear regulators | none |
<!-- ports:end -->

Every "may supply" cell follows the ceilings PR #73 proposes for #66, which are not merged and not measured. The power
budget can lower them; see [Target supply](#target-supply). The Arm debug, Header, RJ45 and every card except the
keyboard card are sense-only or self-powered.

## Qwiic

One 4-pin JST SH receptacle, 1.0 mm pitch, on the right-hand edge. Pin 1 is marked on the board and the word `QWIIC`
is printed above it. The pinout is the Qwiic and STEMMA QT order. **The JST SH drawing was not read for this document**;
check the current and voltage ratings of `SM04B-SRSS-TB` before ordering. The cable can go in only one way.

| Contact | Signal | Direction | Behind it |
|---:|---|---|---|
| 1 | `GND` | return | `GND_I` |
| 2 | `3V3_Q` | out, or in when self-powered | The [target supply](#target-supply) branch for Qwiic. Its [reference select](#one-active-port) feeds `VTA` |
| 3 | `SDA` | both, open-drain | Cell `UIO3` through its port gate |
| 4 | `SCL` | out, open-drain | Cell `UIO2` through its port gate |

- **Voltage.** 3.3 V logic only (PR #73: "No 5 V select in this decoder"). The cells follow the measured port supply.
- **Two-way lines.** `i2c_*` needs both lines to release and turn round. They use the cell's two-way mode (PR #64,
  "Two-way pins without a direction signal"), which the simulation in PR #64 covers from 1.2 to 23 V.
- **Without the logic chip,** `i2c_*` and `wii_nunchuk` fit as they are: SCL is `UIO2` and SDA is `UIO3` in every
  I2C image. With the chip, the I2C programs can also run on the Pmod or the Header, which is how the `Drain` rows
  reach a second port.

## Arm debug

One 10-pin header at 0.05 inch, 2 × 5, with a key position. Pinout from
[Arm, *Cortex-M Debug Connectors*, p2](https://documentation-service.arm.com/static/5fce6c49e167456a35b36af1)
(undated). Seen from above with the shrouded housing's opening toward the board edge, pin 1 is top left beside the
polarizing key. The word `DEBUG` and a dot mark pin 1. **A Samtec drawing for the housing was not read.**

| Contact | Arm name | Direction | Behind it | SWD | JTAG |
|---:|---|---|---|---|---|
| 1 | SWDIO / TMS | both, or out | Cell `UIO3` through its port gate | `UIO3` SWDIO | `UIO0` TMS, by routing |
| 2 | SWDCLK / TCK | out | Cell `UIO2` through its port gate | `UIO2` SWCLK | `UIO3` TCK, by routing |
| 3 | SWO / TDO | in | Cell `UIO1` through its port gate | not driven | `UIO2` TDO, by routing |
| 4 | NC / TDI | out | Cell `UIO0` through its port gate | not driven | `UIO1` TDI, by routing |
| 5 | nRESET | not connected | Nothing. No shipped program drives it | | |
| 6 | VCC (VTref) | in | The [reference select](#one-active-port) for `VTB`, sense only | | |
| 7, 8 | GND | return | `GND_I` | | |
| 9 | KEY | no contact | | | |
| 10 | GNDDetect | not connected | Nothing. A cable cannot be detected here | | |

- **Voltage.** 1.2 to 5 V, following pin 6. The cells take their supply from the measured `VTB`. The port never
  supplies power (PR #73: "Arm debug VTref ... Sense only").
- **SWO is not supported.** Contact 3 is TDO for JTAG. The emulator has no SWO program.
- **Without the logic chip,** SWD fits as it is (`swd_probe`: `UIO2` SWCLK, `UIO3` SWDIO), and JTAG does not fit here.
  JTAG then uses [Pmod](#pmod) contacts 1 to 4. See [conflict 1](#conflicts).

## Pmod

One 12-pin socket at 0.1 inch, 2 × 6, as on Digilent's Pmod boards. The pin order is the Pmod one: signals on 1 to 4
and 7 to 10, ground on 5 and 11, supply on 6 and 12. **The Digilent Pmod Interface Specification was not read for this
document**; confirm the numbering and the socket drawing before ordering. The key (a filled position beside pin 6)
stops a reversed plug.

| Contact | Signal | Direction | Behind it |
|---:|---|---|---|
| 1 to 4 | `IO0` to `IO3` | set by the cell | Cells `UIO0` to `UIO3` through their port gates |
| 5, 11 | `GND` | return | `GND_I` |
| 6, 12 | `VCC` | out, or in when self-powered | One [target supply](#target-supply) branch for both pins (PR #73: "Both supply pins in one branch"). Its reference select feeds `VTA` |
| 7 to 10 | `IO4` to `IO7` | set by the cell | Cells `UIO4` to `UIO7` through their port gates |

- **Voltage.** 1.2 to 5 V logic, following the measured supply pins. The board may supply 3.3 V only (PR #73), so a
  5 V Pmod has to power itself.
- **SPI without the logic chip:** `spi_mode*` sends on `UIO0` (CS), `UIO1` (MOSI), `UIO3` (SCLK) and receives on
  `UIO2` (MISO), which is contacts 1, 2, 4 and 3. That is the usual Pmod SPI order.
- **JTAG without the logic chip:** contacts 1 to 4 are TMS, TDI, TDO and TCK in order.
- **I²S needs routing:** `i2s_tx` sends on `UO5`, `UO6` and `UO7`. The I/O controller routes them to contacts 7, 8 and
  9. Without the chip they reach no port ([conflict 6](#conflicts)).

## Terminals

One 6-way pluggable screw terminal, 3.5 mm pitch, and one **separate keyed 2-way plug** for the
[target supply](#target-supply). Both belong to the same port: the port decoder connects them together or not at all.
The signal plug cannot reach the 3.3 or 5 V supply, and the supply plug cannot reach a signal. The terminal is
labelled `FIELD` on the board. **The terminal-block drawing was not read**; check the pitch, the current and the
wire gauge before ordering.

| Contact | Signal | Direction | Behind it | Fixed pin, no logic chip |
|---:|---|---|---|---|
| 1 | `GND` | return | `GND_I` | |
| 2 | `VTA_T` | in | The [reference select](#one-active-port) for `VTA`, sense only | |
| 3 | `TX` | out | Cell `UO0` through its port gate | `UO0` |
| 4 | `DQ` | both, open-drain | Cell `UIO0` through its port gate | `UIO0` |
| 5 | `IO1` | both, open-drain | Cell `UIO1` through its port gate | `UIO1` |
| 6 | `IO3` | both, open-drain | Cell `UIO3` through its port gate | `UIO3` |

- **Voltage.** 1.2 to 5 V following pin 2. **The 12 V and 24 V pin modes of PR #64 are limited here.** The port gate
  passes 0 to 5.31 V, and no gate on this board passes 23 V. So LIN, K-line, IO-Link and 24 V sensors stay at logic
  levels or wait for #75, which has to give the 12–24 V cell its own disconnect that also works as a port gate.
- **Without the logic chip,** the 1-Wire, Wiegand, ADB, DHT22, TEDS, iButton and MicroLAN rows fit as they are
  (`UIO0`, `UIO1`, `UIO3`), and so does every single-wire send on `UO0`. `lin_sync` listens on `UIO0`, which is
  contact 4 ([conflict 5](#conflicts)).
- **Protection.** A TVS at each contact (not chosen; PR #64 asks for a stand-off above 25.5 V), the ESD array and the
  cell's 22 to 35 mA sink limit. Each line has a current limit and ESD protection (rule 4).
- **Target supply.** 3.3 or 5 V at 50, 100, 250 or 500 mA on the keyed plug, following #73 and the
  [power budget](#target-supply). The 500 mA goal needs the DC input.

## Header

One 26-way keyed box header at 0.1 inch, 2 × 13, the first board's `J3` part (`DC3-2.54-26PAS`, Zhouri ZR20171018-178
A/0 p1: 26 pins, 1.5 A). Every even pin is `GND`, beside its signal in the ribbon cable. Pin 1 is marked with an arrow
and the word `GPIO`.

| Pin | Signal | Pin | Signal |
|---:|---|---:|---|
| 1 | `VTA_H`, reference input | 15 | `UIO6` |
| 3 | `UIO0` | 17 | `UIO7` |
| 5 | `UIO1` | 19 | `UO0` (UART TX) |
| 7 | `UIO2` | 21 | `UI1` (UART RX) |
| 9 | `UIO3` | 23 | `UO1` (spare output) |
| 11 | `UIO4` | 25 | `UI0` (spare input) |
| 13 | `UIO5` | | |

- **Voltage.** 1.2 to 5 V following pin 1. Pin 1 is sense only: the port never supplies power (PR #73).
- **Gates.** Each signal pin reaches its cell through its own port gate, like every other signal port, so a ribbon
  cable left on the Header is disconnected whenever another port is selected.
- **Programs.** UART uses pins 19 and 21 as on the first board. Any `Logic` or `Drain` program that fits twelve
  lines runs here, with the logic chip routing its pins. Without the chip, the header carries exactly the first
  board's `J3` set plus `UI0`.
- **Contact 25** replaces the first board's analog output. The analog DAC and trigger lines of the first board are
  omitted from this proposal (PR #64: "Omit the practice target, trigger and DAC").

## Cards

One `M1` slot on the main board (PR #64, "Module connector", 60 contacts). Its 24 signals are 3.3 V logic and pass
through one [SN74CBTLV3125](https://www.ti.com/lit/ds/symlink/sn74cbtlv3125.pdf) channel each: at most 7 Ω on
(TI SCDS037K p5, 3 V), at most 7 pF off (p5), at most 10 µA with no supply (p5), open within 4.2 ns of the enable
going low (p6). The switches close only while `PORT_EN[M1]` is high **and** the pin's destination bit says module.

| Port | Card | Target connector | Signals from `M1` | Source behind them |
|---|---|---|---|---|
| `CAN card` | CAN | 9-pin D-sub and 2-way terminals | `UO0` TXD, `UI0` RXD | `can_2a` sends on `UO0` and samples `UI0` |
| `RS-485 card` | RS-485 / RS-422 | 5-pin XLR and 3-way terminals | `UI1` RX, `UO0` TX, `UO1` DE | `modbus_rtu` uses exactly these three |
| `Keyboard/USB card` | Keyboard and USB | 6-pin mini-DIN, USB-A | `UIO2` CLK, `UIO3` DATA; `UO0` D+, `UO1` D− | `ps2_device`, `usb_ls_tx` |
| `MIDI/audio card` | MIDI and audio | 5-pin DIN, 3.5 mm jack | `UO0` TX | `midi_tx`, the audio rows |
| `RS-232 card` | RS-232 | 9-pin D-sub | `UO0` TX, `UI1` RX | `uart_*` |
| `Two-wire bus card` | Powered two-wire buses | 2-way terminals | `UIO0` TX, `UIO1` RX | `dali_master` |
| `GPIB card` | GPIB | 24-way GPIB | `UO0–7`, `UI0`, `UI1`, `UIO0`, `UIO1` | `gpib` |
| `Blank card` | Blank | Set by the user | Any of the 24 | The user's circuit |

- **One slot, so at most one card is fitted.** Two slots would need two port codes. The card's hard-wired type code
  must equal the type in the grant, or the lock-out refuses (`NO_HW`, PR #64 "Faults and recovery").
- **Card power is not target power.** The card's own `3V3_I`, `5V_M` and `24V_M` contacts feed its circuits. They are
  switched and current limited in the `M1` section of PR #64, and they stay off until the identity and power checks
  pass. Only the [Keyboard/USB card](#target-supply) passes power to a target, and only through its own
  [branch](#target-supply).
- **Each card is a port** in the program table so that #69 can name them. All share the hardware code `M1`.
- **Unselected cards cannot drive or feed an input.** With the slot's switches open, a card sees only the `MOD_CS`,
  `SCK`, `MOSI`, `MISO` setup link, which is idle while armed, and `EN` and `DRIVE`, both low.

## Conflicts

Each conflict from the issue, with its resolution or remaining limit, and what the logic chip changes.

| # | Conflict | Resolution | Needs routing? | Without the logic chip |
|---|---|---|---|---|
| 1 | SWD and JTAG need different pins on the same Arm contacts | The I/O controller routes `UIO0`/`UIO3`/`UIO2`/`UIO1` to the four contacts for JTAG, and `UIO2`/`UIO3` for SWD | **Yes** | SWD on Arm debug; JTAG on Pmod contacts 1 to 4. Both work, on different ports |
| 2 | The pin cell looks too slow for 10BASE-T (40 ns to 70% against a 50 ns half-bit) | The RJ45 has **its own path**: two isolator channels and one dual driver, no cell. See [RJ45](#rj45) | No | The same. The path does not use cells |
| 3 | 10BASE-T needs two engines and 60 MHz, which the 150 MHz divider cannot make | The two engines are the emulator's (`DR 0027`). A **dedicated 60 MHz oscillator**, within 100 ppm as `DR 0029` asks, is selected for these runs. Both outputs reach the driver | No | The same. The first board still cannot make 60 MHz |
| 4 | Many programs share `UO0` | One program runs at a time, so its `UO0` goes to the selected port's send contact. `lin` (333 words) and `kline` (275) still do not load: a connector cannot fix the loader limit | Partly | Each send is on the cell named for its pin. It still reaches its port |
| 5 | `lin` sends on `UO0` and `lin_sync` listens on `UIO0` | They are different images, so they run in different runs. Routing sends `UO0` to Terminal contact 3 in one run and returns contact 4's receiver to `UIO0` in the other. The single-wire bus is wired to both contacts | Partly | Contact 3 is `UO0` and contact 4 is `UIO0`: the same wiring, two contacts, one terminal block |
| 6 | I²S uses `UO5–7`, which neither `J3` nor `J4` carries | Routing puts `UO5`, `UO6`, `UO7` on Pmod contacts 7, 8 and 9. Their own cells exist on the main board | **Yes** | I²S reaches no port |
| 7 | A reversed source on the RJ45 | [RJ45](#powered-switches-and-injectors): a diode in **each** power lead and a fuse in each lead on the cable side of the clamp | No | The same |

Conflict 1 and 6 depend on routing. Conflict 5 and 4 are easier with it. Conflicts 2, 3 and 7 do not use it.

## One active port

```text
                   I/O controller (settings only, while ARM is low)
                        │ writes PORT and PORTN together
                        ▼
              PORT[2:0]  ──► decoder A, one of eight ──┐
              PORTN[2:0] ──► decoder B, one of eight ──┤ RAW[k] = A[k] AND B[k]   (code 0: none, all low)
                                                       ▼
lock-out (PR #64)  connect = OUT_OK AND OUT_EN ───────► PORT_EN[k] = RAW[k] AND connect     k = 1 … 7
                                                        │
        1 Qwiic ─ 2 gates    2 Arm debug ─ 4 gates    3 Pmod ─ 8 gates    4 Terminals ─ 4 gates
        5 Header ─ 12 gates  6 RJ45 ─ the driver's enable    7 M1 ─ 24 switches, EN and DRIVE
```

- **The port register is the only selector.** Three bits name the port and three more carry its inverted copy, written
  in the same transaction. Decoder A reads the first three, decoder B the complement of the second three. A port's
  enable is high only when both decoders agree on it **and** `connect` is high. Code 0, an unused code, a half-written
  register or a register damaged into any other pattern leaves every port off. Two ports can never be high at once
  because a one-of-eight decoder has one output high at most. This is the same dual-decoder arrangement PR #73 uses
  for the power branches, driven here by the same register, so **power and signals can only ever reach the same port**.
- **The register can be written only while outputs are off.** Its write enable is `NOT ARM` AND the settings-window
  signal from the main controller. While armed it is frozen, and PR #64's rule "a setting that changes while armed
  is a fault" clears `FAULT_SEEN` if it changes anyway.
- **The logic chip cannot close a port.** It has no path to `PORT_EN`, the gate drivers or `M1`. Its outputs go to
  the cells' data, direction and receiver lines. A failed chip can hold one cell's data at the wrong level, and that
  cell still cannot drive without `drive`.
- **The I/O controller cannot close a second port.** It writes the register only in the settings window. The main
  controller reads the register and every gate-enable line back and compares them with the grant before raising
  `ARM`. The read-back is a wired-AND of the pulled-up gate-driver node of each port, through a one-way buffer, so a
  driver stuck on reads back as on and the arm is refused.
- **The hardware lock-out overrides everything.** `connect` comes from the latch of PR #64 and clears on reset,
  loading, a voltage window, a watchdog or `FAULT_SEEN`. Every `PORT_EN` falls with it, and every gate driver has a
  pull-down, so an unpowered driver is off. `drive` (`connect` AND the main controller's final confirmation) is still
  needed before any cell output or the RJ45 driver conducts.
- **Reference contacts are selected the same way.** Each port that has a reference contact (Header pin 1, Terminals
  pin 2, Arm pin 6, Pmod pins 6 and 12, Qwiic pin 2) reaches `VTA` or `VTB` through its own back-to-back P-channel
  pair, closed by that port's `PORT_EN`. The pairs are the `HA`/`HB` source pairs of PR #64 (DMP6110SVT, 60 V,
  0.13 Ω at 4.5 V, Diodes DS37594 Rev. 2-2 p2), so they pass a 24 V reference. Each contact keeps its own
  reverse block, current limit and the two sense dividers of PR #73, which read every port while all are
  disconnected. A powered target on one port cannot feed another port's reference pin.
- **Port gates.** One dual N-channel package per gated contact, 30 contacts in all: the `DMN65D8L`-type pair of
  PR #64 with its gates at the 12 V rail. Its driver is a small N-channel FET from the 12 V rail, turned on by
  `PORT_EN[k]`, with a 100 kΩ pull-down on the gates. The gates open in tens of microseconds (estimate), which only
  happens while everything is off, and block ±25.45 V off. PR #64's table gives 4 Ω on at 5 V gate. **The pair's
  capacitance was not read.** The timing below budgets 15 pF per off gate.

### Changing from Pmod to Qwiic

Both use cells `UIO2` and `UIO3`. This is the trace the issue asks for, between two ports that share pins.

| Step | Who | `ARM` | `connect` | `PORT_EN[Pmod]` | `PORT_EN[Qwiic]` | Gate drivers | Cells `UIO2`, `UIO3` |
|---:|---|:---:|:---:|:---:|:---:|---|---|
| 1 | The run ends, or a fault. The main controller drops `ARM` | 0 | 0 | 0 | 0 | all pulled down | drives, pulls and receiver return off; `VL` on its discharge resistor |
| 2 | **Everything disconnected.** The main controller reads back every gate driver and the cells' enables | 0 | 0 | 0 | 0 | all read low | off. The sense dividers read both ports dead |
| 3 | The I/O controller writes `PORT = Qwiic` and `PORTN = ~Qwiic` | 0 | 0 | 0 | 0 | unchanged | off |
| 4 | The I/O controller installs the cells' settings: two-way mode, pull-ups, supply from the measured port supply | 0 | 0 | 0 | 0 | unchanged | off, settings changed |
| 5 | The main controller reads back the register, the settings and the gate drivers, and compares them with its grant | 0 | 0 | 0 | 0 | all low | off |
| 6 | The main controller raises `ARM`. The lock-out checks `OUT_OK` | 1 | 0 | 0 | 0 | all low | off |
| 7 | One `ARM_CLK` pulse sets `OUT_EN`. `connect` rises | 1 | 1 | 0 | **1** | Pmod low, Qwiic drivers on in tens of µs | pulls and supplies on, no drive |
| 8 | The main controller sees both lines idle high and pulses the final confirmation | 1 | 1 | 0 | 1 | Qwiic on | `drive` on. The program starts |

Between steps 1 and 7 no gate is closed. Nothing is connected between two ports. The same sequence changes any port.

### The light

One light beside each port connector, seven in all: `QWIIC`, `DEBUG`, `PMOD`, `FIELD`, `GPIO`, `RJ45` and `CARD`. Each
is driven from that port's `PORT_EN` line through a one-way buffer, so it shows the hardware state and not what the
firmware believes. It is lit while the port is connected, and dark while everything is disconnected. A second light,
`TARGET PWR`, follows the target supply's permit from PR #73. The first board's `OUTPUTS ON` and `TARGET OK` lights
stay. The light current comes from the board's own 3.3 V rail, never from a target.

## Loading and timing

**The disconnects sit in the pin cell and its port gates.** Every signal contact meets, in order: the connector,
the ESD array or TVS, the port gate (a dual N-channel package), then the cell's contact node with its receiver divider,
its series FET, its sink and its pull-ups. The lock-out removes the gate-driver supplies and the cells' drive
permission, so a wrong logic state cannot close a gate.

**Unused branches count.** Every port gate that shares a cell with the active port stays attached to that cell's node
while open. PR #64's speed table allows 70 pF at a contact. This proposal keeps that 70 pF as the **total** at the
cell node and takes the open gates out of it, at a budget of **15 pF per open gate (estimate: the dual's capacitance
was not read)**. What is left is the external load: the target's pin, the cable and any adapter.

| Cells in use | Gates on them | Open gates | External load allowed |
|---|---:|---:|---:|
| `UIO3` (SDA, SWDIO, SCLK, DQ): Header, Qwiic, Arm debug, Pmod, Terminals | 5 | 4, about 60 pF | 10 pF |
| `UIO0`, `UIO1`, `UIO2` (MOSI, MISO, TMS, SWCLK): Header and three ports | 4 | 3, about 45 pF | 25 pF |
| `UIO4` to `UIO7`, `UO0` (TX, DIN): Header and Pmod or Terminals | 2 | 1, about 15 pF | 55 pF |
| `UI0`, `UI1` (UART RX, spare): Header | 1 | none | 70 pF |

**The gate's capacitance decides this port set.** The first board allows 35 pF for SPI, JTAG and SWD and 60 pF for I2C
([parts.md](parts.md#speed)); a 200 mm ribbon cable takes about 20 pF of that (first-board assumption). At 15 pF per
open gate, `UIO3` has too little left for a Qwiic or a debug cable. A dual with 5 pF per contact off would leave 50 pF.
Until the dual is chosen and its capacitance measured, the `UIO3` allowances are **unconfirmed**, and Qwiic and Arm
debug should be read as short-cable ports.

Delays are from PR #64's speed table, which assumes the barrier at USB, plus the isolator for the barrier #75
proposes: **18.5 ns each way at most, 4.4 ns skew between channels of one chip, 5 ns between chips**
([TI ISO7761, SLLSER1H, revised January 2024, p20](https://www.ti.com/lit/ds/symlink/iso7761.pdf)). #75 has to redo
the table with that barrier. Everything here is an estimate.

| Port and use | Path | Result | External load |
|---|---|---|---|
| Pmod, SPI with replies | SCLK out and MISO back: isolator 18.5, logic 10, cell, gate 4 Ω, cable, target, gate, cell, logic 10, isolator 18.5 | Round trip about 139 ns at 3.3 V (PR #64's 102 ns plus 37 ns), so **about 3.4 MHz** in half a clock, less 5% | 25 pF on MOSI and MISO, 10 pF on SCLK |
| Pmod or Header, SPI send only | MOSI and SCLK out | PR #64's 42 ns edge plus 18.5 ns, about 60 ns to 70%. 12.5 MHz does not fit; **6.25 MHz** leaves 20 ns of its 80 ns half-clock | as above |
| Arm debug, SWD | SWDIO two-way, SWCLK out | **SWCLK 0.72 MHz** (PR #64, limited by SWDIO rising through 2.2 kΩ at 70 pF), plus 37 ns on every turnaround | 10 pF SWDIO, 25 pF SWCLK |
| Arm debug or Pmod, JTAG | TCK out, TDO back | The reply has to fit the same 139 ns round trip. PR #64 gives 30 MHz for the emulator clock at 3.3 V without the isolator; allow less | 10 pF TCK, 25 pF TDO |
| Header, UART at 1 Mbaud | TX out, RX in | About 61 ns of delay on each edge, against a 1000 ns bit | 70 pF |
| Qwiic, I2C at 400 kHz | SCL and SDA two-way | Rise 0.8473 × 2.2 kΩ × 105 pF, about 210 ns, under 300 ns. The 60 ns of isolator delay fits the 600 ns minimum high time, to confirm in UM10204 | 25 pF SCL, 10 pF SDA |
| `M1`, any card | Isolator, logic, 3.3 V switch | The switch adds at most 7 Ω (SCDS037K p5) and 0.25 ns (p6); each open switch adds 7 pF (p5). CAN at 125 kbit/s has 8 µs per bit; keep the loop under 1 µs (PR #64) | per card |
| RJ45 | Isolator 18.5 ns, buffer, transformer | Not a cell path. See [RJ45](#rj45) | the cable |

A lower-capacitance gate is the fix, and the choice belongs to #75 with the logic chip. **Measure the dual's
capacitance before fixing the table.**

## Faults

"Off" in every row means: every port gate open, every cell's series FET, sink, pull-ups and 12–24 V stage off, every
receiver return blocked, the `M1` switches open with `EN` and `DRIVE` low, the RJ45 driver disabled, every reference
select open, and the target supply's `K`, `A[p]` and `B[p]` switches open (PR #73).

| Condition | What turns everything off | Why it cannot come back by itself |
|---|---|---|
| Power-up | The supervisor holds `FAULT` until both rails are good. The port register's own reset input puts code 0 there, so no decoder output is high | `RUN_VALID` needs a grant pulse, `OUT_EN` an `ARM_CLK` edge, and the port register a write in the settings window |
| Reset, of either controller | The reset clears the port register to 0 and the latch. `FAULT_SEEN` presets | Both flip-flops power up or reset to the cleared state (PR #64) |
| Program load | The lock-out takes "loading" from the main controller's side of the input switch (PR #64). `OUT_OK` falls, so `connect` and every `PORT_EN` fall. The register's write enable is low | A new `ARM_CLK` edge is needed after the load |
| Conflicting selections | One register, one decoder: two ports cannot be expressed. A grant that names two is refused by the main controller. A card of the wrong type gives `NO_HW`; a wrong rail gives `RAIL` | A new run with one port |
| USB lost | The permit that crosses the barrier is default-low, so the isolator's own default reads "off". PR #73 trips `USB_LOSS` | Reconnect, enumerate and measure again (PR #73) |
| DC lost during a run that needs it | The DC supervisor trips `DC_LOSS`. The 12 V rail falls, so every gate driver's pull-down opens its gates | A new grant on a budget that is present |
| Isolator bias lost | Choose the `F` variant, whose outputs default **low**, for every line whose high side enables something (SLLSER1H p1). A dead isolator reads "off" | The same |
| Invalid target voltage | The reference window (PR #64: admit 1.20 to 5.10 V or 11.05 to 24.7 V, else `RANGE` or `NO_TARGET`) clears `OUT_OK`. The target supply's window trips `VOLTAGE` (PR #73) | Restore the supply and measure again for 50 ms |
| A cell trip, a short, a foreign voltage | `FAULT_SEEN` (PR #64). The target supply trips `OVERLOAD`, `RISE`, `REVERSE` or `POLARITY` and latches (PR #73) | Cleared only by the next emulator reset, and only if `FAULT` has gone |
| A stuck I/O controller or logic chip | The register is frozen while armed. Gate drivers are read back through one-way buffers and compared before `ARM`. The chip has no path to `PORT_EN` | A stuck driver reads back as on, and the arm is refused |
| A stuck main controller | The watchdogs trip `FAULT` after 20 ms without a valid exchange (PR #64) | The same |

**Backfeed between attached targets.** Several cables can be plugged in at once. What an unselected, powered target
can reach:

| Path from an unselected port | What limits it |
|---|---|
| Signal contacts | The open port gate blocks ±25.45 V. Behind it, the cell's series FET, sink and pull-ups are off and `VL` is on its discharge resistor. The receiver divider takes about 5.6 µA at 5.31 V (PR #64) |
| Reference contacts (Header pin 1, Arm pin 6, Terminal pin 2, Pmod and Qwiic VCC) | The port's own reference select is open. The two sense dividers draw 0.25 mA each at 5 V, 0.50 mA together (PR #73). Nothing else: the reference front end's reverse block is behind the open select |
| Target supply plug | The branch's `A[p]` and `B[p]` back-to-back pairs are open and its rectifier blocks (PR #73). The plug's own dividers draw 0.50 mA at 5 V |
| A card in `M1` | Its switches leak at most 10 µA unpowered (SCDS037K p5). `EN` and `DRIVE` are low. The card's own supplies `5V_M` and `24V_M` are off |
| The RJ45 | The transformer. The cable side touches no board node except through the 2 kV capacitor |

No two ports share a contact, a reference select or a supply branch. They share cells, which are off.

**High-voltage plugs stay out of low-voltage ports.** Every main-board signal connector is a different, keyed family:
JST-SH (Qwiic), 0.05 inch shrouded (Arm debug), keyed 0.1 inch (Pmod), 3.5 mm terminal (Terminals), a different keyed
2-way plug (target supply), a keyed 26-way box header (Header) and 8P8C (RJ45). None mates with another. The only
connector that carries more than 5.31 V on the main board is the DC barrel jack, which is a barrel, and the RJ45,
which is isolated by its transformer. Bus connectors at higher voltages (D-sub, XLR, DIN, GPIB) exist only on cards
and are reached through `M1`'s 3.3 V switches. No port on the main board runs the 12 V or 24 V pin modes in this
proposal.

## Power inputs

```text
                     computer side, GND_USB        ║  barrier                       target side, GND_I
USB-C ─ F1 ─ limiter ─ TUSB320 offer ─┬─ main RP, emulator                   ║
                                      └─ isolated DC/DC (THM 3-0510) ═══════╗║═╗═ reverse block ──┬── 3V3_I
                                                                            ║ ╚═════════════════╣    └─ boost (off with DC) ─ ideal diode ──┐
24 V barrel ─ fuse ─ reverse FET ─ overvoltage cut-off ─ limiter ───────────────────────────────────────┼─ 24 V bus ─┬─ buck 3.3 V ─ reverse block ──┘      │
                                                                                                              (1.1–1.3 A)          ├─ buck-boost 23 V   ├─ buck 11.5 V
                                                                                                                                   ├─ buck 5.6 V ─ linear 5.0, 3.3 V, 5V_M
                                                                                                                                   └─ buck 3.3/5 V ─ switch, limit, reverse block ─ target supply
```

This is the input chain of PR #64 with the input switching PR #73 describes. The DC jack is on `GND_I`, so its power
never crosses the barrier, and the base power crosses only when USB is alone.

**The barrel jack.** 5.5 mm outside, 2.1 mm inside, **centre positive**, marked `24V ⎓` with `+` at the centre on the
board. The adapter must be 24 V, rated for at least 1.5 A (PR #64), and its output must not be connected to mains
earth, because an earthed output joins target ground to the computer's (PR #64, "Checking the budget").

| DC load | Current at 22.8 V | From |
|---|---:|---|
| Every rail and module granted, no PoE, no target | 0.98 A | 22.3 W (PR #64) |
| Low-voltage pins and a 5 V, 0.5 A target, with a Type 1 PoE port at its rated output | 1.13 A | 25.7 W ([poe.md](poe.md#power)) |
| The same with Type 1 held at its overload threshold | 1.42 A | 32.4 W |
| Every rail and module granted, with Type 1 at its rated output | 1.83 A | 41.7 W |
| Every rail granted, with Type 2 held at its overload threshold | 2.95 A | 67.2 W |

- **Current rating.** The jack, its fuse and its traces must carry **3 A** if the optional PoE section is ever fitted,
  and 1.5 A if it is not. The base limiter stays at 1.1 to 1.3 A; the PoE branch leaves before it, as
  [poe.md](poe.md#power) asks. **No jack is chosen and no drawing was read.** Confirm the contact rating for 24 V DC
  at 3 A from the maker's drawing before ordering.
- **In order on the target side:** fuse, reverse-polarity P-channel FET, overvoltage cut-off, 1.1 to 1.3 A limiter,
  then voltage and current sense and the reverse block (PR #64 and PR #73).

| Case | USB path | DC path | What runs |
|---|---|---|---|
| **USB alone** | `VBUS` through F1 and a soft-start switch limited to what the port offers (0.43 to 0.475 A at default current, 1.0 to 1.25 A at 1.5 A or 3 A, PR #64). The isolated converter makes `3V3_I`. The boost makes a low-power 24 V bus | None. The jack reads 0 V, and a comparator on the jack voltage keeps the PoE latch cleared (poe.md) | Controllers, isolators and the cells following the target. Board rails only from a 1.5 A port. Target supply only from a 1.5 A port: PR #73's examples give **100 mA at 3.3 V or 50 mA at 5 V**. PoE off |
| **DC alone** | None. The main controller and the emulator are off | The full chain, every rail | The target side is powered, but the grant cannot be given: the isolators' inputs are unpowered, their outputs read "off", and `FAULT` is set. Nothing is connected. The isolated converter does not pass power backwards, so nothing reaches the computer side |
| **Both** | The computer side only. With DC present the USB power crossing is disabled (PR #73), so only signals cross | Every rail, the target supply at 0.5 A, and the PoE section if fitted | Everything within the budgets. Loss of DC trips `DC_LOSS`; there is no live transfer to USB. Loss of USB trips `USB_LOSS` |

**Each input is protected from the other.** The barrier and a reverse block protect USB from the DC input. The ideal
diode keeps the boost's 24 V out of the DC jack. The 3.3 V buck connects before that diode, so the boost can never
feed its own source (PR #64). Each converter output has a series rectifier or reverse-blocking switch and a normally
open back-to-back pair; both paths are broken before the input changes (PR #73). The inputs are measured after
protection, and a grant that needs more than is present is refused with the missing input named.

## Target supply

Rules from #72, as PR #73 proposes them. All ports start off. **These are ceilings, not measurements, and the power
budget can lower them.**

| Port | May supply | Voltage and limits (#73) | Where the two switches and the diode are | Self-powered with the supply off |
|---|---|---|---|---|
| `Qwiic` | Yes | 3.3 V at 50 or 100 mA | Main board, on Qwiic pin 2 | Yes. The pin's [reference select](#one-active-port) feeds `VTA` from the target's own 3.3 V |
| `Pmod` | Yes | 3.3 V at 50, 100 or 250 mA. Both VCC pins in one branch | Main board, on pins 6 and 12 | Yes. A 5 V Pmod, which this board cannot supply, wires its own 5 V to VCC; the cells follow the measured 5 V |
| `Terminals` | Yes | 3.3 or 5 V at 50, 100, 250 or 500 mA, on the separate keyed plug | Main board | Yes. The signal plug's pin 2 is the reference |
| `Keyboard/USB card` | Yes | 5 V at 50 or 100 mA on the mini-DIN (PS/2), or on the USB-A VBUS. Only one of the two sockets per run | **On the card**, as PR #73 asks: two switches, the diode, Kelvin sense and return, behind contacts reserved on `M1` or a keyed companion connector (#69) | Yes. PS/2 hosts supply 5 V on the cable; the card's sense reads it |
| `Arm debug` | No | Pin 6 is sense only | | Yes, always: the target's VTref is the reference |
| `Header` | No | Pin 1 is sense only | | Yes, always |
| `RJ45` | Not here | Only the optional PoE section (#68), with its own grant | | The port needs no target supply |
| `CAN`, `RS-485`, `MIDI/audio`, `RS-232`, `Two-wire bus`, `GPIB`, `Blank` cards | Not to a target | Card power only: `3V3_I` at 100 mA, `5V_M` at 0.5 A, `24V_M` at 0.25 A (PR #64) | The `M1` switches on the main board | CAN takes its 5 V from `5V_M` through the card (PR #64) |

- **Only the selected port can receive power**, because the power branch decoders read the same port register as the
  signal gates. A port cannot be powered while another is connected, and a card's own rails are a different grant.
- **Sequence.** The five steps of #72 are hardware in PR #73: dead-port check, rise at 25 mA, the user's limit with a
  measured window, signals only then, signals off first at the end. A trip needs a new user action.
- **Signals follow the measured supply**, whichever port gave it. Rule 2 is unchanged: the cells' `VL` follows the
  selected port's reference, measured after the supply is on (powered mode) or by the dead-port check (self-powered).
- **USB alone** supports the lower grades only (PR #73: 100 mA at 3.3 V, 50 mA at 5 V, less with a card), and nothing
  at default current. **The 500 mA grade needs the DC input.** The PoE section is an exclusive DC-only load.

## RJ45

One 8P8C jack with integrated magnetics (a "MagJack"), or a plain jack and a separate transformer. It is on the rear
edge, labelled `10BASE-T TX`. The port **transmits frames only**: no receiver, no link pulses (`DR 0029`: "Link
pulses are not sent"). A powered device may still ignore the frames. **No jack or transformer is chosen and no drawing
was read.** Everything here but the pin order is an estimate.

| Contact | Pair | Signal | Direction | Behind it |
|---:|---|---|---|---|
| 1 | 1 | `TD+` | out | `UO0`, through isolator, buffer and the transformer |
| 2 | 1 | `TD−` | out | `UIO0`, the same way |
| 3, 6 | 2 | not connected | | Open on the cable side, with the termination below. No receive pair |
| 4, 5 | 3 | reserved | | Open, unless the optional PoE section (#68) is fitted. Then its protected power path |
| 7, 8 | 4 | reserved | | The same |

Pin 1 is marked on the board. **Check it against the jack's drawing**; the order inside a jack is mirrored from its
contacts. The emulator sends on pair 1, which is what a station's MDI does, so a hub or switch port receives it on a
straight cable. A partner with Auto-MDIX may not choose its pairs without link pulses: use a switch port or a
crossover cable. That is untested.

**Its own path, not a cell.** The pin cell needs up to 40 ns to reach 70% ([whole-pin simulation](https://github.com/2AMLogic/workbench-io/pull/64#issuecomment-8289038891)),
against a 50 ns half-bit. So:

```text
UO0  ─ ISO776x forward channel ─┐                              ┌─ 39 Ω ±1% ──┐            ┌───────┬──── pin 1  TD+
                                ├─ SN74LVC2G17, two buffers ───┤             ├─ 1:1 ═════╪═ ═════╪═ primary
UIO0 ─ ISO776x forward channel ─┘   at 5 V, enable = drive      └─ 39 Ω ±1% ──┘            └───┬───┘            secondary
      and PORT_EN[RJ45]                                                        centre tap open     │   100 Ω ±1% across pins 1–2
                                                                              (cable side)        │   75 Ω from each pair's centre
                                                                                                  └── common node ── 1000 pF, 2 kV ── GND_I
```

- **Drive network.** Each buffer drives one end of the primary through 39 Ω. The 100 Ω across the cable side comes
  back through the transformer as about 100 Ω, so the peak differential voltage is `(VOH − VOL) × 100 / 178`. With the
  buffers' guaranteed 3.8 V and 0.55 V at 32 mA ([TI SN74LVC2G17, SCES381O, revised November 2026, p5](https://www.ti.com/lit/ds/symlink/sn74lvc2g17.pdf))
  that is 1.8 V; with a rail-to-rail swing it is about 2.5 V. The design aim is **2.5 V ± 5%**, a figure this
  document takes from common PHY practice and **not from IEEE 802.3, which was not read**. A logic family does not
  hold it. **A trimmed or current-mode driver, or a different turns ratio, is needed before the amplitude can be
  claimed.** Nothing has been measured.
- **Current.** About 25 mA per buffer into 178 Ω, inside the 32 mA the part is specified at (p5). Delay: at most 5.4 ns
  at 3.3 V (p1); read the 5 V figure before use.
- **Isolators.** Two forward channels of one ISO776x package: 18.5 ns each way at most, 4.4 ns between channels, 5 ns
  between packages (SLLSER1H p20). `DR 0029` bounds the TD+/TD− skew at 4.5 ns inside the tile. The pair can
  therefore be about 11 ns apart at an edge against a 50 ns half-bit, with a brief interval of no differential
  voltage. **That is a limit to test.** Putting the two buffers on the computer side of the barrier, with only their
  enable crossing, would remove the 18.5 ns and the isolator skew, at the cost of a target-facing primary on the
  computer's ground. This proposal keeps the driver on `GND_I` with everything else that faces a target.
- **Transformer.** 1:1, for 10/100BASE-T, with a hipot rating of at least 1500 Vrms between windings (to confirm from
  the chosen part's drawing). Its chip-side centre tap is left open: the buffers drive both ends.
- **Termination.** 100 Ω ± 1% across the cable-side pair, and a Bob Smith termination: 75 Ω from the cable-side centre
  of every pair to one common node, then 1000 pF rated at 2 kV to `GND_I`. TI ties its cable terminations to chassis
  through "usually 1000 pF to 4700 pF at 2 kV" (SLUSBX9J p90, as [poe.md](poe.md#isolation) cites). There is no
  chassis here, so the capacitor returns to `GND_I`. **No ESD diode on the cable side or on the common node.** The ESD
  array sits on the chip side of the transformer, behind the buffers.
- **Enable.** The buffers' enable is `drive` AND `PORT_EN[RJ45]`. It is pulled low, so the driver is off at power-up,
  in reset, while loading and whenever any other port is selected.
- **Clock.** `DR 0029` needs both engines at 60 MHz within 100 ppm and suggests a dedicated oscillator. The first
  board divides 150 MHz by a whole number and cannot make it. The next board fits a **60 MHz oscillator within
  ±50 ppm** and a two-way clock multiplexer in front of the emulator's `CLK`. The main controller selects it for a
  10BASE-T run and the divider output for everything else. The emulator's four engines share one clock, and the
  program starts both of its engines itself, so the pair stays in lockstep.

### Powered switches and injectors

A PoE switch or injector puts DC on the cable. [poe.md](poe.md#what-each-level-needs-and-the-candidate) reports
44 to 57 V at the source for Type 1 and 50 to 57 V for Type 2 (TI SSZT530 Table 1 p2, read by `poe.md`, not the
standard). The standard says which pairs; **that was not read**. This is what the port withstands, by its ratings:

| Where the power arrives | With the instrument on | With the instrument off |
|---|---|---|
| Our transmit pair, pins 1 and 2, at either polarity | Both wires of a pair are at the same polarity in the arrangement `poe.md` describes, so no DC crosses the winding. The whole cable side floats up to 57 V from `GND_I`, held off by the transformer's insulation (1500 Vrms or more, to confirm) and the 2 kV capacitor. The 100 Ω and 75 Ω see no DC | The same. Nothing on the cable side needs power. The buffers are off, and the transformer blocks |
| The receive pair, pins 3 and 6, either polarity | Open on the cable side, with only its 75 Ω to the common node and the capacitor | The same |
| The spare pairs, pins 4, 5, 7 and 8, without the PoE section | Open, with the same termination. The capacitor blocks DC in both polarities | The same |
| The spare pairs, with the PoE section fitted | The section's own protection, below | The section's port switch and `K` are open and both diodes block (poe.md) |

**Reversed polarity from the cable** ([conflict 7](#conflicts)). `poe.md` finds that a reversed source drives TI's port
clamp through a loop with neither the port fuse nor the blocking diode in it. The arrangement here closes that loop:

1. **A fuse in each power lead**, on the cable side of the clamp. Every path through the clamp leaves through one of
   them. The fuses are sized above the Type 2 overload threshold (1.12 A for 70 ms, poe.md) and below the clamp's
   rating, and are not chosen.
2. **A diode in each lead.** The blocking diode in the positive lead stays. A second diode goes in the negative lead,
   on the cable side of the clamp, its anode at the cable. A reversed source is then blocked twice over, and the
   fuses only open if a diode has failed.
3. **The cost** is a second drop of about 1.1 V (poe.md's figure for the first), which the 54 V rail has to make up
   and `poe.md`'s budget has to carry. Detection and the port-voltage reading shift by it. Untested.

**Compatibility with the PoE section.** Power on the spare pairs keeps DC out of the transformer, which is what
`poe.md` wants for a port that sends on one pair. If the section is fitted, the spare pairs move from "open with a Bob
Smith termination" to the section's protected path, and their 75 Ω resistors are removed. Nothing else on the port
changes.

**Gaps for the RJ45:** the IEEE text for the pair assignments, the voltage and the amplitude; the jack, transformer,
capacitor and oscillator drawings; the driver's amplitude and the pair's skew, both to measure; and the first bench
test with a commercial injector that `poe.md` describes.

## Fit

A sketch, not a layout. Widths are the connector's body across the edge and, in brackets, the plug with its overmold
that has to fit through the case. **Only the USB-C and header widths come from drawings read for this repository**
([housing.md](housing.md), [parts.md](parts.md#target-connector)). The rest are estimates to confirm from the
maker's drawings.

```text
                                          rear edge, 130 mm
     ┌──────────────────────────────────────────────────────────────────────────────────────────┐
     │  DC barrel    RJ45 MagJack           ┌───────────────────────────────────────────┐      │  24V ⎓
     │  [9]           [21.5]                │  card opening, 70 wide, cards on a deck    │      │
     │   ▼             ▼                    │  12 mm above the main board                │      │
     │  ═╪═══           ╔══╗                └───────────────────────────────────────────┘      │
 90  │   ───── 4 ─────  ╚══╝ ───── 5 ──────                                              ┌────┐ │
 mm  │  ┌──────────────┐                                                                      │ │
     │  │ USB-C   [13] │                          main board 130 × 90 mm                      │ │
     │  ═╪═════════════╗         ┌───────────┐   ┌──────────┐   ┌────────┐   ┌────────────┐    │ │
     │  ►              ║         │ emulator  │   │ main RP  │   │ 24 pin │   │ I/O RP,    │    │ │  right edge, 90 mm
     │  front          ║         │ slot      │   │ emulator │   │ cells  │   │ logic chip │    │ │
     │  (left edge)    ║         └───────────┘   └──────────┘   └────────┘   └────────────┘    │ │
     │                 ║                                                                          │ │
     │                 ╚═══════════════════════════════════════════════════════════════════════╣ │
     │                                              ┌──────────┐  ┌───────────────┐  ┌────────────┐ │ │
     │   Qwiic          Terminals 6-way             │  Pmod    │  │ Arm debug     │  │  Header    │ │ │
     │   JST-SH [8]     3.5 mm    [31]   supply plug │  2×6     │  │ 2×5, 0.05"    │  │  2×13 box  │ │ │
     │    ▼               ▼          [10]   ▼        │  [20]    │  │  [9]          │  │  [38]      │ │ │
     │  ═╪═══════   ═╪═══════════════   ═╪══   ═╪═══  └──────────┘  └───────────────┘  └────────────┘ │ │
     │  ── 4 ──────  ─────── 4 ─────────  ── 4 ──     ─────────────── 4 ────────────── 4 ───────────── │ │
     └──────────────────────────────────────────────────────────────────────────────────────────────────┘
                                       bottom edge, 130 mm
```

| Edge | Length | Connectors, body widths | Sum with 4 to 5 mm between plugs | Spare |
|---|---:|---|---:|---:|
| Front (left) | 90 mm | USB-C 13 (plug 12.85, housing.md) | 13 | 77 |
| Right | 90 mm | Header 38 (2 × 13 body about 33, plug block as housing.md), Arm debug 9 (estimate), Pmod 20 (estimate) | 79 | 11 |
| Rear | 130 mm | DC jack 9 (estimate), RJ45 21.5 (estimate), cards 70 | 115.5 | 14.5 |
| Bottom | 130 mm | Qwiic 8 (estimate), Terminals 31 (estimate), supply plug 10 (estimate) | 61 | 69 |

- **Changes from the first board.** The outline grows from **120 × 90 to 130 × 90 mm** to hold the rear row. The case
  needs a **new rear opening** (DC jack, RJ45 and cards) and a **new bottom opening** (Qwiic, Terminals and the supply
  plug). The first-board case opens at the front and right only ([housing.md](housing.md#what-you-can-reach-without-opening-it)).
- **Cards.** A card lies flat on a second deck about 12 mm above the main board, connectors at a rear bracket, so the
  case grows from 27.1 to about 40 mm. The `M1` slot's mating axis is vertical. A vertical card in the present 27 mm
  case would be 22 mm tall, too small for a D-sub.
- **Clearance.** Each plug needs 25 to 30 mm of free space beyond the edge for its overmold and the cable's bend,
  and the ribbon cable for the Header needs its 20 mm block as on the first board (0.60 mm spare there). The rear and
  bottom edges are new, so the case walls have to be drawn around these. Nothing is checked in 3D.
- **Heat.** The DC input, the PoE section (3.4 to 8.3 W more, `poe.md`) and the logic chip sit on one board.
  [housing.md](housing.md) has no heat calculation.

## Gaps

1. **PR #64 and PR #73 are not merged.** Everything taken from them is an assumption at the commits named above.
2. **IEEE Std 802.3 was not read**: pair assignments, voltage, amplitude, link pulses and PoE, as `poe.md` records.
3. **Drawings not read**: the JST-SH, Pmod, Arm header, terminal block, RJ45, transformer, DC jack and oscillator
   parts; the dual N-channel gate's capacitance; the 5 V delay of the TD buffer.
4. **Not designed**: the port register's decoders and read-back, the gate drivers, the reference selects, the clock
   multiplexer, the card deck and the new case openings.
5. **Timing** is an estimate that #75 has to redo with the barrier in place and the real gate capacitance.
6. **The 12 V and 24 V pin modes** reach no port in this proposal. LIN, K-line, IO-Link and 24 V sensors wait for #75.
7. **The RJ45 amplitude** is not held by a logic driver, and the pair's skew is untested.

## Checks

Run from the repository root with Python 3.9 or later:

```sh
python3 docs/check_protocols.py
python3 docs/test_protocols.py
```

`check_protocols.py` now reads the port names between the `ports` markers in this file and requires an eighth cell
in every program row. The row must name one of those ports, or `External` or `Unsupported`. A row with no port entry
fails with `no port entry`; a port that is not defined fails with `undefined port`. `test_protocols.py` breaks both
rules in a copy and checks the exit code and the message. These checks cover the table, not the circuits.

## Wording for external product pages

> A later workbench-io board is planned with familiar connectors: an RJ45 for 10BASE-T transmit only, Qwiic, the Arm
> debug connector, a Pmod, screw terminals and a 26-way header, with plug-in cards for CAN, RS-485, RS-232, PS/2,
> MIDI, two-wire buses and GPIB. Only one target port is connected at a time. It may power a target from the selected
> port, off by default. The ports are a design proposal: nothing has been built or tested.

