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

| Taken from | What |
|---|---|
| [Front-end proposal](front-end.md) (#63, merged from PR #64) | The [pin cell](front-end.md#the-pin-cell), its 24 identical copies, the `M1` connector, the DC input and the [lock-out](front-end.md#hardware-interlock) |
| [Target supply proposal](target-power.md) (#72, merged from PR #73) | Which ports may supply a target, the limits, the two switches in each branch and the [sequence](target-power.md#hardware-sequence) |
| [Robb's barrier direction](https://github.com/2AMLogic/workbench-io/pull/64#issuecomment-8288721553), to be worked in #75 | USB, the main controller and the emulator on the computer side. The pin cells, I/O controller, logic chip, DC input, target supply and cards on the isolated side, ground `GND_I`. The front-end proposal still isolates at USB, so this is an **assumption** |
| [Robb's logic-chip decision](https://github.com/2AMLogic/workbench-io/pull/64#issuecomment-8289177790) | A programmable logic chip on the target side routes any emulator signal to any pin cell or card signal. It is off until configured, and the lock-out overrides it |
| [Robb's port-power decision](https://github.com/2AMLogic/workbench-io/issues/66#issuecomment-8288763532) | The next board may power targets under #72. The first board keeps safety rule 5 |
| [The PoE study](poe.md) | The optional RJ45 power section and the unresolved reversed source |
| Emulator programs at [`c018ba5`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/tree/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a) | Pin assignments in [the program table](protocols.md), and [DR 0029](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/spec/decision-records/0029-10base-t-transmit-in-firmware.md) for 10BASE-T |

**IEEE Std 802.3 was not read for this document either** (see [poe.md](poe.md#sources)). Nothing below says what the
standard requires. Both merged documents are proposals too: their circuits have been calculated or simulated, not built.

## Cells and ports

```text
computer side, GND_USB         ║ barrier        target side, GND_I
emulator UI, UO, UIO ─ isolators ═══ logic chip (routing) ─┬─ 24 pin cells ─ port switches ─┬─ Header (12)
main RP2350B ─ grant, ARM ══════════ hardware lock-out     │                                ├─ Qwiic (2)
                               ║                           │                                ├─ Arm debug (4)
                               ║                           │                                ├─ Pmod (8)
                               ║                           │                                └─ Terminals (4)
                               ║                           └─ 24 bus switches ─ M1 ─ one card, one target connector
emulator UO0, UIO0 ─ own isolator ══ three-state driver ─ transformer ─ RJ45
                               ║     24 V jack ─► rails ─► target supply (off by default)
```

- **Cells.** A cell is named here by the emulator pin it serves when no logic chip is fitted: cell `UIO3` is the one
  wired to `UIO3`. Every path that can drive a cell's contact passes through a transistor that is off unless the
  lock-out lets it conduct.
- **Routing.** With the logic chip, any emulator signal can use any cell. Without it, each cell serves its own pin. The
  routing is written only while outputs are off, and is read back and compared with the grant before arming.
- **Port switches.** Each signal contact reaches its cell through one channel of a
  [TMUX7412F](https://www.ti.com/lit/ds/symlink/tmux7412f.pdf) on the 12 V rail, connector on the protected `S` side
  (TI SCDS404B). A channel withstands ±60 V there, powered or not (p5), stays off without power whatever its select pin
  says (p1), and is at most 15 Ω at 12 V up to 85 °C (p13). It opens within 210 ns and closes within 750 ns (p14). The
  cell side must stay between 0 V and the 12 V rail (p35), so these ports carry 0 to 5.31 V only.
- **The cells' own transistors are a second disconnect behind the port switches.** All ports share the cells, so they
  cannot separate two ports from each other. Only the port switches do that.

### What each candidate becomes

| Candidate | Where | Reason |
|---|---|---|
| USB-C | Main board, computer side | Host link and base power |
| 24 V DC barrel | Main board, target side | Required. More power than USB can give ([Power inputs](#power-inputs)) |
| RJ45 | Main board, target side | Required. 10BASE-T transmit only, through its own driver and transformer ([RJ45](#rj45)) |
| 4-pin JST-SH, Qwiic | Main board | Two wires carry every I2C sensor. 3.3 V only ([Qwiic](#qwiic)) |
| 10-pin Arm debug | Main board | SWD and JTAG in the connector targets already have ([Arm debug](#arm-debug)) |
| 12-pin Pmod | Main board | SPI, JTAG and I²S on existing Pmod boards ([Pmod](#pmod)) |
| Pluggable screw terminals | Main board | 1-Wire, Wiegand, single-wire sends and slow inputs, at logic levels ([Terminals](#terminals)) |
| 26-way header | Main board | Twelve cells at 0.1 inch, for everything else from 1.2 to 5 V ([Header](#header)) |
| 9-pin D-sub | Plug-in card | CAN and RS-232 need different transceivers, so one card each ([Cards](#cards)) |
| 5-pin XLR or terminals | Plug-in card | RS-485 and RS-422 need their own transceiver. One card, built with either connector ([Cards](#cards)) |
| 5-pin DIN | Plug-in card | MIDI needs a current-loop output ([Cards](#cards)) |
| 6-pin mini-DIN and USB-A | Two plug-in cards | PS/2 and low-speed USB. One connector on each card, so a card never has two sockets to choose from ([Cards](#cards)) |
| 3.5 mm jack | Plug-in card, later | Audio and tape need filtering and level setting ([Cards](#cards)) |
| BNC | Omitted | Coax needs a line driver, which #69 defers |
| 24-way GPIB | Plug-in card | Bus transceivers and termination ([Cards](#cards)) |

Omitted from the main board: every connector whose bus needs a transceiver. That keeps CAN, RS-485, MIDI loops and
GPIB drivers away from the 5 V logic.

<!-- ports:begin -->
### The kept ports

Program rows in [protocols.md](protocols.md) name a port from the first column of this table. `External` and `Unsupported`
in a row mean no port here can carry it; the row says why.

| Port | Board | Contacts with a signal | Voltage at the contact | May supply a target | Protection | Conversion | Programs |
|---|---|---|---:|---|---|---|---|
| `RJ45` | Main | 2 of 8 | Isolated by the transformer | Only through the optional PoE section (#68) | Transformer, a blocking capacitor for each pair, three-state driver | Driver and transformer. The emulator sends Manchester | `eth_10bt_p`, `eth_10bt_n` |
| `Qwiic` | Main | 2 | 3.3 V logic, following pin 2 | Yes, 3.3 V at 50 or 100 mA | ESD array, port switch, cell's 22–35 mA sink limit | None | `i2c_*`, `wii_nunchuk` by routing |
| `Arm debug` | Main | 4 | 1.2 to 5 V, following pin 1 | No. Pin 1 is sense only | ESD array, port switch, 220 Ω in the cell | None | `swd_probe`, `jtag_probe` by routing |
| `Pmod` | Main | 8 | 1.2 to 5 V, following the supply pins | Yes, 3.3 V at 50, 100 or 250 mA | ESD array, port switch, 220 Ω in the cell | None | `spi_mode*`, `jtag_probe`, `i2s_tx` by routing |
| `Terminals` | Main | 4 | 1.2 to 5 V, following contact 2 | Yes, 3.3 or 5 V at 50 to 500 mA on a separate keyed plug | TVS, ESD array, port switch, 220 Ω in the cell | None in this proposal | `onewire_master`, `wiegand*`, `lin_sync`, `dht22`, `teds`, `ibutton` |
| `Header` | Main | 12 | 1.2 to 5 V, following pin 1 | No. Pin 1 is sense only | ESD array, port switch, 220 Ω in the cell | None | `uart_*`, the `Logic` and `Drain` rows |
| `CAN card` | Card | 2 bus wires | CANH and CANL from the transceiver | No. The target powers the transceiver | Relay on both wires, ESD diodes | TCAN1042H transceiver | `can_2a` |
| `RS-485 card` | Card | 1 pair, or 2 pairs for RS-422 | RS-485 levels | No | TVS, current-limited drivers, optional termination | THVD1450 transceiver | `modbus_rtu`, `dmx512_*`, `ssi`, `biss_c`, `endat`, `nmea0183`, `bacnet` |
| `PS/2 card` | Card | 2 | 5 V | Yes, 5 V at 50 or 100 mA | ESD array, series resistors, two switches and a diode in the supply | Open-drain 3.3 to 5 V | `ps2_device`, `ibm_xt`, `ibm_at` |
| `USB card` | Card | 2 | 3.3 V data, 5 V VBUS | Yes, 5 V at 50 or 100 mA. Bench load only | ESD array, two switches and a diode in VBUS | Low-speed line interface | `usb_ls_tx` |
| `MIDI card` | Card | 1 current loop | 5 mA loop | No | Current-limited loop | Current-loop output | `midi_tx` |
| `Audio card` | Card | 1 | Up to about 1 V (estimate) | No | Series resistor and capacitor, ESD array | Filter and level setting | `bell103`, `bell202`, `kansas`, `bbc_tape`, `spectrum`, `datasette`, `ltc`, `spdif` |
| `RS-232 card` | Card | TX, RX | RS-232 levels | No | The transceiver's bus pins, ESD array | TRS3232E transceiver | `lk201` (RS-423, to check), `uart_*` at RS-232 levels |
| `Two-wire bus card` | Card | 2 bus wires | DALI 10 to 22.5 V. M-Bus and KNX later | No. Isolated and separately supplied | Isolation, bus current limit | Driver to choose (#69) | `dali_master`, `mbus`, `knx`, `ft12` |
| `GPIB card` | Card | 16 of 24 | 5 V bus levels | No | Bus transceivers, termination on the card | SN75160B and SN75161B | `gpib` |
| `Blank card` | Card | Any of 24 | The user's circuit, within `M1` limits | No | The `M1` switches and the user's own limits | The user's | `epp`, `hub75` as a wide port |
| `USB-C` | Main | Host link | 5 V in | Not a target port | Fused soft-start switch. It replaces the first board's F1 | None | none |
| `DC barrel` | Main | 24 V in | 22.8 to 25.2 V | Not a target port | Fuse, reverse-polarity FET, cut-off, limiter | Bucks and linear regulators | none |
<!-- ports:end -->

Every "may supply" cell is a ceiling from [target-power.md](target-power.md#port-assumptions). None has been measured,
and the power budget can lower it. See [Target supply](#target-supply).

## Qwiic

One 4-pin JST SH receptacle, `SM04B-SRSS-TB`, side entry, 1.0 mm pitch, on the bottom edge. Rated 1.0 A with AWG 28 wire
and 50 V ([JST SH p1](https://www.jst-mfg.com/product/pdf/eng/eSH.pdf), undated). Pin 1 is marked on the board. The cable
goes in only one way. The signal order is the usual Qwiic and STEMMA QT one; **SparkFun's own document was not read.**

| Contact | Signal | Direction | Behind it |
|---:|---|---|---|
| 1 | `GND` | return | `GND_I` |
| 2 | `3V3_Q` | out, or in when self-powered | The Qwiic branch of the [target supply](#target-supply), and the [reference switch](#voltage-references) |
| 3 | `SDA` | both, open-drain | Cell `UIO3` through its port switch |
| 4 | `SCL` | both, open-drain | Cell `UIO2` through its port switch |

- **Voltage.** 3.3 V only. A self-powered supply outside 3.0 to 3.6 V is refused in hardware.
- **Two-way lines** use the cell's [two-way mode](front-end.md#two-way-pins-without-a-direction-signal), so a target can
  stretch SCL.
- **Without the logic chip,** every `i2c_*` image fits: SCL is `UIO2` and SDA is `UIO3`. **`wii_nunchuk` does not.** It
  has SDA on `UIO0` and SCL on `UIO1`
  ([source](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/examples/protocols/controllers.py#L455-L458)).
  The logic chip must route `UIO0` to cell `UIO3` and `UIO1` to cell `UIO2`. Without it, this program reaches no Qwiic
  contact.

## Arm debug

One 10-pin shrouded header at 0.05 inch, 2 × 5. Pinout from
[Arm, *Cortex-M Debug Connectors*, p2](https://documentation-service.arm.com/static/5fce6c49e167456a35b36af1) (undated).
Odd contacts are one row and even contacts the other, with 1 opposite 2. Seen from above, pin 1 is at the end marked with
a dot and the word `DEBUG`. Contact 7 is the key: that pin is left out.

| Contact | Arm name | Direction | Behind it | SWD | JTAG, by routing |
|---:|---|---|---|---|---|
| 1 | VCC (VTref) | in | The [reference switch](#voltage-references), sense only | | |
| 2 | SWDIO / TMS | both, or out | Cell `UIO3` through its port switch | `UIO3` SWDIO | `UIO0` TMS |
| 3, 5 | GND | return | `GND_I` | | |
| 4 | SWDCLK / TCK | out | Cell `UIO2` through its port switch | `UIO2` SWCLK | `UIO3` TCK |
| 6 | SWO / TDO | in | Cell `UIO1` through its port switch | not used | `UIO2` TDO |
| 7 | KEY | none | No pin | | |
| 8 | NC / TDI | out | Cell `UIO0` through its port switch | not used | `UIO1` TDI |
| 9 | GNDDetect | not connected | Nothing | | |
| 10 | nRESET | not connected | Nothing. No shipped program drives it | | |

- **Voltage.** 1.2 to 5 V, following contact 1. **The board never drives contact 1.**
- **SWO is not supported.** The emulator has no SWO program.
- **Without the logic chip,** SWD fits as it is. JTAG does not fit here and uses [Pmod](#pmod) contacts 1 to 4. See
  [conflict 1](#conflicts).

## Pmod

One 12-pin right-angle socket at 0.1 inch, 2 × 6. **The Digilent Pmod Interface Specification could not be read for this
document.** The numbering below is the usual one: contacts 1 to 6 are the top row and 7 to 12 the bottom row, both from
the same end. Confirm it before ordering.

**A plain socket does not stop a board being plugged in upside down or one contact over.** The checks before arming would
not notice an unpowered one, and its supply would then reach the board's signal pins, up to the current limit. So the
case opening or a key has to prevent it. Until that is designed, do not enable the supply on this port.

| Contact | Signal | Direction | Behind it |
|---:|---|---|---|
| 1 to 4 | `IO1` to `IO4` | set by the cell | Cells `UIO0` to `UIO3` through their port switches |
| 5, 11 | `GND` | return | `GND_I` |
| 6, 12 | `VCC` | out, or in when self-powered | One [target supply](#target-supply) branch for both, and the [reference switch](#voltage-references) |
| 7 to 10 | `IO5` to `IO8` | set by the cell | Cells `UIO4` to `UIO7` through their port switches |

- **Voltage.** 1.2 to 5 V logic, following the measured supply pins. The board may supply 3.3 V only.
- **SPI without the logic chip:** contacts 1 to 4 are CS (`UIO0`), MOSI (`UIO1`), MISO (`UIO2`) and SCLK (`UIO3`).
- **JTAG without the logic chip:** contacts 1 to 4 are TMS, TDI, TDO and TCK.
- **I²S needs routing:** `UO5`, `UO6` and `UO7` go to contacts 7, 8 and 9 ([conflict 6](#conflicts)).

## Terminals

One 6-way pluggable screw terminal at 3.5 mm pitch for signals, and a **separate keyed 2-way plug at 5.08 mm pitch** for
the [target supply](#target-supply). Both belong to one port. Neither plug fits the other's socket. Contact 1 is at the
left, seen from outside the case, and the numbers are printed on the board and the case. Label: `LOGIC 5V MAX`. **No
terminal-block drawing was read.**

| Contact | Signal | Direction | Behind it, and the pin without a logic chip |
|---:|---|---|---|
| 1 | `GND` | return | `GND_I` |
| 2 | `VREF` | in | The [reference switch](#voltage-references), sense only |
| 3 | `TX` | out | Cell `UO0` through its port switch |
| 4 | `DQ` | both, open-drain | Cell `UIO0` through its port switch |
| 5 | `IO1` | both, open-drain | Cell `UIO1` through its port switch |
| 6 | `IO3` | both, open-drain | Cell `UIO3` through its port switch |
| S1 | `OUT+` | out | The Terminals branch of the target supply, 3.3 or 5 V |
| S2 | `OUT−` | return | `GND_I`, with its own Kelvin sense |

- **Voltage.** 1.2 to 5 V, following contact 2. **The cells' 12 V and 24 V modes reach no port in this proposal.** LIN,
  K-line, IO-Link and 24 V sensors stay at logic levels or need an external transceiver until #75 gives those modes
  their own disconnect.
- **Without the logic chip,** 1-Wire, Wiegand, DHT22, TEDS, iButton, MicroLAN and every single-wire send on `UO0` fit.
  `lin_sync` listens on `UIO0`, contact 4 ([conflict 5](#conflicts)).

## Header

One 26-way keyed box header at 0.1 inch, 2 × 13, the first board's `J3` part (`DC3-2.54-26PAS`, Zhouri ZR20171018-178 A/0
p1: 26 pins, 1.5 A). Every even pin is `GND`, beside its signal in the ribbon cable. Pin 1 is marked with an arrow and the
word `GPIO`.

| Pin | Signal | Pin | Signal |
|---:|---|---:|---|
| 1 | `VREF`, reference input | 15 | `UIO6` |
| 3 | `UIO0` | 17 | `UIO7` |
| 5 | `UIO1` | 19 | `UO0` (UART TX) |
| 7 | `UIO2` | 21 | `UI1` (UART RX) |
| 9 | `UIO3` | 23 | `UO1` (spare output) |
| 11 | `UIO4` | 25 | `UI0` (spare input) |
| 13 | `UIO5` | | |

- **Voltage.** 1.2 to 5 V, following pin 1, which is sense only.
- **Programs.** UART uses pins 19 and 21 as on the first board. Any `Logic` or `Drain` program that fits twelve lines runs
  here with the logic chip routing its pins. Without the chip, the header carries the first board's `J3` set plus `UI0`.
- **Pin 25** replaces the first board's analog output. The front-end proposal omits the DAC and trigger.

## Cards

One [`M1` slot](front-end.md#module-connector) of 60 contacts. Its 24 signals are 3.3 V logic, and each passes through one
channel of an [SN74CBTLV3125](https://www.ti.com/lit/ds/symlink/sn74cbtlv3125.pdf) (TI SCDS037K):

- **The enables are active low.** `OE#` high disconnects a channel (p1). Each `OE#` is pulled up to `3V3_I` and is pulled
  low only by `SEL[M1]` AND that pin's "module" setting. So no command, or a broken wire, leaves the channel open.
- At 3 V a channel is at most 7 Ω near ground and **15 Ω at 2.4 V** (p5, −40 to 85 °C packages). An open channel is
  7 pF **typical**; TI gives no maximum (p5). It opens within 4.2 ns (p6) and leaks at most 10 µA without power (p5).

**Each card has exactly one target connector.** PS/2 and USB-A are therefore two cards, and so are MIDI and audio. The
RS-485 card is built with the XLR or with terminals, never both. This removes the choice between two sockets, which
would have needed its own selector. [target-power.md](target-power.md#port-assumptions) describes one keyboard card with
both sockets, of which only one may be powered. Two cards keep that rule by construction.

- **Identity.** A hard-wired type code on the card names its one connector and must match both the identity memory and
  the grant. A wrong type is refused as `WRONG_HW`, and no card as `NO_HW`. There is no code for a card with two
  connectors. A grant that names PS/2 while the USB card is fitted closes nothing.
- **Signals** close only with `SEL[M1]`, `PRESENT` and the matching type.
- **Target power** exists only on the PS/2 and USB cards. Each carries its own two series switches, diode and Kelvin
  sense, driven by `A[M1]` and `B[M1]` over contacts reserved for this, and only if the type matches
  ([target-power.md](target-power.md#port-assumptions)). Other cards have no such contacts and cannot source.
- **Card power is not target power.** `3V3_I`, `5V_M` and `24V_M` feed the card's own circuits.
- **CAN takes 5 V from the target.** `VC` is an input that powers the transceiver
  ([front-end.md](front-end.md#the-first-module-classic-can)). The card never supplies it.

Contacts are numbered as on the connector itself, seen from its mating side. **The bus standards were not read for this
table**: these are the usual assignments, and #69 has to confirm each one against its source before layout.

| Port | Target connector on the card | Contacts | Signals from `M1` |
|---|---|---|---|
| `CAN card` | 9-pin D-sub plug | 2 CANL, 3 `GND_I`, 7 CANH, 9 target 5 V **in**. Others open | `UO0` TXD, `UI0` RXD |
| `RS-485 card`, XLR build | 5-pin XLR socket | 1 common, 2 data −, 3 data +. 4 and 5 open | `UO0` TX, `UI1` RX, `UO1` driver enable |
| `RS-485 card`, terminal build | 5-way pluggable terminal | 1 common, 2 data −, 3 data +, 4 receive −, 5 receive + (RS-422) | The same |
| `PS/2 card` | 6-pin mini-DIN socket | 1 DATA, 3 `GND_I`, 4 +5 V out or in, 5 CLK. 2 and 6 open | `UIO2` CLK, `UIO3` DATA. `ibm_*` use `UIO0` and `UIO7`, by routing |
| `USB card` | USB-A receptacle | 1 VBUS out, 2 D−, 3 D+, 4 `GND_I` | `UO0` D+, `UO1` D− |
| `MIDI card` | 5-pin DIN socket, output | 4 loop source, 5 loop sink, 2 shield. 1 and 3 open | `UO0` TX |
| `Audio card` | 3.5 mm jack | Tip signal out, ring open, sleeve `GND_I` | `UO0` |
| `RS-232 card` | 9-pin D-sub plug | 2 RXD in, 3 TXD out, 5 `GND_I`. Others open | `UO0` TX, `UI1` RX |
| `Two-wire bus card` | 2-way pluggable terminal | 1 and 2 bus pair, isolated | `UIO0` TX, `UIO1` RX |
| `GPIB card` | 24-way GPIB receptacle | 1–4 DIO1–4, 5 EOI, 6 DAV, 7 NRFD, 8 NDAC, 9 IFC, 10 SRQ, 11 ATN, 12 shield, 13–16 DIO5–8, 17 REN, 18–24 `GND_I` | `UO0–7`, `UI0`, `UI1`, `UIO0`, `UIO1`. Slow lines are card settings |
| `Blank card` | Set by the user, one connector | Set by the user | Any of the 24 |

Each card is a port in the program table so that #69 can name it. All share the hardware code `M1`.

## Conflicts

| # | Conflict | Resolution or remaining limit | Needs routing? | Without the logic chip |
|---|---|---|---|---|
| 1 | SWD and JTAG need different pins on the same Arm contacts | For JTAG, `UIO0`, `UIO3`, `UIO2` and `UIO1` are routed to contacts 2, 4, 6 and 8. For SWD, `UIO3` and `UIO2` go to contacts 2 and 4 | **Yes** | SWD on Arm debug, JTAG on Pmod |
| 2 | The pin cell looks too slow for 10BASE-T | The RJ45 has **its own path** with no cell ([RJ45](#rj45)) | No | The same |
| 3 | 10BASE-T needs two engines and 60 MHz | A **dedicated 60 MHz oscillator** is selected for these runs. Both engines are the emulator's. No link pulses are sent | No | The same. The first board still cannot make 60 MHz |
| 4 | Many programs share `UO0` | One program runs at a time, and only the selected port is connected. `lin` (333 words) and `kline` (275) still do not load | No | The same. `UO0` reaches Header, Terminals, the cards and the RJ45 |
| 5 | `lin` sends on `UO0` and `lin_sync` listens on `UIO0` | They are two images in two runs. At logic level an external LIN transceiver's TXD goes to Terminals contact 3 and its RXD to contact 4. A direct single-wire LIN contact waits for #75 | No | The same |
| 6 | I²S uses `UO5–7`, which no first-board header carries | `UO5`, `UO6` and `UO7` are routed to Pmod contacts 7, 8 and 9 | **Yes** | I²S reaches no port |
| 7 | A reversed source on the RJ45 | Without the PoE section no DC path exists. With it, a **two-way clamp and a normally open relay** block the loop before power is on. **A source swapped onto a live port is still a limit** ([trace](#with-the-optional-poe-section)) | No | The same |

`wii_nunchuk`, `ibm_xt` and `ibm_at` also depend on routing.

## One active port

```text
I/O controller ─ PORT[2:0]  ─► decoder A, one of eight ─ A[k] ─┐
                 PORTN[2:0] ─► decoder B, one of eight ─ B[k] ─┤
                                                               ├─ SEL[k]  = A[k] AND B[k] AND JOIN    signal switches
lock-out ─ SUPPLY ─ 15 ms ─► JOIN latch ───────────────────────┤
                └──────────────────────────────────────────────┴─ REF[k]  = A[k] AND B[k] AND SUPPLY  reference switch

k: 1 Qwiic (2)  2 Arm debug (4)  3 Pmod (8)  4 Terminals (4)  5 Header (12)  6 RJ45 driver  7 M1 (24)     0: none

every SEL[k], REF[k], RJ45 and M1 enable, read at the switch ─► monitor ─► FAULT
```

`SUPPLY`, `connect`, `drive`, `FAULT` and `FAULT_SEEN` are the
[front-end lock-out's signals](front-end.md#hardware-interlock). `SUPPLY` ramps the pin supplies with every contact
isolated. This proposal adds `JOIN`, a latch set 15 ms after `SUPPLY` and cleared at once when `SUPPLY` falls.

- **One register selects the port.** Three bits name it and three more carry the inverse. Each pair of decoders reads its
  own copy, and a switch needs both to agree. Code 0, a half-written register or a damaged one selects nothing. A
  one-of-eight decoder has one output high at most. The target supply's branches `A[p]` and `B[p]` use the same two
  decoders, so **power and signals can only reach the same port**.
- **Writable only while `ARM` is low.** A change while armed **sets** `FAULT_SEEN`, which clears every permit.
- **The logic chip and the I/O controller cannot close a switch.** Neither has a path to `SEL`, `REF` or `JOIN`. The I/O
  controller only writes the register before arming, and the main controller reads it back against its grant.

### Detecting a stuck switch

A single "all off" line made from a wired AND cannot work: it reads low both when all gates are off and when one is stuck
on. So each enable is read **separately**, at the last switch it drives, by a comparator of its own, and the monitor
combines them by OR:

| State | Check, in hardware | On failure |
|---|---|---|
| `SUPPLY` low (disarmed) | `ANY_ON` = OR of every `SEL[k]`, `REF[k]`, RJ45 enable and `M1` enable must be low. Every cell contact must read below 0.5 V | `FAULT`, lockout `STUCK` |
| `SUPPLY` high (armed) | Each enable must equal its own request within 2 µs | `FAULT`. All permits clear |

Example: Pmod's enable sticks on. `ANY_ON` is high, so `FAULT` stays asserted. A reset cannot clear `FAULT_SEEN` while
`FAULT` is present, so `RUN_VALID` never sets and Qwiic cannot be armed. The lockout ends only when `ANY_ON` reads low.
If Pmod's enable sticks on **during** a Qwiic run, both are joined for at most the 2 µs check plus the 0.28 µs release.

**Remaining limit.** This reads the enables, not the channels. A channel that fails short inside the switch is seen only
if its target is powered, by the 0.5 V check. An unpowered target on it would share the line with the selected one,
through 220 Ω or the sink limit. Check every open channel on a fixture at assembly. The circuit has not been simulated.

### Voltage references

Each port's reference contact has its own two sense dividers ([target-power.md](target-power.md#where-the-power-goes)),
so it is measured **before** any switch closes. `REF[k]` then connects it to the pin-supply feed `VTA`.

- **The switch is a back-to-back N-channel pair,** not the P-channel pair of the high rails. A P-channel gate cannot go
  below ground, so at 1.2 V it would have 1.2 V of drive. The [DMP6110SVT](https://www.diodes.com/datasheet/download/DMP6110SVT.pdf#page=2)
  can need 3 V just to reach threshold. With its gate on the 12 V ±5% rail, an N-channel pair has at least
  11.4 − 5.31 = 6.1 V at the top of the range and 10.2 V at 1.2 V. Candidate: the target supply's
  [SiR472ADP](https://www.vishay.com/docs/62880/sir472adp.pdf), 30 V, ±20 V gate, 11.5 mΩ at 4.5 V (Vishay 62880 Rev. B
  p1). Two of them drop 0.23 mV at 10 mA.
- **Each port has its own voltage window in hardware.** Its comparator vetoes `SUPPLY` and, during a run, trips:

  | Port | Admitted at setup | Trip during the run (nominal) |
  |---|---:|---:|
  | Qwiic | 3.0 to 3.6 V | 2.95 and 3.65 V |
  | Arm debug, Pmod, Terminals, Header | 1.20 to 5.10 V | 1.14 and 5.26 V |
  | Any of them when the board supplies it | In the [target supply window](target-power.md#voltage-and-current) | 96.5 and 103.5% |

- **A 12 V or 24 V reference cannot qualify any port.** The high band of the front end (10.9 to 25.2 V) has no enable from
  these ports, so it reads as `RANGE`. The open pair blocks 30 V.

### Changing from Pmod to Qwiic

Both use cells `UIO2` and `UIO3`. There are two ways in, because **a self-powered target cannot pass the dead check that
sourcing needs**.

| Step | What happens | `SUPPLY` | `JOIN` | `connect` | `drive` | `SEL` Pmod | `SEL` Qwiic |
|---:|---|:---:|:---:|:---:|:---:|:---:|:---:|
| 1 | Pmod runs | 1 | 1 | 1 | 1 | 1 | 0 |
| 2 | **Stop, or a trip.** All permits clear together. Signals are released first, then any target supply opens ([timing](#signals-first-then-power)) | 0 | 0 | 0 | 0 | 0 | 0 |
| 3 | **Everything disconnected.** `ANY_ON` is low, every branch gate is off, node `X` is below 150 mV, and the pin supplies and cell contacts are below 0.5 V | 0 | 0 | 0 | 0 | 0 | 0 |
| 4 | The register and cell settings for Qwiic are written, then read back by the main controller. A new user grant is given | 0 | 0 | 0 | 0 | 0 | 0 |
| 5a | **Self-powered:** the converter, `K`, all branches and the bleed are held off. Contact 2 must read 3.0 to 3.6 V for 50 ms | 0 | 0 | 0 | 0 | 0 | 0 |
| 5b | **Sourcing:** contact 2 must read below 150 mV on both paths at the power arm edge, or the result is `LIVE` and nothing closes. Then the branch rises at 25 mA within 40 ms, changes to the user's limit and must hold 3.135 to 3.465 V for 1 ms | 0 | 0 | 0 | 0 | 0 | 0 |
| 6 | One `ARM_CLK` pulse. `REF[Qwiic]` closes and the pin supplies ramp over 10 ms. Contacts are still isolated | 1 | 0 | 0 | 0 | 0 | 0 |
| 7 | After 15 ms the port switches close. The cells put only their dividers on the contacts | 1 | 1 | 0 | 0 | 0 | **1** |
| 8 | Both contacts stay below the too-high limit for 50 µs. Pull-ups and receivers turn on. If not done 25 ms after step 6, the run ends | 1 | 1 | 1 | 0 | 0 | 1 |
| 9 | Both lines idle high. The main controller confirms, and the program starts | 1 | 1 | 1 | 1 | 0 | 1 |

From step 2 to step 6 no signal switch is closed. No pull-up is connected before the voltage is verified. The same steps
change any port. The RJ45 has no reference, so its steps 5 and 8 have nothing to measure.

### Signals first, then power

[The target supply sequence](target-power.md#hardware-sequence) needs signals released within about 1 µs of a trip, and
power cut 10 µs after it at the latest.

| After a trip | Event | Basis |
|---:|---|---|
| 0 | `SUPPLY`, `JOIN`, `connect` and `drive` clear together, without a clock | Lock-out |
| ≤ 0.07 µs | Every `SEL` is low | Allowance: 50 ns for the latch, 20 ns for a gate |
| **≤ 0.28 µs** | Every port switch is open | 210 ns, −40 to 125 °C (SCDS404B p14, 300 Ω and 12 pF test load) |
| then | `K`, `A[p]` and `B[p]` start to open, once every `SEL` reads low | Monitor |
| 10 µs | They open anyway, even if a `SEL` still reads high | Independent timer |

The cells' own transistors may take up to 20 µs, but the open port switches already separate them from the contact. Hold
the 12 V rail above 10.8 V for 120 µs after an input fails, and trip at that level.

### The light

One light beside each connector: `QWIIC`, `DEBUG`, `PMOD`, `LOGIC`, `GPIO`, `RJ45` and `CARD`. Each is driven through a
one-way buffer from the enable **read back at that port's switches**, so it shows the hardware and not the request. It is
dark while everything is disconnected. Another light, `TARGET PWR`, follows the target supply's permit. Light current
comes from the board's own 3.3 V rail.

## Loading and timing

**The switches sit beside the pin cells**, so that an unselected port adds only an open switch and not its trace and cable.
Contact order: connector, ESD array, trace, port switch, cell.

Capacitance at a cell's contact, calculated by [`ports.py`](../hardware/sim/ports.py):

| Part | Allowed | Basis |
|---|---:|---|
| Cell, ESD array and routing | 35 pF | [Front-end budget](front-end.md#i2c-pull-ups) |
| The closed port switch | 20 pF | 16 pF **typical** at 25 °C (SCDS404B p14) plus an allowance |
| Each open port switch | 16 pF | 13 pF **typical** on the cell side (p14) plus an allowance |
| Cable, adapter and target | **35 pF** | The first board's limit for SPI, JTAG and SWD ([parts.md](parts.md#speed)) |

| Cells | Ports that share them | Open switches | Total with 35 pF outside |
|---|---|---:|---:|
| `UIO3` | Header, Qwiic, Arm debug, Pmod, Terminals | 4 | 154 pF |
| `UIO2` | Header, Qwiic, Arm debug, Pmod | 3 | 138 pF |
| `UIO0`, `UIO1` | Header, Arm debug, Pmod, Terminals | 3 | 138 pF |
| `UIO4` to `UIO7` | Header, Pmod | 1 | 106 pF |
| `UO0` (UART TX) | Header, Terminals | 1 | 106 pF |
| `UO1`, `UI0`, `UI1` (UART RX) | Header | 0 | 90 pF |

The [front-end speed table](front-end.md#speed-of-each-protocol) assumes 70 pF, so **these ports are slower than it says.**
Results at 3.3 V use the same model with this load, the switch's 15 Ω and an isolator of 18.5 ns each way
([TI SLLSER1H p20](https://www.ti.com/lit/ds/symlink/iso7761.pdf#page=20)). They are calculations.

| Port and use | Limit | Result | External load |
|---|---|---|---:|
| Pmod or Header, SPI with replies | 165 ns round trip in half a clock | **2.7 MHz** | 35 pF a line |
| Pmod or Header, SPI send only | 45 ns edge, 10.3 ns of skew and 20 ns of setup, 76 ns in all | **6.25 MHz** (80 ns half clock) | 35 pF |
| Arm debug, SWD | SWDIO rises through 2.2 kΩ and needs 517 ns before SWCLK | **0.41 MHz** SWCLK, 0.91 MHz in line reset (fixed probe) | 35 pF |
| Arm debug or Pmod, JTAG | 161 ns reply in four cycles | Emulator clock **21.4 MHz** | 35 pF |
| Header, UART | 73 ns edge delay | 1 Mbaud | 35 pF |
| Qwiic, I2C at 400 kHz | Rise 290 ns with only the cell's 2.2 kΩ, of 300 ns | 400 kHz | **35 pF**, less than the first board's 60 pF |
| Qwiic, I2C at 100 kHz | Rise 601 ns, of 1000 ns (UM10204 limit, to confirm) | 100 kHz | 200 pF |
| `M1` | Isolator, logic chip, 15 Ω switch | Set by each card. CAN needs its loop under 1 µs | per card |
| RJ45 | Its own path | See [RJ45](#rj45) | the cable |

The typical capacitances have no guaranteed maximum. **Measure them before fixing this table.** #75 has to redo it with the
chosen logic chip, whose 10 ns a pass is an assumption.

## Faults

"Off" means: every port switch and reference switch open, every cell transistor off, the `M1` switches open with `EN` and
`DRIVE` low, the RJ45 driver off, and the target supply's `K`, `A[p]` and `B[p]` open.

| Condition | What turns everything off | Why it cannot come back by itself |
|---|---|---|
| Power-up | The supervisor holds `FAULT`, which presets `FAULT_SEEN`. The port register resets to 0. Pull-downs hold every `SEL` low | A run needs a grant, an `ARM_CLK` edge and a fresh register write |
| Reset of either controller | Clears the port register and `RUN_VALID` | The same |
| Program load | "Loading" clears `OUT_OK`, so `SUPPLY` and `JOIN` fall | A new `ARM_CLK` edge after the load |
| Conflicting selections | Disagreeing decoders select nothing. A wrong card gives `WRONG_HW`, a wrong power branch `SELECT` | A new grant that names one port |
| A stuck enable | `ANY_ON`, or a mismatch while armed | `FAULT` stays asserted, lockout `STUCK` |
| USB lost | Isolator outputs default low ("F" versions, SLLSER1H p1). `USB_LOSS` | Reconnect, enumerate, measure and grant again |
| DC lost during a run that needs it | `DC_LOSS` | A new grant on a budget that is present |
| 12 V rail low | Trips at 10.8 V. Without power the switches stay off (SCDS404B p1) | `FAULT_SEEN` |
| Invalid target voltage | The port's window trips: `NO_TARGET`, `RANGE` or `VOLTAGE` | Restore the supply, 50 ms stable, new grant |
| Foreign voltage on a contact | The cell's trip. Above the 12 V rail the switch also opens itself within 0.7 µs (p14) and its fault flag sets `FAULT`. It would close again by itself (p14), so the latch matters | `FAULT_SEEN` |
| Failed logic chip or I/O controller | Neither can close a switch. A changed setting while armed sets `FAULT_SEEN` | New run |
| Failed main controller | Watchdogs trip | New run |

**Backfeed between attached targets.** What an unselected, powered target can reach:

| Contact | What limits it |
|---|---|
| Signals | The open switch leaks at most 2 nA powered (SCDS404B p13). With the board unpowered it is at most 125 µA at ±60 V (p13) |
| References and supply pins | The open reference pair, the open branch pairs and the branch diode. The two sense dividers draw 0.50 mA at 5 V |
| A card | The `M1` switches, at most 10 µA unpowered. A card's target supply has its own pairs and diode |
| RJ45 | The transformer and capacitors |

**High-voltage plugs stay out of low-voltage ports.** The main board's signal connectors are all different: JST SH,
0.05 inch shrouded, 0.1 inch Pmod socket, 3.5 mm terminal, 26-way box header and RJ45. The 5.08 mm supply plug fits none
of them. Bus connectors are only on cards. Loose wires can still be put in the wrong terminal: the port switch
withstands 60 V, and the board label says `LOGIC 5V MAX`.

## Power inputs

```text
computer side, GND_USB               ║ barrier    target side, GND_I
USB-C ─ fuse ─ soft-start limiter ─┬─ main RP2350B, emulator
                                   └─ isolated DC/DC ═══ reverse block ─┬─ 3V3_I ─ boost (off with DC) ─ diode ─┐
24 V jack ─ fuse ─ reverse FET ─ cut-off ─ limiter ─┬─ 3.3 V buck ─ block ─┘                                     ├─ 24 V bus
                                                    └─ diode ─────────────────────────────────────────────────────┘
24 V bus ─ bucks and linear regulators ─ pin rails, 12 V, 5V_M, 24V_M, target supply
```

**USB-C.** The first board's resettable fuse F1 holds only 0.75 A ([parts.md](parts.md)), so **it cannot stay.** As in the
[front-end proposal](front-end.md#usb-and-power), replace it with a fuse rated to hold at least 1.5 A when hot and a
soft-start switch limited to 1.0–1.25 A, closed only when the port offers 1.5 A or more.

**The barrel jack.** **Centre positive**, marked `24V ⎓`. Candidate
[Same Sky PJ-002AH](https://www.sameskydevices.com/product/resource/pj-002ah.pdf): 24 V DC, 5 A, 2.0 mm pin (sheet of
2024-09-12, pp1–2). Use a 24 V ±5% adapter rated for at least 1.5 A whose output is not connected to mains earth.

| DC load | Current at 22.8 V | From |
|---|---:|---|
| Every rail and module, target supply at 0.5 A, no PoE | 1.09 A | 24.8 W ([target-power.md](target-power.md#power-budget)) |
| RJ45 with Type 1 PoE only | 0.98 A | 22.3 W (the same table) |
| Low-voltage pins, a 5 V 0.5 A target and Type 1 PoE at its overload threshold | 1.42 A | 32.4 W ([poe.md](poe.md#power)). Over the 25.1 W budget, so refused |
| Every rail granted, Type 2 PoE at its overload threshold | 2.95 A | 67.2 W ([poe.md](poe.md#power)). Refused too. The jack's 5 A rating would cover it |

| Case | USB path | DC path | What runs |
|---|---|---|---|
| **USB alone** | Fuse, limiter and isolated converter make `3V3_I` | None. The ideal diode keeps the boost's 24 V out of the jack | Controllers and cells that follow the target, from a 1.5 A port. Target supply only as [below](#usb-alone-is-limited-by-the-measured-voltage) |
| **DC alone** | None | Every rail is made | Nothing can be granted without the computer. The converter and reverse block keep power out of USB |
| **Both** | The computer side only. The USB power crossing is off | Every rail | Everything within the budget. No live change between inputs |

**Each input is protected from the other** by the barrier, the reverse block on each feed to `3V3_I`, and the ideal diode
in front of the 24 V bus.

## Target supply

These are ceilings from [target-power.md](target-power.md#port-assumptions), not measurements. All ports start off.

| Port | May supply | Voltage and limits | Switches and diode | Self-powered, supply off |
|---|---|---|---|---|
| `Qwiic` | Yes | 3.3 V at 50 or 100 mA | Main board, contact 2 | Yes, 3.0 to 3.6 V on contact 2 |
| `Pmod` | Yes | 3.3 V at 50, 100 or 250 mA, both VCC pins together | Main board, contacts 6 and 12 | Yes, including a 5 V board |
| `Terminals` | Yes | 3.3 or 5 V at 50, 100, 250 or 500 mA | Main board, keyed plug | Yes, through contact 2 |
| `PS/2 card` | Yes | 5 V at 50 or 100 mA | On the card, contact 4 | Yes. The host's 5 V is measured there |
| `USB card` | Yes | 5 V at 50 or 100 mA. No USB host claim | On the card, VBUS | Not applicable |
| `Arm debug`, `Header` | No | Sense only | | Always |
| `RJ45` | No | Only the optional PoE section, with its own grant | | Not applicable |
| `CAN card` | No | The target supplies 5 V to the card | | Always |
| All other cards | No | Card power only | | Always |

Self-powered and sourced targets follow different steps, 5a and 5b [above](#changing-from-pmod-to-qwiic). In self-powered
mode the converter and both branch switches are held off. Losing the target's supply never starts the board's.

### USB alone is limited by the measured voltage

The limiter guarantees only its **low** end, 1.0 A. So the power that may be granted is 1.0 A times the measured input
voltage, not the 1.25 A that [target-power.md](target-power.md#power-budget) assumes. With that document's formulas:

| Grade on USB alone, no card | Input needed | Measured voltage needed at 1.0 A |
|---|---:|---:|
| 3.3 V, 50 mA | 4.757 W | 4.76 V |
| 5 V, 50 mA | 5.000 W | 5.00 V |
| 3.3 V, 100 mA | 5.346 W (1.188 A at 4.5 V) | 5.35 V |

**At the 4.5 V worst case, USB alone can supply no target.** Refuse a grade whose product of current and measured voltage
is too low, and name the DC input as what is missing. A limiter that guarantees 1.19 A and stays below the port's 1.5 A
would allow the 100 mA grade. None is chosen. 500 mA always needs the DC input.

## RJ45

One 8P8C jack and a separate transformer on the rear edge, labelled `10BASE-T TX ONLY`. The port **transmits frames
only**: no receiver and no link pulses (`DR 0029`: "Link pulses are not sent"). A device may ignore the frames.

Contacts are numbered 1 to 8 from the left, looking into the jack with its latch notch down. Check this against the
chosen jack.

| Contact | Pair | Signal | Direction | Behind it |
|---:|---|---|---|---|
| 1 | 1 | `TD+` | out | `UO0`, through isolator, driver and transformer |
| 2 | 1 | `TD−` | out | `UIO0`, the same way |
| 3, 6 | 2 | not used | | The transformer's second winding, termination only |
| 4, 5 | 3 | not used | | Termination only, or the optional PoE section |
| 7, 8 | 4 | not used | | The same |

The receive pair of a hub or switch port sees pair 1 through a straight cable. A partner that chooses its pairs
automatically may not do so without link pulses. That is untested.

```text
UO0  ─ isolator ─┐  SN74LVC2G125, two three-state buffers   39 Ω               1:1          1  TD+ ┐
                 ├─ VCC from switch: A[6] AND SUPPLY     ──/\/\──┐         ║ ┌──────────── line, 100 Ω
UIO0 ─ isolator ─┘  OE# low only for: B[6] AND drive     ──/\/\──┘ winding ║ └──────────── 2  TD− ┘
                                                          39 Ω               centre tap
                                                                                │
each pair's centre (4 times) ── 75 Ω ── 10 nF, 200 V ──┬── common node ── 1000 pF, 2 kV ── GND_I
```

- **Two hardware disconnects.** A UART run on the Header also moves `UO0`, so the driver must be off then. The
  [SN74LVC2G125](https://www.ti.com/lit/ds/symlink/sn74lvc2g125.pdf) (TI SCES204Q) has an active-low enable for each
  buffer. Each of two permits is enough to stop it:

  | State | Driver supply `VCC_TX` | `OE#` | Outputs |
  |---|---|---|---|
  | RJ45 selected and `drive` on | On | Low | Driving |
  | RJ45 selected, `drive` off | On | High, by its pull-up | High impedance, at most 10 µA (p7) |
  | Another port selected, reset, load or any fault | Off | High | High impedance. `Ioff` is at most 10 µA at 5.5 V (p7) |
  | 5 V rail lost | Off | Falls with the rail | The same. `Ioff` holds at `VCC` = 0 |

  The `OE#` pull-up goes to the 5.0 V rail **ahead** of the supply switch, so `OE#` is already high when `VCC_TX` rises
  or falls, as TI asks (p1). Only an open-drain gate fed by `B[6]` AND `drive` can pull it low. It turns off within
  3.4 ns (p7). Both controls are in the [stuck-switch check](#detecting-a-stuck-switch).
- **Load.** The two 39 Ω resistors and the buffers' own resistance match the line. **There is no 100 Ω resistor across the
  pair.** With one, a matched line would make 50 Ω in all. Calculated peak into a matched line is **2.2 to 3.0 V** from
  5 V ±5%, using TI's 3.8 V and 0.55 V limits at 32 mA and 4.5 V (p7). Common practice aims near 2.5 V; the standard's
  limits were not read. This spread probably needs a trimmed driver.
- **Current.** At most 30 mA, within TI's 32 mA test point. **A shorted pair could draw 68 mA**, above the 50 mA absolute
  maximum (p5). The `VCC_TX` switch must limit between 32 and 45 mA and set `FAULT`. Not chosen.
- **Edges.** TI's 4.4 ns channel skew covers outputs that switch in the **same** direction (SLLSER1H p20 note 2). `TD+` and
  `TD−` switch in opposite directions, so add the 5.9 ns pulse distortion: 10.3 ns. The buffers add up to 2.7 ns (p7, 1.0
  to 3.7 ns at 5 V) and the emulator 4.5 ns (`DR 0029`). Up to **17.5 ns** of the 50 ns half bit can have no valid
  differential level. Whether a receiver accepts that is unknown. Measure it first.
- **Isolator.** Two forward channels of a package of their own, with the output side on the 5.0 V rail because the
  buffer's input high level scales with its supply. TI tabulates equal supplies only, so the 3.3 V figures are used.
- **Transformer.** Candidate
  [HALO TG110-E050N5LF](https://www.haloelectronics.com/pdf/discrete-ultra-100baset.pdf) (revised 07/2024): two 1:1
  windings with centre taps, 1500 Vrms, 1.0 Ω, −40 to 85 °C (pp1–2). It gives no rating for DC through a winding.
- **Clock.** `DR 0029` needs both engines at 60 MHz within 100 ppm. Fit a **60 MHz oscillator within ±50 ppm** and a clock
  multiplexer, changed only in reset. All other runs keep the divided clock.

### Powered switches and injectors

[poe.md](poe.md#what-each-level-needs-and-the-candidate) reports up to 57 V from a PoE source. The source can put it
between any two pairs, in either polarity. **Without a capacitor for each pair this port would burn:** the 75 Ω
resistors of two pairs meet at one node, so 57 V would drive 380 mA through them, 10.8 W in each, even with the board
off. The capacitor to `GND_I` is not in that loop.

So each pair has its own 10 nF in series with its 75 Ω, as
[Microchip ENT-AN0098 rev. 2.2](https://ww1.microchip.com/downloads/en/AppNotes/VPPD-01740.pdf#page=8) requires for PoE
(p6, Figure 4). Any path between two pairs now crosses two capacitors, and any path to the board crosses three
capacitors or the transformer.

| Power arrives between | Either polarity, instrument on or off | Rating that has to hold it |
|---|---|---|
| Pair 1 and pair 2 | Both wires of a pair are at one voltage, so no current flows in a winding. The capacitors block | 57 V on two 200 V capacitors in series. Either alone is enough |
| Pair 3 and pair 4 | The same. These pairs have no winding | The same |
| A data pair and a spare pair | The same | The same |
| Any pair and `GND_I` | The transformer and the 2 kV capacitor block | 1500 Vrms (HALO p1), 2 kV |

These parts are passive, so being off changes nothing. Plugging in causes a pulse of at most 380 mA with a time constant
of 0.75 µs, about 8 µJ in all (calculated).

**Not protected: DC between the two wires of one pair,** from a miswired cable or a faulty injector. The winding is then
a short of about 1 Ω and only the source limits the current. Say so beside the port. **Not chosen:** the 200 V and 2 kV
capacitors and the jack. No jack drawing could be read, so its contact spacing and voltage rating are open. Require at
least 1500 Vrms from contacts to board.

### With the optional PoE section

The section would use the spare pairs, 4 and 5 positive, 7 and 8 negative. Their 75 Ω branches stay, because the
capacitors block its DC. [poe.md](poe.md#backfeed-54-v-and-restart) left a reversed source open.

**A fuse or a series diode does not solve it.** TI puts a one-way clamp across the contacts
([SLUSBX9J Figure 7-1, p84](https://www.ti.com/lit/ds/symlink/tps23861.pdf#page=84)). Call the contacts P and N:

| | Current at N | Current at P | Through the clamp |
|---|---|---|---|
| Normal, P positive, board supplying | Into the board | Out of the board | None |
| Reversed source, N positive | **Into the board** | **Out of the board** | Forward |

The direction in both leads is the same, so a diode that lets the port work also lets the reversed current pass. A fuse
opens only above its rating, and a current-limited source can stay below that for ever. So the clamp itself must block:

1. **A two-way clamp** replaces the one-way part. An
   [SMAJ58CA](https://www.diodes.com/assets/Datasheets/SMAJ5.0CA-SMAJ200CA.pdf) stands off 58 V in **both** directions with
   at most 5 µA and breaks down no lower than 64.4 V (Diodes DS19005 Rev. 19-2 p3). At ±57 V there is no loop, so the fuse
   does not matter and a weak source is no different from a strong one.
2. **A normally open two-pole relay** separates both leads from everything else in the section. It closes only after an
   isolated measurement shows the contacts dead in both polarities, and opens on any fault. An
   [Omron G6K](https://omronfs.omron.com/en_US/ecb/products/pdf/en-g6k.pdf) withstands 750 VAC between open contacts and
   switches up to 60 V DC and 1 A (p3). That suits Type 1. Type 2 can exceed 1 A.
3. **The blocking diode** in the positive lead and the fuse stay, for a forward source and for a clamp that fails short.

| State | N positive by 57 V (reversed) | P positive by 57 V (forward) |
|---|---|---|
| Instrument off, or section not granted | Relay open. Clamp leakage only | The same |
| Relay closed, port FET still off | **Limit.** The 54 V rail holds P up through its diode, so N can reach about 54 + 57 = 111 V above `GND_P` | The blocking diode holds it off |
| Port powered | **Limit.** The two sources add | The blocking diode holds it off |

111 V is over the 70 V absolute maximum of the PoE chip's `DRAIN` pin (SLUSBX9J p4). It needs a source to be swapped
onto the cable between the dead check and the relay opening again. **Do not fit the section until #68 either keeps that
voltage off the chip or shows that the relay opens first.** The port without the section is not affected.

## Fit

A sketch, not a layout. Each width is the wider of the connector and its plug.

| Connector | Width, mm | Source |
|---|---:|---|
| USB-C | 12.85 | Plug maximum, [housing.md](housing.md) |
| Header, 2 × 13 box | 41 | Estimate: 12 × 2.54 mm plus 10.5 mm of shroud |
| Pmod | 20.5 | Socket is 6 × 2.54 = 15.24 mm ([Samtec SSW print](https://suddendocs.samtec.com/prints/ssw-1xx-xx-xxx-x-xx-xxx-xx-mkt.pdf) p1). The Pmod board is wider: **estimate** |
| Arm debug | 14 | Header is 5 × 1.27 + 6.35 = 12.70 mm ([Samtec SHF print](https://suddendocs.samtec.com/prints/shf-1xx-01-x-d-xx-xx-mkt.pdf) p1). The plug: **estimate** |
| Qwiic | 7 | Header 6.0 mm, plug 7.0 mm with its ribs ([JST SH](https://www.jst-mfg.com/product/pdf/eng/eSH.pdf) pp2–3) |
| Terminals, 6 × 3.5 mm | 24 | Estimate |
| Supply plug, 2 × 5.08 mm | 12 | Estimate |
| DC barrel | 11 | Estimate for the plug's grip |
| RJ45 | 16.5 | Estimate |
| Card opening | 70 | Estimate |

Every edge keeps 6 mm clear at each corner and 5 mm between neighbours:

| Edge | Length | Connectors, in the order drawn | Used | Spare |
|---|---:|---|---:|---:|
| Front (left) | 90 mm | USB-C | 24.9 mm | 65.2 mm |
| Rear (top) | 130 mm | DC barrel, RJ45, card | 119.5 mm | 10.5 mm |
| Right | 90 mm | Header, Pmod | 78.5 mm | 11.5 mm |
| Bottom | 130 mm | Qwiic, Terminals, supply plug, Arm debug | 84.0 mm | 46.0 mm |

```text
                               rear edge, 130 mm
        6   11   5   16.5   5              70               spare 10.5, 6
      ┌───┬────┬───┬──────┬───┬────────────────────────────┬──────────┐
      │   │ DC │   │ RJ45 │   │ card, on a deck above      │          │  6
      │   └────┘   └──────┘   └────────────────────────────┘    ┌─────┤
      │                                                         │     │
      │                                                         │ Hdr │ 41
 front├─────┐    emulator     main        24 cells and          │     │      right
 edge │USB-C│    slot         RP2350B     port switches         └─────┤      edge
 90 mm├─────┘                                                         │  5   90 mm
      │              ║ barrier ║          I/O RP2350B,          ┌─────┤
      │                                   logic chip            │Pmod │ 20.5
      │                                                         └─────┤
      │   ┌───────┐   ┌───────────┐   ┌────────┐   ┌───────┐          │  spare 11.5, 6
      │   │ Qwiic │   │ Terminals │   │ supply │   │ Debug │          │
      └───┴───────┴───┴───────────┴───┴────────┴───┴───────┴──────────┘
        6     7     5      24       5     12     5     14     spare 46, 6
                               bottom edge, 130 mm
```

- **No edge is overfull, but 7 of the 10 widths include an estimate.** Replace them with drawings before layout.
- **Changes from the first board.** The outline grows from 120 × 90 to **130 × 90 mm** for the rear row. The case gets new
  rear and bottom openings; today it opens at the front and right only
  ([housing.md](housing.md#what-you-can-reach-without-opening-it)).
- **Access.** Allow 25 to 30 mm beyond each edge for a plug and its cable (estimate). The sockets sit side by side on
  straight edges, so no plug crosses another.
- **Cards** lie on a deck about 12 mm above the board, so the case grows from 27.1 to about 40 mm. Check this in 3D.

## Gaps

1. **Not read:** IEEE Std 802.3, the Pmod and Qwiic documents, the bus standards behind the card pinouts, and drawings
   for the RJ45 jack, terminals, box header and plugs.
2. **Not designed or simulated:** the decoders, `JOIN`, the stuck-switch monitor, the voltage windows, the clock
   multiplexer and the card deck.
3. **No guaranteed maximum** for the port switch's capacitance, so every speed is provisional.
4. **A port switch that fails short** is not always detected.
5. **RJ45:** amplitude spread, up to 17.5 ns of edge skew, DC within one pair, and a source swapped onto a live PoE port.
6. **12 V and 24 V pin modes** reach no port. LIN, K-line, IO-Link and 24 V sensors wait for #75.
7. **USB alone** cannot be relied on to supply a target.

## Checks

Run from the repository root with Python 3.9 or later:

```sh
python3 docs/check_protocols.py
python3 docs/test_protocols.py
python3 hardware/sim/ports.py --check
```

`check_protocols.py` reads the port names between the two `ports` markers in this file. Every program row must name one of
them, or `External` or `Unsupported`. It exits 1 for a missing or undefined port, and for missing, repeated or reversed
markers. `test_protocols.py` breaks each of these in a copy. `ports.py` repeats the loading, speed, release, USB, RJ45 and
edge arithmetic above. None of them tests a circuit.

## Wording for external product pages

> A later workbench-io board is planned with familiar connectors: an RJ45 for 10BASE-T transmit only, Qwiic, the Arm
> debug connector, a Pmod, screw terminals and a 26-way header, with plug-in cards for CAN, RS-485, RS-232, PS/2,
> MIDI, two-wire buses and GPIB. Only one target port is connected at a time. It may power a target from the selected
> port, off by default. The ports are a design proposal: nothing has been built or tested.
