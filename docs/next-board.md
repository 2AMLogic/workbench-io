# The next board

**Design only, 2027-01-02. Nothing here has been built, ordered or tested.** The schematic, gateware and layout are
drawn and checked by programs. Electrical figures come from datasheets, arithmetic or simple simulations. The
[first board](concept.md), its firmware, the emulator and the contest entry are unchanged.

This design replaces the pin circuit in [front-end.md](front-end.md), the sockets in [ports.md](ports.md), the supply in
[target-power.md](target-power.md), the card slot in [cards](cards/README.md) and the [PoE study](poe.md). Those pages
stay as background. Where they differ, this page is right.

![The next board, drawn by KiCad](images/next-board-top.png)

[Schematic (PDF)](schematics/next-board.pdf) · [KiCad files](../hardware/next-board) ·
[Pin maps](../hardware/next-board/design.py) · [Parts and datasheets](next-board-parts.md) · [Adapter list](../hardware/next-board/adapters.csv)

## What it is for

The emulator runs [154 protocol programs](protocols.md). Each one needs the right voltage, pull-ups and plug. The next
board provides them in three parts:

- **24 fast pins, 1.2 to 5 V.** Eight two-way, eight outputs and eight inputs, all on one 50-way header.
- **Four wide pins, −12 to +24 V**, on their own 20-way header. They give real RS-232 levels, and the 12 and 24 V buses.
- **Adapters** that plug into a header and carry the expected connector and a printed label. Eight ship with the board.
  The two Ethernet programs use the on-board RJ45. They still need an [external reference on the fast header](contact-maps.md#rj45-one-path-for-two-programs) for the guard.

It connects to a computer with one USB-C cable. A second USB-C socket takes a charger when a target needs more power.

## How it fits together

```text
Computer side                                ║  Target side
USB-C ─ main controller ─ emulator slot ─────║── routing logic ─┬─ 24 fast pins ─ header
             │                               ║        │         ├─ 4 wide pins ── header
             │                               ║        │         └─ 10BASE-T transmitter
             ├─ settings, arm ───────────────║── I/O controller ─ measures, asks for supplies, writes settings
             └─ "computer side healthy" ─────║── guard ─ reads the adapter, allows each supply and output
       isolated 5 V converter ───────────────║── supplies ◄─ USB-C power input, 9 to 15 V (optional)
```

- **Isolation.** Seven digital isolators and one isolated converter are the only parts that cross the gap, which is at
  least 3.5 mm wide on every copper layer. It breaks ground loops and noise. It has no safety or working-voltage rating.
  A grounded charger, scope or second USB cable on the target side can join the grounds again.
- **Routing logic** (Lattice iCE40HX4K). Connects any emulator signal to any pin, with inversion and push-pull or open-drain drive. It
  adds no clock delay. [Gateware](../hardware/next-board/gateware/router.v) and its simulation are in the repository.
- **Guard** (Lattice iCE40UP5K, with its own flash). The only chip that can switch on a target supply or an output. It reads the adapter itself and
  works without the I/O controller's firmware, which cannot change it. [Gateware](../hardware/next-board/gateware/guard.v).
- **I/O controller** (STM32G0B1). Measures the target, sets each pin from a short list of settings, asks the guard for supplies, and reports to the computer.
- **Two-way pins.** The emulator gives no direction signal. A comparator tells a low from the emulator (under 0.34 V) from
  a low sent back by the board (about 0.5 V), so an open-drain bus works without one.

## The two pin types

| | Fast pin | Wide pin |
|---|---|---|
| Levels | 1.2 to 5 V, one setting for all 24 | High 3.3 to 24 V, low 0 or −14 V |
| Drive | Push-pull or open drain | Push-pull, or pull low up to about 50 mA |
| Pull-ups | 4.7 k and 2.2 k on two-way pins, 10 k on inputs | 1 k pull-up or 5.1 k load |
| Short to ground | 28 mA at 5 V | 67 mA at 24 V until the trip |
| Meant to survive | ±24 V, powered or not | −12 to +24 V |
| Reads | 1.2 to 5 V logic | Adjustable threshold |

Each contact has an ESD part, a series resistor and a protector (TI TMUX7462F) that opens when the voltage leaves the
allowed range, also with the board unpowered. A fast pin has two clamps as well.
In order from the contact: 51 Ω, protector, strong clamp, 110 Ω, small clamp, then the level shifter and the pull-up switches. The clamps lead into a 5.2 V supply that can take current.
In the [simulation](../hardware/sim/next_pins.py):

| A fast contact touches | At the protector's inner pin, limits −0.7 and 5.94 V | At the shifter and switches, limits −0.5 and 6.0 V |
|---|---:|---:|
| +24 V | +5.78 V | +5.56 V |
| −24 V | −0.59 V | −0.35 V |

- These are peaks, in the first 0.7 µs. The limits are the absolute maximum of the weakest part at each point. The strong clamp is modelled at its datasheet maximum for 25 °C. The margins are small, so this is the first thing to measure. Measure it cold too: a diode drops more then, perhaps 60 mV, which would bring the protector's inner pin to about −0.65 V.
- If an outside voltage stays on a driving pin, at most 47.7 mA flows in the shifter. The part's absolute limit is 50 mA, so this margin is small too. It is no reason to leave two drivers connected.
- An outside voltage of about 6 to 9 V can stay below the protector's limit and push up to 60 mA into the clamp supply. That supply takes 0.5 A, which is eight pins at once. More pins than that are not covered.
- **The resistors cost drive strength.** A device that pulls a pin up with 3 mA sees a low of about 0.6 V.
- At a low level setting, an outside voltage under about 6 V can push the pin supply up through the shifter.

**The supply contacts on the headers are not protected against 24 V.**

**SPI reads are slow.** A reply crosses the isolators twice, 180 to 200 ns in the worst case. Reads work up to about **2.5 MHz**.
Writes keep the emulator's full speed.

**Wide pins are slow.** Time during which a pin disagrees with its command uses up a heat budget. Agreement refills it at a third of that rate. A short therefore
trips within 20 µs, and one that comes and goes still trips once it lasts for more than a quarter of the time. Edges count too, which limits a wide pin to about
160 kbit/s. The fastest IO-Link speed, 230.4 kbit/s, will not work.

## Before an output turns on

The guard enforces this order. Firmware and the computer can stop it but cannot skip it:

1. At power-up, reset and while a program loads, every driver, pull-up and supply is off. Inputs are disconnected from the emulator.
2. The I/O controller reads every pin while it floats. The computer shows the levels and suggests settings. The user chooses.
3. The user may ask for target supplies. The request names the adapter. The guard allows it only if that adapter is fitted and may have those supplies,
   each supply contact is unpowered, and the charger and protector supplies are in range. It refuses
   a code that no adapter has, also when no supply is asked for. So an adapter with one bad contact gets no outputs, unless that was its only one.
   With nothing fitted it allows outputs for loose wires, but no supply, and **the 3.3 V limit does not apply**: nothing tells the guard what is connected.
4. The reference voltage must lie between about 1.1 and 5.5 V. For RS-232, a steady negative level from the other device can stand in for it. It must last 256 µs,
   and is lost after 40 ms without it. Data at 300 baud or more does not disturb it.
5. The routing logic must report a complete settings table, by checksum. The user then arms the outputs. From that moment the routing and the pin settings cannot change.

**A fault turns the outputs off first and the supplies 2 µs later.** Both stay off until a new request. Faults are: another adapter or none, a supply
missing or overloaded, a protector that opens, a lost charger, a stopped controller or an unplugged computer. Losing the reference, or a wide pin that does not follow
its command, turns only the outputs off. They need a new arm.

**What the guard does not check:** the level voltage, the wide pins' high level and the reading threshold. The I/O controller's firmware sets those, also while outputs are on.
The guard only refuses more than 3.6 V for an adapter marked 3.3 V. An adapter that grounds only one contact is never marked 3.3 V, since losing that contact would look like no adapter. Its comparators have tolerances, which `check.py` works out.

## Headers

Seen from above with the board's front edge towards you. Odd contacts are the row nearest the edge. The fast header has pins in a shroud. The wide one is a
socket, so neither kind of adapter fits the other. One contact on each is blocked. `design.py` tries each plug both ways round and up to four columns off, and the
blocked contact stops every one. The two headers share no supply.

<!-- headers -->
**Fast header, 50 contacts.**

| |  |  |  |  |  |  |  |  |  |  |  |  |  |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2–26 | 5V_SW | GND | UIO1 | UIO3 | GND | UIO5 | UIO7 | no pin | UO1 | UO3 | GND | UO5 | UO7 |
| 1–25 | VCC_IO | GND | UIO0 | UIO2 | GND | UIO4 | UIO6 | GND | UO0 | UO2 | GND | UO4 | UO6 |

| |  |  |  |  |  |  |  |  |  |  |  |  |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 28–50 | GND | UI1 | UI3 | GND | UI5 | UI7 | GND | ID1 | ID3 | ID5 | GND | 5V_SW |
| 27–49 | GND | UI0 | UI2 | GND | UI4 | UI6 | VREF | ID0 | ID2 | ID4 | ID6 | VCC_IO |

**Wide header, 20 contacts.**

| |  |  |  |  |  |  |  |  |  |  |
|---|---|---|---|---|---|---|---|---|---|---|
| 20–2 | GND | ID5 | ID3 | ID1 | no pin | GND | GND | GND | GND | GND |
| 19–1 | ID6 | ID4 | ID2 | ID0 | W3 | W2 | W1 | W0 | GND | VCC_HV |
<!-- end -->

## Adapters

An adapter tells the board what it is by grounding some of seven contacts. The board has the pull-ups. An adapter always grounds an odd number, so no
single bad contact can turn one adapter into another, and no grounds at all means that no adapter is fitted. An adapter's code only
limits what the user may switch on. It never turns anything on.

The first eight ship with the board and are drawn and routed. The rest are planned as separate products.

![The eight adapters that ship with the board](images/next-board-adapters.png)

Plugged in, they lie flat over the front edge, and one of each kind fits at the same time. These pictures come from the KiCad files of the board and the adapters:

![The breakout and the RS-232 adapter on the board](images/next-board-plugged-in.jpg)

![Each of the eight adapters on the board](images/next-board-adapters-plugged-in.jpg)

The routing logic can send any emulator signal to any pin, so each adapter keeps one fixed set of pins whichever program runs. RS-485 and 1-Wire need the pin
supply set to 3.3 or 5 V. CAN needs the switched 5 V too. RS-485 has two pairs, and its drivers stay off until a program
turns them on. The 120 Ω end-of-cable resistors are fitted with jumpers.

<!-- adapters -->
| Adapter | Connector | Header | Grounded ID contacts | Supplies it may use | Programs |
|---|---|---|---|---|---|
| **Labelled breakout** | Pins and screw terminals | fast | 0 | VCC_IO, 5V_SW | `uart_tx`, `uart_tx_115200`, `uart_tx_9600`, `uart_rx`, `uart_rx_115200`, `uart_rx_9600`, `ws2812`, `sent`, `dshot600`, `wiegand26`, `wiegand34`, `quadrature`, `mdio`, `dht22`, `sdi12`, `quad_decode`, `spi_monitor`, `wwvb`, `dcf77`, `msf`, `pocsag`, `ax25`, `track2`, `aiken` |
| **RS-232** | 9-pin D | wide | 1 | none | `ft12` |
| **RS-485 and RS-422** | Screw terminals, two pairs | fast | 2 | VCC_IO, 5V_SW | `modbus_rtu`, `ssi`, `biss_c`, `nmea0183`, `endat`, `bacnet` |
| **CAN** | 9-pin D and terminals | fast | 3 | VCC_IO, 5V_SW | `can_2a` |
| **1-Wire** | Terminals and iButton probe | fast | 4 | VCC_IO | `onewire_master`, `teds`, `ibutton`, `microlan` |
| **Pmod** | 12-pin Pmod socket | fast | 2 5 6 | VCC_IO, 3.3 V only | `spi_mode0`, `spi_mode1`, `spi_mode2`, `spi_mode3`, `spi_mode0_burst3`, `i2s_tx` |
| **Qwiic** | 4-pin Qwiic | fast | 3 4 5 | VCC_IO, 3.3 V only | `i2c_std`, `i2c_fast`, `i2c_std_sr`, `i2c_std_sr_poll`, `i2c_fast_sr`, `i2c_fast_sr_poll` |
| **Arm debug** | 10-pin Cortex debug | fast | 3 4 6 | none | `swd_probe`, `jtag_probe` |
| Vehicle buses | Screw terminals | wide | 5 | VCC_HV | `lin`, `lin_sync`, `psi5`, `vpw`, `pwm`, `kline` |
| PC keyboard and mouse | 6-pin mini-DIN and 5-pin DIN | fast | 6 | VCC_IO, 5V_SW | `ps2_device`, `ibm_xt`, `ibm_at` |
| DMX lighting | 5-pin XLR | fast | 0 1 2 | VCC_IO, 5V_SW | `dmx512_tx`, `dmx512_rx` |
| MIDI | 5-pin DIN | fast | 0 1 3 | VCC_IO, 5V_SW | `midi_tx` |
| USB low speed | USB-A | fast | 0 1 4 | VCC_IO, 5V_SW | `usb_ls_tx` |
| Infrared | LED and receiver module | fast | 0 1 5 | VCC_IO, 5V_SW | `nec_ir`, `nec_ir_rx`, `rc5`, `hp_ir` |
| Audio | 3.5 mm jack | fast | 0 1 6 | VCC_IO, 5V_SW | `ltc`, `rtty`, `bell103`, `bell202`, `caller_id`, `kansas`, `bbc_tape`, `spectrum` |
| Digital audio | Optical and coax | fast | 0 2 3 | VCC_IO, 5V_SW | `spdif` |
| Building buses | Two-pin terminals, one version per bus | both | 0 2 4 | VCC_IO, VCC_HV | `dali_master`, `knx`, `mbus`, `opentherm`, `ebus` |
| IO-Link | M12 | wide | 0 2 5 | VCC_HV | `io_link` |
| GPIB | 24-pin IEEE 488 | fast | 0 2 6 | VCC_IO, 5V_SW | `gpib` |
| Parallel printer | 25-pin D | fast | 0 3 4 | VCC_IO, 5V_SW | `centronics`, `epp` |
| LED panel | HUB75 16-pin | fast | 0 3 5 | VCC_IO, 5V_SW | `hub75` |
| SD card | Card socket | fast | 0 3 6 | VCC_IO, 3.3 V only | `sd_1bit` |
| Smart card | Card socket | fast | 0 4 5 | VCC_IO, 5V_SW | `iso7816` |
| Timing and pulses | BNC | fast | 0 4 6 | VCC_IO, 5V_SW | `nim`, `irig_b`, `irig_a`, `photon`, `coincidence`, `reciprocal`, `pulse_width`, `interval`, `delay`, `pulse_train`, `geiger`, `laser_sync`, `lock_in`, `manchester`, `divider` |
| Isolated switch | Terminals and 2.5 mm jack | fast | 0 5 6 | VCC_IO | `camera`, `morse`, `american_morse`, `ita2`, `rotary` |
| Nintendo | Console plugs | fast | 1 2 3 | VCC_IO | `nes`, `snes`, `n64_joybus`, `gamecube`, `wii_nunchuk` |
| 9-pin controllers and mice | 9-pin D | fast | 1 2 4 | VCC_IO, 5V_SW | `atari_joystick`, `atari_paddles`, `genesis3`, `genesis6`, `amiga_mouse`, `atari_st_mouse` |
| Other consoles | Console plugs | fast | 1 2 5 | VCC_IO, 5V_SW | `saturn`, `dreamcast_maple`, `playstation`, `pc_engine`, `neo_geo`, `three_do` |
| PC game port | 15-pin D | fast | 1 2 6 | VCC_IO, 5V_SW | `pc_gameport` |
| Link cables | Handheld and 2.5 mm plugs | fast | 1 3 4 | VCC_IO | `gameboy`, `gameboy_color`, `ti_link` |
| Vintage keyboards | Mixed plugs | both | 1 3 5 | VCC_IO, 5V_SW | `adb`, `sun_type4`, `lk201`, `amiga_keyboard`, `mac_m0110` |
| Commodore | 6-pin DIN and edge connector | fast | 1 3 6 | VCC_IO, 5V_SW | `commodore_iec`, `datasette` |
| Floppy drives | 34-pin ribbon | fast | 1 4 5 | VCC_IO, 5V_SW | `disk_ii`, `c1541`, `mfm`, `fm` |
| IBM terminals | BNC and twinax | fast | 1 4 6 | VCC_IO, 5V_SW | `ibm3270`, `ibm5250` |
| Measuring tools | Gauge plugs | fast | 1 5 6 | VCC_IO | `digimatic`, `caliper` |
| Punched card and tape | Ribbon header | fast | 2 3 4 | VCC_IO, 5V_SW | `card`, `paper` |
| HP-IL | HP-IL plugs | fast | 2 3 5 | VCC_IO, 5V_SW | `hpil` |
| SpaceWire | 9-pin micro-D | fast | 2 3 6 | VCC_IO, 5V_SW | `spacewire` |
| CAMAC | Crate edge connector | fast | 2 4 5 | VCC_IO, 5V_SW | `camac` |
| Outside equipment | Terminals to a modem or coupler | fast | 2 4 6 | VCC_IO, 5V_SW | `hart`, `x10`, `profibus` |
<!-- end -->

### Assembly of the adapters

A machine places parts on the top only. `J1`, the through-hole connector underneath, is soldered by hand from the top after that, and so are the other
through-hole parts. The breakout and the RS-232 adapter have only through-hole parts. They carry the same marks, so a machine can still align them.

Each adapter has three [fiducials](layout.md#fiducials) on the board itself, not on panel rails: 1 mm of copper in a 2 mm solder mask opening.

| Adapter | Marks, x and y in mm from the top left |
|---|---|
| Labelled breakout | (4, 4), (71.5, 4), (4, 40) |
| RS-232 | (4, 4), (38, 4), (3.5, 34) |
| RS-485 and RS-422 | (4, 4), (71.5, 4), (4, 34) |
| CAN | (4, 4), (71.5, 4), (4, 38) |
| 1-Wire | (4, 4), (71.5, 4), (4, 32) |
| Pmod | (4, 4), (71.5, 4), (4, 28) |
| Qwiic | (4, 4), (71.5, 4), (4, 22) |
| Arm debug | (4, 4), (71.5, 4), (4, 24) |

The picture of the eight adapters above was made before the marks were added.

    python3 hardware/next-board/adapter_boards.py   # draw the adapters and check them
    python3 hardware/export_fab.py                  # write Gerbers, drills and placement to adapters/<name>/fab/

Away from a Mac, set `KICAD_SYMBOL_DIR` to KiCad's symbols folder for the first command.

### Which programs have a route

<!-- routes -->
| Status | Programs | Meaning |
|---|---:|---|
| Routed | 44 | The adapter is drawn, and every signal passes the right way in the gateware simulation. Timing and levels are not part of this check |
| Waiting | 81 | The adapter is planned but not drawn |
| Refused | 29 | The program is longer than the 256 words that the emulator holds |

Refused: `lin`, `spdif`, `wiegand26`, `wiegand34`, `ft12`, `biss_c`, `sd_1bit`, `hart`, `nmea0183`, `ltc`, `dreamcast_maple`, `playstation`, `ibm_at`, `disk_ii`, `c1541`, `fm`, `hp_ir`, `bell103`, `caller_id`, `kansas`, `datasette`, `ax25`, `track2`, `x10`, `bacnet`, `opentherm`, `vpw`, `pwm`, `kline`.
<!-- end -->

[routes.csv](../hardware/next-board/routes.csv) lists every program, its adapter and its signals. [routes.py](../hardware/next-board/routes.py) writes it.

[Contact maps](contact-maps.md) trace the 52 programs of the drawn adapters and the RJ45 and record proposed contacts or
missing prerequisites for 31 [planned peripheral programs](contact-maps.md#planned-peripherals).
[Field bus proposals](planned-field.md) cover another 20 programs for vehicle, lighting and building buses and outside equipment.
[USB, audio, timing and sensor maps](planned-maps.md) cover 38 programs across eight more planned adapters.

"Outside equipment" means that the board supplies logic levels to a modem, coupler or transceiver that the user provides.

## Power

<!-- power -->
| Load on 5V_IO | USB alone | With the power input |
|---|---:|---:|
| Logic and barrier | 140 mA | 140 mA |
| Pin supplies, idle | 65 mA | 65 mA |
| RS-232, four drivers | 105 mA | 105 mA |
| VCC_IO 5 V at 500 mA | off or reduced | 568 mA |
| 5V_SW at 500 mA | off or reduced | 500 mA |
| VCC_HV 24 V at 100 mA | off or reduced | 600 mA |
| **Total** | **310 mA** | **1978 mA** |

USB alone: 773 mA from the computer with RS-232 running, 631 mA without. The isolated supply has 50 mA left for a target with RS-232 running and 155 mA without.
Power input: 11.2 W of the 18 W that a 9 V, 2 A charger gives.
<!-- end -->

- **Without the power input** everything up to 5 V works, and so does RS-232. Target supply is limited to what is left over.
  The computer's socket must offer more than the basic 500 mA. The controller reads the USB-C current advertisement before it switches the target side on.
- **With a 9 to 15 V USB-C charger** the board can supply a target with up to 500 mA at 2.5 to 5 V, 500 mA at 5 V, and 12 or 24 V at about 100 mA.
- If the charger cannot give 9 V, or is unplugged, the 12 and 24 V supply stays off and the board falls back to USB.
- **The pin supply is never given to a target below 2.5 V.** The supply switch is not rated for less. A 1.2 or 1.8 V target must power itself.
- Every target supply limits its current, blocks current flowing back, and needs the user's request.

## Ports on the board

Pmod, Qwiic and Arm debug are adapters, not sockets on the board. Sockets that share pins and a supply would let two powered targets meet.

| Port | Pins | Notes |
|---|---|---|
| RJ45 | Own driver | 10BASE-T **transmit only**. No link pulses and no receiver. For PoE, add an injector |

## Lights and test headers

For the first power-up, and for a person or a program that debugs the board with a logic analyser.

- **32 lights in a grid**, beside the emulator slot: UIO, UO and UI, eight each, and a column for the protocol in use, BUSY, PASS and FAIL.
- **Four test headers beside the grid**: UIO, UO, UI and LINK. Row *n* of each header lines up with row *n* of the lights. LINK has the clock, reset,
  "computer side healthy", the arm request, and the settings bus to the isolators.
- **Two test headers on the target side.** STATE shows what the guard sees and allows. RAILS has the eight supplies, for a meter.
- **Five lights that need no light firmware**: 5V, 3V3, RUN, ARMED and HOLD. ARMED shows the computer's request. The guard has the last word, and OUTPUTS ON shows that.

Each header is two rows at 0.1 inch (2.54 mm), eight signals with **a ground pin beside every one**, so each probe gets a short return.

| Header | Signals, 1 to 8 | Side |
|---|---|---|
| UIO, UO, UI | 0 to 7 | Computer |
| LINK | CLK, RST, OK, EN, CS, SCK, SDO, SDI | Computer |
| STATE | OUT, GO, LOCK, PWR, RAIL, WIN, PD, HOST | Target |
| RAILS | 5V, 3V3, 1V2, VL, VCL, VP, VN, PD | Target |

**Connect a probe ground on one side only.** An analyser with its ground on both sides joins the two grounds, and the isolation is gone.

- The headers are for listening. Each signal passes a resistor of its own, and the two-way lines, the clock, the link and the guard's signals also pass a one-way buffer.
  `check.py` proves from the netlist that a slipped probe cannot arm the board, switch on a supply or fake a good one.
- The RAILS resistors are 10 k to 470 k. Use a meter with a 10 MΩ input, which reads at most 5 % low on VL and 1 % or less on the others. The header cannot supply a circuit.
- The light controller is an STM32C031C6T6. It listens to the computer side only. It reads the UI column by polling, so it can miss short input pulses. UIO and UO use edge interrupts.
- **Its firmware is not written for this board yet.** Until then the grid stays dark. The headers and the plain lights work without it.

**Fiducials.** Three 1 mm marks near the corners align the assembly machine. They are not symmetric, so a board turned round is noticed. Two 0.5 mm marks sit at
opposite corners of the main controller, whose pads are 0.4 mm apart.

## Checks

```sh
python3 hardware/next-board/generate.py --check   # files match the generator
python3 hardware/next-board/check.py              # safety rules on the netlist, power budget
python3 hardware/next-board/routes.py --check     # every program's route, through the gateware simulation
python3 hardware/next-board/contact_maps.py --check  # drawn contacts and all planned maps
python3 hardware/next-board/planned_maps.py --check  # just the batches in planned/, no KiCad
python3 hardware/sim/next_pins.py --check         # pin simulation against datasheet limits
python3 hardware/test_next_board.py               # the above, with faults put in on purpose, and the gateware
```

Two more need extra tools. `hardware/next-board/layout.py` rebuilds the board from the placement and the saved routing and
checks it. Run it with the Python that comes with KiCad. `hardware/housing/next_housing.py --check` compares the case with the board and needs
CadQuery 2.6.1 and KiCad's 3D models.

## Layout

| Top | Bottom |
|---|---|
| ![Top](images/next-board-top.png) | ![Bottom](images/next-board-bottom.png) |

![The next board at an angle](images/next-board-angle.png)

A program placed the parts. [Freerouting](https://github.com/freerouting/freerouting) 2.6.0 drew the tracks from that placement,
and `layout.py` then widened the supplies and added vias. It draws the long supply tracks (VL, VCC_IO, 5V_SW and 5V_IO) before the routing, because wide ones found no room afterwards. Four layers could not hold the routing: 139 connections were
still open after four passes. Six layers closed all of them.

The pictures use stand-in shapes for the Ethernet socket, the 1-Wire socket and the main controller, and library parts of the same body size for
some other chips.

<!-- layout -->
Checked with KiCad 10.0.9 by `hardware/next-board/layout.py`, with zones refilled and the board compared to the schematic:
0 unconnected items, 0 rule findings and 0 differences from the schematic.
The 200 x 124 mm board has 6 copper layers, 1011 parts, all on the top side, 12357 tracks and 2207 vias. Full report: [next-board-drc.json](../hardware/next-board/next-board-drc.json).

Computer-side and target-side copper must stay 3.5 mm apart. This is a design choice to break ground loops, not a safety rating.

| Layer | Closest approach | Near x, y |
|---|---|---|
| F.Cu | 3.50 mm | 55, 1 |
| B.Cu | 3.50 mm | 55, 1 |
| In1.GND | 3.50 mm | 55, 1 |
| In2.Cu | 4.10 mm | 55, 61 |
| In3.Cu | 4.98 mm | 55, 114 |
| In4.PWR | 3.50 mm | 55, 1 |

Supply paths, calculated from the routed copper. "Good for" is the continuous current that warms the weakest section by 20 °C (IPC-2221, 35 µm copper on every layer, 25 µm via plating). The drop is along the single best route. Current returns through the inner ground plane and the ground pours.

| Supply | From, to | Current | Drop | Weakest section | Good for |
|---|---|---|---|---|---|
| PD_VBUS | J6.A4, Q9.1 | 1.4 A | 29 mV | 1.00 mm inner | 1.6 A |
| VPD | Q9.5, U96.2 | 1.4 A | 5 mV | 1.10 mm outer | 3.5 A |
| BUCK_SW | U96.8, L2.1 | 2 A | 5 mV | 1.00 mm outer | 3.2 A |
| 5V_PD | L2.2, D106.2 | 2 A | 12 mV | 1.00 mm outer | 3.2 A |
| 5V_IO | D106.1, U103.4 | 0.7 A | 9 mV | 1 via | 0.9 A |
| 5V_IO | D106.1, U105.1 | 0.5 A | 18 mV | 1 via | 0.9 A |
| 5V_IO | D106.1, L6.1 | 0.7 A | 1 mV | 1.00 mm outer | 3.2 A |
| 5V_IO | D106.1, U97.1 | 0.15 A | 1 mV | 0.75 mm outer | 2.6 A |
| 5V_IO | D1.1, U97.1 | 0.3 A | 0 mV | 1.00 mm outer | 3.2 A |
| VL | U103.1, U104.2 | 0.6 A | 22 mV | 1 via | 0.9 A |
| VCC_IO | U104.5, J7.1 | 0.5 A | 24 mV | 1 via | 0.9 A |
| 5V_SW | U105.6, J7.2 | 0.5 A | 22 mV | 1 via | 0.9 A |
| VCC_HV | U107.15, J8.1 | 0.15 A | 6 mV | 0.40 mm inner | 0.8 A |
| VBUS_ISO | U3.5, U4.3 | 0.5 A | 4 mV | 0.80 mm inner | 1.4 A |
| VCLAMP | D35.1, Q10.3 | 0.25 A | 1 mV | 0.60 mm outer | 2.2 A |
| VCLAMP | D63.1, Q10.3 | 0.25 A | 2 mV | 0.30 mm outer | 1.4 A |
| VCLAMP | D7.1, Q10.3 | 0.25 A | 1 mV | 0.35 mm outer | 1.5 A |
<!-- end -->

## Case

| Closed | Apart |
|---|---|
| ![Closed case](images/next-housing.png) | ![Case taken apart](images/next-housing-exploded.png) |

**Nothing has been printed or fitted.** The case is 205.8 × 129.8 × 27.1 mm: a base, a lid and a cover over the emulator. The front is
open so that adapters and ribbon plugs can go in with the lid on. The lid is also open over the lights and every test header. Files are in [`hardware/housing/next`](../hardware/housing/next).

Against the 3D model of the board, the nearest part is 0.45 mm from the case. The limit we set is 0.4 mm. The breakout and the RS-232 adapter fit at the same time,
and 3 mm screws pass the five holes. Plug bodies and cable bends are not modelled.

## Not settled

- The 24 fast pins share a circuit but not one repeated layout. Each was placed and routed on its own, so delays differ slightly from pin to pin.
- Signal timing was simulated from parts, without the routed track lengths. USB and the 10BASE-T pair have no impedance check.
- Heat was calculated for the supply tracks only. The supply chips have no thermal simulation.

- Nothing has been measured. The first things to test are the 24 V fault on a fast pin, the 0.34 V detector, and heat in the supplies.
- The clamp supply is a feedback loop that was simulated with a simple model of its reference. Its transistor gives off 2.6 W at 0.5 A, and how long it can do that is not worked out.
- The pin simulation uses simple models, not the makers' models.
- Both Lattice chips get 3.3 V before 1.2 V. The maker recommends the other order. Each is held in reset until the supplies settle, which should be enough, but it must be tested.
- The guard must be programmed through its own pin header before the board can switch anything on.
- Firmware for the three controllers and the computer's software is not written for this board.
- Eight adapters are drawn. The others are a list of connectors and circuits to design.
- The eight adapters have rule checks only. Their circuits have not been simulated.
