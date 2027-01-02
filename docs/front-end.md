# A programmable front end for the next board

> **Superseded by [the next board](next-board.md)** (2027-01-02). Kept as background. Where the two differ, that page is right.

**Proposal and simulation, 2027-01-02. Nothing built or measured.** On the [first board](concept.md)
USB and target share ground. The changes below apply only to the next board. All host behaviour here is
proposed. The existing board, software, firmware, programs and emulator stay unchanged.

**What to try first.** Use a self-powered 3.3 V target and one port. With 35 pF of cable and
target per wire, the pinned SPI programs on Pmod or Header can send the first burst at an
estimated 2.679 MHz and [return a byte from the second at 1.071 MHz](#speed-of-each-protocol).
On Qwiic the [polling I2C image fails data hold](#i2c-pull-ups) at that load.
The [power budget](#what-runs-on-each-input) can veto any rate. Default USB needs DC to run
this board. A higher offer can run a limited profile on USB alone. No logic port exposes
the [12–24 V cell experiment](#joined-contact-and-short-detection).

## What connects to what

```text
GND_USB (computer)                       ║ functional isolation    GND_I (one target return)
USB-C D+/D− ─ main RP2350B ─ load, clock, reset ─ emulator
                  │                               ├─ pad logic ◄═╬═► ECP5 router ┬─ 24 identical cells ─ A,B ─ one logic port
                  │                               │              ║               └─ M1 switches ─ card ─ A,B ─ socket
                  │                               └─ TX pair ════╬═► translator ─ dedicated RJ45 driver, relay, transformer
                  ├─ setup/status ◄═══════════════════════════════╬═► I/O RP2350B ─ settings, sense, router and card setup
                  └─ run/arm, feedback ◄══════════════════════════╬═► independent interlock ─ all permits including M2
VBUS ─ protected input ─┬─ host, emulator, pad logic              ║
                        └─ isolated DC/DC ═══════════════════════╬═► block ─┬─ secondary rails, logic and cards
                                                                 ║          └─ limited target supply ─ K ─ A[p],B[p] ─ diode
                                      floating 24 V DC jack ─ protection, converters and reverse blocks ─► secondary
```

Only isolated power and digital channels cross. The TX pair bypasses the router and M1.
USB shield, CC, U41, flash and the adapter's USB lead stay on the computer side. Omit practice target,
DAC and trigger. Keep the gap under parts and away from screws, shields and test headers. Check continuity
with all cables fitted. An earthed DC negative, a common analyzer, scope, programmer, another USB lead to the
target or a ground clip across the gap defeats isolation. Use a floating adapter and separately isolated
instruments where needed. All target contacts and cards share ground even when off. Different grounds need
separate isolated interfaces. No personnel protection or working-voltage rating is implied.

### Channel and pin budget

Use ten [ISO7763F](https://www.ti.com/lit/ds/symlink/iso7761.pdf#page=20) packages, each three forward
and three reverse at **3.3 V on both sides** (TI SLLSER1H pp1, 5–6, 16, 20). Use active-high permits,
local pull-downs and hardware gates. The F default is low with the receiving side powered. A dead output
side needs its own bias supervisor and passive release. Never interpret default-low data as permission.

| Crossing | Computer → target | Target → computer | Inactive |
|---|---|---|---|
| Six packages | 8 UO and 8 UIO sends | 8 UI and 8 UIO returns | 32 data channels, four unused lanes tied low at source. Pad switches open |
| Three packages | SPI select (active high), clock, MOSI, grant, ARM, ARM_CLK, final, power edge, HOST_OK | MISO, RUN_VALID, OUT_OK, OUT_EN, FAULT_FREE, signal-off, power-off, reference-good, reply-valid | All low, no edge accepted until a healthy idle interval |
| One dedicated package | UO0 and UIO0 copies to RJ45, host watchdog toggle | I/O watchdog toggle, bias-good, card-good | TX disabled, missing toggles time out |

That uses 28 channels each way. The HOST_OK wire is the hardware AND of supervisor, USB permission,
reset released, load finished, run and required input class. MISO status packets carry surveyed voltages,
faults and detailed feedback. **Zero extra direction wires.** The
[contacts](../hardware/daughterboard/contacts.csv) expose no UIO enables. Use static direction, the
[local detectors](#two-way-pins-without-a-direction-signal), or reserve up to two output bits as A/B
strobes and tap them on both sides. Route the 3.3 V RJ45 copy through a matched 3.3→5 V pair
[after isolation](ports.md#drive-and-clock). Do all other conversion inside a cell or card.

**Candidate router.** Lattice LFE5U-25F caBGA256, [FPGA-DS-02012-3.4](https://www.latticesemi.com/view_document?document_id=50461)
pp42–43, 51–54, 56–58 and **98**, §4.3.2. The [192-pin estimate](https://github.com/2AMLogic/workbench-io/pull/64#issuecomment-8289202209)
fits the advertised 197 only before reserving configuration. The 381-ball 25F also has 197.
Reserve all 13 shared pins in bank 8, including configuration flash. Keep dedicated JTAG, PROGRAMN,
INITN and DONE for programming and independent supervision. Use this allocation of the remaining **184**.

| Bank | Used / available | Connections |
|---|---:|---|
| 0 | 24 / 24 | M1, 24 independently gated bidirectional signals |
| 1 | 32 / 32 | All 32 data channels |
| 2 | 32 / 32 | Six cells × five, setup clock and select |
| 3 | 32 / 32 | Six cells × five, setup MOSI and MISO |
| 6 | 32 / 32 | Six cells × five, 100 MHz clock on a clock input and reset |
| 7 | 32 / 32 | Six cells × five, route-valid and fault-free to the interlock |

Each group of five carries shifter A data (both directions), DIR, independent comparator return, high command
and sink command. Slow selects, pulls, readback, card enables, power and lock-out are external, saving
eight general pins over the estimate. Buffer request wires before bank 1 and multiplex replies after it.
Keep all VCCIO at 3.15–3.45 V for LVCMOS33 (3.135–3.465 V). Use 4 mA drive into local buffers,
budget ≤1 mA DC per output against 10 mA average per I/O in a bank. Hold external sources isolated
until **all** banks are good. Side banks lack general hot socket support. Bring VCCIO up before or with
1.1 V core and 2.5 V auxiliary power. POR watches only bank 8 among the I/O rails.
At nominal voltages 77 mA core, 16 mA auxiliary and 7 × 0.5 mA bank give 136 mW typical **static**
at 85 °C with the minimum test pattern. Reserve 600 mW including local conversions, configuration,
I/O and switching. Verify startup with Diamond Power Calculator, clock sites, reserved balls, simultaneous
switching, routing and timing by constraint and fit before layout. There are no spare pins.

Never depend on a blank FPGA driving low. For example 2.2 kΩ at 150 µA pull-up gives 0.33 V
(p53, active pull-up), but a high output could override it. Put normally disabled buffers **after**
the FPGA, with external pull-downs at the actual gates. Separate the FPGA pins from these pulls when
disabled. Supervisors, INITN, DONE, external verification and the [lock-out](#hardware-interlock)
must all agree before releasing any gate. A blank flash, reload, low rail, missing clock, stale readback
or unknown version inhibits the buffers, gates and power grant.

### Routing a run

Number UI0–7, UO0–7 and UIO0–7 as 0–7, 8–15 and 16–23 respectively. Use those names independently
for physical cells and M1 positions. The [port wiring](ports.md#cells-and-ports) populates only a subset
of the 24 identical cells. The I/O RP writes slow supply and pull latches through readback shift
registers, then the FPGA's shadow table through a separate SPI port. For each emulator pad store one
byte containing the destination index or FF for unused. Direction and cell/card select come from the
pin word. Decode the table into one forward mux per endpoint and one inverse mux per returning pad.
Any compatible pair can connect without moving a protocol into the FPGA.

- On M1 the connector fixes [direction](cards/README.md) too. UI positions only return to the emulator and UO positions only
  go to the card. Refuse any other mode there, even when the locked profile agrees with the table.
- Check [contact roles](ports.md#cells-and-ports) **after** remapping. The emulator pad and
  the physical contact must both support the selected mode. For JTAG route pads UIO0/1/2/3
  to Arm cells UIO3/0/1/2 respectively. TDO uses the receive lane from cell UIO1 to pad
  UIO2. Never drive that cell on Arm, even from an output pad.
- Reject a fixed `UIO` send without its [pad hold](#speed-of-each-protocol), duplicate pads or destinations, unexposed cells, inputs used as sources, outputs used as
  receivers, a split two-way route, a reserved direction or request bit used as data, a card direction
  outside its ID map, and a mix of ports. Validate inside the FPGA and independently in both RPs.
  For a split open-drain card endpoint, the route byte indexes the send position in the
  locked card map. That entry specifies the mode and mandatory return position. Compare
  both decoded selectors on readback and reserve both positions for the same pad. Reject
  a missing, substituted or shared return. Neither position gets a second route byte.
  On the [PS/2 card](ports.md#socket-interlock) M1 UIO2 sends clock and M1 UI2 returns
  it to the same pad's weak sink. UIO3 and UI3 form the data pair. Moving the pad moves
  both directions together. Both M1 switches in each pair share the endpoint enable.
- **Lock the map, not just its modes.** Each M1 image has one reviewed profile listing every emulator
  pad, M1 position, mode, direction and return. The table must equal it entry for entry, and the
  profile must pass the structural checks above. Two pads with the same capability still cannot trade
  places. Exchanging UIO0 and UIO1 on GPIB would assert EOI for DAV. Exchanging UO0 and UO1 on
  [Modbus](cards/rs485.md) would turn its idle word, D high and DE low, into an enabled low.
  An intentional remap has its own profile. `ibm_at` and `ibm_xt` use the same pads but separate
  profiles. The XT entries are `listen`, returns only, with both sends off even if a detector asserts.
- A **send-only open drain** uses the card profile's from-emulator and OD masks with
  no return. The [GPIB talker](cards/gpib.md) uses twelve identity routes. Send DIO
  on UO0–7 and receive NRFD and NDAC on UI0/1. For DAV and EOI select the UIO0/1
  **low detectors** with local 2.2 kΩ pulls. An asserted detector requests a gated
  terminal sink. Otherwise release it. Disable the raw sends and the weak returns
  on these two pads. The model calls this mode `sink` and reserves `drain` for two-way
  paths. Reject either substitution and compare the entire map with the locked profile.
- Hold outputs off, verify all-off feedback and discharge, load the complete table atomically,
  compare the image ID and version **2** against the main controller's allowlist and read the active
  selectors and actual slow latches back. With connectors open, walk a one and a zero in both directions
  via test muxes, checking selected and idle outputs. Compare against the original grant. Gate write
  clocks externally once locked. A write attempt, configuration start or changed feedback trips.
- On Qwiic the unchanged `wii_nunchuk` uses pad UIO0 → cell UIO3 → contact 3 (SDA), UIO1 → cell UIO2
  → contact 4 (SCL). ACK goes from contact 3 through both switches, cell UIO3 comparator, inverse mux
  and reverse UIO0 lane to its weak low. Adding UIO2 → cell UIO3 conflicts even if both request
  open-drain. Deny the whole table. This image cannot wait for stretching. For CAN route UO0 → M1 UO0,
  M1 UI0 → UI0 and leave all UIO switches open.
- **Direction is separate from remapping.** Direction A/B changes gate a fixed path.
  A one-way output can use a direction bit as an active-high enable. For
  [SDI-12](ports.md#terminals) lock UO0 to TX and reserve UO1 as its enable.
  Pass UO0 only while both drive and UO1 are high. Otherwise open the output and
  leave the receive path off. The program supplies the inverted data and drops
  UO1 after the stop bit. Omitting the enable would keep driving low.
  For a two-way push-pull turn, disable the previous driver immediately.
  Wait for off feedback and at least 100 ns before enabling its opposite,
  restarting on another change. Use a separate hardware non-overlap gate as well as the FPGA counter.
  Reserve 50 ns for old gate removal (shifter B disable ≤49 ns at 1.2 V, TI SCES934A p13),
  34.4 ns for command transport and 78 ns for new data enable. Allow ≥250 ns for the change, with
  both endpoints released, before sampling. For example disable transmit at 0 ns, require its
  gate off by 50 ns locally, and let receive turn on at 100 ns at the earliest. A reversal at
  60 ns cancels receive and postpones transmit to 160 ns. The bridge test walks this timer
  at 1 ns resolution and checks that excessive gate delay would be caught. Coordinate pad output-enable in the program with the
  direction strobe. Refuse push-pull turns with no explicit timing contract. The split low-only path
  needs no turnaround driver. High-source/sink changes use the same 100 ns blank, with external
  cross-inhibition on simultaneous commands.

## The pin cell

| Setting | Choices | Bits |
|---|---|---:|
| Mode | off, input, push-pull, open-drain | 2 |
| Pull-up | off, weak 47 kΩ, medium 4.7 kΩ, strong 2.2 kΩ. Only medium above 5 V | 2 |
| Supply | off, follow `VTA`, follow `VTB`, 1.2, 1.8, 2.5, 3.3, 5, 12 or 24 V. Other codes are invalid | 4 |
| Direction | fixed, automatic (open-drain), or follows direction signal A or B | 2 |
| Receiver | comparator, or fast Schmitt input (5 V and below). Both follow the pin's supply | 1 |
| Reference | `VTA` or `VTB`, the one that must be live for a board rail | 1 |
| Destination | logic contact, or module connector | 1 |
| Startup | Low or high pad hold for fixed `UIO` sends, [mark latch](#header-uart-startup) for Header TX, none otherwise | 2 |
| Spare | must be zero | 1 |

That is 16 bits for each pin, 48 bytes for the board, sent in index order without index bytes. All zeros means off. **Four more
bytes describe the run:** its type (00 fixed, 01 requesting), the emulator outputs used as direction signals A and B
(pin index 8–23, or FF for none), and the sources of the two high rails. The direction signals reach the cells through
gates, never through a controller. Send and verify all 52 bytes plus the 24-byte routing map,
four-byte image version and two port bytes (code and complement). Slow settings live in external
latches, fast ones in the router. Inactive or unsupported codes must leave gates open.

```text
pad on USB ───┬─ ISO + router ── SN74LXC1T45 ── 220 Ω ── series FET ──┬── A,B ─ contact
              │                  (supply VL)     └ clamp to 5.5 V     │
              ├─ low detector ── ISO + router ── current-limited sink ┤
              ├─ 430 Ω weak low ◄─ ISO + router ◄─ comparator ◄─ divider
              ├─ 2.2 kΩ to 3V3_USB (two-way, or hold high)            │
              └─ 10 kΩ to GND_USB (hold low)                          │
  VL, up to 5.31 V ── N-channel pairs ── 47, 4.7 or 2.2 kΩ ───────────┤
  VH, 10.3–25.45 V ─┬─ P-channel drive ── 470 Ω ──┬── Schottky ───────┤
                    └─ P-channel ─────── 4.7 kΩ ──┘                   │
  HA, HB ── one P-channel FET and Schottky for each ──► VH            │
                                                                      └─ TVS to GND_I
```

- **Push-pull, 5 V and below.** One [SN74LXC1T45](https://www.ti.com/lit/ds/symlink/sn74lxc1t45.pdf) per pin runs from
  1.1 to 5.5 V on each side (TI SCES934A p5). Its direction input has a pull-down, and low makes the contact side an
  input (p1), so the unconfigured state does not drive. Worst short at 5.31 V through 220 Ω ±1% is 24.4 mA. TI allows 32
  mA at 4.5 V, 24 mA at 3 V, 12 mA at 2.3 V, 8 mA at 1.65 V and only 0.1 mA at 1.1 V (p5). A lower-voltage short is over
  the recommended current but below the 50 mA absolute limit (p4), so it must trip, not persist.
- **Open-drain, low band.** The series FET stays off. A transistor sinks the contact, limited to 22–35 mA by a sense
  resistor and a second transistor. Budget 80 Ω total at low current, so 0.24 V at 3 mA. Add a controlled slew.
- **High above 5 V** comes from a P-channel drive through 470 Ω, or from the 4.7 kΩ pull-up alone in open-drain mode. Use discrete
  devices, 100 ns blanking and a separately limited sink as [modelled below](#joined-contact-and-short-detection).
  A short to ground takes up to 55 mA and 1.4 W in 470 Ω until the trip.
- **Receive.** A [TLV3202](https://www.ti.com/lit/ds/symlink/tlv3202.pdf) compares the contact with half the pin's
  supply, both divided by the same ratio. The fast path uses the SN74LXC1T45's Schmitt input for SPI and JTAG replies.
  At 1.65 V TI guarantees a low only below 0.35 V and a high above 1.13 V (p6). That misses the I2C low level, so I2C
  uses the comparator.

### Joined contact and short detection

[The transient deck](../hardware/sim/joined_pin.py) connects both stages to one contact, before any
port switch. Model a 1 Ω output switch, 220 Ω ±1%, 8 Ω plus the blocking switch, 2 pF feedthrough,
8 pF shifter pad, 47 kΩ ±1% parking resistor to ground, Schottky clamps, divider and the inactive high stage.
Keep its contact diode and **also** park the unselected VH through a diode from a gated 5.5 V bias
before enabling the low path. Isolate the bias for supply changes and discharge. In high mode the
shifter is off. Include a 1 nF VH reservoir, rail diode, body diode, 470 Ω ±1% plus 10 Ω,
and separate **150 Ω ±1% high-band sink** with 80–100 mA active limiting. Without limiting,
25.45 V / 148.5 Ω gives 171 mA. This sink is distinct from the low-band 80 Ω path and the
**430 Ω emulator return**. Peak current below is through the contact, either sign.

First command at 1 µs, reverse at 5 µs. Times from command to 70% and 30% include 100 ns
break-before-make on the high path. Sweep the parking resistor independently at both ends of
its tolerance for each of two paired resistance/limit corners. Round times up.
These are behavioural switches and generic diodes. The load excludes the internal shifter capacitances.
No isolator, cable, thermal model or guaranteed device drive is inferred.

| Supply | Load | Rise | Fall | Peak | Shifter DC | Shifter min to max | High at 4.99 µs |
|---|---:|---:|---:|---:|---:|---|---:|
| 1.2 V | 50 pF | 15 ns | 15 ns | 5.0 mA | 28.0 µA | 0.00 to 1.20 V | 1.20 V |
| 1.8 V | 50 pF | 15 ns | 15 ns | 7.5 mA | 42.0 µA | 0.00 to 1.80 V | 1.80 V |
| 3.3 V | 50 pF | 15 ns | 15 ns | 13.8 mA | 77.1 µA | 0.00 to 3.30 V | 3.30 V |
| 5 V | 50 pF | 15 ns | 15 ns | 21.0 mA | 116.9 µA | 0.00 to 5.00 V | 5.00 V |
| 11.5 V | 200 pF | 234 ns | 137 ns | 73.1 mA | — | -0.24 to 1.45 V | 11.18 V |
| 11.5 V | 1000 pF | 760 ns | 279 ns | 74.0 mA | — | -0.19 to 0.80 V | 11.10 V |
| 25.2 V | 200 pF | 226 ns | 148 ns | 99.5 mA | — | -0.25 to 3.27 V | 24.82 V |
| 25.2 V | 1000 pF | 722 ns | 331 ns | 99.9 mA | — | -0.21 to 1.80 V | 24.76 V |

**Shifter DC** is the larger magnitude of `i(Vdata)` at 4.99 and 8.99 µs with no external
DC load. This includes parking current upstream of the contact probe. The old 10 kΩ control
draws **122.2 µA** at 1.2 V, exceeding the conservative 100 µA allowance
([TI SCES934A pp5–7](https://www.ti.com/lit/ds/symlink/sn74lxc1t45.pdf#page=5)).
At 1.3 V and minimum parking resistance the new path draws 30.3 µA. Allow another
24 µA leakage, leaving 45.7 µA. Limit additional steady loads to **45 µA** on a push-pull
output or turn in this range, including pulls in either state. Refuse unknown or greater loads.

Apply the limit to the **whole possible VL range**. The [sense allowance](target-power.md#voltage-and-current)
on each path is ±(0.5% of actual port voltage + 26 mV). Both channels can have the same error.
For readings from L to H volts, the actual reference can be as low as `(L − 0.026)/1.005`
or as high as `(H + 0.026)/0.995`. Require this entire interval inside the
[port window](ports.md#voltage-references) and the user's limits. For a followed rail
multiply only the lower bound by 0.99 for feed drop. For a board rail start with its own
±1% tolerance instead, then apply the same drop. That 1% covers the supply **upstream** of
the cell's [VL selector](#survey-and-user-selected-levels) at the whole run's current. Subtract the selector's drop
separately, 9 Ω maximum ([TI SCDS389C p6](https://www.ti.com/lit/ds/symlink/tmux1208.pdf#page=6))
times the external, internal and pull currents below. VL in the tables is the result.

TI guarantees only 0.1 mA below 1.65 V (p5). The [grant check](../hardware/sim/routed_front_end.py)
uses these limits for the entire locked window. The readings shown are for a self-powered
logic port other than Qwiic.

| Possible VL | Followed reference readings | Outputs and turns |
|---|---:|---|
| 1.1–1.3 V throughout | 1.232–1.2675 V | Declared load plus pulls ≤45 µA |
| Any part between 1.3 and 1.65 V, or spanning both | Any overlap with the open interval (1.2675, 1.7016) V | Refuse. Inputs and open drain only |
| 1.65 V and above throughout | 1.7016–5.0485 V with no external load or pull, higher [with load](#selector-drop) | Lowest shifter and feed limit over the window, less internal loads and pulls |

Require a finite, nonnegative worst-case external current in either driven state for **every**
push-pull output and turn. Missing load data blocks the grant even with voltage confirmation.
Use the minimum VL to select the 8, 12, 24 or 32 mA shifter rating above. Cap it at the
[26 mA feed limit](#foreign-voltage-and-shorts). At maximum VL reserve the currents through
the 47 kΩ parking resistor, 522 kΩ divider and selected pull, all at −1%, plus 20 µA leakage
and the greater of 4 µA or the current through the 1 MΩ midpoint bleed at −1%. Budget these
together even if they peak in opposite states. Keep the 45 µA cap including pulls at low VL.

<a id="selector-drop"></a>
**The load sets the minimum reading.** Calculate VL with the declared load, then select the
rating from that VL. At a 1.701 V reading the reference can be 1.66667 V. Even with no upstream
drop, a 640 Ω load to ground leaves 1.6497 V at the shifter, where only 0.1 mA is
guaranteed, although the contact still passes 70% at about 1.8 mA. Refuse it. With the
upstream 1% included, the lowest followed readings without a pull, rounded up, are:

| VL limit | External load | Minimum followed reading |
|---:|---:|---:|
| 1.65 V | 0 mA | 1.7016 V |
| 1.65 V | 2.1 mA | 1.7208 V |
| 1.65 V | 7.9 mA | 1.7738 V |
| 2.3 V | 9 mA | 2.4439 V |
| 3 V | 13 mA | 3.1912 V |
| 4.5 V | 25 mA | 4.8239 V |

The regression compares these calculated VL bounds with a DC ngspice circuit of the feed,
selector, parking, divider, leakage and port switches. At their full allowed loads the
1.8, 2.5, 3.3 and 5 V board rails stay above 1.65, 2.3, 3 and 4.5 V respectively.
Switching current adds to this drop. Include it when qualifying transients.

For example, the 1.8 V board rail can reach 1.818 V. Of 8 mA, reserve 66.6 µA internally,
leaving at most 7,933 µA external, or 7,098 µA with a 2.2 kΩ pull, rounded down. Refuse
8.1 mA regardless of consent. The [aggregate power check](#board-rails-and-the-dc-input),
loaded logic levels and transient limits can reduce these ceilings further.

A reading of 1.200 V cannot establish the 1.20 V minimum at the port. A reading of
1.684 V can mean an actual 1.650 V, giving 1.6335 V after drop. With a 2,222 Ω pull
the deck gives **665.5 µA** there and **492.1 µA** at 1.2078 V. Refuse both. Charge
each pull from the top of the VL range. A 47 kΩ ±1% pull leaves just under 19 µA for the
target at 1.212 V and 17 µA at 1.3 V. 2.2 and 4.7 kΩ never fit the 45 µA allowance.
Qualify transient charging and loaded levels separately. The higher resistance also lets
the idle shifter reach 3.27 V in the high-band experiment.

With and without the idle bias, VH before the first edge is respectively 5.37 and 0.00 V at
5 V, 50 pF and the upper resistance corner. The rises differ by less than 1 ns because the
output diode already blocks the body-diode charging path. Retain the bias until real leakage
and parasitics are measured. Require −0.5 to +6.5 V on the off shifter and at most VCCB + 0.5 V when driving
(SCES934A p4). A clamp to 5.5 V alone cannot meet the latter at low rails. Require an additional
local tracking clamp and a limited shunt to ground with no injection into VL. Verify its transient
rating and total capacitance before use. The high band is a cell experiment only. **No connector
grant** passes those levels through the low-voltage switch drains, dividers or reference FETs.

The same script clocks one independent counter per pin at 100 MHz in the proposed FPGA. Compare
the command with the local receiver. Keep **two scores per pin, one for each commanded level**.
On mismatch raise the score of the level being driven by one tick. On agreement subtract one
third from that same score only. Saturate at zero and latch either at 5 µs. Agreement at the other
level proves nothing. A contact stuck low always agrees with a low. The earlier shared score let that
agreement erase a short opposed in only 1/3 of the bits at 6.25 Mbit/s or 1/4 at 250 kbit/s. Released
open drain changes neither score, including indefinite stretching. Stop the entire run on any latch and keep the pin bitmap until explicit user recovery
with outputs off, reset, recheck and new grant. Power loss may erase the bitmap but starts inhibited.

- High band uses the slowest simulated rise and fall plus 150 ns for sense and sampling allowance.
  No blanking. Low band freezes the count over each transition. At 3.3 V budget 13 ns shifter,
  60 ns edge, 55 ns comparator and 10 ns sampling. Blank 140 ns and require ≥160 ns dwell.
  Use 57 ns shifter, 200 ns blank and ≥250 ns dwell at **all other** low rails. This assumes a
  compensated fast comparator path. Confirm that bound with the real divider. An independent
  edge timer sets the same latch on a shorter command interval, even during blanking. Count
  transitions, so two equal bits extend the dwell. The mask starts at the actual edge, even
  between samples. Report the trip at the end of the detecting tick. With edges aligned to
  the clock, alternating every 100 ns trips at 110 ns with either short polarity. Verify
  edge capture between ticks before using these bounds.
- Test constant 0 and 1, alternating, 0011, 00011101, 001, 0001 and the inverses of the last two,
  and a released line held low. For each
  short polarity use 16 offsets spanning two bits per pattern that opposes the short, 256 cases
  per accepted row. Detection and disconnect are maxima for those patterns and offsets.
  Add readback delay and two ticks to detection, then 360 ns for physical isolation.
  For energy use the phase-independent opposed time bound below plus those same allowances,
  multiplied by maximum voltage and current. Use 5.313 V and 35 mA for Low, 1.212 V and
  35 mA for the 1.2 V board rail and 25.45 V and 100 mA for High. Round energy up.

| Monitor | kbit/s | Normal peak | Detection | Off by | Energy |
|---|---:|---:|---:|---:|---:|
| Low | 6250 | 0.00 ns | 160.158 µs | 160.518 µs | 8.01 µJ |
| 1.2 V | 4000 | 0.00 ns | 100.202 µs | 100.562 µs | 1.13 µJ |
| High | 230.4 | 910.00 ns | 31.980 µs | 32.340 µs | 16.09 µJ |
| High | 250 | 910.00 ns | 29.930 µs | 30.290 µs | 16.09 µJ |
| High | 500 | 5003.33 ns | 3 false trips, refuse | — | — |

A persistent short trips within **500 unmasked opposed samples**. Integrate the actual opposed intervals
from short onset through the detecting tick, including blanking. At 165 ns per alternating bit,
250 opposed bits can conduct for **41.250 µs**. At 255 ns, 100 can conduct for **25.500 µs**.
The tests shift the 10 ns sampling clock through both polarities and start shorts mid-bit.

For minimum dwell D and blank B in ns, each full opposed interval supplies at least
`n = floor((D − B)/10)` samples. Require n ≥ 1. Allow B plus one tick for phase per interval,
including the last one, and one extra tick for a partial first interval if the short starts
after blanking. Thus opposed time is bounded by `5000 + ceil(500/n) × (B + 10) + 10` ns.
That gives **42.510 µs** at 160 ns minimum dwell, **26.010 µs** at 250 ns and **5.030 µs**
on the unblanked high stage with ≥4,000 ns dwell. At other slow low-band settings allow up to
**4.95 µJ** at 5.313 V. Tests include patterns down to 1/16 opposed bits. Wall time depends
on how often the program drives that level. If it never does, there is no contention or deadline.

This bounds a short to a fixed level only. Two driven contacts shorted together can agree at the
same level often enough to clear a score. Require the [per-cell current trip](#foreign-voltage-and-shorts)
to latch that case on a fixture before granting push-pull outputs. **250 kbit/s** is
the tested high-stage ceiling under these assumptions. The 500 kbit/s alternating control trips
without a short. The 360 ns disconnect there is a required future gate budget, with no such
connector fitted. Do not infer a LIN, K-line or IO-Link interface from these results.

### Foreign voltage and shorts

A contact can meet 24 V by mistake while its cell is set for 5 V or less. Robb's [first
simulation](https://github.com/2AMLogic/workbench-io/pull/64#issuecomment-8288245603) of the push-pull path used a
simplified BSS138 model. Without a clamp the shifter pin reached about 10 V, over its 6.5 V absolute limit (SCES934A
p4). With a clamp to a 5.5 V rail it peaked at 5.9 V. With the shifter driving low, 25 mA and 0.45 W remained in the
FET, above the 300 mW rating (Diodes DS30144 Rev. 25-2 p2). So each cell needs the clamp **and** two fast trips:

1. **Wrong level, independent backup.** A hard-wired timer outside the FPGA trips if the cell drives one level but its receiver reads the other for more than 10 µs. This also catches
   shorts on the sink and on push-pull outputs. It does not count a released open-drain line, which a target may hold
   low. It restarts on agreement, so the per-level score and current trip must cover shorter opposed bits.
2. **Too high.** The contact stays more than 25% plus 0.3 V above the pin's supply for 2 µs. This catches 24 V arriving
   while the cell drives high, and a 5 V target on a 1.8 V pin. For supplies of 5 V and below, the limit is never above
   5.6 V ±1%, so a contact cannot slowly charge `VL` past the supply selector's rating.

Both trips act only while the contact is connected. Before that, every path that could conduct is open, and the too-high
comparator decides [whether the contact may connect](#connecting-a-contact).

Either trip turns off the whole front end within 20 µs, a target to measure. Limit low-band sink faults to 35 mA. For a future high-band short at 25.45 V
and 100 mA the 20 µs budget is 51 µJ. Allow 3.8 µJ at 5.313 V and 35 mA. These independent
limits apply to sustained faults. A separate shunt comparator in each source and sink folds back
or opens the channel on excess current even with correct readback. Set DC thresholds no higher
than the selected part and declared load permit. Allow charging only through the bounded edge window,
then latch any continuing overload. Dimension resistors, switches and thermal cut-outs for repeated
pulses and worst continuous limited dissipation if digital detection fails. Limit VL feed current below
the selector's 30 mA absolute limit (26 mA maximum including inrush), with separate branch limits
for the shifter. Limit high sources to 55 mA and the shared high rails to 3.5 W combined.

For example, 3.3 V through 260 Ω into 1 kΩ still reads high at 2.62 V. A 2 mA comparator
trips on 2.62 mA. On the high stage 25.2 V through 480 Ω into 2 kΩ still gives 20.32 V,
but 10.16 mA exceeds an 8 mA grant. These are resistor-only controls in the joined-pin
check. For each grant qualify current immediately after the maximum transition interval.
Never treat correct digital readback as proof of safe current.

Choose a sink and series FET rated at least 50 V, with enough single-pulse capability and
a guaranteed on-resistance at the gate voltage used. BSS138 is a modelling choice only. Its on-resistance is guaranteed
at 10 V gate and its threshold can be 1.5 V (p2), so a 6.5–7 V gate does not guarantee a full 5 V level. The contact TVS
needs a stand-off above 25.5 V and a clamp voltage below the FET rating. Neither part is chosen.

## Supply for each pin

**Following the target is the default.** A reference contact is an input only, behind reverse blocking and a current
limit. Its feed switch stays open while the instrument is unpowered. Allow 1% drop under load before the selector. The cell design routes it to the
low selector from 1.14 to 5.26 V, and to the high selector from 10.9 to 25.2 V. Anything else is refused, including
5.3–10.8 V. With ±1% trip error the edges are 1.129–1.151, 5.207–5.313, 10.79–11.01 and 24.95–25.45 V. Admit 1.20–5.10 V
or 11.05–24.7 V at setup, after 50 ms stable, with the whole ADC uncertainty inside the band and the user's narrower
limits. The [port windows](ports.md#voltage-references) further restrict this to the low band.
For a sourced target use the tighter operating window, then wait for stable signal reference.

### Survey and user-selected levels

The following is the proposed host interaction. At reset and before each run keep **all** drive and
pulls off, including pad returns, card bias and termination. With the port banks open, the I/O RP scans
24 buffered cell dividers and both reference channels through one analog mux and ADC. A cell reading
then describes only the board-side stub. For the selected port add protected high-impedance sense taps
**ahead of B** on the signal pads and the [two independent reference dividers](ports.md#voltage-references).
Select buffered copies only. Budget these taps inside the cell's capacitance and leakage allowances.
The hardware trip path does not go through the ADC mux. Report 26 indexed records with min, max,
validity, source and age. A card without sense, a disconnected cell or a missing Kelvin pair returns
**unavailable**, never a measured zero. VTA maps to the selected reference, VTB is unpopulated on
these ports and must report unavailable. No high rail or VTB enable is wired.

Example after eight scans over 50 ms on Header with 3.27–3.31 V VTA. Suggested settings assume
the selected program's pin roles. Voltage alone cannot identify a protocol.

| Cell and sample range | Evidence | Suggested supply, rising threshold and mode |
|---|---|---|
| UI1, 3.24–3.30 V | Steady high near VTA, possibly pulled up | Follow VTA, 1.78 V, input |
| UIO0, 0.00–0.04 V | Unknown, low or unconnected | Follow VTA, 1.78 V, input until role known |
| UIO1, 0.42–2.70 V | Unknown, floating or changing | Follow VTA, 1.78 V, input. Repeat at idle |
| UIO3, 3.25–3.29 V with an I2C program | Consistent with a pull-up | Follow VTA, 1.78 V, open-drain. Leave pulls off until load check |

The user chooses supply, receiver and mode. Thresholds track that supply. For a self-powered
Arm, Header, Terminals or Pmod target, allow a board **signal** rail of 1.2, 1.8, 2.5, 3.3 or 5 V
with a valid VTA. Require the declared device input and injection limits to fit the selection.
Compare the **upper** rail bound (+1%) to the **lower** reference bound
[`(L − 0.026)/1.005`](#joined-contact-and-short-detection). A 1.837 V reading permits an actual
1.802 V (rounded), below the 1.818 V board maximum. Require confirmation whenever the rail
can be higher. The minimum reading that avoids this warning is `1.005 × upper rail + 0.026 V`,
rounded up here to whole millivolts. The 5 V rail always needs confirmation because its
threshold exceeds the maximum admitted reading of 5.0485 V.

| Board rail | Upper rail | Minimum L without an above-reference warning |
|---|---:|---:|
| 1.2 V | 1.212 V | 1.245 V |
| 1.8 V | 1.818 V | 1.854 V |
| 2.5 V | 2.525 V | 2.564 V |
| 3.3 V | 3.333 V | 3.376 V |
| 5 V | 5.050 V | 5.102 V (outside window) |

Name each affected physical pin and bind permission to the run, map, port, measurement
range, rail and mode. For example, “Header 19 (UO0), 3.3 V push-pull on a 1.80 V supply may inject
current or damage the input. Confirm for this run.” Cancel leaves it off. Confirmation replaces the
old 0.2 V rule. It never creates a reference or overrides a trip, an unknown absolute rating,
a Qwiic level restriction, or a missing sensing path. On sourced ports use only the measured target
feed for signal power. No higher board-rail override there.

Before arming check settled supplies and contact windows again. While running keep analog trips
continuous and repeat the pin scan at least every 10 ms, prioritizing the independent target-power
ADC at ≤100 µs intervals. Report the pin, expected band, observed range and time for a sustained
mismatch, such as 1.8 V high on a 3.3 V input expecting ≥2.31 V. Compare only known idle or driven
plateaux, label ambiguous activity unknown and never infer a short from a released low.
Inhibit on a changed reference outside the granted range, a new over-reference condition, stale
required data or unsafe mismatch. Require a fresh survey and permission. Never retune live.

**Selecting a supply.** Each pin has two supply nodes that never join. `VL` feeds the shifter and the pull-ups for 5 V
and below. `VH` feeds a separate drive and pull-up for the higher supplies. So 12 V or 24 V has no path to a 5 V part.

- **`VL`: one [TMUX1208](https://www.ti.com/lit/ds/symlink/tmux1208.pdf) per pin** picks a reference or a board rail. It
  breaks before it makes (TI SCDS389C §8.1.5), with at most 9 Ω at a 5 V ±10% supply (p6) and 30 mA absolute (p5). Its
  signal pins are limited to its supply + 0.5 V (p5), so run it from 5.32–5.48 V, above the 5.313 V trip, and keep that
  supply up [until its pins are empty](#power-loss). For a higher supply it stays disabled and `VL` stays discharged.
  The shifter's outputs are off with `VL` below 0.1 V (SCES934A p1).
- **`VH`: two shared high rails, `HA` and `HB`** (Robb, 2027-01-01). Each is connected once per run to `VTA`, `VTB`, 11.5
  V or 23 V, through back-to-back P-channel FETs on the board. Any pin can use either, so at most two high voltages exist
  in a run, and all modes of a run share them. Each pin has one P-channel FET and one Schottky diode per rail. The diodes
  stop a pin, or the higher rail, feeding the other rail. This is a future cell option only.
  Do not populate the rail feeds on the proposed ports.
- **A third Schottky at the contact.** Without it, a 5 V signal would charge the unused `VH` through the body diode of
  the drive FET, and load the line. With it, no contact voltage reaches `VH`. The low path needs no extra pair, because
  its series FET and the `VL` pull-up pairs already block the contact.
- **Discharge.** `VH` has no added capacitor, so keep it below 1 nF. Its own reference divider, rated for the highest
  supply, always discharges it and takes 2.0 ms from 25.45 V. `HA` and `HB` each have a 2.2 kΩ, 0.5 W resistor and a 60
  V FET to `GND_I`. With at most 1.2 µF that takes 10.5 ms, at a peak of 0.30 W. Each `VL`, with at most 1.2 µF, has a 1
  kΩ resistor and an N-channel FET, separate from the selector, and takes 2.9 ms from 5.31 V. Allow 10 ms for a pin and
  20 ms for a rail. A discharge switch opens before a source closes.
- **Change supply only with the cell off.** Open every source, wait, and measure both nodes below 0.5 V. Then turn off
  the reference and rail feeds, close the new source and ramp the feeds over about 10 ms. The ramp keeps the charging
  current inside the 30 mA limit. Contacts stay isolated until the supply has settled. Check again before the final
  confirmation. A selection that changes while armed is a fault.
- A source that is not selected sees only leakage.
- The receiver has one reference divider on each node. The supply code selects one after division, below 3.6 V, so the
  threshold moves with the **selected** supply.

**Every supply switch has enough gate drive at both ends of its range.** Gate figures are calculated. Limits are at
25 °C.

| Switch | Passes | Blocks | Gate drive | Candidate |
|---|---:|---:|---|---|
| `VL` pull-ups, three N-channel pairs | 0–5.31 V | 25.45 V | Gate on a 12 V ±5% rail: 6.1–12.9 V | [DMN65D8L](https://www.diodes.com/assets/Datasheets/DMN65D8L.pdf): 60 V, ±20 V gate, 4 Ω at 5 V (Diodes DS35923 Rev. 7-2 p2) |
| `VH` rail selects, drive and pull-up, single P-channel | 10.3–25.45 V | 25.45 V | Gate at half the supply: 5.1–12.9 V | [BSS84DW](https://www.diodes.com/assets/Datasheets/ds30204.pdf), two in one package: 50 V, 20 V gate, 10 Ω at 5 V (Diodes DS30204 Rev. 21-2 p2) |
| `HA` and `HB` sources, P-channel pairs on the board | 10.79–25.45 V | 25.45 V | The same | [DMP6110SVT](https://www.diodes.com/assets/Datasheets/DMP6110SVT.pdf): 60 V, ±20 V gate, 0.13 Ω at 4.5 V (Diodes DS37594 Rev. 2-2 p2) |

Off, an N-channel gate is at `GND_I` and a P-channel gate is at its source. The `VL` path adds at most 17 Ω to a
pull-up, so a 0.1% 2.2 kΩ resistor stays within 1% at 25 °C. Check it hot. The high sink and the drive's gate transistor
are N-channel, driven from 3.15 V logic. [BSS138DW](https://www.diodes.com/assets/Datasheets/ds30203.pdf) is specified
only at 10 V (Diodes DS30203 Rev. 16-2 p2), so choose a 50 V dual that is specified at 3 V or less, or raise the gate
voltage.

A [TPIC6C595](https://www.ti.com/lit/ds/symlink/tpic6c595.pdf) shift register could switch the rail selects and pull-ups
and hold their settings. Its outputs withstand 33 V (TI SLIS061D p4) and are off while its enable pin is high (p1), so
pull that pin up and let only the lock-out lower it. It needs 5 V logic inputs, high from 0.85 of its supply (p4).

**A contact above its supply** pushes current back through a `VL` pull-up that is on, until the too-high trip opens it. At
25.45 V that is 9.2 mA through 2.2 kΩ into 5.31 V. With at least 0.8 µF on `VL`, it rises 0.23 V in 20 µs, which stays
inside the selector's limit. The reference feeds block this current from the target.

### Power loss

The charge on `VL` stays on the selector's drain even with every source open. If the selector's supply fell from 5.32 V
to zero in 1 ms, a 5 V pin would pass the limit after 0.23 ms, even with a 2.2 kΩ discharge working throughout, and
would still hold 3.44 V at the end. So the selectors run from a rail of their own, `V_SEL`:

- **Hold-up.** A reverse block feeds at least 30 µF, counted after tolerance, DC bias and ageing. Only the selectors
  (2.7 µA each, p6), the discharge gates and a supervisor load it, with at most 1 mA while it holds up. 5.32–5.48 V is
  measured after the block.
- **Everything opens.** When the feed falls below 5.2 V ±1%, the supervisor, which also runs from `V_SEL`, disables
  every selector and opens the reference and rail feeds within 20 µs. Pull-downs hold them off after that.
- **Independent discharge.** The discharge gates are pulled up to `V_SEL` and held low by open-drain logic only while a
  cell may have a supply. Losing that logic's own supply therefore starts the discharge. Each of the seven selector
  sources, the two references after their feeds and the five low rails, has the same circuit with 100 Ω, 0.5 W and at
  most 10 µF. It empties in 2.5 ms.

Calculated this way, no selector pin is more than 0.40 V above `V_SEL` at any time, against the 0.5 V limit. That holds
for a last input that is removed abruptly or fades over as long as 1 s, and includes the 0.23 V lift above. It assumes
ideal switches.

### Connecting a contact

A supply ramp must not look like a fault. A 3.3 V I2C bus with its own 4.7 kΩ pull-ups idles at 3.284 V against the 940
kΩ divider. During a 10 ms ramp to 3.3 V that is above the too-high limit for 7.23 ms. So the supply and the contact are
switched separately:

1. **Supply.** Arming ramps the pin supplies. The sink, the series FET, all pull-ups, the `VH` drive and the module
   switches stay off. Keep the two port switches open until JOIN
   at 15 ms, when the supplies are stable. Only protected sensing may touch a contact before then. Neither trip can latch a fault.
2. **Check.** Allow 1 µs after JOIN for the switches to settle. Require both
   [gate returns](ports.md#detecting-a-stuck-switch) on within 2 µs of JOIN.
   Once settled with both returns on, require each contact voltage below its
   limit for 50 µs continuously. A voltage failure restarts only this timer.
   Neither the gate deadline nor the 25 ms deadline from signal arm moves.
3. **Connect.** Only then does `connect` latch. Pull-ups and receivers turn on and the trips become active,
   even before final drive confirmation. A contact trip now ends the run. Recovery of the level cannot
   reconnect the pins. If the check has not passed by 25 ms, hardware trips and main reports the pin.
4. **Disconnect.** Stop, request or fault clears `connect` first, so a bus that idles high while `VL` discharges is not
   a fault either.

In the cell-only calculation an idle bus at every supply connects after 15.05 ms without a fault.
Allow another 1 µs after JOIN for the two port switches before starting the 50 µs check. 24 V on a 3.3, 5 or 11.5 V
pin, and 5 V on a 1.8 V pin, never connect. 24 V that arrives later trips as before.

[`front_end_supply.py --check`](../hardware/sim/front_end_supply.py) repeats the arithmetic above, both of these
sequences and the historical comparison at the end. **No circuit simulation covers the supply switches yet.**

| Voltage | This proposal |
|---|---|
| 1.2–5 V logic | Only exposed cells, further limited by port, direction, supply, load and timing |
| 12 or 24 V signals | Cell study only. No protected port, refuse all such routes |
| Below 1.14 V, 5.3–10.8 V, above 25.2 V | Refused |
| Negative voltages, RS-232, RS-485, CAN | Module. Never on a pin cell |
| Fast 24 V push-pull, high-current drive such as GPIB, transformer and isolated interfaces | Module, later |

## Input thresholds and hysteresis

Fast-mode I2C needs input hysteresis of at least 0.05 × VDD, low levels up to 0.3 × VDD and high levels from 0.7 × VDD
([NXP UM10204 Rev 7.0](https://www.nxp.com/docs/en/user-guide/UM10204.pdf), Table 10). At 5.1 V that is 255 mV, and the
TLV3202's own 1.2 mV typical (TI SBOS561C pp5–6) is nowhere near it. A fixed feedback voltage would be too small at 5 V
or too large at 1.2 V.

**Move the reference, in proportion to the supply.** The comparator output switches one more resistor into the reference
divider, so the trip point is 0.54 of the supply while the input reads low and 0.46 while it reads high. With 470 kΩ
upper legs, the lower legs are 470 kΩ for the contact, 174 kΩ for the reference and 732 kΩ switched. Above 5 V they are
52.3, 26.7 and 150 kΩ. Use 0.1% resistors. Budget ±10 mV for the comparator: 6 mV maximum offset over temperature, about
2.5 mV from the 56 dB minimum common-mode rejection, and bias current (SBOS561C pp5–6).

Worst cases calculated by [`hardware/sim/pin_cell.py`](../hardware/sim/pin_cell.py):

| Pin supply | Lowest falling trip (≥ 0.3) | Highest rising trip (≤ 0.7) | Least hysteresis (≥ 0.05) |
|---|---:|---:|---:|
| 1.2 V | 0.531 V (0.443) | 0.670 V (0.558) | 0.096 V (0.080) |
| 1.8 V | 0.807 V (0.448) | 0.995 V (0.553) | 0.143 V (0.080) |
| 3.3 V | 1.496 V (0.453) | 1.808 V (0.548) | 0.263 V (0.080) |
| 5.0 V | 2.277 V (0.455) | 2.729 V (0.546) | 0.398 V (0.080) |
| 11.5 V | 5.164 V (0.449) | 6.296 V (0.548) | 0.885 V (0.077) |
| 23.0 V | 10.428 V (0.453) | 12.493 V (0.543) | 1.770 V (0.077) |

Figures in brackets are fractions of the pin's supply. The check also allows the 1% feed drop. It excludes noise and
dynamic error. Match the divider RC constants, counting input capacitance. The reference takes about 0.6 µs to settle
with 5 pF on its node, so confirm hysteresis at speed. Hold each divided node below 3.6 V with a low-leakage shunt clamp
to `GND_I`, and follow it with a [TMUX1511](https://www.ti.com/lit/ds/symlink/tmux1511.pdf), which allows 3.6 V
unpowered (SCDS390B pp4,6).

## Existing programs run unchanged

The user starts a run with a program and a **start setting** for the pins it uses. No program has to send a request.
SPI, JTAG and UART use fixed directions from the same [pin table](parts.md#every-signal-used-by-the-shipped-programs) as
the first board. I2C and SWDIO use the two-way mode below.

### Two-way pins without a direction signal

The emulator's output enable does not leave the chip, so the cell tells two kinds of low apart on the emulator pin:

- **The emulator pulls low.** Through an assumed 100 Ω, against 2.2 kΩ to `3V3_USB`, the pin falls to about 0.15 V. The
  detector, set at 0.34 V ±40 mV, turns on the contact's sink.
- **The target pulls low.** The cell returns a weak low through 430 Ω, which puts 0.50–0.59 V on the emulator pin. The
  emulator reads a low, below the FPGA's 0.8 V limit (ECP5 p57), but the detector does not see a drive. So the cell
  cannot hold itself low.

TI's [TCA9517](https://www.ti.com/lit/ds/symlink/tca9517.pdf) I2C buffer uses the same idea, with a low of about 0.5 V
that it does not take as an input (SCPS242D §9.3.3). Here is the [pinned I2C
program](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/8095fecfdb23d6aa564e96ae9c09ef3f31c05885/firmware/templates/i2c_txn.asm#L58-L82),
which uses `UIO2` for SCL and `UIO3` for SDA:

1. The user authorizes I2C on pins 18 and 19 with a supply and pull-ups. The main controller loads the program and stops
   the clock before its first instruction, as today. It installs the settings, arms, connects the pulls, checks that
   both lines idle high and confirms.
2. It starts the clock. Both pins are released, so they read high through their 2.2 kΩ. The program's poll of
   `UIO_IN[2]` sees SCL high.
3. For START the program drives SDA low. The pin falls below the detector and the sink pulls SDA low. SCL follows in the
   same way.
4. **Stretching.** The program releases SCL while the target holds it low. The comparator still reads low, so the pin
   rises only to 0.50–0.59 V. The sink turns off and the program keeps polling a low. When the target lets go, the
   contact rises, the weak low opens and the program sees a high.
5. **ACK.** The program releases SDA. The target pulls it low, the cell returns the weak low, and the program samples 0.

[The two-way ngspice study](../hardware/sim/pin_cell.py) keeps all 112 original 100 pF cases and
adds 288 Qwiic cases with 34.4 ns transport **in each direction**, 110 Ω sink path, 2,178 Ω pull with aiding leakage or
2,252 Ω with opposing leakage and 1% feed drop, ±24 µA contact leakage, ±30 µA at the emulator pad in the same slowing direction, 80 Ω target path including switches and the [UIO3 load](ports.md#loading-and-timing).
Use 46 pF on the emulator, 3.15/3.45 V, opposite 1% resistor corners, 0.30/0.38 V detector and
40/80 ns RC time constants on the ideal decisions. Count four forward sink transitions and six
returns, including the entire intervals between samples. No oscillation or self-hold in the sweep.
The deliberately bad 150 Ω **return** locks low both without the crossing and at 177 pF with it.

Each routed row is the worst of 32 cases. Times start with the stimulus. Drive and release at the contact
use 30% and 70%. Pad release (own low or end of stretch) uses 2 V and ACK uses 0.8 V.
During stretch and ACK require contact below 30%, forward sink off and weak low between the
detector and 0.8 V. This ideal model omits slew shaping, noise and divider settling.

| VTA | Total | Driven low | Returned low | Pad idle | Drive | Release | Pad release | Stretch ends | ACK |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3 V | 147 pF | 0.148 V | 0.586 V | 3.083 V | 136 ns | 527 ns | 562 ns | 446 ns | 155 ns |
| 3 V | 177 pF | 0.148 V | 0.586 V | 3.083 V | 140 ns | 609 ns | 612 ns | 500 ns | 157 ns |
| 3 V | 342 pF | 0.148 V | 0.586 V | 3.083 V | 164 ns | 1065 ns | 896 ns | 788 ns | 165 ns |
| 3.3 V | 147 pF | 0.163 V | 0.586 V | 3.083 V | 136 ns | 525 ns | 560 ns | 446 ns | 155 ns |
| 3.3 V | 177 pF | 0.163 V | 0.586 V | 3.083 V | 140 ns | 608 ns | 612 ns | 498 ns | 157 ns |
| 3.3 V | 342 pF | 0.163 V | 0.586 V | 3.083 V | 164 ns | 1062 ns | 894 ns | 786 ns | 165 ns |
| 3.6 V | 147 pF | 0.177 V | 0.586 V | 3.083 V | 136 ns | 524 ns | 560 ns | 446 ns | 155 ns |
| 3.6 V | 177 pF | 0.177 V | 0.586 V | 3.083 V | 140 ns | 606 ns | 612 ns | 498 ns | 157 ns |
| 3.6 V | 342 pF | 0.177 V | 0.586 V | 3.083 V | 164 ns | 1059 ns | 894 ns | 784 ns | 165 ns |

The local pull-up has reverse blocking to prevent a separately powered adapter feeding the host.
Verify real low levels at 1.5 mA. On SWDIO a driven high on the emulator also releases the
remote sink. A returned low against that high is limited by 430 Ω (≤8.2 mA). The target must
wait through turnaround. Never enable a strong return driver in this mode.

### Speed of each protocol

Use [ports.py](../hardware/sim/ports.py) for the routed estimates. The 102 ns estimate at 70 pF
omitted the crossings and switches. Adding the switches and two propagation delays gave 175 ns
at 177 pF. Neither includes the following timing allowances. All rates below are estimated
ceilings for a qualifying image and target with equal nominal signal and reference voltages.
For intermediate or mixed levels recheck loaded thresholds, RC and part timing before granting.
Do not interpolate a clock from the table. Loaded levels, drive strength and the power budget
must independently pass. Use the exact integer divider, rounding rates here only for display.

- [ISO7763F, SLLSER1H p20](https://www.ti.com/lit/ds/symlink/iso7761.pdf#page=20) gives 6–18.5 ns,
  5.9 ns pulse distortion, 4.4 ns same-package skew and 5 ns matched part skew. Budget
  `C = 18.5 + 5.9 + 10 = 34.4 ns` for **each** crossing and route. Add `A = 18.5 − 6 + 5.9 = 18.4 ns`
  once for differential uncertainty across unmatched paths. The 10 ns includes local gating and
  FPGA I/O. Constrain and measure it. Cap isolator output load at the 15 pF test load with local buffers.
- With 35 pF external, UIO3 is 177 pF, UIO2 and UIO1 are 161 pF, UO0 is 129 pF and UI1 is 113 pF.
  Charge through 230 Ω plus two 15 Ω channels. Include 1% feed drop. Use `E = −ln(1 − 0.7/0.99) × 260 Ω × total C` for the edge.
  Use [SCES934A p13](https://www.ti.com/lit/ds/symlink/sn74lxc1t45.pdf#page=13) at 85 °C for
  send/receive (57/34, 18/16, 14/13, 13/13, 12/12 ns in table order).
  Allow 20 ns for the target **including driving its loaded reply**, 3 ns receiver RC, 2 ns pad,
  10 ns capture and 5 ns flight. Require a fitted load test. Apply the [steady shifter
  budget](#joined-contact-and-short-detection) and verify VOL before considering any 1.2 V
  I2C load needing 2 mA through 110 Ω.
- SPI round trip is `2C + A + send + E(SCLK) + 20 + 3 + receive + 2 + 10 + 5`.
  Even send-only needs setup `send + E(UIO3) + 10 + A + 20 + 5`.
- [JTAG](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/8095fecfdb23d6aa564e96ae9c09ef3f31c05885/firmware/asm/jtag_probe.asm#L43-L55)
  has four cycles for TDO but only one for TMS/TDI setup and one high. Use the slower of Arm UIO2
  and Pmod UIO3 for TCK. Require target high/hold needs ≤20 ns. Add 5.9 ns distortion and 10 ns logic variation to the
  monitor dwell when sizing the shortest pulse. Choose the fastest integer division of 150 MHz leaving 5% of each interval.
  This rejects 5 MHz SPI even send-only and 10 MHz HUB75 (50 ns half-period). SD requires separate
  checks for chip select, startup and image size. No wide card timing follows from a cell test.
- Header UART allows 10% of a bit for the larger of transmit and receive plus A.
  The 1 Mbaud proposal misses 100 ns even at 5 V. The lower ceiling assumes matched endpoint
  rates and an image clockable at that rate.

#### Header UART startup

Use a fixed, one-way map per image. For receive connect pin 21 to UI1 and leave TX
disconnected through all UO result writes. For transmit use UO0 → cell UO0 → pin 19 only.
Require the mark setting in the locked image profile. A direct route is unsafe because
the [core resets UO0 low](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/8095fecfdb23d6aa564e96ae9c09ef3f31c05885/rtl/protocol_core.v#L618-L633).
The [50-cycle transmitter](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/8095fecfdb23d6aa564e96ae9c09ef3f31c05885/firmware/asm/uart_tx.asm#L52-L65)
writes its first high on instruction two, 260 cycles before START.

1. A peer listening before `connect` must provide its own idle bias. Count it in the load.
   From `connect`, pull TX high through 4.7 kΩ and require the same 50 µs continuous idle
   and load checks as SPI select. Require reset-low UO0 and TX high before confirmation.
   **Refuse 1.2 V TX** for the same pull-current conflict as CS. Only RX qualifies there.
2. At confirmation enable a high (mark) command in the router. Check TX still high, then
   start the clock. Hold mark regardless of the pause or the initial low. Only a high UO0
   observed with drive enabled can set the pass latch. Switch to UO0 while both are high.
   Compare readback to the actual gated command. Keep this gate in the 10 ns logic budget.
   If the high never comes, keep mark until stop or fault. Loss of drive opens the output
   and clears the latch, including on reset or load.
3. The [startup model](../hardware/sim/routed_front_end.py) replays the three pinned TX
   images' logic levels through the first stop bit. At 25 MHz and 500 kbaud, with a 4 µs pause and
   first clock edge half a cycle later, UO0 rises at 4.10 µs and START falls at 14.50 µs.
   With direct UO0, a receiver triggered at confirmation samples **0x3E** with a valid
   stop. With the mark latch its first falling edge is START and it gets **0x5A**.
   These are ideal logic times. Verify glitch-free handoff and loaded levels on a fixture.

#### SPI on Pmod or Header

The [pinned programs](../firmware/emulator.sha) execute both
bursts with the same core divider. Budget MOSI setup and hold against the shorter half
period, two cycles for the first burst and five for the second. Count MISO time from
the peripheral's launch edge to the emulator's IN instruction.

| Modes | Launch | First burst, 4 cycles/bit | Second burst, 10 cycles/bit |
|---|---|---|---|
| [0](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/8095fecfdb23d6aa564e96ae9c09ef3f31c05885/firmware/asm/spi_mode0.asm#L115-L125) and [2](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/8095fecfdb23d6aa564e96ae9c09ef3f31c05885/firmware/asm/spi_mode2.asm#L175-L195) | Previous trailing edge, first bit preloaded at CS | 2 + 1 = 3 cycles, discarded | 5 + 1 = 6 cycles, kept |
| [1](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/8095fecfdb23d6aa564e96ae9c09ef3f31c05885/firmware/asm/spi_mode1.asm#L115-L124) and [3](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/8095fecfdb23d6aa564e96ae9c09ef3f31c05885/firmware/asm/spi_mode3.asm#L175-L197) | Leading edge | 1 cycle, discarded | 4 cycles, kept |

At 3.3 V and divider 17, the 2.206 MHz first burst in modes 1/3 offers just 113.3 ns
against 209.7 ns required, **96.4 ns short**. Never use the first burst for replies.
The program overwrites those samples. Only the second burst assembles a byte for UO.
Require a target that accepts the first write at the higher rate and meets CS timing
including first-bit preload. At divider 14 the 186.7 ns shortest half-period leaves
10.8 ns beyond the 175.9 ns dwell budget. The second burst has at least 373.3 ns for MISO.

**SPI startup.** The [pinned programs](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/8095fecfdb23d6aa564e96ae9c09ef3f31c05885/firmware/asm/spi_mode2.asm#L76-L81)
leave CS, MOSI and SCLK as inputs until their fourth instruction. They write the idle image first,
then enable the pads at least 13 cycles before the first select. No output enable crosses the barrier, so the
board must hold those pads at the **same** levels until then:

| Modes | CS, UIO0 | MOSI, UIO1 | SCLK, UIO3 |
|---|---|---|---|
| 0 and 1 | High | Low | Low |
| 2 and 3 | High | Low | **High** |

- **Pads.** Hold high with the existing gated 2.2 kΩ pull-up, low with a gated 10 kΩ pull-down on the
  computer side. After the survey and loading, with every contact open, the main RP sets them from the
  locked grant. They stay set for the whole run. Budget 30 µA per pad, including 10 µA into the isolator
  ([SLLSER1H p15](https://www.ti.com/lit/ds/symlink/iso7761.pdf#page=15)). At 3.15 V and worst
  1% resistors that gives 0.98 and 0.10 of the supply, against limits of 0.7 and 0.3 (p7). Driving
  against a high hold takes up to 1.6 mA, as on a two-way pad. Include it in the pad load test.
- **Contacts.** CS must already read high at the contact before confirmation. From `connect` use
  a 4.7 kΩ ±1% cell pull at 1.8 V and above. Check 70% high with 1% feed drop, two 15 Ω switches
  and 24 µA opposing leakage. Check low current at zero volts with minimum pull resistance.
  Include any target pull in the same load budget.
- **Refuse 1.2 V SPI.** Even an ideal passive target pull needs at most
  `0.30 × 1.2 V / 24 µA = 15 kΩ` to hold CS high. At the highest valid low it still draws
  `0.70 × 1.2 V / 15 kΩ = 56 µA`, above the **45 µA** allowance. A stronger pull draws
  more. Changing the clock cannot fix this. The 275 ns reply estimate is for comparison only.
- **Handoff.** With the clock stopped, require every held pad and the CS contact at the
  granted level for 50 µs continuously starting no earlier than `connect`. A mismatch restarts
  this timer. Confirm on a later rising edge, read CS high and SCLK
  at the selected polarity at the contacts, and only then start the clock. The program's first driven
  levels equal the held ones, so neither contact moves until it selects the target.

The [startup check](../hardware/sim/routed_front_end.py) walks all four modes from confirmation through
the fourth instruction with both lane orders. Without holds, mode 2 selects the target and can clock it as SCLK
rises before CS. A single hold or the wrong polarity also fails. This is a logic check. Measure both
lines on a fixture from power-up to the first select. The route validator refuses **any** fixed `UIO` send
without a hold. Refuse a program whose idle levels are unknown. A `UIO` direction strobe needs a low
hold, which selects receive.

#### Routed timing estimates

SPI entries show **first MHz / setup spare ns**, then **second MHz / reply spare ns**
for modes 0/2 and 1/3 respectively. JTAG gives **core MHz / setup, reply spare ns** and
UART gives **Mbaud / spare ns**. Only the 3.3 V row uses the faster monitor.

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

**SWD on Arm debug.** Use 2.2 kΩ, no external pull, the same switch/leakage model as I2C
from **zero** and 177 pF on SWDIO. Assume detector or sense including conditioning ≤80 ns.

On the emulator pad use the [two-way model](#two-way-pins-without-a-direction-signal).
Sweep 3.15 and 3.45 V with independent ±1% corners on the 2.2 kΩ pull and 430 Ω return.
The [30 µA pad allowance](#spi-on-pmod-or-header) covers every emulator pad, so apply it here
in either direction. Sinking slows the rise. The pad then settles at
`V = 3.15 − 30 µA × 2222 Ω = 3.0833 V`. The slowest rise starts at
`V × 426.7 / (2222 + 426.7) = 0.4967 V`, including the
1 Ω return switch. After it opens, the pad takes
`2222 Ω × 46 pF × ln((V − 0.4967)/(V − 2))` to reach 2 V.
For the fall to 0.8 V use the parallel resistance and the weak low as the
final voltage. That same network bounds release of the local detector from zero to 0.38 V
with the weak sink still on. Across all sixteen corners the maxima give the shared allowance
below, rounded up to 0.01 ns.

SWD pad rise 88.955 ns, fall 43.634 ns, detector 23.847 ns, allow 88.96 ns.
Use `R = 88.96 + 80 + C + 5 + A` to release a low. Data setup costs R plus
the slower of pull-up rise to 70% or 175 ns fall and 20 ns setup. ACK costs
`2C + send + E(UIO2) + 20 + 80 + 88.96 + 10 + 5 + A`. Check all of these deadlines.

| Image | Data setup | Turn release to SWCLK | SWCLK to ACK sample | Return to reclaim | Request / reset cycles |
|---|---:|---:|---:|---:|---:|
| [Fixed probe](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/8095fecfdb23d6aa564e96ae9c09ef3f31c05885/firmware/asm/swd_probe.asm#L195-L206) | 2 | 1 | 2 | 3 | 9 / 4 |
| [Host transaction](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/8095fecfdb23d6aa564e96ae9c09ef3f31c05885/firmware/templates/swd_txn.asm#L143-L216) | 1 (write parity) | 2 | 5 | 3 | 16 / 4 |

Require R before the turnaround rise and allow the entire ACK budget for target release before
reclaim. Check the target's peak SWCLK against reset, including one-cycle highs. At 3.3 V the
probe's 400 ns cycle misses the host parity deadline by 353 ns. At a 1.782 V reading the Host needs
768.48 ns for setup. With 5% reserved, divider 121 gives only 766.333 ns, so use
divider 122 (772.667 ns usable). Slowing the clock cannot fix
the [strict-target connection failure](../firmware/README.md#known-limits).

| Supply | Image | Setup / ACK ns | Core MHz | Request MHz | Reset MHz | Spare setup / ACK / worst turn ns |
|---|---|---:|---:|---:|---:|---:|
| 1.2 V | Probe | 785 / 400 | 2.419 | 0.269 | 0.605 | 42 / 427 / 187 |
| 1.2 V | Host | 785 / 400 | 1.210 | 0.076 | 0.302 | 42 / 3734 / 1427 |
| 1.8 V | Probe | 768 / 361 | 2.459 | 0.273 | 0.615 | 45 / 453 / 180 |
| 1.8 V | Host | 768 / 361 | 1.230 | 0.077 | 0.307 | 45 / 3706 / 1400 |
| 2.5 V | Probe | 759 / 357 | 2.500 | 0.278 | 0.625 | 41 / 443 / 173 |
| 2.5 V | Host | 759 / 357 | 1.250 | 0.078 | 0.312 | 41 / 3643 / 1373 |
| 3.3 V | Probe | 753 / 356 | 2.500 | 0.278 | 0.625 | 47 / 444 / 173 |
| 3.3 V | Host | 753 / 356 | 1.261 | 0.079 | 0.315 | 40 / 3611 / 1360 |
| 5 V | Probe | 747 / 355 | 2.542 | 0.282 | 0.636 | 39 / 432 / 167 |
| 5 V | Host | 747 / 355 | 1.271 | 0.079 | 0.318 | 39 / 3579 / 1347 |
| 1.2 V board | Probe | 897 / 409 | 2.113 | 0.235 | 0.528 | 49 / 537 / 247 |
| 1.2 V board | Host | 897 / 409 | 1.056 | 0.066 | 0.264 | 49 / 4324 / 1667 |
| 1.8 V board | Probe | 813 / 365 | 2.308 | 0.256 | 0.577 | 53 / 502 / 207 |
| 1.8 V board | Host | 813 / 365 | 1.163 | 0.073 | 0.291 | 47 / 3935 / 1493 |
| 2.5 V board | Probe | 798 / 360 | 2.381 | 0.265 | 0.595 | 42 / 480 / 193 |
| 2.5 V board | Host | 798 / 360 | 1.190 | 0.074 | 0.298 | 42 / 3840 / 1453 |
| 3.3 V board | Probe | 788 / 359 | 2.381 | 0.265 | 0.595 | 52 / 481 / 193 |
| 3.3 V board | Host | 788 / 359 | 1.200 | 0.075 | 0.300 | 45 / 3808 / 1440 |
| 5 V board | Probe | 778 / 358 | 2.419 | 0.269 | 0.605 | 48 / 469 / 187 |
| 5 V board | Host | 778 / 358 | 1.220 | 0.076 | 0.305 | 42 / 3742 / 1413 |

**Followed or board supply.** A row with a plain voltage is for a followed reference, which loses only
the 1% feed drop. Leakage costs most at the lowest actual voltage, `(reading − 0.026)/1.005`.
A "board" row is for the independent board rail. That rail can be 1% low before the feed drop, while
the target sits at its highest actual voltage, `(reading + 0.026)/0.995`. Highs must reach 70% of that.

Every row covers only this window of reference readings:

| Supply | Lowest reading | Highest reading |
|---|---:|---:|
| 1.2 V | 1.232 V | 1.257 V |
| 1.8 V | 1.782 V | 1.818 V |
| 2.5 V | 2.475 V | 2.525 V |
| 3.3 V | 3.267 V | 3.333 V |
| 5 V | 4.950 V | 5.048 V |

At 3.3 V the board rail leaves `3.3 × 0.99 × 0.99 = 3.234 V` against a target of up to 3.376 V. The rise takes
541.66 ns and setup 788.42 ns, so the Host needs divider 125 and the Probe 63.
**Size the clock from the window locked in the grant.** If that window reaches outside the table, do not use the row.
Recalculate with `swd_divider` in [ports.py](../hardware/sim/ports.py), and refuse the other protocols until they are
recalculated too. The nominal voltage alone cannot select a divider.
The I²C and I²S figures in this document are for a followed reference only. Refuse them on a board rail until calculated.

**I²S, CAN and Ethernet.** The [Pmod adapter](ports.md#3-wire-audio-adapter) at 3.3 V
has 160 ns half-cycles. Subtract A, 10 ns logic, 13 ns send, 5 ns flight and the relevant edge.
That leaves 62 ns setup and 57 ns hold, 54 and 49 ns above the assumed 8 ns requirement.
**Refuse 3.125 MHz BCLK.** Distortion can shorten a pulse to 144.1 ns, below 160 ns.
Dividing the core by 4 instead of 3 gives 197.4 ns after distortion, but 2.344 MHz BCLK
and 36.62 kHz frames would need separate PLL and sample-rate qualification.

For [CAN](#the-first-module-classic-can) at 125 kbit/s replace the [card sheet's](cards/can.md)
67 ns crossing estimate with 2C + A and two 10 ns M1 paths, 107.2 ns in all. Allow 50 ns
for the gate, 85 ns for TXD rise, 175 ns TXD→RXD
([SLLSES7D §7.8 p12](https://www.ti.com/lit/ds/symlink/tcan1042h.pdf#page=12),
60 Ω, 100 pF bus and 15 pF RXD), 50 ns for the short cable and settled contacts,
300 ns for RXD/2 settling, 55 ns comparator and 50 ns return and capture.
Total 872.2 ns, 127.8 ns inside the 1 µs loop budget. With 100 ns for both banks
and wiring plus 2 × 50 ns cable the loop takes 1022.2 ns. Refuse that path.
Relay operation is outside the frame.
[10BASE-T TX](ports.md#drive-and-clock) has only 27.5 ns of each 50 ns half bit left after
estimated skew. Neither this nor the amplitude estimate qualifies a receiver.

### I2C pull-ups

Use `VL`, the selected pin supply, for the pull-ups and threshold. Allow 10 mA from a followed reference, including both
lows.

- **Pull-ups off** opens all three resistor branches, each with a back-to-back FET pair. There is no path to the
  emulator's pull-ups. The line still sees the 940 kΩ divider (5.6 µA at 5.31 V), switch and FET leakage, ESD parts and
  capacitance. Budget 10 µA total instrument current per line and 35 pF for the cell, sensing, protection and local routing before the port branches. Check both over voltage and
  temperature.
- **Sink edges.** Without slew control, 80 Ω into 100 pF would fall in about 7 ns (0.8473 RC), too fast at 5 V. Target
  30–100 ns and check against the Fast-mode limits of 20 × (VDD / 5.5 V) ns to 250 ns across the declared loads (UM10204
  Table 10).

The user supplies bounds on each existing pull-up to the same rail, including tolerance, bus capacitance and device sink
capability. Explicitly declare an absent pull-up as open. Refuse unknown loads or foreign pull-up rails. A high idle
line alone gives no resistance estimate. For **auto**, test off, medium, then strong separately on each wire, taking the
weakest passing choice that the user permits. Budget ±1% including switch and VL selector resistance. Apply the same checks to a fixed
choice. Never probe with an extra pull-up before permission.

1. Combine the existing and selected resistances in parallel. At the lowest resistance require `Vmax / Rmin + 20 µA`
   within the weakest sink rating. Cap this at 2 mA through 2 V and 3 mA above. Allow 20 µA total leakage in either
   direction, including the target. Reject off with no pull-up.
2. With the highest resistance and total capacitance check the rise from 30% to 70%. The ideal time is `0.8473 R C`.
   With leakage use `x = 0.99 − 20 µA × R / Vmin` for the final high as a fraction of the rail. Require `x > 0.7` and `R
   C ln((x − 0.3)/(x − 0.7)) ≤ 300 ns`. Check the 20 ns minimum rise at minimum R and C with leakage aiding the pull-up.
   Verify both edges, spike filtering and sample timing on the fitted bus.
3. Cell-only comparison with conservative 1.70–5.40 V corners and 100 pF total, no external resistors. At 4,747 Ω the estimate is 473
   ns. At 2,222 Ω it is 205 ns. The latter draws at most 2.50 mA at 5.4 V and 0.94 mA at 2 V with 2,178 Ω. Select 2.2
   kΩ. With existing 4.7 kΩ ±1% and 60 pF, off gives 284 ns. Adding 2.2 kΩ would exceed 3 mA at the high corner.

[NXP UM10204 Rev 7.0](https://www.nxp.com/docs/en/user-guide/UM10204.pdf), Tables 10–11 and §7.1, gives the Fast-mode
levels, 0.4 V at 3 mA above 2 V or 0.2 × supply at 2 mA below or at 2 V, and the rise-time model. This is a per-bus
estimate. The whole probe's capacitance includes more than a single I2C pin.

**Routed Qwiic.** Include both switches, idle branches and 4 µA extra bleed.
[The rise calculation](ports.md#loading-and-timing) gives 299.4 ns at 5 pF external,
301.5 ns at 6 pF (reject Fast-mode), 697 ns at 200 pF (303 ns Standard-mode margin).
The 35 pF comparison thus also fails Fast-mode with this pull. Even at 5 pF the
[polling template](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/8095fecfdb23d6aa564e96ae9c09ef3f31c05885/firmware/templates/i2c_txn.asm#L99-L145)
at 50 MHz leaves only 100 ns beyond the 1.3 µs minimum low (70 cycles). That misses the
200 ns fall/detection allowance. **Do not grant 400 kHz** from the rise result alone.

**Refuse `i2c_txn.asm` on Qwiic even at a 10 MHz core with 200 pF outside.** Allow
1.3 µs for either release and 0.2 µs for either low, including the routed delay.
Minimum bit intervals of 70 and 55 cycles give 6.8 µs low and 4.2 µs high, 2.1 and
0.2 µs over Standard minima. Sampling at least 28 cycles after reading SCL leaves
2.6 µs after the return allowance for a target already asserting ACK. Those intervals
alone suggest 80 kHz. Two other checks fail.

- **Data hold.** The [transmit OUT](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/8095fecfdb23d6aa564e96ae9c09ef3f31c05885/firmware/templates/i2c_txn.asm#L103-L125)
  changes SDA and drops SCL together. [UM10204 rev. 7.0, Table 11 notes 1–2 and
  Figure 38, pp44–45](https://www.nxp.com/docs/en/user-guide/UM10204.pdf#page=44)
  requires SCL below 30% before SDA leaves its valid band. Pair the two independent
  transients at each of the 288 routed corners, using identical command times and
  external loads of 5, 35 and 200 pF per wire. Subtract UIO2's fall to 30% from
  the earlier UIO3 transition into the band (fall through 70% or rise through 30%).
  The simulated hold is **-32 to -12 ns** even without adverse skew. For example at
  3.3 V and 200 pF outside, SDA (342 pF) can cross at about 126 ns while SCL (326 pF)
  reaches low at about 158 ns. Slowing the core leaves this simultaneous write intact.
- **Repeated START.** From the [successful SCL read to the SDA command](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/8095fecfdb23d6aa564e96ae9c09ef3f31c05885/firmware/templates/i2c_txn.asm#L165-L179)
  allow 34 cycles, or 3.4 µs. Model the first possible read at the SCL pad's 2 V crossing.
  Add SDA's delay to 70% falling and the signed difference between that read and
  SCL's 70% rising crossing at the contact. Repeated START setup is **3293 to 3583 ns**,
  below the 4700 ns Standard minimum. Even adding a full three-cycle polling interval
  leaves the best case about 0.81 µs short.

Require separate, timed data changes and a verified repeated START interval before
reconsidering this image. Check START, STOP, data valid time, spike suppression,
unequal loads and worst differential skew for each image. Fixed-clock images cannot
wait for stretching. No Qwiic rate is granted here.

## Module connector

M1 carries **all 24 emulator signals**, so a wide interface such as GPIB is not ruled out. Its signals are 3.3 V logic
only. A module's bus voltages stay on the module and its own target contacts. The [adapter cards](cards/README.md#mating-faces) now number these
positions and add the M2 companion for interlocks and target power. The [48-position
estimate](protocols.md#module-connector) in the program table was a first sizing. This version has 60, mainly for the
5 V and 24 V supplies, more ground returns and a separate setup link.

| Contacts | Count | Use |
|---|---:|---|
| `UI0–7`, `UO0–7`, `UIO0–7` | 24 | Routed at 3.3 V, through one FET switch for each signal |
| `GND_I` | 16 | One beside every two signals, and four for the supplies |
| `3V3_I` | 2 | 100 mA total, current limited |
| `5V_M` | 2 | 5 V ±5%, 0.5 A total. Needs the DC input |
| `24V_M` | 2 | From the DC input, 0.25 A total |
| `MOD_CS`, `SCK`, `MOSI`, `MISO` | 4 | Setup from the I/O controller. Idle while armed |
| `ID_SDA`, `ID_SCL` | 2 | Identity memory |
| `PRESENT` loop | 2 | One contact at each end, so a tilted module reads absent |
| `EN` | 1 | Both bank selects, VALID and `connect`. Low disables the module |
| `DRIVE` | 1 | High only after final confirmation |
| `MOD_OK` | 1 | Pulled low on the board. A sourcing card can assert it only [after power verification](cards/power.md#target-branch) |
| `MOD_V` | 1 | A module voltage, scaled and buffered to stay below 3 V. The I/O controller measures it |
| Reserved | 2 | Open, between `24V_M` and the rest |
| **Total** | **60** | |

[SN74CBTLV3125](https://www.ti.com/lit/ds/symlink/sn74cbtlv3125.pdf) switches have four separate enables, pass both
directions without a direction signal, and at a 3 V supply are at most 7 Ω near ground and 15 Ω at 2.4 V (TI SCDS037K
p5, −40 to 85 °C). Unpowered they leak at most 10 µA (p5). A pin's destination bit closes its module switch and keeps
its cell off, or the reverse. The lock-out opens all of them.

- **Identity.** The write-protected memory holds module type, revision, signal map and a CRC. A hard-wired code on each
  fitted block is checked against it. Continuity-test the module at assembly, because neither record proves the right
  part was soldered. Check both at boot and before each selection. Reject unknown revisions, mismatches and missing
  modules.
- **Module supplies.** `5V_M` and `24V_M` each have a switch and a current limit. Both are off until the identity is
  checked, DC is good, the budget passes and the user grants that supply. They power the card. A card that passes power to a target, such as USB-A,
  must follow the [target power rules](#power-for-the-target).
- **No live insertion.** Loss of `PRESENT` is a fault.
- **Signals used inside a transfer stay direct,** including a data bus's direction. Slow ones, such as interface clear,
  may be module settings, changed only while disarmed. The [GPIB card](cards/gpib.md) uses 12 of 24
  signals for the addressed talker. It needs DC for relay coils on `5V_M` and local 5 V from `24V_M` for drivers.

Keep both reserved M1 positions open. Add [keyed M2](ports.md#socket-interlock) with 24 positions.
1–12 carry independent bank permits and feedback, the second presence loop, physical type and returns.
Only the PS/2 and USB-A builds populate 13–24 for protected X, two independent power switches and
feedback, Kelvin sense and continuity. **Never** use M1 rails as target power. Require both presence
loops, physical type, ID, revision, rail request, current budget and locked user permission. Initially
allow only limited ID power from 3V3_I. Missing or mismatched sensing keeps power and drivers off.
Gate all M1 paths with the locked port, both banks and VALID. Require confirmed socket gates as
well as DRIVE to transmit. Check the [numbered contacts](cards/README.md#mating-faces)
and [per-card reservations](cards/power.md) including actual coil and bias loads.

### Who owns each signal

| Phase | `UI0–7` | `UO0–7` and `UIO7` | `UIO0–6` | Request decoder |
|---|---|---|---|---|
| Reset and load | Main controller only | Checksums to the main controller. Cells and module off | Cells and module off | Held in reset |
| Stopped, being set up | Main controller, held low | Cells and module off | Cells and module off | Held in reset |
| **Fixed run** | Cell or module for each pin. Unused ones low | Cell, module or results | Cell or module | **Held in reset for the whole run** |
| **Requesting run,** transfer | The same, except `UI4` READY and `UI3` ERROR | The same | `UIO4–6` are the request port, with their cells and module switches forced off. The rest as before | Listens to `UIO4–6` only |
| **Requesting run,** request | READY low, all bus inputs held | All drive blocked | Port only | Decodes one frame |

The grant chooses fixed or requesting. INSTALL sends it as the run type, the main controller reads it back, and hardware
latches it with the grant until the next reset. So **the request port and a bus never share a pin in the same run,** and
bus activity cannot start a setup. Existing programs and modules that need all 24 signals use a fixed run. To change
their settings, stop and start a new run. Only a new program that changes buses on its own gives up `UIO4–6`, `UI3` and
`UI4`.

A bus can hold `UI7` high during a run. Once the program runs, the emulator ignores program mode until the next reset
([`protocol_program_memory.v`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/8095fecfdb23d6aa564e96ae9c09ef3f31c05885/src/protocol_program_memory.v#L28-L30)).
The lock-out therefore takes "loading" from the main controller's side of the input switch. `UO0–7` and `UIO7` cannot
carry results while a module uses them, so the grant turns result capture off for such a run.

## The first module: Classic CAN

Use the [CAN sheet](cards/can.md) with two independent signal banks, a termination
relay, switched 5 V coils and the [routed loop budget](#speed-of-each-protocol).

The shipped
[`can_2a.asm`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/8095fecfdb23d6aa564e96ae9c09ef3f31c05885/firmware/asm/can_2a.asm)
sends on `UO0` (low is dominant), reads `UI0` and runs at 125 kbit/s from 50 MHz. It needs a fixed run with `UO0` and
`UI0` sent to the module and every other cell off. It also uses the `UIO` direction register as a counter, so its `UIO`
pins move and must stay disconnected.

`UO0` resets low, which would hold the bus dominant. On the module, a latch keeps TXD recessive until it has seen `UO0`
high after `DRIVE`. The program sets `UO0` high in its second instruction.

C1 contacts are 1 target 5 V, 2 `GND_I`, 3 CANH, 4 CANL, in a keyed connector that does not fit a logic connector. Never route CANH or
CANL to a logic part.

Power a [TCAN1042H](https://www.ti.com/lit/ds/symlink/tcan1042h.pdf) (5 V only) from C1's protected rail `VC`. The
module sends half of `VC` to `MOD_V`, and the main controller admits 4.85–5.15 V at setup. Require a 100 mA target
allowance including sensing and pull-ups. TI SLLSES7D pp8–9 specifies 4.5–5.5 V operation and at most 80 mA dominant
into 50 Ω under the stated test. The budget excludes shorts. Trip the feed on overcurrent.

- Pull STB and TXD up to `VC` locally. Separate open-drain gates must actively pull STB low for normal mode and TXD low
  for dominant. Idle is recessive. Their low/high input limits are 0.8/2 V. RXD gives ≤0.4 V low or ≥4 V high at 2 mA.
  Divide by two with 10 kΩ per leg, disconnect through a TMUX1511 and compare against 1.1 V on the instrument side to
  drive `UI0`. See pp9–10, Tables 9-4 and 9-5.
- Define `d = CANH − CANL`. Restrict each bus pin to −5…+10 V relative to GND_I on this bench. Within ±20 V common mode
  the normal receiver reports recessive for d ≤0.5 V and dominant for d ≥0.9 V. Treat the gap as indeterminate (p11). At
  the driver, dominant d is 1.5–3 V into 50–65 Ω, CANH 2.75–4.5 V and CANL 0.5–2.25 V. Recessive d is −120…+12 mV into
  60 Ω (p10, DC test loads).
- Two independent normally open two-pole relay banks each break both wires. A third relay adds 120 Ω ±1% across the pair behind it only
  for an explicitly permitted end node. Use off at a tap, two end resistors total (60 Ω nominal in parallel, p27). No
  external pulls or idle bias. Use a private, quiescent test bus that tolerates losing the termination on a fault.
  Confirm termination count with power off before granting the mode.
- Candidate [Omron G6K-2F DC5](https://components.omron.com/us-en/system/files/2026-05/datasheet_pdf/K106-E1.pdf)
  non-latching relays (K106-E1-16 p3) have 100 mΩ initial contact resistance maximum and 3 ms maximum operate and
  release times under test conditions. Use switched 5V_M for all coils. Even 0.4 Ω total in series with 60 Ω costs about 10 mV at 1.5 V. Budget 10 ms per
  change including bounce and coil clamp effects. Verify with the actual drivers. Drop TXD drive and force standby
  electronically on a fault, before waiting for contacts to open.
- A [TLV6700](https://www.ti.com/lit/ds/symlink/tlv6700.pdf) on the module checks `VC` and feeds `MOD_OK`. With UV and
  OV ratios of 11.75 and 13.50, its lowest falling trip is 4.533 V and its highest rising trip 5.471 V (thresholds from
  SNVSAV2B pp5–6, ±0.3% ratio error, rounded outwards). Sense overvoltage before the feed drop and undervoltage after
  it.

## USB and power

### Starting on default current

Use the [USB-C and DC protection](ports.md#power-inputs). Keep detection and an indicator upstream
within 25 mA. A [TUSB320LAI](https://www.ti.com/lit/ds/symlink/tusb320lai.pdf) in sink GPIO mode
reports the offer (SLLSEQ8D pp11–12). Assume default current until configured and explicitly allowed
500 mA. Reserve 100 mA total at attach ([USB 2.0](https://www.usb.org/document-library/usb-20-specification)
§7.2.1.4 p174 and Table 7-7 p178). With **either** offer, DC present or absent, start only
the main RP, flash and USB clock behind a 70–75 mA soft limit. Require ≥4.30 V after protection at
4.40 V attach, a host buck valid there, 80% efficiency and ≤50 mA peak at 3.45 V. Input margin
is `4.30 × 0.070 − 3.45 × 0.050 / 0.80 = 85 mW`. Leave the emulator, isolators, secondary converter,
card rails and outputs off. If this fails, refuse to start even with DC. Verify enumeration, suspend,
inrush, VBUS capacitance (USB 2.0 §7.2.4.1 p177), controller peak and regulator dropout.

After permission require 4.50–5.25 V **measured after losses**, including uncertainty. Limit to
430–475 mA at default or 1.00–1.25 A on a 1.5/3 A offer. Use the lower end for all grants.
With housekeeping the upper ends are 500 mA and 1.275 A. Lost permission, suspend or changed input
class clears HOST_OK, shuts down and requires a new start. DC cannot power USB or replace its permission.

### What runs on each input

[Calculated budgets](../hardware/sim/target_power.py), no measured efficiencies. Reserve peak **or**
measured worst case, whichever is greater, including wiring, temperature and regulator losses.

| Load | Limited | Full |
|---|---:|---:|
| Main RP with flash, emulator slot, pad logic and lights on 3.45 V | 60 + 150 + 50 mA | 100 + 300 + 50 mA |
| Ten isolators, **each side** | 90 mA | 220 mA |
| Computer input including isolators, 85% conversion | 1.43 W | 2.72 W |
| Secondary I/O RP and flash | 0.21 W | 0.21 W |
| FPGA including core converters | 0.60 W | 0.60 W |
| 24 cells, 72 comparators, gate supplies, slow latches and clamps | 0.45 W | 0.45 W |
| Switch bias including conversion | 0.20 W | 0.20 W |
| ADC, monitors, feedback, interlock and lights | 0.18 W | 0.18 W |
| Secondary base including isolators, rounded up | 1.96 W | 2.40 W |

At 3.3 V the ISO7763F table gives 8.4 mA DC high, 8.1 mA at 10 Mbit/s and 21.9 mA at
100 Mbit/s maxima per side (SLLSER1H p16, square input, 15 pF). Reserve 9 or 22 mA, verify
mixed activity. Limit the smaller profile to ≤10 million transitions/s per lane including
unused data, clocks and results. Gate unused copies at source. Otherwise require Full.
Switch allocation covers 16 quad packages at 0.5 mA each × 12.6 V / 0.80 = 126 mW plus
control. Keep safety bias on dedicated reverse-blocked reservoirs. For 120 µs, budget
100 mA on 100 µF effective at each control rail (0.12 V loss), and 20 mA on 100 µF at 12 V
(24 mV). Trip at ≥11.30 V before the package diodes. Require ≥11.21 V through the opening
guard there and ≥10.8 V at each package thereafter. Verify the remaining 66 mV against ESR
and diode losses beyond the budgeted 410 mV drop.

The host stays on USB. With DC off use a reverse-blocked isolated converter such as the
[THM 3-0510](https://www.tracopower.com/sites/default/files/products/datasheets/thm3_datasheet.pdf)
(October 8, 2026 pp1–3, 4.5–9 V, 3.3 V 1 A, 81% typical). Limit secondary to 3 W and
use 70% efficiency. With DC on disable the crossing and supply the secondary at 80% from
22.8 V × 1.10 A after protection. Sequence starts with pins and cards off, reserve 0.10 W
extra secondary for soft charging. Stage capacitors within this, e.g. 100 µF to 12 V stores
7.2 mJ, so allow well over 72 ms at 0.10 W. Running rows include 0.15 W pin reservation
instead. All figures below are W after subtracting loads. Each DC pair gives startup / running.
Refuse even one negative margin.

| Profile | USB available | DC | USB start spare | USB run spare | DC spare | Base and pins |
|---|---:|---|---:|---:|---|---|
| Limited | 1.935 | no | -2.438 | -2.509 | — | refuse |
| Limited | 1.935 | yes | 0.505 | 0.505 | 22.505 / 22.443 | pass |
| Limited | 4.500 | no | 0.127 | 0.056 | — | pass |
| Limited | 4.500 | yes | 3.070 | 3.070 | 22.505 / 22.443 | pass |
| Full | 1.935 | no | -4.356 | -4.428 | — | refuse |
| Full | 1.935 | yes | -0.785 | -0.785 | 21.955 / 21.893 | refuse |
| Full | 4.500 | no | -1.791 | -1.863 | — | refuse |
| Full | 4.500 | yes | 1.780 | 1.780 | 21.955 / 21.893 | pass |

### Board rails and the DC input

- Use a floating 22.8–24.0 V, ≥1.5 A adapter. Fuse, reverse FET, overvoltage cut-off,
  1.1–1.3 A limiter and reverse block precede conversion. The jack excludes a +5% 25.2 V input.
  No live input transfers. **DC alone** can bias the secondary (Full startup needs 3.125 W
  of 25.08 W), but has zero USB budget against the required 1.43 W minimum and no host grant.
- Use bucks for the large steps, a blocked boost on isolated USB for switch bias and 5.6 V,
  then linear 5.0 and 3.3 V. Make 2.5, 1.8 and 1.2 V from 3V3_I. Charge and run the selected
  loads within the aggregate reservation. At 75% local conversion the 0.15 W allowance gives
  112.5 mW, at most 20 mA through the 5.6 V feed or 32 mA through 3.45 V, before other loads.
  Include pull, idle and switching current (at least C × V × rising edges/s). For example
  177 pF × 3.3 V × 2.679 MHz = 1.56 mA on SCLK alone. With DC, budget up to 0.2 A
  at 5.6 V separately if required. Keep the hypothetical 3.5 W high rails off.
- Fit the [M1 limits](#module-connector) per rail, each with current limiting, reverse
  blocking, soft start, gate feedback and overcurrent trip. Charge one at a time inside
  its running allocation. Reserve 0.345 + 2.8 + 6.30 = 9.445 W including linear drops
  and headroom. No USB-only grant for a card requiring relay or switch bias.
  RJ45 needs DC too. Reserve 0.56 W for its 100 mA TX feed plus 0.25 W for relay and
  translators. Full with this load takes 4.013 W from DC, leaving 21.067 W (rounded).

### Power for the target

The [target supply](target-power.md#hardware-sequence) has its own latch and switches.
Use [these port ceilings](ports.md#target-supply) and the [combined budget](target-power.md#power-budget)
including startup clamp and conversion losses. Power and signal grants are distinct. With USB only
at 4.5 V even the smallest 3.3 V target grade needs 5.230 W. At 5.23–5.25 V and 1 A guaranteed,
only that 50 mA grade fits the limited profile. Check lower bounds continuously. **Do not offer**
this narrow interval without measured margin. No DC-only run, 12/24 V target, PoE or simultaneous
ports. A 500 mA request needs DC and the keyed Terminals supply.

## Request and reply

The main RP owns USB, loading, permission and the arm pulse. The first board's buffer selects disappear, which frees
[main GPIO27–41](../firmware/core/pins.h). Use GPIO27–30 for a private PIO SPI link (CS, clock, MOSI, MISO, main as
master), 31 for final confirmation, 32 to read inverted `FAULT_FREE`, 33 to read `RUN_VALID` and 34 for the grant pulse. Keep
GPIO42/43 for latch and lock-out readback and 46/47 for ARM and ARM_CLK. Read USB voltage and current locally on GPIO44/45, CC on 22/23, light on 24,
power edge on 25. Allocate 35–41 for isolated feedback and watchdogs. Generate the active-high
HOST_OK outside the RP. Latch detailed feedback in a local SPI expander if needed.
No analog wire crosses. On the I/O RP reserve four pads for each of host, router, slow chain and
module SPI, two for ID, five mux addresses, four ADC inputs and 16 digital monitor/control pins
(43 of 48). Buffer and multiplex the slow senses. Keep analog trips and power timing outside both RPs.

**Permission lasts one run.** Default deny. While stopped the user specifies the start setting, any modes the program
may ask for, target profiles, allowed pull-ups and the highest supply for each pin. After loading, with ARM low, the
main RP computes the safe pull-ups and power above, intersects them with the grant and installs the result. The I/O RP
reads the settings back, and the main RP compares all 82 board bytes and any 16-byte card
profile with its own copy. A change or revocation
first disarms. The emulator cannot write this link or issue individual switch commands. The mode describes a timing
budget. The program and clock still determine the waveform, so use only programs trusted to meet that budget.

A requesting run asks for a named mode. The grant holds the complete pin settings for each one.
Cards use fixed runs only.

| Mode byte (hex) | Requested operation |
|---|---|
| 10 | I2C at the approved run clock, automatic within the approved choices per wire |
| 11, 12, 13 | Same clock, both pulls off, both 4.7 kΩ, or both 2.2 kΩ respectively, subject to both wire masks |
| 20, 21 | Refuse in requesting runs. Select the CAN tap or terminated end at fixed-run setup only |

- **Program to I/O RP, requesting runs only.** `UIO4` is request (high), `UIO5` clock and `UIO6` data, with external
  pull-downs. Start all low. Raise request, clock exactly four bytes MSB first, sample rising edges, change data on
  falling edges, then return all low. Use 100 kHz, at least 2 µs setup and hold. Bytes are `A6 sequence mode CRC`, hex.
  CRC-8 covers preceding bytes, polynomial 07, initial 00, no reflection or final XOR. Start at sequence 1, increment on
  success, stop before wrap. No overlap or retry. Allow 1 ms total and 50 µs between edges, then 100 ms for setup. An
  unexpected clock, wrong length, extra frame while busy or wrong sequence fails the run. The I/O RP validates the
  entire frame and checks the installed modes before staging anything.
- **I/O RP to program, requesting runs only.** `UI4` is READY and `UI3` ERROR. Both low means idle or busy, 10 means
  this request succeeded, 01 a latched failure. Treat 11 or no answer as failure. Starting a request asynchronously
  drops READY and blocks drive. Release every bus pin and observe READY low before accepting a fresh high. Hold the
  answer until the next request or disarm. Hardware gates READY with actual drive permission. A program must stop on
  ERROR, loss of READY during a transfer or timeout.
- **Unchanged programs** get no READY. The main RP checks the [held idle levels](#speed-of-each-protocol) and confirms the
  start setting before it starts their clock, and stops the clock on any fault. For
  [Header TX](#header-uart-startup) confirmation enables mark until the first high.
- **Main to I/O RP and back.** Use SPI mode 0 at 1 MHz. Each packet is `type run sequence length`, up to 128 data bytes,
  then CRC-16. INSTALL sends one mode: its number, 48 bytes of pin settings, the 4 run bytes,
  24 routes, four version and two port bytes, and one optional 16-byte
  [card profile](cards/README.md#identity-and-grant), 99 bytes in all. The I/O RP generates
  and verifies the inverse locally on the module link. All modes of a run must carry the same run bytes. POLL returns state (idle,
  checking, staged, connected, ready or error), mode, settings read back or fault code, tagged with the run, sequence
  and echoed poll counter on the next exchange. The largest reply is 102 bytes including state, mode, fault code, counter and 98
  bytes of settings. Main checks the proposal against its own grant before raising ARM. Poll every 5 ms with a fresh
  counter. Reject corrupt, stale or mismatched replies immediately. Trip independent hardware watchdogs after 20 ms
  without valid exchanges. Drop ARM on USB stop, close, suspend or lost host keepalive (250 ms budget). CRC detects
  errors. Authority comes from the separate link.

### Why other traffic is safe

Use a hardware switch for all eight `UI` lines. Reset or load selects the main RP, holds the request decoder in reset,
clears partial frames and disconnects replies, cells and module. This preserves `UI0` data, `UI1` checksum selection,
`UI2/3` bank, `UI5/6` straps and `UI7` load. At run, break before connecting the receivers, module and any status pins.
In a requesting run, only start decoding after all three request wires have been low for 50 µs. Time out if they fail to
idle within 1 ms. In a fixed run the decoder never leaves reset, so no traffic on any of the 24 signals can become a
request.

The [result path](schematics.md#results-from-the-emulator) only listens to `UO0–7` and the `UIO7` strobe. The [light
stream](../firmware/README.md#light-frame) on `UO3` cannot select a mode. Neither the decoder nor a reply drives those
nine lines. Programs must preserve the reserved bits when writing a whole port.

With the Icepi adapter use header 18 (run) and 22 (reset) as mandatory hardware interlocks with the bypass jumpers
removed. Its USB host must release through `host_mask` every `UI` bit that a cell, module or reply uses while running.
Before switching those lines over, use the main RP's input drivers to send test patterns with ARM low. Check the
program's echo on the result port and refuse a failed or missing echo. An unchanged program has no echo, so do not use
one that needs a `UI` line through the adapter until its released bits can be checked another way. Keep the main loader
disconnected in adapter mode. The Icepi has its own loader and clock.

## Hardware interlock

Retain the [asynchronous lock-out](parts.md#the-lock-out). Freeze the settings while armed. Hardware, not the I/O RP's
firmware, decides `settings valid`: legal supply codes, a zero spare bit, a pad hold on every fixed `UIO` send, a legal run type, direction signals that are
outputs or FF, one destination per pin, only the medium pull-up and no shifter path or fast receiver above 5 V, no high
supply or VTB code on these ports, request-port pins off in a requesting run, and a passing reference for every
board rail. A setting that changes while live is a fault. Keep the port address and identity locked
through an entire run. Unlock pin settings only with ARM low and verified isolation.

```text
FAULT      = FPGA blank, reloading or unverified OR locked map or port mismatch OR
             power bad OR a controller unhealthy OR watchdog OR granted rail or reference out of range
             OR a second arm edge while the corresponding latch is set
             OR built-in signal gate early, invalid, late or lost
             OR contact check timeout OR cell trip while connect is on OR overcurrent
             OR module presence, identity or required bias lost (module granted)
             OR MOD_OK out of sequence, timed out or lost after assertion (module granted)
             OR socket bank feedback early, illegal, timed out or lost (module granted)
             OR setting changed while armed OR an input the grant needs is lost
FAULT_SEEN = preset by FAULT at any time. Clear only on qualified user recovery after reset and load
RUN_VALID  = set only by the main RP's grant pulse while ARM is low and the load has finished.
             Cleared by FAULT_SEEN, reset or loading
OUT_OK     = RUN_VALID AND ARM AND NOT loading AND NOT requesting AND settings valid
             AND (no module selected OR module qualified)
OUT_EN     = set only by a new main ARM_CLK edge. Cleared by loss of OUT_OK
SUPPLY     = OUT_OK AND OUT_EN. Ramps the pin supplies, with every contact isolated
JOIN       = SUPPLY stable 15 ms AND valid selected reference AND both independent decoders match
connect    = set when, after JOIN and switch settling, every contact in use passes for 50 µs.
             Cleared by loss of SUPPLY
SETTLED    = connect AND both bank feedbacks on for the settling interval.
             Cleared by loss of connect
drive      = SETTLED AND final confirmation AND measured target valid
```

Use external off-state pulls, a supervisor and five [SN74LVC1G74](https://www.ti.com/lit/ds/symlink/sn74lvc1g74.pdf)
flip-flops. A low preset or clear overrides the clock (TI SCES794G Table 8-1):

- **`FAULT_SEEN`** has FAULT on its preset and a fixed zero on its data input. Use the first grant
  pulse after a user-requested reset/load with ARM low as its recovery clock. Consume that pulse
  for recovery only. Require a separate grant edge after FAULT_FREE returns.
  While FAULT persists the preset wins. It powers up set, because the supervisor holds FAULT
  until power is good. Stretch every fault to at least 1 µs so that a short one is not lost.
- **`RUN_VALID`**, **`OUT_EN`** and **`connect`** have their presets tied inactive. A local
  power-on lock requires HOST_OK to have been observed low and then high before accepting
  any arm edge. Loss of HOST_OK clears them and the power request asynchronously.
- **Final confirmation** clears on loss of `connect`. Start the idle timer at `connect`,
  independently of bank feedback. Require 50 µs continuously good, including held pads and any
  SPI select or Header TX. Restart on mismatch until confirmed. Accept a fresh rising edge from the main RP
  only after both idle and `SETTLED` have qualified on an earlier event. Discard an early,
  simultaneous or held command. Once driving, normal traffic can leave idle.

**Built-in ports.** Require both signal gates off before JOIN. At JOIN request both
and start the independent 2 µs gate timer. Either may turn on first. Trip if
either gate is still off at expiry, reports an invalid level or drops out,
even during voltage qualification. With JOIN at 17,020 µs and one gate still off,
shutdown starts at 17,022 µs. Without acknowledgement the local power branch
opens by 17,031.7 µs, even if no input changes until 17,121 µs.

**Socket banks settle separately.** On an M2 card `connect` **requests** the two socket banks
after the contact check. Require both returns off from grant until `connect`. Then, on
the PS/2 and USB-A cards, require both on for 50 µs continuously, finishing within a proposed **1 ms** of the request.
Keep drive blocked until then. One bank may change first. Require exactly two valid returns at every
event. A missing or illegal level, a return that goes off again or a timeout trips the run.
If both first read on 951 µs after the request, the check would finish at 1,001 µs. Trip at
1,000 µs even if the next sample comes later. Measure the power cut-off from that deadline.
Relay cards keep their [10 ms settling time](cards/README.md#common-parts).
All these limits need qualification.

Each power or signal arm edge is single-use in the fixed-grant model. The pulse returning
low leaves its latch set. A second edge while that latch is set trips the run, clears
confirmation and starts shutdown. It cannot restart a ramp. The disarm and all-off checks
for a permitted change of settings are described [below](#independent-power-and-signal-gates).

The I/O RP can set none of them. Use `SUPPLY` to gate the pin supplies and connect to gate pulls and receive.
Require **drive** for any active source or sink. Gate module EN and DRIVE further with
[the socket permits](ports.md#socket-interlock). Only drive can pass a
sink, push-pull or module drive, or assert READY. Buffer all monitors one way. The list of monitored rails, references
and module is latched with the grant and covers all of its modes. It stays in force during requests and empties only
after `FAULT_SEEN` or a reset has ended the run. Measure cutoff time at each real rail, and bound supply slew and
transients before relying on these margins.

**Card qualification.** Monitor both presence loops, identity, physical type, sense continuity,
required bias and power trips from grant lock onward. Keep every signal permit low during
preparation. For PS/2 or USB-A sourcing through M2, require `MOD_OK` **low** through the last
power verification sample. On entry to the supply's DRIVE state start a proposed **1 ms**
assertion timer. Trip on early or missing assertion. From the first valid high require
50 ms continuously high with valid references before accepting signal arm. Any loss after
assertion trips immediately, including during those 50 ms. The [card sequence](cards/README.md#hardware-sequence)
qualifies non-sourcing cards separately. No card needs signal enable to assert `MOD_OK`.

**A request and a fault look different.** A request clears `OUT_EN` and confirmation. It has no connection to
`FAULT_SEEN` or `RUN_VALID`. For example, with polls every 5 ms:

| Time | Event | `FAULT_SEEN` | `RUN_VALID` | `OUT_EN` |
|---:|---|:---:|:---:|:---:|
| 0 | Transfer under way | 0 | 1 | 1 |
| 0.1 ms | A granted rail trips | **1** | **0** | 0 |
| 0.4 ms | The rail recovers | 1 | 0 | 0 |
| 0.9 ms | The program starts a request | 1 | 0 | 0 |
| 5 ms | Main polls, sees the fault, drops ARM and deletes the grant | 1 | 0 | 0 |
| later | Any ARM_CLK or grant pulse without an emulator reset | 1 | 0 | 0 |
| later | User starts a new run: reset, load, grant, arm | 0 | 1 | 1 |

With no fault, the same request leaves `FAULT_SEEN` at 0 and `RUN_VALID` at 1, and the grant continues. If both happen
together, the fault wins, because the two act on different flip-flops. The main RP stops on `FAULT_SEEN` or on loss of
`RUN_VALID`, whatever the I/O RP reports. Seeing `OUT_EN` low without a request or a fault also ends the run. A
stuck-high command, a queued request or a recovered supply cannot restart a bus.

### Independent power and signal gates

Use discrete supervisors, window detectors, edge latches, counters and two separate decoders.
The I/O RP supplies code and complement. A separate serial latch captures the main RP's
approved port from the isolated setup link. Compare in hardware and freeze **before power arm**.
[Port A and B](ports.md#one-active-port) each control a different series switch in every signal,
pull path, reference feed and target branch. Wrong code, faulty complement or a write while locked
clears both permits. With one bank stuck on, the other still isolates all unselected contacts.
Only the interlock has direct gate access. Require actual off feedback before
the next run. A short inside an analog switch can escape gate sensing, so do not claim two-fault
coverage. Use separate pulled-low permission inputs at the final stage of every path.

1. At power-up hold all latches clear except the fault preset. After self-test, user recovery,
   reset and load, require healthy idle and a **new** grant. Until its own qualification phase
   starts, a missing target voltage inhibits drive without faulting an intentionally dead source
   port. A self-powered target keeps K and all power pairs open. Validate the reference directly
   at the port for 50 ms continuously with signal switches open. Time from the first valid
   reading. A stale, invalid or out-of-window reading restarts the check before arm.
   A premature arm edge or loss after arm trips the grant. Never fall back to sourcing.
2. For sourcing require a separate low then rising power arm on that grant. Use the
   [hardware sequence](target-power.md#hardware-sequence) with independent live, reverse and
   polarity vetoes. Discard an edge without healthy idle or with confirmation already high.
   Only an accepted edge starts the 1 ms check. Require fresh readings of both voltage paths
   and local X in [0, 150 mV), plus all-off feedback, through the closing sample.
   Lock K and both selected branch pairs, with opposing body diodes and
   a final series diode. Rise at 25 mA within 40 ms, verify current below 10 mA and then at
   least 1 ms in the tighter voltage window at the selected limit. Keep pulls and drivers
   disconnected through this and the subsequent pin ramp. The supply's DRIVE state only
   **permits** the separate signal sequence once any card is qualified. Check each separate reference independently.
3. Continuous comparators, loss of either bias, stale readings, reset, loading or watchdogs
   clear the hardware permits independent of firmware or the FPGA. At the signal contact the
   two bank switches cut **all** paths, including pulls, in parallel. Behind them, slower
   cell trips and selector discharge can finish after isolation. With the target dead, no
   signal has a DC source through the ideal open switches. All passive sensing returns to
   ground. Test leakage, ESD paths, stored charge and rapid reference collapse in both power
   orders before relying on this. No self-powered target may lose its reference faster than
   the trip and disconnect allow without separately proving the transient injection safe.

The joined-pin check also forces a stale 5.313 V drive and 2,178 Ω pull against a dead
input clamp and 10 kΩ load, in **both** directions. In this DC isolation control the
two switch models have 15 Ω on and 100 GΩ off, with a 1 MΩ midpoint bleed. With neither
or either stage stuck on, require ≤100 pA injection and ≤1 µV at the dead rail. With
**both** shorted the rail rises above 4 V. These bounds test topology only. Actual switch
leakage is not that small. Require a leakage budget and a safe rail decay test per target.

[Event checks](../hardware/sim/routed_front_end.py) supplement the 10 µs source integration.
Inputs hold between events. Process intervening timer expiries in order, including qualification,
power isolation and discharge. A change exactly at a check participates in that check. Good
contacts from 17,021 µs therefore latch at 17,071 µs even without a sample there. Loss at
17,072 µs trips the run. A missing `MOD_OK` due at 3,020 µs starts shutdown then and isolates
power by 3,029.7 µs even without acknowledgement. The checks include 18 M2 cold starts,
nine faults on each sourcing card, with `MOD_OK` or a socket bank missing, early, mixed or lost.
From a local trip allow 50 ns latch, 20 ns gates, 80 ns extra for a sourcing card and
210 ns switch opening. Even with one stuck stage that is **280 ns main, 360 ns card**.
A remote host loss adds up to 300 ns after input bias crosses 1.7 V (SLLSER1H p20),
giving **660 ns** worst. Use an early power-good detector and hold the healthy side up
through inhibit. Do not rely on the data defaults or assume a bound on an unsupervised slow
brownout. Measure from supervisor threshold too. Budget at most 100 ns extra for detection.

Freeze the original power branch through shutdown. Require the [signal guard](ports.md#signals-first-then-power)
of 500 ns minimum **and** gate-off returns. Even if an acknowledgement is missing, command all
power pairs off by 5.6 µs locally (inside the 6 µs limit), leaving 4 µs for parallel gate
discharge. That fits 10 µs even with 400 ns upstream delay. Missing feedback latches an
additional lockout. Discharge only X after isolation. The integrated model drops signal permits
and starts OPEN on the fault event, including a reference or contact trip. It reports the
original powered branch until the switch delay expires, even if the decoder changes.
With 100 ns detection, local isolation takes 4.6 µs for a 70 ns acknowledgement or 9.7 µs
without one. Host loss with no acknowledgement takes 10 µs. Model all three acknowledgements
(70 ns, 800 ns, absent), local/remote loss, both sourcing port types and either or neither
bank stuck. Also test faults in a run, a live port at the power arm edge, reset, loading, bad
configuration, both orders of loss and restoration and held commands. Restored power never
restores permission. These are bounds on assumed delays, not measured switch times.

### One permitted change

In a self-powered run a request can switch preapproved pull settings on the **same**
port only after disarming. Source grants accept fixed runs only.
For example `A6 01 10 50` requests automatic I2C. Release the bus, drop READY, clear OUT_EN and
confirmation, take ARM low, verify both banks off and VL and VH discharged. Check the frame,
grant and new load again before staging. Repeat the complete readback, idle, arm and confirmation
sequence. A 400 kHz request that fails the routed timing checks is denied, even if the pull alone fits.
Switching from Qwiic to CAN now requires stopping, clearing the power grant, opening and checking
every branch and starting a **new run**. Reject that change within a requesting run.

### Faults and recovery

**Off** in every row means all sinks, push-pull paths, pull-ups, pin supplies and module switches off, module `EN` and
`DRIVE` low, CAN TXD recessive, standby asserted, all CAN relays de-energized and READY low. Only passive protection,
sense and status remain. Cancel the run and invalidate permissions. Report ERROR when the replies are connected and
retain the reason for the host. Reset or loss of power can destroy that reason, so report RESET on the next boot.

| Event | Host status, all paths off | Required before a new grant |
|---|---|---|
| Unknown mode / known but disallowed, including termination or supply | UNKNOWN / DENIED | Use a defined mode / obtain user permission |
| Missing module, wrong revision, bad record or strap | NO_HW / WRONG_HW | Fit and verify the matching hardware |
| Bad frame, CRC, order, duplicate, command before release | BAD_REQUEST | Correct sender and start from idle |
| Incomplete message, setup deadline, watchdog, host gone | TIMEOUT | Restore links and check both controllers |
| Power-up, brownout, reset, load, run lost or stop | RESET / LOADING / STOPPED | Finish reset and verified load, check run and input ownership |
| Missing reference, undervoltage or overvoltage, including under load | NO_TARGET / RANGE | Restore supply, measure again for 50 ms |
| Above-reference choice missing confirmation | CONFIRM | Recheck ratings and confirm the named pin for this run or choose another level |
| Grant needs more power than is present, or that input is lost | POWER, with the missing input | Use a 1.5 A port, connect the DC input, or use weaker pulls |
| Wrong level or foreign voltage on a contact, before or after it connects | PIN, with its index | Correct wiring and recheck idle |
| Unsafe pull combination, bus busy, failed enable feedback or overcurrent | LOAD / BUSY / FAULT | Correct wiring, loading or hardware and recheck idle |

Every recovery requires a new user-authorized run, which resets and reloads the emulator, and another main arm pulse.

## Safety review before layout

| [Safety rule](concept.md#safety-rules) | Hardware to keep or add |
|---|---|
| 1. Off at startup, reset and load | `FAULT_SEEN` powers up set. Reset and load clear `RUN_VALID`. Pulls keep gates, supplies and module switches off even if the emulator drives zeros. |
| 2. Measure before drive | Reference trips veto both connection and drive. A contact connects only after its supply has settled and its own voltage has passed the too-high check. Main checks the ADC before arming. A fault consumes the grant. |
| 3. No back-power through signals | The default supply is the target's own. Board signal rails require an independently live reference and matching grant. Loss of the reference is a fault. Open selectors, pull-up pairs and the `VH` diodes block reverse current, and the reference feeds always do. C1 supplies its transceiver. Verify leakage and rail decay in both power orders. |
| 4. Current limit and ESD on every line | 220 Ω or limited sink, pull-up resistors, analog current trips, level trips, clamp and ground-return TVS in each cell. Reverse blocking and current trips on each reference, rail and module feed. Return each clamp to its own side of the barrier. |
| 5. Next board, only one verified dead target on a fresh grant | `VTA`, `VTB` and `VC` contacts are inputs only. No connection to board rails, to one another, to VBUS or to the DC input. The separate target supply is off unless granted, current limited and blocks reverse current. |

Use [ESD2CAN24-Q1](https://www.ti.com/lit/ds/symlink/esd2can24-q1.pdf) on CANH/L (TI SLVSFW5D p6, ±24 V stand-off).
TCAN1042H limits dominant steady-state short current to 100 mA magnitude per pin in the p10 single-pin tests. Protect
the separate termination branch with a fusible resistor and thermal cutoff. Check clamp voltages, contact faults and
thermal limits on the bench. Part protection figures give no complete-board ESD or short-circuit guarantee.

Before enabling real targets, check on a fixture:

1. Replay load checksums, all result bytes, light frames and random traffic on all 24 signals of a fixed run, with a
   scope on READY and the connectors. Expect no selections.
2. Run the unchanged I2C and CAN programs. Stretch SCL, return ACK and NACK, and measure both trip points at 1.8, 3.3
   and 5 V.
3. Replay the valid and denied requests above, measuring the dead interval and both bus levels.
4. **Trip a granted rail at 0.1 ms, restore it at 0.4 ms, and start a request at 0.9 ms.** Require `RUN_VALID` low at
   the 5 ms poll, and no restart after further requests, ARM_CLK or grant pulses. Repeat with the fault during the
   request frame, on its first edge, during setup, and as a pulse shorter than a poll.
5. On isolated cell coupons change each pin through every supply. Require the old source open and both supply nodes below 0.5 V before the
   new one closes. Time the discharge from 25.2 V. Measure each switch's drop at 1.2 V and at 24 V.
   Lower each reference below its rail and remove it in both power orders. With pins at 5 V, remove the last input
   abruptly and over 1 ms, 100 ms and 1 s. Require every selector pin within 0.5 V of `V_SEL` throughout.
6. Arm onto a 3.3 V bus that idles high through 4.7 kΩ, with the pulls off. Require `connect` without a fault. On a protected test coupon only, arm onto
   24 V. Require no `connect` and no current beyond the divider. Then apply 24 V to a contact while its cell drives low,
   drives high, sinks and is off. Measure cutoff time and shifter voltage.
7. Interrupt each bit, revoke permission, remove either supply, unplug the module, reset each controller and hold drive
   low or high through a voltage dip. Require the fault table outcomes, including no restart after recovery. Repeat with
   the analyzer and stand-in connections checked for isolation bypasses.
8. Start from a 1.5 A port, DC alone and both, and from a default-current port with and without DC, and remove each
   input during a run. Measure the current from the port, and confirm that no voltage reaches the unused input. Reverse
   the DC input.

## Reproducing the results

From the repository root with Python 3.9+ and ngspice, run

```sh
python3 hardware/sim/pin_cell.py --check
python3 hardware/sim/joined_pin.py --check
python3 hardware/sim/front_end_supply.py --check
python3 hardware/sim/routed_front_end.py --check
python3 hardware/sim/ports.py --check
python3 hardware/sim/target_power.py --check
python3 -m unittest discover -s hardware -p 'test_*.py'
```

Missing measurements, unexpected control results and failed limits fail the checks.
The transient tables use ngspice 47. Versions 42 and 44.2 can move a crossing or a
sampled peak by one printed digit. For these tables the tests allow 1 ns (the decks
use 1–2 ns maximum steps) and 0.1 mA on peak current. Voltages, case identities and
calculated rows must match exactly. The simulations enforce electrical limits before
rounding. Keep all real modes inhibited pending
the fixture checks above, actual device selection, layout and thermal qualification.

<details>
<summary>Regression reference only — superseded USB-isolated experiment from #64</summary>

These numbers reproduce only the earlier, isolated-at-USB circuit in `front_end_supply.py`.
**Never use these for grants.** Retain the controls to distinguish the effects of the new barrier,
switches and timing allowances. The earlier default estimate is 1.355 W, 393 mA at 3.45 V for
controllers, isolator, cells and watchdogs (310 mA) plus 20 mA lights. **62 mA is left**.
That assumed 62 mA left after enumeration, but startup gives **68.5 mA** at 3.45 V against
controller and isolator, **116 mA**. On higher USB the calculation was
“All 800 mA above (2.760 W), plus 0.200 W for board rails. Reserve **0.040 W**”.
That gave 27 mA at 5 or 3.3 V, 58 mA at 2.5 V or less, 13 mA at 11.5 V or 6.5 mA at 23 V.
A 23 V pin takes 0.124 W held low through 4.7 kΩ or 0.129 W driven high, so one pin fits in the
0.150 W converted output. All 24 take 3.09 W. The old DC sum needs 22.3 W, of 25.1 W.

| Old 70 pF cell | Reply | SPI | JTAG core | UART edge |
|---|---:|---:|---:|---:|
| 1.2 V | 167 ns | 2.7 MHz | 21.4 MHz | 86 ns |
| 1.8 V | 110 ns | 4.2 MHz | 30.0 MHz | 47 ns |
| 3.3 V | 102 ns | 4.2 MHz | 30.0 MHz | 42 ns |
| 5.0 V | 100 ns | 4.7 MHz | 37.5 MHz | 41 ns |

| Old SWD | Setup | Core | Request | Reset |
|---|---:|---:|---:|---:|
| Fixed `swd_probe.asm` | 2 cycles | 6.52 MHz | 0.72 MHz | 1.63 MHz |
| Built by `host_txn.py` | 1 cycle | 3.33 MHz | 0.21 MHz | 0.83 MHz |

Even this unloaded example needs 282 ns before SWCLK and puts host parity about 67 ns *after* SWCLK
if run at the probe clock.

</details>
