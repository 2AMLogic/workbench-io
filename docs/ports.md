# Ports of the next board

> **Superseded by [the next board](next-board.md)** (2027-01-02). Kept as background. Where the two differ, that page is right.

**Design proposal, 2027-01-02. Nothing here has been built, ordered or tested.** Every figure is a datasheet value, a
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
| [Front-end proposal](front-end.md) (#63 and #75) | The [pin cell](front-end.md#the-pin-cell), its 24 identical copies, the `M1` connector, the DC input and the [lock-out](front-end.md#hardware-interlock) |
| [Target supply proposal](target-power.md) (#72, merged from PR #73) | Which ports may supply a target, the limits, the two switches in each branch and the [sequence](target-power.md#hardware-sequence) |
| [Robb's barrier direction](https://github.com/2AMLogic/workbench-io/pull/64#issuecomment-8288721553) | USB, the main controller and the emulator on the computer side. The pin cells, I/O controller, logic chip, DC input, target supply and cards on the isolated side, ground `GND_I`. [Channel budget](front-end.md#channel-and-pin-budget) |
| [Robb's logic-chip decision](https://github.com/2AMLogic/workbench-io/pull/64#issuecomment-8289177790) | A programmable logic chip on the target side routes any emulator signal to any pin cell or card signal. It is off until configured, and the lock-out overrides it |
| [Robb's port-power decision](https://github.com/2AMLogic/workbench-io/issues/66#issuecomment-8288763532) | The next board may power targets under #72. The first board keeps safety rule 5 |
| [The PoE study](poe.md) | The optional RJ45 power section and the unresolved reversed source |
| Emulator programs at [`c018ba5`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/tree/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a) | Pin assignments in [the program table](protocols.md), and [DR 0029](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/spec/decision-records/0029-10base-t-transmit-in-firmware.md) for 10BASE-T |

**IEEE Std 802.3 was not read** (see [poe.md](poe.md#sources)). No compliance claim is made.
The two merged proposals also describe unbuilt circuits.

## Cells and ports

```text
computer side, GND_USB         ║ barrier        target side, GND_I
emulator pads ─ pad logic ─ isolators ═ routing logic ────┬─ 24 pin cells ─ A,B switches ─┬─ Header (12)
main RP2350B ─ grant, ARM ══════════ hardware lock-out     │                                ├─ Qwiic (2)
                               ║                           │                                ├─ Arm debug (4)
                               ║                           │                                ├─ Pmod (8)
                               ║                           │                                └─ Terminals (4)
                               ║                           └─ 24 bus switches ─ M1 ─ one card, one target connector
emulator UO0, UIO0 ─ own isolator ══ 3.3→5 V translator, three-state driver ─ relay ─ transformer ─ RJ45
                               ║     24 V jack ─► rails ─► target supply (off by default)
```

- **Cells.** A cell is named here by the emulator pin it serves when no logic chip is fitted: cell `UIO3` is the one
  wired to `UIO3`. Every path that can drive a cell's contact passes through a transistor that is off unless the
  lock-out lets it conduct.
- **Routing.** Require the logic chip for every run. Any compatible emulator signal can use any exposed cell.
  References below to operation without routing describe the physical pin map only. A blank or absent FPGA inhibits drive. The
  routing is written only while outputs are off, and is read back and compared with the grant before arming.
- **Contact roles.** The grant checks the physical contact even when the pad changes.
  Header UI0/1 receive only and UO0/1 send only. Header and Pmod UIO cells take
  their mode from the grant. Qwiic requires two-way open drain. On Arm, contact 6
  receives only, 4 and 8 send only, and 2 takes either the split SWDIO path or a
  TMS output. Terminals 4–6 can receive or use a low-only sink with readback.
  Reject push-pull on all three, including direction-controlled turns.
- **Signal isolation.** Each contact, inputs included, has **two** normally open channels in series, in separate
  [TMUX7412F](https://www.ti.com/lit/ds/symlink/tmux7412f.pdf) packages. From the connector go through ground-return
  ESD protection, then S→D of B, then S→D of A, then the common cell node. The cell's 220 Ω or limited sink is on a
  spur from that node. Neither limits current between two closed branches. See [single faults](#detecting-a-stuck-switch).
  Use active-high selects with pull-downs (TI SCDS404B pp1,36). Each S pin tolerates ±60 V faults, including powered
  off. D has to stay within the rails (pp5,35). Restrict signals to 0–5.31 V. Both stages take the held-up 12 V
  through [blocked feeds](#losing-the-switch-bias). At 12 V ±10%, up to 85 °C, budget 15 Ω per channel, 210 ns to
  open and 750 ns to close under TI's test conditions (pp13–14).

### Two-way signals at the barrier

Keep the analog part that observes the emulator **on the computer side**, beside each UIO pad. In two-way
mode the local 2.2 kΩ goes to the pad's 3.3 V rail and the 430 Ω return switch goes to its ground. Only digital
decisions cross, using separate default-low channels in opposite directions.

```text
pad → low detector → isolator ║ → fixed route → gated sink → cell → A,B → target
pad ← 430 Ω sink   ← isolator ║ ← inverse route ← contact comparator ← cell
```

Use the [front-end assumptions](front-end.md#two-way-pins-without-a-direction-signal) on this local supply. An
emulator low of about 0.15 V trips the 0.34 ±0.04 V detector. When a target holds SCL low, the returned weak low
(0.50–0.59 V) still reads low at the emulator but, on release by the emulator, lets the detector turn the forward
sink off. Stretch ends when the contact comparator releases the return. The isolator never has to distinguish two
logic lows. Freeze both routes together, disable the raw push-pull path in this mode and gate both sinks off on
loss of either bias or permit. SWDIO and a PS/2 card need the same split. The [routed simulations](front-end.md#two-way-pins-without-a-direction-signal)
include both crossings. Verify pad levels, timing and release on the fixture before enabling stretching.

### What each candidate becomes

| Candidate | Where | Reason |
|---|---|---|
| USB-C | Main board, computer side | Host link and base power |
| 24 V DC barrel | Main board, target side | Required. More power than USB can give ([Power inputs](#power-inputs)) |
| RJ45 | Main board, target side | Required. 10BASE-T transmit only, through its own driver and transformer ([RJ45](#rj45)) |
| 4-pin JST-SH, Qwiic | Main board | Two signal lines for I2C sensors. 3.3 V only ([Qwiic](#qwiic)) |
| 10-pin Arm debug | Main board | SWD and JTAG in the connector targets already have ([Arm debug](#arm-debug)) |
| 12-pin Pmod | Main board | SPI, JTAG and I²S on existing Pmod boards ([Pmod](#pmod)) |
| Pluggable screw terminals | Main board | 1-Wire, Wiegand, single-wire sends and slow inputs, at logic levels ([Terminals](#terminals)) |
| 26-way header | Main board | Twelve cells at 0.1 inch, for everything else from 1.2 to 5 V ([Header](#header)) |
| 9-pin D-sub | Plug-in card | RS-232 only. CAN keeps its incompatible keyed C1 ([Cards](#cards)) |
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
| `RJ45` | Main | 2 of 8 | Isolated by the transformer | Only through the optional PoE section (#68) | Floating transformer, unused pins open, relay and three-state driver | Driver and transformer. The emulator sends Manchester | `eth_10bt_p`, `eth_10bt_n` |
| `Qwiic` | Main | 2 | 3.3 V logic, following pin 2 | Yes, 3.3 V at 50 or 100 mA | ESD array, two switches, cell's 22–35 mA sink limit | None | `i2c_*`, `wii_nunchuk` by routing |
| `Arm debug` | Main | 4 | 1.2 to 5 V, referenced to pin 1 | No. Pin 1 is sense only | ESD array, two switches, 220 Ω in the cell | None | `swd_probe`, `jtag_probe` by routing |
| `Pmod` | Main | 8 | 1.2 to 5 V, referenced to the supply pins | Yes, 3.3 V at 50, 100 or 250 mA | ESD array, two switches, 220 Ω in the cell | None | `spi_mode*`, `jtag_probe`, `i2s_tx` by routing and an adapter |
| `Terminals` | Main | 4 | 1.2 to 5 V, referenced to contact 2 | Yes, 3.3 or 5 V at 50 to 500 mA on a separate keyed plug | TVS, ESD array, two switches, 220 Ω in the cell | None in this proposal | `onewire_master`, `wiegand*`, `lin_sync`, `dht22`, `teds`, `ibutton` |
| `Header` | Main | 12 | 1.2 to 5 V, referenced to pin 1 | No. Pin 1 is sense only | ESD array, two switches, 220 Ω in the cell | None | `uart_*`, the `Logic` and `Drain` rows |
| `CAN card` | Card | 2 bus wires | CANH and CANL from the transceiver | No. The target powers the transceiver | Two relay banks on both wires, TVS | TCAN1042H transceiver | `can_2a` |
| `RS-485 card` | Card | 1 or 2 differential pairs | RS-485 levels | No | TVS, current-limited drivers, optional termination | One THVD1450 per pair | `modbus_rtu`, `dmx512_*`, `ssi`, `biss_c`, `endat`, `nmea0183`, `bacnet` |
| `PS/2 card` | Card | 2 | 5 V | Yes, 5 V at 50 or 100 mA | ESD array, series resistors, two switches and a diode in the supply | Open-drain 3.3 to 5 V | `ps2_device`, `ibm_xt`, `ibm_at` |
| `USB card` | Card | 2 | 3.3 V data, 5 V VBUS | Yes, 5 V at 50 or 100 mA. Bench load only | ESD array, two switches and a diode in VBUS | Low-speed line interface | `usb_ls_tx` |
| `MIDI card` | Card | 1 current loop | 5 mA loop | No | Current-limited loop | Current-loop output | `midi_tx` |
| `Audio card` | Card | 1 | Up to about 1 V (estimate) | No | Series resistor and capacitor, ESD array | Filter and level setting | `bell103`, `bell202`, `kansas`, `bbc_tape`, `spectrum`, `datasette`, `ltc` |
| `RS-232 card` | Card | TX, RX | RS-232 levels | No | The transceiver's bus pins, ESD array | TRS3232E transceiver | `uart_*` at RS-232 levels |
| `Two-wire bus card` | Card | 2 bus wires | DALI 10 to 22.5 V. M-Bus and KNX later | No. Isolated and separately supplied | Isolation, bus current limit | Separate [field circuits](cards/two-wire.md) | `dali_master`, `mbus`, `knx`, `ft12` |
| `GPIB card` | Card | 16 of 24 | 5 V bus levels | No | Bus transceivers, termination on the card | SN75160B and SN75161B | `gpib` |
| `Blank card` | Card | Any of 24 | The user's circuit, within `M1` limits | No | The `M1` switches and the user's own limits | The user's | `epp`, `hub75` as a wide port |
<!-- ports:end -->

These two connectors are inputs. No program may name them, and the [checker](#checks) refuses a row that does.

| Input | Board | Carries | Protection | Conversion |
|---|---|---|---|---|
| `USB-C` | Main, computer side | Host link and 5 V in | Fused soft-start switch. It replaces the first board's F1 | None |
| `DC barrel` | Main, target side | 22.8 to 24.0 V in | Fuse, reverse-polarity FET, cut-off, limiter | Bucks and linear regulators |

Every "may supply" cell is a ceiling from [target-power.md](target-power.md#port-assumptions). None has been measured,
and the power budget can lower it. See [Target supply](#target-supply).

## Qwiic

One 4-pin JST SH receptacle, `SM04B-SRSS-TB`, side entry, 1.0 mm pitch, on the bottom edge. Rated 1.0 A with AWG 28 wire
and 50 V ([JST SH p1](https://www.jst-mfg.com/product/pdf/eng/eSH.pdf), undated). Pin 1 is marked on the board. The cable
goes in only one way. See J2 and J4 in the
[SparkFun Qwiic LED Stick schematic v10 p1](https://cdn.sparkfun.com/assets/b/c/9/c/1/Qwiic_LED_Stick_-_Schematic.pdf).

| Contact | Signal | Direction | Behind it |
|---:|---|---|---|
| 1 | `GND` | return | `GND_I` |
| 2 | `3V3_Q` | out, or in when self-powered | The Qwiic branch of the [target supply](#target-supply), and the [reference switch](#voltage-references) |
| 3 | `SDA` | both, open-drain | Cell `UIO3` through both switches |
| 4 | `SCL` | both, open-drain | Cell `UIO2` through both switches |

- **Voltage.** 3.3 V only. A self-powered supply outside 3.0 to 3.6 V is refused in hardware.
- **Two-way lines** require the [local low detector and return](#two-way-signals-at-the-barrier) on both SCL and SDA.
  Only a program that polls SCL can wait for stretching. The fixed-clock images still need non-stretching targets.
- **Pin assignment.** The `i2c_*` images put SCL on `UIO2` and SDA on `UIO3`. The
  [polling template fails data hold](front-end.md#i2c-pull-ups) at every tested load.
  **`wii_nunchuk` needs a remap.** It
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
| 2 | SWDIO / TMS | both, or out | Cell `UIO3` through both switches | `UIO3` SWDIO | `UIO0` TMS |
| 3, 5 | GND | return | `GND_I` | | |
| 4 | SWDCLK / TCK | out | Cell `UIO2` through both switches | `UIO2` SWCLK | `UIO3` TCK |
| 6 | SWO / TDO | in | Cell `UIO1` through both switches | not used | `UIO2` TDO |
| 7 | KEY | none | No pin | | |
| 8 | NC / TDI | out | Cell `UIO0` through both switches | not used | `UIO1` TDI |
| 9 | GNDDetect | not connected | Nothing | | |
| 10 | nRESET | not connected | Nothing. No shipped program drives it | | |

- **Voltage.** 1.2 to 5 V, referenced to contact 1. **The board never drives contact 1.**
- **SWO is not supported.** The emulator has no SWO program.
- **Without the logic chip,** SWD fits as it is. JTAG does not fit here and uses [Pmod](#pmod) contacts 1 to 4. See
  [conflict 1](#conflicts).

## Pmod

One 12-pin right-angle socket at 0.1 inch, 2 × 6.
[Digilent Pmod Interface Specification, 28-Oct-2020](https://digilent.com/reference/_media/reference/pmod/pmod-interface-specification-1_3_1.pdf),
figs. 2 and 5 and the 12-pin tables (pp3–7). With the module extending to the right in the board plan, the
pin 1/7 end is nearest the rear. Pins 1–6 are the upper row, 7–12 the lower. Admit a single-width board only.

A bare socket allows reversal and a one-column offset. Recess it behind a six-column guide with a polarizing rib
on top. Require a matching captive sleeve indexed to the module's component side and a closed seating interlock
before enabling the port, even for self-power. A bare board needs an adapter. Verify that an offset, flipped or
unsleeved plug stops **before** contact. Until then leave this port inhibited.

| Contact | Signal | Direction | Behind it |
|---:|---|---|---|
| 1 to 4 | `IO1` to `IO4` | set by the cell | Cells `UIO0` to `UIO3` through their port switches |
| 5, 11 | `GND` | return | `GND_I` |
| 6, 12 | `VCC` | out, or in when self-powered | One [target supply](#target-supply) branch for both, and the [reference switch](#voltage-references) |
| 7 to 10 | `IO5` to `IO8` | set by the cell | Cells `UIO4` to `UIO7` through their port switches |

- **Voltage.** 1.2 to 5 V logic, following the measured supply pins. The board may supply 3.3 V only.
- **SPI without the logic chip:** contacts 1 to 4 are CS (`UIO0`), MOSI (`UIO1`), MISO (`UIO2`) and SCLK (`UIO3`).
- **JTAG without the logic chip:** contacts 1 to 4 are TMS, TDI, TDO and TCK.
- **I²S needs routing and an adapter** ([below](#3-wire-audio-adapter), [conflict 6](#conflicts)).

### 3-wire audio adapter

The [pinned transmitter](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/asm/i2s_tx.asm#L7-L26)
sends word select, bit clock and data, and no master clock. Route them to the Pmod Type 7 positions
([Digilent §5.6 p12](https://digilent.com/reference/_media/reference/pmod/pmod-interface-specification-1_3_1.pdf#page=12)):

| Contact | Type 7 use | Routed from | Cell | PCM5102A pin on the adapter |
|---:|---|---|---|---|
| 1 | LRCLK | `UO5` WS | `UIO0` | 15 `LRCK` |
| 2 | DAC data | `UO7` SD | `UIO1` | 14 `DIN` |
| 3 | ADC data | nothing. Cell `UIO2` stays off | | none |
| 4 | BCLK | `UO6` BCLK | `UIO3` | 13 `BCK` |
| 9 | optional MCLK | nothing. Contacts 7 to 10 stay off | | none |

**A Type 7 module that needs MCLK does not work here.** Use a custom adapter with a DAC that makes its own clock, such as the
[TI PCM5102A](https://www.ti.com/lit/ds/symlink/pcm5102a.pdf) (SLAS859C). With `SCK` held at ground it starts a PLL from
BCK after 16 LRCK periods (p25). Strap `FMT`, `FLT` and `DEMP` low and `XSMT` high (p5). At 50 MHz (150 MHz divided by 3)
the image sends 64 BCK per frame: BCLK 3.125 MHz and 48.83 kHz. TI lists 3.072 MHz for 48 kHz (Table 11), so the clock
is 1.7% fast. TI states no tolerance there. The [monitor timing](front-end.md#speed-of-each-protocol) also
rejects this rate. Divider 4 gives 197.4 ns minimum pulse but changes the sample rate. Leave disabled.

## Terminals

One 6-way pluggable screw terminal at 3.5 mm pitch for signals, and a **separate keyed 2-way plug at 5.08 mm pitch** for
the [target supply](#target-supply). Both belong to one port. Neither plug fits the other's socket. Contact 1 is at the
left, seen from outside the case, and the numbers are printed on the board and the case. Label: `LOGIC 5V MAX`. See the [Würth drawings](#fit) for both mating pairs.

| Contact | Signal | Direction | Behind it, and the pin without a logic chip |
|---:|---|---|---|
| 1 | `GND` | return | `GND_I` |
| 2 | `VREF` | in | The [reference switch](#voltage-references), sense only |
| 3 | `TX` | out | Cell `UO0` through both switches |
| 4 | `DQ` | both, open-drain | Cell `UIO0` through both switches |
| 5 | `IO1` | both, open-drain | Cell `UIO1` through both switches |
| 6 | `IO3` | both, open-drain | Cell `UIO3` through both switches |
| S1 | `OUT+` | out | The Terminals branch of the target supply, 3.3 or 5 V |
| S2 | `OUT−` | return | `GND_I`, with its own Kelvin sense |

- **Voltage.** 1.2 to 5 V, referenced to contact 2. **The cells' 12 V and 24 V modes reach no port in this proposal.** LIN,
  K-line, IO-Link and 24 V sensors stay at logic levels or need an external transceiver because no high-voltage disconnect is fitted.
- **Without the logic chip,** 1-Wire, Wiegand, DHT22, TEDS, iButton, MicroLAN and every single-wire send on `UO0` fit.
  `lin_sync` listens on `UIO0`, contact 4 ([conflict 5](#conflicts)). For `sdi12`, use `UO1` as the cell's
  [output enable](front-end.md#routing-a-run) to release `UO0` on contact 3. Check polarity and line levels
  before connecting a sensor.

## Header

One 26-way keyed right-angle box header at 0.1 inch, 2 × 13, [Würth 61202621721](#fit).
Follow the first board's [J3 numbering](parts.md#target-connector), odd pins opposite the next even pins. Every even pin is `GND`, beside its signal in the ribbon cable. Pin 1 is marked with an arrow and the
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

- **Voltage.** 1.2 to 5 V, referenced to pin 1, which is sense only.
- **Programs.** UART uses pin 19 for TX or pin 21 for RX, one direction per run.
  Require the [TX mark latch](front-end.md#header-uart-startup) and 4.7 kΩ idle pull.
  At 1.2 V the pull exceeds the load allowance, so permit RX only. With routing, up to twelve `Logic` or `Drain`
  signals can reach this header. Loader, voltage and timing limits still apply. Without routing it carries
  the first board's `J3` digital set plus `UI0`.
- **Pin 25** replaces the first board's analog output. The front-end proposal omits the DAC and trigger.

## Cards

Use the [unbuilt design sheets](cards/README.md), [mating views](cards/README.md#mating-faces),
[plug sweeps](cards/fit.md) and [rail limits](cards/power.md) with these assignments.
The [program index](protocols.md#card-designs) records loader and mode refusals.

One [`M1` slot](front-end.md#module-connector) of 60 contacts. Its 24 signals are 3.3 V logic, and each passes through one
channel of an [SN74CBTLV3125](https://www.ti.com/lit/ds/symlink/sn74cbtlv3125.pdf) (TI SCDS037K):

- **The enables are active low.** `OE#` high disconnects a channel (p1). Each `OE#` is pulled up to `3V3_I` and is pulled
  low only by `SEL[M1]` AND that pin's "module" setting. Without that command the channel stays open.
- At 3 V a channel is at most 7 Ω near ground and **15 Ω at 2.4 V** (p5, −40 to 85 °C packages). An open channel is
  7 pF **typical**. TI gives no maximum (p5). It opens within 4.2 ns (p6) and leaks at most 10 µA without power (p5).

**Each card has exactly one target connector.** PS/2 and USB-A are therefore two cards, and so are MIDI and audio. The
RS-485 card is built with the XLR or with terminals, never both. This removes the choice between two sockets, which
would have needed its own selector. [target-power.md](target-power.md#port-assumptions)
limits the powered builds to PS/2 and USB-A.

- **Identity.** A hard-wired type code on the card names its one connector and must match both the identity memory and
  the grant. A wrong type is refused as `WRONG_HW`, and no card as `NO_HW`. There is no code for a card with two
  connectors. A grant that names PS/2 while the USB card is fitted closes nothing.
- **Card power is not target power.** `3V3_I`, `5V_M` and `24V_M` feed the card's own circuits. Never connect them
  to VBUS, PS/2 power or the target reference. Only the PS/2 and USB cards can **source** a target.

### Socket interlock

Keep all [60 M1 contacts](front-end.md#module-connector), including both open positions. Change the two global
controls at the board end. With `VALID` meaning both presence loops, the locked type and identity match, good
bias and the card's hardware checks, drive the pins as follows. Pull all permits low at the receiving end.

```text
EN      = A[7] AND B[7] AND VALID AND connect
DRIVE   = EN AND drive                     drive needs both bank returns settled
SEL[M1] = A[7] AND B[7] AND VALID AND JOIN
SOCK_A  = A[7] AND VALID AND connect       independent gate to first bank
SOCK_B  = B[7] AND VALID AND connect       independent gate to second bank
```

Add a **keyed 24-way companion M2** beside M1. Looking into the board socket, 1 and 2 are at the keyed end,
odd pins in the upper row. The [numbered views](cards/README.md#mating-faces) use this assignment. The last twelve contacts are absent from
non-sourcing cards. An open feedback line denies permission.

| M2 | Purpose |
|---|---|
| 1, 2 | `SOCK_A`, `SOCK_B` to card |
| 3, 4 | Independent switch-bank feedback to board, including termination and driver checks |
| 5, 6 | Presence loop to and from card |
| 7–10 | Hard-wired type bits to board, zero invalid |
| 11, 12 | `GND_I` returns |
| 13, 14 | Protected `X` after the common cut-off, and power return |
| 15, 16 | Independent power branch permits `A[p]`, `B[p]` to the card |
| 17, 18 | Actual power gate states back to the sequencer |
| 19, 20 | Buffered analog divider and Kelvin return from the socket |
| 21, 22 | Separately buffered ADC divider and Kelvin return from the same pad |
| 23, 24 | Sense continuity and interlock loop |

On the card, check the physical type, presence and circuitry before the power grant. Route 13 through **both**
[branch pairs and the blocking diode](target-power.md#where-the-power-goes) to just PS/2 pin 4 or USB pin 1.
Use the independent power latch for 15/16, with the two decoders locked to this same socket. Power can rise with
`EN` low. The power latch checks identity, presence, bias and power faults independently of
signal `VALID`. Follow the [card qualification sequence](cards/power.md#target-branch) before enabling
signals. Self-powered PS/2 skips the power branch.

- **Every card.** Put **two series banks** between the socket signal contacts and *all* receivers, drivers, pull-ups, bias and
  termination. Only local protection is outside. Gate bank A with `SOCK_A`, bank B with `SOCK_B`.
  `EN` qualifies receivers and permitted termination. Require **both** banks settled and `DRIVE` for any output,
  including driver enables and loop current. Force shutdown or gate the output separately where a part
  lacks a disable input. Never rely on floating M1 inputs. Return actual bank states on M2 pins 3/4,
  including the last gate in each path. Use distinct feedback levels for all-off, all-on and mismatch.
  Treat a mixed bank, open feedback wire or local driver or termination mismatch as invalid. Compare on
  the board against the original requests. `connect` only requests these banks. Accept final confirmation as a
  [fresh edge after both have settled](front-end.md#hardware-interlock), never on the same event. An unqualified card, including a bare user breakout, stays off.
- **PS/2 and USB.** Use the [main board's two TMUX stages](#cells-and-ports) with the same
  [blocked feeds and clamps](#losing-the-switch-bias). Derive held-up 12 V switch
  bias locally from `24V_M`, so these builds require DC. Power contact-side electronics from the checked
  socket rail through a limited reverse block. Count that load in the grant. Apply the
  [fast release timing](#signals-first-then-power) even if one stage sticks. For PS/2 carry the two
  detector outputs on M1 `UIO2/3` and the corresponding comparator returns on otherwise unused M1
  `UI2/3`. In this fixed run take the latter to the pads' weak return gates instead of emulator UI inputs.
  The [locked pairs](front-end.md#routing-a-run) take clock and data from emulator pads
  `UIO2` and `UIO3` for `ps2_device`. For the IBM mapping use pad `UIO0` ↔ M1
  (`UIO2`, `UI2`) for clock and pad `UIO7` ↔ M1 (`UIO3`, `UI3`) for data. Reserve
  all four positions. Authorize AT and XT with separate
  [locked profiles](front-end.md#routing-a-run). Keep both sends inhibited for receive-only XT, even if
  a low detector asserts. This wiring does
  not remove the [program size and setup limits](protocols.md).
- **Other cards.** Use normally open, non-latching relay contacts in both banks. Each coil needs its own
  bank permit. Check contact ratings, insulation and driver disable timing against each sheet before granting.
  Allow 10 ms per relay change including bounce as in [the CAN proposal](front-end.md#the-first-module-classic-can).
  [Omron G6K-2F](https://omronfs.omron.com/en_US/ecb/products/pdf/en-g6k.pdf) K106-E1-11 p3 gives 3 ms maximum
  operate and release under test conditions. Use the switched 5 V module feed for relay coils and budget each
  against its 0.5 A total before granting. On a trip, drop drive, receive gates, termination and coil commands
  asynchronously. Wait out release and check off feedback before loading, changing ports or removing module
  bias in an orderly stop. These cards have **no target supply branch**. Relay opening cannot meet a 1 µs
  target-power deadline.
- **CAN with a live target during a Qwiic run.** Both socket commands, `EN` and `DRIVE` are low even though
  `connect` and `drive` are high. Both CANH/L relay banks and the separate 120 Ω relay are open. On-card
  pull-ups to target-derived `VC` hold STB and TXD high. Gate the STB pull-down and RXD return switch with
  `EN`, TXD pull-down with `DRIVE` and the [recessive-start latch](front-end.md#the-first-module-classic-can).
  Admit 4.85–5.15 V at setup under the [CAN feed limits](front-end.md#the-first-module-classic-can).
  On a trip the target may keep `VC` live indefinitely. Local pull-ups still force standby and the card
  cannot feed the target or a dead M1 rail. Use the switched RXD divider and open drains in that proposal.

### Card contacts

Numbers are the molded contact numbers viewed from the mating face. On our terminal blocks, 1 is on the left.
The following are bench connections. Ground and shield contacts do not count as switched signals.

| Port | Target connector on the card | Contacts | Signals from `M1` |
|---|---|---|---|
| `CAN card` | Keyed four-way C1 | 1 target 5 V **in**, 2 `GND_I`, 3 CANH, 4 CANL, both bidirectional | `UO0` TXD, `UI0` RXD |
| `RS-485 card`, XLR build | One 5-pin XLR, socket for TX or plug for RX | 1 common, 2 data −, 3 data +. 4 and 5 open | DMX TX on `UO0` or RX to `UI1`. Direction locked per image |
| `RS-485 card`, terminal build | Keyed 5-way terminal | 1 common, 2/3 pair I −/+, 4/5 pair II −/+ | See below |
| `PS/2 card` | 6-pin mini-DIN socket | 1 DATA, 3 `GND_I`, 4 +5 V out or in, 5 CLK. 2 and 6 open | CLK `UIO2` out and `UI2` back, DATA `UIO3` out and `UI3` back. Both open-drain |
| `USB card` | USB-A receptacle | 1 VBUS out, 2 D−, 3 D+, 4 `GND_I` | `UO0` D+, `UO1` D−, both out |
| `MIDI card` | 5-pin DIN socket, output | 4 loop source, 5 loop sink, 2 shield. 1 and 3 open | `UO0` TX |
| `Audio card` | 3.5 mm TRS jack | 1 tip signal out, 2 ring open, 3 sleeve `GND_I` (our cable numbering) | `UO0` |
| `RS-232 card` | 9-pin D-sub plug, DTE | 2 RXD in, 3 TXD out, 5 `GND_I`. Others open | `UO0` TX, `UI1` RX |
| `Two-wire bus card` | Keyed 2-way terminal, one build per bus | 1 and 2 isolated bus pair, + and − where polarized | DALI `UIO0` TX, `UIO1` RX. Other transmit builds use `UO0` |
| `GPIB card` | 24-way GPIB receptacle | 1–4 DIO1–4, 5 EOI, 6 DAV, 7 NRFD, 8 NDAC, 9 IFC, 10 SRQ, 11 ATN, 12 shield, 13–16 DIO5–8, 17 REN, 18–24 `GND_I` | `UO0–7` DIO out, `UI0` NRFD and `UI1` NDAC in, `UIO0` DAV and `UIO1` EOI out. Other controls released |
| `Blank card` | One user-defined connector | User pinout subject to the same gates and identity checks | Any of the 24 |

**Avoid two interchangeable D-subs.** Keep the [front-end C1](front-end.md#the-first-module-classic-can)
pinout and use a four-way latching housing, key up, 1 at left. Only RS-232 gets a D-sub. C1's supply could
otherwise land on another cable. No passive RS-232 adapter qualifies for `lk201`, which needs RS-423.

**S/PDIF is `External`.** The `spdif` image has a 6.144 MHz timing grid, which the audio card's filter would remove.
Coax needs a 75 Ω source giving 0.5 V peak to peak ±20% into 75 Ω, and optical needs a transmitter with a logic input
([Cirrus CS4265, DS658F5 §10.1 p51](https://statics.cirrus.com/pubs/proDatasheet/CS4265_F5.pdf#page=51)). No card here has
either.

**Terminal build.** Keep /RE low on used pairs during a transfer and gate the return separately. Fit one [THVD1450](https://www.ti.com/lit/ds/symlink/thvd1450.pdf) per pair (TI SLLSEY3E
pp4–5, active-high DE, active-low receiver enable, A positive, B negative). AND each DE separately with the
hardware drive permit. Disable unused receivers and drivers. With fixed wiring use these locked modes.

| Image | Pair I | Pair II |
|---|---|---|
| Modbus, NMEA | `UO0` TX, `UO1` DE, `UI1` RX for Modbus | Off |
| BACnet | `UO0` TX, fixed send only on a private bench pair | Off |
| SSI, BiSS-C | `UIO1` clock out | Data in to `UIO0`, DE low |
| EnDat | `UO0` clock out, DE high while permitted | `UO1` data out, DE follows `UO2` while permitted |

The [EnDat image](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/examples/protocols/instruments.py#L303-L310)
keeps clocking as it drops data enable. It reads no reply. A single half-duplex transceiver cannot do this.
An XLR build carries only one pair. The program table's loader limits still apply to every build.

**Pinout sources.** The terminals and TRS cable are project assignments. For the standard contacts use:

- [ETC DMX adapter table](https://support.etcconnect.com/ETC/Getting_Started_with_ETC_and_FAQ/What_is_the_Pinout_for_a_5_Pin_XLR_to_RJ45_DMX_Adapter)
  (unpaginated, Data 1 only) and [Digilent PmodPS/2 rev C, May 2016 p2](https://digilent.com/reference/_media/pmod%3Apmod%3ApmodPS2_rm.pdf#page=2)
  (mini-DIN diagram, not the six-pin Pmod header).
- [USB Type-C release 2.0 p78, Table 3-13](https://www.usb.org/sites/default/files/USB%20Type-C%20Spec%20R2.0%20-%20August%202019.pdf#page=78)
  for Standard-A and [MMA CA-033, August 2014 pp2,4, figs. 1 and 3](https://midi.org/wp-content/uploads/wpforo/default_attachments/1709416667-ca33-MIDI-10-Electrical-Specification-Update.pdf)
  for DIN OUT and cable shield. Use the 5 V circuit with 220 Ω in each leg.
- [FTDI FT_000204 v2.0 p8, fig. 3.1](https://ftdichip.com/Support/Documents/DataSheets/Modules/DS_DB9-USB-RS232.pdf#page=8)
  for male DTE and [NI 371851C pA-4, fig. A-1](https://download.ni.com/support/manuals/371851c.pdf#page=21) for GPIB.

## Conflicts

| # | Conflict | Resolution or remaining limit | Needs routing? | Without the logic chip |
|---|---|---|---|---|
| 1 | SWD and JTAG need different pins on the same Arm contacts | For JTAG, `UIO0`, `UIO3`, `UIO2` and `UIO1` are routed to contacts 2, 4, 6 and 8. For SWD, `UIO3` and `UIO2` go to contacts 2 and 4 | **Yes** | SWD on Arm debug, JTAG on Pmod |
| 2 | The pin cell looks too slow for 10BASE-T | The RJ45 has **its own path** with no cell ([RJ45](#rj45)) | No | The same |
| 3 | 10BASE-T needs two engines and 60 MHz | A **dedicated 60 MHz oscillator** is selected for these runs. Both engines are the emulator's. No link pulses are sent | No | The same. The first board still cannot make 60 MHz |
| 4 | Many programs share `UO0` | One program runs at a time, and only the selected port is connected. `lin` (333 words) and `kline` (275) still do not load | No | The same. `UO0` reaches Header, Terminals, the cards and the RJ45 |
| 5 | `lin` sends on `UO0` and `lin_sync` listens on `UIO0` | They are two images in two runs. At logic level an external LIN transceiver's TXD goes to Terminals contact 3 and its RXD to contact 4. No direct LIN contact | No | The same |
| 6 | I²S uses `UO5–7`, which no first-board header carries | `UO5`, `UO6` and `UO7` are routed to Pmod contacts 1, 4 and 2. No image makes MCLK, so the codec needs a [3-wire adapter](#3-wire-audio-adapter) | **Yes** | I²S reaches no port |
| 7 | A reversed source on the RJ45 | Without the PoE section no DC path exists. With it, a **two-way clamp and a normally open relay** block the loop before power is on. **A source swapped onto a live port is still a limit** ([trace](#with-the-optional-poe-section)) | No | The same |

`wii_nunchuk`, `ibm_xt` and `ibm_at` also depend on routing.

## One active port

```text
locked PORT[2:0]  ─► decoder A ─ A[k] ┬ AND JOIN   ─► signal bank A[k]
                                      └ AND SUPPLY ─► reference bank A[k]
locked PORTN[2:0] ─► decoder B ─ B[k] ┬ AND JOIN   ─► signal bank B[k]
                                      └ AND SUPPLY ─► reference bank B[k]

port k: 1 Qwiic   2 Arm debug   3 Pmod   4 Terminals   5 Header   6 RJ45   7 M1   0 none
```

`SUPPLY`, `connect`, `drive`, `FAULT` and `FAULT_SEEN` are the [front-end lock-out's signals](front-end.md#hardware-interlock).
`SUPPLY` ramps the pin supplies. `JOIN` sets after 15 ms with good rails and clears asynchronously with `SUPPLY`.
The drawing shows the five cell ports. The [card socket](#socket-interlock) and [RJ45](#rj45) use the same
selection and their own disconnects. `SEL[k]` below means **both** signal banks conducting, never a shared
enable wire.

- Latch a three-bit code and its complement from the I/O controller. B decodes the inverted second field.
  Require a complete write, nonzero code, complementary fields and agreement with the main controller's
  locked grant. Inhibit both banks otherwise. Each decoder can select at most one port. Drive its own
  series stage through separate packages, traces and gate drivers, with the opposite stage in another
  package. No shared per-port output can assert both. A failed decoder selecting several ports still
  needs the other decoder to complete a path.
- The same two independent selections gate the target supply branches through their separate power latch.
  Freeze the register **before power arm**, through setup, drive, release and the off checks. Only then allow
  writes with `ARM` low. A write attempt or changed setting while locked sets `FAULT_SEEN` and drops permits.
  The logic chip has no path to the enables. Even a valid but wrong request from the I/O controller cannot
  change a live grant.
- The separate power latch captures only the selected branch outputs. Keep these latched through the
  [shutdown guard](#signals-first-then-power) even when reset clears the request register. No new branch
  can close during that delay. Remove the latched outputs with the independent cut-off.

### Losing the switch bias

Selects cannot help a shorted outer stage once the 12 V is gone. Let Pmod hold pin 4 at 3.3 V with B₃ shorted S to D.
The contact then sits on B₃'s drain, and the drain's [internal diode](https://www.ti.com/lit/ds/symlink/tmux7412f.pdf#page=33)
leads to VDD (SCDS404B p33). On a shared rail the target would power every switch. VD may exceed VDD by only 0.7 V (p4).
Give every package its own rail instead:

```text
shared 12 V ─ 1 µF ─ feed diode ─►┬─ VDD of one package, 0.1 µF
                                  └─◄─ clamp diode ─┐      outer (B) packages only, one per channel
contact ─ ESD ─ S [B] D ────────────────────────────┼─ 1 MΩ ─ GND_I
                                                    └─ S [A] D ─ cell node
```

The feed and clamp are [BAS70](https://www.diodes.com/assets/Datasheets/ds11007.pdf) parts (Diodes DS11007 Rev. 28-2
pp1–2: 0.41 V at 1 mA, 0.1 µA at 50 V, 2 pF at 0 V, all maxima at 25 °C). No package serves two ports or both stages.

| 12 V lost, contact held at up to 5.31 V | What happens |
|---|---|
| Both stages good | B stays open. Unpowered or floating, S is high impedance to ±60 V (p33) |
| B shorted | The drain is at the contact voltage. Its own package rail follows, 0.41 V below, inside the 0.7 V limit. The feed diode blocks the shared 12 V. A's source is fault protected and A is unpowered, so **the cell node stays isolated** |
| A shorted | B is open and its source blocks. Nothing reaches A |

- **The state can last for ever.** It does not depend on hold-up. The target supplies one package's own current, budgeted
  at TI's 0.5 mA maximum (p14, 13.2 V, no figure below 8 V). The rail it lifts is at most about 4.9 V, below the lowest
  5.1 V rising lockout (p6), and the selects are low as well.
- **Cost when healthy.** The feed leaves 10.99 V from a 12 V −5% rail. Trip that rail no lower than 11.30 V, so each package
  keeps the 10.8 V its timing needs until release. That leaves the supervisor 0.10 V below the −5% corner. The clamp adds
  3 pF to a selected path, and the 1 MΩ up to 4 µA on Qwiic. Both are in [the timing](#loading-and-timing). Verify that
  hot clamp leakage leaves the middle node below 0.5 V when off.
- **Remaining limit.** Plugging a live target into an **unpowered** board that already has a shorted B charges 0.1 µF, about
  0.49 µC, through the clamp. The 0.7 V limit can be passed during that pulse and the package may be damaged further. A and
  the shared rail are still separate from it. Test this, and both table faults, on a fixture with 12 V removed.

### Detecting a stuck switch

Read each bank's actual enables separately at the switches, including reference gate-to-source voltages and
card feedback. Normalize active lows first. `ANY_ON` is their OR, together with `NOT TX_OFF` from the
[RJ45 rail check](#enable-feedback). **Its two buffer enables are not in this OR:** they are low whenever
their rail is off. Check target supply gates separately, since they can be on while signal banks are off.

| State | Hardware check | Failure |
|---|---|---|
| Disarmed, after release | `ANY_ON` low, cell nodes below 0.5 V, target supply off checks pass | Inhibit loading and grants, latch `STUCK` or `DISCHARGE` |
| Armed | Each gate agrees with its stage request within 2 µs. With drive blocked, allow the [socket deadline](front-end.md#hardware-interlock) for encoded M2 returns turning on, and the longer relay settling interval for mechanical motion only | Trip and latch `FAULT_SEEN` |

**Single fault during a Qwiic run.** Trace Pmod 4 → B₃ → A₃ → shared `UIO3` → A₁ → B₁ → Qwiic 3.
If B₃ shorts internally or its enable sticks high, A₃ is still open, even when Pmod drives low and passes
the 0.5 V check. With A₃ stuck, B₃ is open. This also holds during turn-off and before the next grant.
There is no need for the monitor to win a race against contention. A stuck enable trips the monitor.
A short inside a package may be invisible. Test each stage independently on a fixture. Two simultaneous
shorts or a copper bridge around both stages are outside this single-fault argument.

### Voltage references

Default to following the selected supply. For self-powered Header, Arm debug, Pmod and Terminals
only, [the survey and confirmation rules](front-end.md#survey-and-user-selected-levels) allow
different low-band signal rails. Always qualify the port itself. Qwiic stays at 3.3 V.

Put two independent [sense dividers](target-power.md#where-the-power-goes) at each contact before any
switch. Select only buffered measurements. For power to the pin cells, put **two independent back-to-back
pairs in series per port** before the common `VTA` feed. Keep `VTB` and the high rail paths disabled.
For example, Pmod 6/12 → ref B₃ → ref A₃ → `VTA` ← ref A₁ ← ref B₁ ← Qwiic 2. With either Pmod
stage stuck conducting, the other pair still blocks in both directions. The Qwiic supply cannot feed
Pmod through `VTA` or the two separately gated target supply stages. The cell feed also retains its
reverse block and current limit. All logic targets must share a compatible return. Different grounds
require separate isolation.

- Use common-source N-channel pairs, with gate-to-source pull-downs and active turn-off. Feed each
  gate driver through its own blocking diode, as for the [switch packages](#losing-the-switch-bias). A shorted
  FET lifts the common source, and the gate clamp would otherwise lead from the contact to the 12 V rail. The 12 V ±5%
  supply then gives at least 11.4 − 0.41 − 5.31 = 5.68 V of drive at the high end and 9.8 V at 1.2 V.
  Four [SiR472ADP](https://www.vishay.com/docs/62880/sir472adp.pdf) devices (Vishay 62880 Rev. B p1,
  30 V, ±20 V gate, 11.5 mΩ each at 4.5 V) drop 0.46 mV at 10 mA at the stated resistance. Clamp each
  gate locally to its common source. Check hot resistance, off leakage and fault transients before layout.
- **Each port has its own voltage window in hardware.** Its comparator vetoes `SUPPLY` and, during a run, trips:

  | Port | Admitted at setup | Trip during the run (nominal) |
  |---|---:|---:|
  | Qwiic | 3.0 to 3.6 V | 2.95 and 3.65 V |
  | Arm debug, Pmod, Terminals, Header | 1.20 to 5.10 V | 1.14 and 5.26 V |
  | Any of them when the board supplies it | In the [target supply window](target-power.md#voltage-and-current) | 96.5 and 103.5% |

  For self-powered ports the setup limits apply to the **entire possible voltage range**.
  With [both sense errors included](front-end.md#joined-contact-and-short-detection) this
  requires readings within **3.041–3.556 V** on Qwiic and **1.232–5.0485 V** on the other
  logic ports. A nominal 1.2 V signal setting still needs a qualified reference. Require
  50 ms continuously valid before signal arm. Keep the locked limits active throughout
  the run in addition to the hardware trips.

- **A 12 V or 24 V reference cannot qualify any port.** The high band of the front end (10.9 to 25.2 V) has no enable from
  these ports, so it reads as `RANGE`. Keep each device below 30 V including transients.
  The [target sense inputs](target-power.md#voltage-and-current) are for 0–5.5 V only. Protect each
  divided node with a local shunt to ground, above its valid 2.75 V maximum and below the 3.6 V switch limit
  even without bias. At 24 V budget at most 2.4 mA and 58 mW per 10 kΩ input resistor (nominal). Saturation
  or lost clamp bias vetoes the grant. Prove clamping and divider accuracy before relying on this veto.

### Changing from Pmod to Qwiic

Both use cells `UIO2` and `UIO3`. Choose exactly one of steps 5a and 5b. For 5b enforce the
[full sourcing sequence](target-power.md#hardware-sequence), including the 1 ms dead check through
connection. The table shows settled states. `SUPPLY` refers to the pin cells only.

| Step | What happens | `SUPPLY` | `JOIN` | `connect` | `drive` | `SEL` Pmod | `SEL` Qwiic |
|---:|---|:---:|:---:|:---:|:---:|:---:|:---:|
| 1 | Pmod runs | 1 | 1 | 1 | 1 | 1 | 0 |
| 2 | **Stop, or a trip.** Clear the signal permits together. Signals are released first, then any target supply opens ([timing](#signals-first-then-power)) | 0 | 0 | 0 | 0 | 0 | 0 |
| 3 | **Everything disconnected.** `ANY_ON` is low, every branch gate is off, node `X` is below 150 mV, and the pin supplies and cell contacts are below 0.5 V | 0 | 0 | 0 | 0 | 0 | 0 |
| 4 | The register and cell settings for Qwiic are written, then read back by the main controller. A new user grant is given | 0 | 0 | 0 | 0 | 0 | 0 |
| 5a | **Self-powered** with the converter, `K`, all branches and the bleed off. Contact 2 must read 3.041 to 3.556 V for 50 ms continuously | 0 | 0 | 0 | 0 | 0 | 0 |
| 5b | **Sourcing:** contact 2 must read below 150 mV on both paths at the power arm edge, or the result is `LIVE` and nothing closes. Then the branch rises at 25 mA. Require in-window voltage and under 10 mA within 40 ms. Change to the user's limit and hold 3.135 to 3.465 V for 1 ms | 0 | 0 | 0 | 0 | 0 | 0 |
| 6 | One `ARM_CLK` pulse. Both Qwiic reference pairs close and the pin supplies ramp over 10 ms. Contacts are still isolated | 1 | 0 | 0 | 0 | 0 | 0 |
| 7 | After 15 ms request both banks. Wait at least 1 µs and require both gate returns on. Trip if either misses 2 µs from JOIN or drops out | 1 | 1 | 0 | 0 | 0 | **1** |
| 8 | Both contacts stay below the too-high limit for 50 µs with only dividers connected. Retry voltage checks until 25 ms after step 6. On success, latch the pull-ups and receivers on | 1 | 1 | 1 | 0 | 0 | 1 |
| 9 | Both lines idle high for another 50 µs. The main controller confirms on a later edge, then starts the program | 1 | 1 | 1 | 1 | 0 | 1 |

From the end of release in step 2 through step 6 all signal paths are open. No pull-up connects before
voltage verification. Use the same all-off interval for every change. On cards, follow the
[socket sequence](#socket-interlock) after `connect`, waiting for both banks before final confirmation.
RJ45 has its own [rail and relay checks](#transmit-shutdown).

### Signals first, then power

[The target supply sequence](target-power.md#hardware-sequence) calls for signal release within about 1 µs
and an independent power cut-off at 10 µs. Start **two hardware timers on the trip**, independent of
feedback. A low gate acknowledges a command only. It says nothing about a channel still turning off.

| Time from trip | Event in a run sourcing target power |
|---:|---|
| 0 | Clear `SUPPLY`, `JOIN`, `connect` and `drive` asynchronously. Inhibit fresh grants |
| ≤70 ns | Both signal bank commands low at the main board. Allow 50 ns latch and 20 ns gates |
| ≤150 ns | Both PS/2 or USB socket commands low, allowing 80 ns more for connector, local logic and fan-out |
| ≤280 ns main, ≤360 ns card | Add 210 ns to the last gate transition. The two banks open concurrently |
| **500 ns earliest** | Release the power latch only after this guard **and** all expected signal gate off acknowledgements. This starts opening `K`, `A[p]` and `B[p]` |
| 5.6 µs latest | Reserve 400 ns for detection and remote delay. Force the opening command even if a gate still reads on. Allow 4 µs for the FETs to open by the 10 µs deadline. Missing acknowledgement also locks out rearming |

These are design budgets. SCDS404B p14 tests at 8 V, 300 Ω and 12 pF. Prove the 500 ns guard at the
actual loads and temperature, including timer tolerance. The [power switch calculation](target-power.md#path-and-timing)
gives 27 nC per pair at a 10 mA sink, or 2.7 µs. Give each pair a separate sink working in parallel.
The 4 µs allocation includes logic, card delay and margin. Inhibit sourcing until both timings are verified.
Slower relay paths must finish opening before the all-off check and cannot be used on a sourcing port.

The cells' own transistors may take 20 µs but are behind the fast switches. Trip on impending loss of bias.
Hold the switch and control supplies up for at least 120 µs, including the card gates, with the 12 V rail
above 11.21 V through the 500 ns guard and above 10.8 V after it. Check the
[reservoir budget](target-power.md#hardware-sequence) with the additional switches fitted. Abrupt loss of all energy can remove power sooner. The default is passive release.
Follow the same discharge check on `X`, with no bleed at a target contact.

### The light

Drive the light beside each port from the AND of its two actual bank indications through a one-way buffer.
For M1 also require `EN` and both feedback checks. For RJ45 require the relay command, `TX_GOOD` and both active
buffer enables. These indicate enabled hardware, not contact continuity. A separate `TARGET PWR` light
follows the power latch. All lights use the board's own 3.3 V rail.

## Loading and timing

Place both switches of each branch together beside the shared cell. Open the inner switch before
counting a branch as idle. Its D capacitance remains, but it screens the outer switch, trace and cable
in this lumped model. There are **60 channels for 30 contacts**. No timing claim applies after a fault.

| Part | Load in [ports.py](../hardware/sim/ports.py) | Basis |
|---|---:|---|
| Cell, ESD array and routing | 35 pF | [Front-end budget](front-end.md#i2c-pull-ups) |
| Selected path | 2 × 20 pF | 16 pF **typical** per channel at 25 °C (SCDS404B p14) plus margin |
| Clamp on the selected path | 3 pF | BAS70, 2 pF **maximum** at 0 V ([switch bias](#losing-the-switch-bias)) plus pads |
| Each unused branch | 16 pF | 13 pF **typical** at D (p14) plus stub and margin |
| Cable, adapter and target | 35 pF for the comparison | [First-board SPI, JTAG and SWD limit](parts.md#speed) |

| Cells | Ports that share them | Idle branches | Total with 35 pF outside |
|---|---|---:|---:|
| `UIO3` | Header, Qwiic, Arm debug, Pmod, Terminals | 4 | 177 pF |
| `UIO2` | Header, Qwiic, Arm debug, Pmod | 3 | 161 pF |
| `UIO0`, `UIO1` | Header, Arm debug, Pmod, Terminals | 3 | 161 pF |
| `UIO4` to `UIO7` | Header, Pmod | 1 | 129 pF |
| `UO0` (UART TX) | Header, Terminals | 1 | 129 pF |
| `UO1`, `UI0`, `UI1` (UART RX) | Header | 0 | 113 pF |

Use the [complete routed timing budget](front-end.md#speed-of-each-protocol) including distortion,
skew, the short monitor and the program's shortest setup and sampling intervals. The rates in
the first table below are reproduced by [ports.py](../hardware/sim/ports.py). The estimates
assume 35 pF external and the same nominal logic and reference levels. Read each rate / margin
as MHz / ns except UART (Mbaud / ns). JTAG lists core MHz and setup, reply margins for the slower
of the two physical TCK cells. These rates supersede the propagation-only 175 ns example.

Use one divider for both bursts of the [pinned SPI modes](front-end.md#speed-of-each-protocol).
The first column of rates gives send MHz / setup spare ns. The second gives MHz / MISO
spare ns for modes 0/2 and 1/3. Only the second burst keeps a reply, after six or four
core cycles respectively. At 3.3 V even divider 17 gives modes 1/3 just one cycle in
the first burst (first IN spare -96.4 ns, discarded). Do not claim 2.206 MHz replies.

**Refuse 1.2 V SPI on both Pmod and Header.** To [hold CS high](front-end.md#speed-of-each-protocol)
the target pull must be at most 15 kΩ. Even an ideal pull then draws at least 56 µA
when low, exceeding the 45 µA allowance. The reply delay alone cannot qualify either burst.

| Supply | SPI reply | Divider | SPI first | SPI second | JTAG | UART delay | UART |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1.2 V | 275 ns | — | Refuse (CS) | Refuse (CS) | 3.571 / 113, 845 | 156 ns | 0.5 / 44 (RX only) |
| 1.8 V | 218 ns | 21 | 1.786 / 152 | 0.714 / 622, 342 | 3.571 / 152, 902 | 117 ns | 0.5 / 83 |
| 2.5 V | 211 ns | 21 | 1.786 / 156 | 0.714 / 629, 349 | 3.571 / 156, 909 | 113 ns | 0.5 / 87 |
| 3.3 V | 210 ns | 14 | 2.679 / 64 | 1.071 / 350, 164 | 5.357 / 64, 537 | 112 ns | 0.5 / 88 |
| 5 V | 208 ns | 21 | 1.786 / 158 | 0.714 / 632, 352 | 3.571 / 158, 912 | 111 ns | 0.5 / 89 |
| 1.2 V board | 285 ns | — | Refuse (CS) | Refuse (CS) | 3.571 / 102, 835 | 164 ns | 0.5 / 36 (RX only) |
| 1.8 V board | 222 ns | 21 | 1.786 / 147 | 0.714 / 618, 338 | 3.571 / 147, 898 | 120 ns | 0.5 / 80 |
| 2.5 V board | 215 ns | 21 | 1.786 / 152 | 0.714 / 625, 345 | 3.571 / 152, 905 | 116 ns | 0.5 / 84 |
| 3.3 V board | 214 ns | 14 | 2.679 / 60 | 1.071 / 346, 160 | 5.357 / 60, 533 | 115 ns | 0.5 / 85 |
| 5 V board | 211 ns | 21 | 1.786 / 155 | 0.714 / 629, 349 | 3.571 / 155, 909 | 114 ns | 0.5 / 86 |

Plain rows follow the target's reference. "Board" rows use the independent rail at its
[lowest against the highest target](front-end.md#speed-of-each-protocol). Both cover only the reading windows listed there.

| Port and use | Timing estimate | Result | External load per line |
|---|---|---|---:|
| Pmod or Header SPI | UIO3 clock, UIO2 reply | At 3.3 V send at 2.679 MHz, keep replies at 1.071 MHz. 5 MHz send fails the shortest dwell | 35 pF |
| Arm debug SWD at 3.3 V | 753 ns setup, 356 ns ACK. [Both images and all voltages](front-end.md#speed-of-each-protocol) | Fixed probe 0.278 MHz request, 0.625 MHz reset. Host 0.079 and 0.315 MHz | 35 pF |
| JTAG on Arm debug / Pmod | Arm UIO2 205 ns, Pmod UIO3 210 ns at 3.3 V. One-cycle high | Core clock above, not TCK rate | 35 pF |
| Pmod, I²S to the adapter | 62 ns setup and 57 ns hold around BCLK, UIO0, UIO1 and UIO3 | BCLK **3.125 MHz** refused, 144.1 ns pulse below 160 ns | 35 pF |
| Header, UART | Budget the slower direction. Require TX mark at startup | 1 Mbaud misses the 100 ns limit | 35 pF |
| Qwiic, Fast-mode | Rise 299.4 ns at 5 pF outside, 301.5 ns at 6 pF | 400 kHz rise limit only. Reject at 50 MHz core on low time | **5 pF** |
| Qwiic, Standard-mode | Rise 697 ns with 200 pF outside | Refuse `i2c_txn` at 10 MHz core. Hold and repeated START fail | 200 pF |
| M1 | Include isolation, route, switch, card and both banks | CAN loop 872.2 ns, spare 127.8 ns at 125 kbit/s. See [card limits](cards/README.md#route-before-numbering) | CAN test load only |
| RJ45 | Dedicated translator, driver, relay and transformer | See [RJ45](#rj45) | Matched 100 Ω line |

**Qwiic example.** Use the [feed drop and leakage model](front-end.md#i2c-pull-ups) at 3.0 V with only
the cell's 2.2 kΩ pull-up. Conservatively charge the whole load through both switch resistances. With
`R = 2222 + 30 = 2252 Ω` and `x = 0.99 − 24 µA × R / 3.0 V` (4 µA is the middle-node bleed), use `R C ln((x − 0.3)/(x − 0.7))`.
SDA has 142 pF internally. At 35 pF outside it misses 300 ns. The 300 and 1000 ns limits are from
[NXP UM10204 rev. 7.0 p44, Table 11](https://www.nxp.com/docs/en/user-guide/UM10204.pdf#page=44).
At 3.6 V, 2178 Ω draws at most 1.68 mA including leakage. At 3 mA the 80 Ω sink plus 30 Ω loses
0.33 V. Include existing resistors, leakage, fall time, minimum rise and actual sink ratings in every grant.

The [paired timing study](front-end.md#i2c-pull-ups) also checks when SDA changes relative
to SCL. With independent worst-case delay bounds at a 10 MHz core, the polling image has
6800 ns low, 4200 ns high and 2600 ns ACK spare. Allowing an immediate SDA transition
and the earliest possible SCL read gives hold -200 ns and repeated START setup 2100 ns.
The simulation also fails both checks with matched delays. A slower clock cannot separate
simultaneous outputs. Keep this image disabled at all three tested loads.

No guaranteed maximum is given for switch capacitance. Measure loads and repeat the timing checks with
the actual logic, isolation, routed returns and card before setting speeds. The table predicts edge and
reply budgets only. It does not establish protocol throughput.

## Faults

"Off" means: every port switch and reference switch open, every cell transistor off, the `M1` switches open with `EN` and
`DRIVE` low, the RJ45 driver off, and the target supply's `K`, `A[p]` and `B[p]` open.

| Condition | What turns everything off | Why it cannot come back by itself |
|---|---|---|
| Power-up | The supervisor holds `FAULT`, which presets `FAULT_SEEN`. The port register resets to 0. Pull-downs hold both banks off | A run needs a grant, an `ARM_CLK` edge and a fresh register write |
| Reset of either controller | Clears the port register and `RUN_VALID` | The same |
| Program load | "Loading" clears `OUT_OK`, so `SUPPLY` and `JOIN` fall | A new `ARM_CLK` edge after the load |
| Conflicting selections | Disagreeing decoders select nothing. A wrong card gives `WRONG_HW`, a wrong power branch `SELECT` | A new grant that names one port |
| A stuck enable | `ANY_ON`, a failed [RJ45 qualification](#enable-feedback), or a mismatch while armed | `FAULT` stays asserted, lockout `STUCK` |
| USB lost | Isolator outputs default low ("F" versions, SLLSER1H p1). `USB_LOSS` | Reconnect, enumerate, measure and grant again |
| DC lost during a run that needs it | `DC_LOSS` | A new grant on a budget that is present |
| 12 V rail low | Trip at 11.30 V or above, so each package keeps 10.8 V through release. Without power the switches stay off, even with [one stage shorted](#losing-the-switch-bias) | `FAULT_SEEN` |
| Invalid target voltage | The port's window trips: `NO_TARGET`, `RANGE` or `VOLTAGE` | Restore the supply, 50 ms stable, new grant |
| Foreign voltage on a contact | The cell's trip. Above the 12 V rail the switch also opens itself within 0.7 µs (p14) and its fault flag sets `FAULT`. It would close again by itself (p14), so the latch matters | `FAULT_SEEN` |
| Failed logic chip or I/O controller | Neither can close a switch. A changed setting while armed sets `FAULT_SEEN` | New run |
| Failed main controller | Watchdogs trip | New run |

**Backfeed between attached targets.** What an unselected, powered target can reach:

| Contact | What limits it |
|---|---|
| Signals | SCDS404B p13 gives 2 nA maximum off leakage at its 1/10 V test points to 85 °C. At ±60 V on S, allow 130 µA powered or 125 µA unpowered |
| References and supply pins | The two reference stages, the open branch pairs and the branch diode. The two sense dividers draw 0.50 mA at 5 V |
| A card | Both socket banks open ahead of the transceiver and termination. The separate M1 logic switches leak at most 10 µA each unpowered. The power branch has its own pairs and diode |
| RJ45 | Only the floating transmit winding. Unused contacts open |

**Preventing interchange.** Use recessed, closed-end shrouds and captive plug collars. Give the 3.5 mm
logic and 5.08 mm supply blocks different offset ribs and full-width stops so even a partial plug cannot
engage. On cards give the five-way differential, four-way CAN and each two-wire voltage class their own
incompatible keys. Require the matching keyed insert on both halves, including replacements. No raw
terminal header is accessible. The Pmod sleeve, Arm key, ribbon notch, JST latch and separate RJ45 and
barrel cutouts constrain the other plugs. Check all wrong mates with gauges before enabling supplies.
These measures cannot detect swapped loose wires or a miswired cable. Mark the terminals `LOGIC 5V MAX`.

## Power inputs

```text
computer side, GND_USB               ║ barrier    target side, GND_I
USB-C ─ fuse ─ soft-start limiter ─┬─ main RP2350B, emulator
                                   └─ isolated DC/DC ═══ reverse block ─┬─ 3V3_I ─ boost (off with DC) ─ diode ─┐
24 V jack ─ fuse ─ reverse FET ─ cut-off ─ limiter ─┬─ 3.3 V buck ─ block ─┘                                     ├─ 24 V bus
                                                    └─ diode ─────────────────────────────────────────────────────┘
24 V bus ─ bucks and linear regulators ─ pin rails, 12 V, 5V_M, 24V_M, target supply
```

**USB-C.** Retain J1's contact assignment ([GCT USB4105 drawing p1](https://gct.co/files/drawings/usb4105.pdf),
revision B4, receptacle face). A4/A9/B4/B9 take VBUS in, A1/A12/B1/B12 return, A5/B5 are CC1/2,
A6/B6 and A7/B7 carry D+ and D− both ways. Leave A8/B8 open. The first board's resettable fuse F1
holds only 0.75 A ([parts.md](parts.md)). As in the
[front-end proposal](front-end.md#usb-and-power), replace it with a fuse rated to hold at least 1.5 A when hot and a
staged soft-start limiter. Reserve 25 mA upstream, limit the main controller alone to
70–75 mA until enumeration, then select 430–475 mA with default 500 mA permission or
1.0–1.25 A with a confirmed 1.5 A or higher offer.

**Barrel jack, centre positive**, marked `24V ⎓`. Candidate
[Same Sky PJ-002AH](https://www.sameskydevices.com/product/resource/pj-002ah.pdf): 24 V DC, 5 A, 2.0 mm pin (sheet of
2024-09-12, pp1–2). Contact 1 takes positive DC, 2 is sleeve return and 3 (switched) stays open.
Specify an unearthed 1.5 A or greater adapter within **22.8–24.0 V** at the jack. The full +5% corner
of a nominal 24 V supply exceeds this connector and plug rating. A downstream cut-off cannot protect the jack.

| DC load | Current at 22.8 V | From |
|---|---:|---|
| Full stress sum, target supply at 5 V 0.5 A, no PoE | 1.15 A | 26.25 W, refused ([target-power.md](target-power.md#power-budget)) |
| Full RJ45 with Type 1 PoE only | 1.08 A | 24.55 W nominal only. Not granted (the same table) |
| Low-voltage pins, a 5 V 0.5 A target and Type 1 PoE at its overload threshold | 1.42 A | 32.4 W ([poe.md](poe.md#power)). Over the 25.1 W budget, so refused |
| Every rail granted, Type 2 PoE at its overload threshold | 2.95 A | 67.2 W ([poe.md](poe.md#power)). Refused too. The jack's 5 A rating would cover it |

| Case | USB path | DC path | What runs |
|---|---|---|---|
| **USB alone** | Fuse, limiter and isolated converter make `3V3_I` | None. The ideal diode keeps the boost's 24 V out of the jack | Limited profile only, from a 1.5 A port. Target supply only as [below](#usb-alone-is-limited-by-the-measured-voltage) |
| **DC alone** | None | Secondary bias only | Nothing can be granted without the computer. The converter and reverse block keep power out of USB |
| **Both** | The computer side only. The USB power crossing is off | Secondary rails by grant | Default USB still limits the host. Full needs a 1.5 A offer. No live change between inputs |

**Each input is protected from the other** by the barrier, the reverse block on each feed to `3V3_I`, and the ideal diode
in front of the 24 V bus. Keep `5V_M` and `24V_M` switched off unless DC is present and the card is granted.
The USB boost cannot authorize either rail.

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
For sourcing, require a single common Pmod rail and reject split supplies. On Terminals sense S1/S2 and
separately qualify contact 2 at the requested logic level. Never strap S1 to that reference on the board.

### USB alone is limited by the measured voltage

Use only **1.0 A** behind the high-current limiter and the [combined loads](target-power.md#power-budget).
Compare against the lower bound on measured voltage. Round requirements up to 10 mV.

| Limited profile, no card | Input needed | Minimum at 1 A |
|---|---:|---:|
| 3.3 V, 50 mA | 5.230 W | 5.23 V |
| 5 V, 50 mA | 5.473 W | 5.48 V |
| 3.3 V, 100 mA | 5.819 W | 5.82 V |

**At 4.5 V, USB alone cannot supply a target.** Only 3.3 V at 50 mA can fit at the very top
of the 5.25 V range, with ≤20 mW to spare. Withhold pending measurement. 3.3 V at 100 mA also
exceeds the converter's 3 W ceiling. Require DC for all card builds, RJ45 and larger grades.

## RJ45

One 8P8C jack and a separate transformer on the rear edge, labelled `10BASE-T TX ONLY`. The port **transmits frames
only**: no receiver and no link pulses (`DR 0029`: "Link pulses are not sent"). A device may ignore the frames.

Use the [Amphenol RJE3C-188-6XX2](https://cdn.amphenol-cs.com/media/wysiwyg/files/drawing/p-rje3c-188-6xx2.pdf)
(drawing P-RJE3C-188-6XX2 rev A, sheet 1). Look **into the jack, latch up**. Contact 1 is at the right, 8 at
the left. Leave the built-in LEDs unused and the shield isolated from board ground.

| Contact | Pair | Signal | Direction | Behind it |
|---:|---|---|---|---|
| 1 | 1 | `TD+` | out | `UO0`, through isolator, driver, relay and transformer |
| 2 | 1 | `TD−` | out | `UIO0`, the same way |
| 3, 6 | 2 | unused | | Both open |
| 4, 5 | 3 | unused | | Both open unless redesigned for #68 |
| 7, 8 | 4 | unused | | Both open unless redesigned for #68 |

The receive pair of a hub or switch port sees pair 1 through a straight cable. A partner that chooses its pairs
automatically may not do so without link pulses. That is untested.

```text
UO0  ─ isolator ─ 3.3→5 ─ buffer ─ 56 Ω ─ NO pole 1 ─┐ 1:1 ┌─ 1 TD+ ┐
                                             ) ║ (          100 Ω line
UIO0 ─ isolator ─ 3.3→5 ─ buffer ─ 56 Ω ─ NO pole 2 ─┘     └─ 2 TD− ┘

5 V ─ reverse-blocking switch ─┬─ VCC_TX, local bypass and 1 kΩ bleed
                              ├─ 330 Ω ─ OE1# ─ open drain ─ GND_I
                              └─ 330 Ω ─ OE2# ─ open drain ─ GND_I
```

### Transmit shutdown

A UART run on Header also moves `UO0`. Require **A[6]** and `SUPPLY` for the local rail and an
independent normally open two-pole relay in the primary. Only close the relay after rail qualification,
with `OE#` high. Allow the [G6K settling interval](#socket-interlock) before enabling, and after opening
before any other selection or load. **B[6]** and `drive` must also be true for each open drain to sink.
Use discrete normally off sinks, with gate pull-downs and an asynchronous gate clamp on loss of **either**
power-good, A, B or drive. Include the gate discharge in the 70 ns command allowance. The relay coil
loses its permit on any trip. Monitor the coil drive, local rail, both sink gates and both enable pins.

#### Enable feedback

`OE#` low means "enabled" only on a good rail. With `VCC_TX` off both pull-ups end at zero, so a healthy
unpowered buffer also reads low. Judge the rail first. Run these comparators and both gate readings from
`3V3_I`, and include their inputs in the 10 pF and 10 µA budgets below.

```text
TX_DEAD = VCC_TX below 0.3 V
TX_GOOD = VCC_TX above the 4.65 V local trip
TX_OFF  = TX_DEAD AND coil off AND both sink gates low
TX_QUAL = latch. Set by TX_GOOD AND both gates low AND both OE# ≥ 0.7 VCC_TX for 1 ms
          Cleared at once by A[6], SUPPLY or TX_GOOD going low
RELAY   = A[6] AND SUPPLY AND TX_GOOD AND TX_QUAL
```

- **Every other port, loading and a grant need `TX_OFF`.** It never looks at `OE#`, so a cold start passes. A
  live coil or gate latches `STUCK`. A rail that rises while another port runs trips that run.
- **After an RJ45 run** the rail is held until the relay has opened, then switched off. A fixed 1 kΩ bleed on
  `VCC_TX` takes at most 22 µF from 5.25 V to 0.3 V in 64 ms. `TX_OFF` is low until then, so the next port waits.
  After 100 ms latch `DISCHARGE`. The bleed's 5.3 mA is part of the 100 mA load below.
- **Arming RJ45.** Between `TX_DEAD` and `TX_GOOD` the pins decide nothing, and the relay stays open. Require `TX_GOOD`
  within 10 ms. If either pin is not high within 2 ms of it, latch `STUCK` and drop `SUPPLY`. So a sink that is stuck on is
  found before the relay can close. It is invisible while the rail is dead, where it can do nothing. With 10 ms for the
  relay the sequence fits the 25 ms arm limit.
- **Confirmed.** Each pin must then agree with its gate within 2 µs, or the run trips with `FAULT_SEEN`.

| Condition | Physical result |
|---|---|
| Reset, loading, different port or cold start | Relay open, supply switch off, sinks off. `OE#` reads low and is ignored. `TX_OFF` is the proof |
| RJ45 armed, rail rising | Each pull-up follows the buffer's own rail. Relay open until `TX_QUAL` |
| RJ45 qualified, before confirmation | Buffer powered with both `OE#` verified high. Relay closes and settles |
| Confirmed with both permits and both rails good | Both enables low, relay closed, transmit |
| Upstream 5 V fails first | Reverse block retains local charge. Release sinks immediately. Local pull-ups still have the same voltage as the buffer |
| Local rail falls first while controls live | Local supervisor clamps both gates off even with stale upstream permits. Pull-ups track the falling rail. No upstream feed into `OE#` |
| Both dead | Relay open and sinks off. Only at zero VCC use the 10 µA `Ioff` limit |

[TI SN74LVC2G125, SCES204Q pp6–7,10,13](https://www.ti.com/lit/ds/symlink/sn74lvc2g125.pdf#page=10)
specifies local pull-ups during ramps. Budget 10 pF total per enable (4 pF typical input), 10 µA leakage
including the sink and 330 Ω ±1%. Each sink must take at least 16.1 mA at a valid low. At 4.5 V the final
high is at least 4.496 V. From zero to 0.7 VCC takes **4.02 ns**, with 2.47 ns/V at that threshold
(limit 5 ns/V). Allow 5 ns, then the buffer's 3.4 ns disable time at 4.5–5.5 V up to 85 °C. With the gate
allowance the total is under 80 ns **from trip**. Add supervisor delay for the time from a rail fault.

Design for a local trip no lower than 4.65 V with supervisor delay ≤1 µs. Require ≥10 µF effective
behind the reverse block. At an assumed 100 mA total, 1.08 µs costs 11 mV, leaving 139 mV for ESR,
tolerance and transients before 4.5 V. On a normal stop disable first and hold the supply through relay
release. On loss of input the relay may still be moving as the rail decays. The local pulls remain
connected throughout. Verify both ramps, actual sink capacitance, response and hold-up before enabling.
A hard short across the reservoir invalidates the timing estimate.

### Drive and clock

- **Load.** Use two 56 Ω ±1% resistors and no local 100 Ω shunt. With a matched 100 Ω line, estimated
  differential peak is **1.87 to 2.49 V** at 5 V ±5%. Use TI's 3.8 V and 0.55 V limits at 32 mA and 4.5 V
  (p7) to estimate buffer resistances. Allow 2 Ω for the windings and 0.2 Ω initial for the relay.
  The low end may be inadequate. Measure amplitude, relay bandwidth and return loss before claiming frames.
- **Current.** At most 24.9 mA in the matched model. A shorted pair could draw 47.3 mA with ideal buffers,
  below the 50 mA absolute limit but over the 32 mA operating limit (pp5–6). The previous 39 Ω choice
  allowed 68 mA even from the bypass capacitor. Require an independent overcurrent trip on the signal
  path above the matched load and below 32 mA, and qualify the fault transient before use.
- **Edges.** TI's 4.4 ns channel skew covers outputs that switch in the **same** direction (SLLSER1H p20 note 2). `TD+` and
  `TD−` switch in opposite directions, so add the 5.9 ns pulse distortion: 10.3 ns. The buffers add up to 2.7 ns (p7, 1.0
  to 3.7 ns at 5 V), the post-isolation translator 5 ns (assumed mismatch) and the emulator 4.5 ns
  (`DR 0029`). Up to **22.5 ns** of the 50 ns half bit can have no valid differential level. Measure it.
- **Isolator.** Both sides run at 3.3 V. Add a matched, powered-off protected translator pair
  to VCC_TX **after** the isolator. Require propagation ≤12 ns, mismatch and distortion combined
  ≤5 ns, input loading within 15 pF and output high ≥0.7 VCC_TX. Qualify both rails before enabling.
  Neither translator nor transformer is covered by the digital simulation. Do not grant TX yet.
- **Transformer.** Candidate
  [HALO TG110-E050N5LF](https://www.haloelectronics.com/pdf/discrete-ultra-100baset.pdf) (revised 07/2024): two 1:1
  windings with centre taps, 1500 Vrms, 1.0 Ω, −40 to 85 °C (pp1–2). It gives no rating for DC through a winding.
- **Clock.** `DR 0029` needs both engines at 60 MHz within 100 ppm. Fit a **60 MHz oscillator within ±50 ppm** and a clock
  multiplexer, changed only in reset. All other runs keep the divided clock.

### Powered switches and injectors

[The PoE study](poe.md#what-each-level-needs-and-the-candidate) allows up to 57 V **between pairs**.
The jack is rated 60 V DC, 1.25 A per contact, 100 W maximum and 1000 V AC dielectric test for one minute
(Amphenol rev A sheet 1). Specify a mating cable rated for that DC service. Do not infer a 1500 V port
rating from the transformer alone.

**Leave all centre taps and unused contacts open.** Fit no common termination, no path to `GND_I` and
no PoE components. A matched differential load is still at the far end. This sacrifices common-mode
termination. Check radiation, ringing and susceptibility with the actual cable.

| 57 V applied | Either polarity, powered or unpowered |
|---|---|
| Across the two data pairs | 1 and 2 move together on a floating winding. 3 and 6 end at isolated pads |
| Across the two spare pairs | All four pads open individually |
| Data to spare, including multiple energized pairs | No common node or return between pairs. The only connected pair is isolated from the driver by the 1500 Vrms transformer |

This removes the intentional DC and capacitive paths between pairs even with the driver active. It does
not remove parasitic coupling (HALO p2 gives 35 pF maximum between windings). Verify hot-plug transients,
PCB separation and ESD on a fixture. **DC across contacts 1 and 2 of the same pair is outside this
protection.** The winding would carry fault current with no guaranteed DC rating. Mark this on the case.

#### Why omit the common termination?

Connecting two 75 Ω branches directly to one node dissipates 10.8 W per resistor at 57 V. A capacitor
from that node to ground cannot help. The [separate blocking capacitors in ENT-AN0098 rev. 2.2,
fig. 4](https://ww1.microchip.com/downloads/en/AppNotes/VPPD-01740.pdf#page=8) break the DC path but
can retain charge with the unit off. For comparison, take just two 75 Ω, 10 nF series branches.
They give 150 Ω, 5 nF, τ = 0.75 µs. Peak current is ΔV/R and total heat is ½ C ΔV².

| Initial → final voltage | Step | Peak current | Total heat |
|---|---:|---:|---:|
| 0 → ±57 V | 57 V | 380 mA | 8.1 µJ |
| +57 → −57 V or reverse, no discharge | 114 V | 760 mA | 32.5 µJ |

For that **two-branch comparison only**, the [calculation](../hardware/sim/ports.py) also checks
±1% resistors and ±5% capacitors. Bound the peak by 0.768 A, each resistor by 44.6 W, capacitor slew
by 80.8 V/µs and total heat by 34.1 µJ (rounded).

- [Vishay MKP1837, 26017 rev. 19-May-2026 pp1–2](https://www.vishay.com/docs/26017/mkp1837.pdf)
  includes 10 nF, 160 V DC and 390 V/µs. Even the full modeled step is below that voltage.
- [Vishay CRCW2512-HP, 20043 rev. 17-Mar-2026 pp1,5–6](https://www.vishay.com/docs/20043/crcwhpe3.pdf#page=5)
  admits over 100 W and over 114 V at 1 µs on the single-pulse curves. Bounding a resistor by its peak
  for 1 µs exceeds its energy for this exponential pulse. The curve assumes negligible mean load and fewer
  than 1000 pulses. It does not qualify arbitrary repetitions, a four-pair network or the winding current.

Those component checks do not justify fitting the network. The open contacts above avoid this stored
charge altogether.

### With the optional PoE section

#68 would have to join 4 and 5 for positive and 7 and 8 for negative, behind a separate isolated supply
and grant interlocked to RJ45. [The PoE study](poe.md#backfeed-54-v-and-restart) left a reversed source open.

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
   lists 60 V DC and 1 A as independent switching maxima (K106-E1-11 p3). Its 1 A DC load rating is
   at 30 V. Verify the actual breaking load separately. Neither rating covers a 111 V reversal.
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

Reserve **160 × 90 mm**, up from 120 × 90 mm. This is an edge study. It does not place the
cells or route the board. The rear length includes the side exit of a GPIB cable. All dimensions
below are in mm. A lane reserves the entire width for one connector and its specified mate, including
space for tolerances and any required key. It is a design constraint on adapters and card builds.

| Connector | Body and mate from drawings | Lane |
|---|---|---:|
| USB-C | [GCT USB4105 B4 p1](https://gct.co/files/drawings/usb4105.pdf) 8.94, [Type-C release 2.5 fig. 3-3](housing.md#what-you-can-reach-without-opening-it) plug overmold up to 12.85 × 7.0 | 14 |
| Header | Würth [61202621721 rev 002.001](https://www.we-online.com/components/products/datasheet/61202621721.pdf) right angle 40.68 ±0.20 and [61202623021 rev 002.000](https://www.we-online.com/components/products/datasheet/61202623021.pdf) IDC 37.70 ±0.15, both p1. At most 1 A per plug contact (p2) | 42 |
| Pmod | [Samtec SSW rev CM pp1–2](https://suddendocs.samtec.com/prints/ssw-1xx-xx-xxx-x-xx-xxx-xx-mkt.pdf) double right angle, 6 × 2.54 + 0.51 = 15.75 ±0.25. [Digilent fig. 5 p5](https://digilent.com/reference/_media/reference/pmod/pmod-interface-specification-1_3_1.pdf#page=5) shows 20.32 modules on 22.86 centres. Limit sleeve to 23 | 24 |
| Arm debug | [Samtec SHF rev V pp1–2](https://suddendocs.samtec.com/prints/shf-1xx-01-x-d-xx-xx-mkt.pdf) right angle 5 × 1.27 + 6.35 = 12.70 reference, [FFSD-05 catalog p1](https://suddendocs.samtec.com/catalog_english/ffsd.pdf) notched IDC 5 × 1.27 + 4.19 = 10.54. Omit pin 7 in the assembly | 14 |
| Qwiic | [JST SH pp2–3](https://www.jst-mfg.com/product/pdf/eng/eSH.pdf) SM04B-SRSS-TB and SHR-04V-S, allow the larger 7.0 outline including ribs | 9 |
| Terminals | Würth [3221 rev D p1](https://www.we-online.com/components/products/datasheet/6913221100xx.pdf) horizontal 5 × 3.5 + 4.9 = 22.4, [3631 p1, 31-Mar-2016](https://www.we-online.com/components/products/datasheet/691363110006.pdf) screw plug 6 × 3.5 = 21.0. Lower current rating 8 A | 24 |
| Supply | Würth [691312510002](https://www.we-online.com/components/products/datasheet/691312510002.pdf) and [691352510002](https://www.we-online.com/components/products/datasheet/691352510002.pdf), rev 002.000 pp1–2, horizontal header and screw plug each 10.16 ±0.5, 15 A at 25 °C | 12 |
| DC barrel | [PJ-002AH](https://www.sameskydevices.com/product/resource/pj-002ah.pdf) body 9.00, [PP-2155TL-M](https://www.sameskydevices.com/product/resource/pp-2155tl-m.pdf) grip Ø7.8, length 32 ±1, insertion 9.5 ±0.3. Both 12-Sep-2024 p2 | 12 |
| RJ45 | [Amphenol rev A sheet 1](https://cdn.amphenol-cs.com/media/wysiwyg/files/drawing/p-rje3c-188-6xx2.pdf) 19.10 body, 21.64 over feet. [econ connect MPL8/8K p1](https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/6161/MPL8_8K.pdf) unbooted plug 11.68. Restrict boots to 20 | 24 |
| Card exit | [NI 183285B-XX, 30-Apr-1999 sheet 1](https://www.ni.com/content/dam/web/dimensional-drawings/1999/183285b-xx.pdf) P2/P3 GPIB hood 72.4 maximum, 88.9 with strain relief, 20.8 high. Require all card faceplates and plug sweeps to fit this lane | 92 |

Allow **6 at each end** and **5 between lanes**. The drawing gives the actual lane coordinates,
measured rightwards or downwards from the top left. Centred USB uses its spare equally at both ends.

```text
                            rear, 160
         6..18    23..47               52..144
      ┌──[ DC ]───[ RJ45 ]──────[ card and cable exit ]─────────┐ 0
      │                                                        ├─ 6
      │                         M1 and M2 above board          │ Header
      │                                                        │
front ┤38                                                      ├─ 48  right
 90   │USB-C                                                   ├─ 53    90
      ┤52                                                      │ Pmod
      │                                                        ├─ 77
      └─[ Q ]──[ Logic ]──[ Pwr ]──[ Debug ]───────────────────┘ 90
       6..15    20..44     49..61    66..80
                            bottom, 160
```

| Edge | Length | Order | Used | Spare |
|---|---:|---|---:|---:|
| Front (left) | 90 mm | USB-C | 26 mm | 64 mm |
| Rear (top) | 160 mm | DC barrel, RJ45, Card exit | 150 mm | 10 mm |
| Right | 90 mm | Header, Pmod | 83 mm | 7 mm |
| Bottom | 160 mm | Qwiic, Terminals, Supply, Arm debug | 86 mm | 74 mm |

- Keep the first board's [front and right access](housing.md#what-you-can-reach-without-opening-it),
  recut the right wall and add rear and bottom openings. Use flush faces. Keep the USB overmold clear
  and a finger opening above the RJ45 latch. Remove terminal plugs straight out for screwdriver access.
  Route ribbon cables out normal to the edge. Reserve 40 clear outside the faces before bending leads,
  increasing this for grips, bend radii or modules that need more.
- Offset the GPIB hood centre to x = 90, strain relief pointing right. Its envelope spans
  90 − 36.2 = 53.8 through 53.8 + 88.9 = 142.7. Take the lead rightward **behind** the case, clear of
  the right edge's first opening at y = 6. No stacking. Limit the card itself to x = 52…128 so the
  right-edge header has 32 of board depth clear of the card. Allow 24 vertical clearance around the
  GPIB plug and space for both screws. A deck 12 above the PCB and a case about 45 high are estimates.
  The front and bottom-right corners have no adjacent crossing plugs. Check keys, cable bends, case
  thickness, the deck and screw access on a mechanical sample before freezing the outline.

## Gaps

1. IEEE Std 802.3 was not read. The [card designs](cards/README.md) remain unbuilt. Bus compliance
   and electrical and mechanical qualification still require hardware tests.
2. The enable circuits, power supervisors, clock selection, keyed collars and card deck are proposals.
   The release, hold-up and loading budgets require measurements before enabling a grant.
3. Switch capacitance has no guaranteed maximum. A latent internal short can escape enable monitoring. Plugging a
   live target into an unpowered board with such a short can overstress that one package.
4. RJ45 still needs waveform and emissions tests. Intra-pair DC on the transmit winding and a source
   swapped onto a live PoE section remain outside the design. Leave the PoE section unfitted.
5. No MCLK for I²S codecs, and the adapter's PLL is unproven at 48.83 kHz. No 12 or 24 V logic contacts. LIN, K-line, IO-Link and field sensors require external interfaces.
6. USB alone cannot be relied on to supply a target.

## Checks

Run from the repository root with Python 3.9 or later:

```sh
python3 docs/check_protocols.py
python3 docs/test_protocols.py
python3 hardware/sim/ports.py --check
python3 hardware/test_ports.py
```

`check_protocols.py` reads the port names between the two `ports` markers in this file. Every program row must name one of
them, or `External` or `Unsupported`. It exits 1 for a missing or undefined port, and for missing, repeated or reversed
markers. The USB-C and DC inputs are outside the markers, so they count as undefined. `test_protocols.py` breaks each of
these in a copy. `ports.py` repeats the loading, speed, release, switch bias, USB, RJ45 and edge arithmetic above. The unit
tests check the figures against this document, enumerate the decoder inputs with one stuck stage, and exercise lost switch
bias with either stage shorted, RJ45 feedback from a cold start, after a discharge and with a stuck sink, shutdown, the I2C
boundary and both injector polarities. These are logic and arithmetic checks only.

## Wording for external product pages

> A later workbench-io board is planned with familiar connectors: an RJ45 for 10BASE-T transmit only, Qwiic, the Arm
> debug connector, a Pmod, screw terminals and a 26-way header, with plug-in cards for CAN, RS-485, RS-232, PS/2,
> MIDI, two-wire buses and GPIB. Only one target port is connected at a time. It may power a target from the selected
> port, off by default. The ports are a design proposal: nothing has been built or tested.
