# Contact proposals: parallel, display, storage and instrument bus adapters

**Proposals only. No adapter on this page has a schematic, and nothing has been built or tested.** This page covers 13 of the programs that wait
for an adapter drawing: GPIB, the parallel printer port, an LED panel, SD and smart cards, floppy drives, IBM terminals and CAMAC. It says which
contact each signal would reach, or why there is no such path yet. The 52 programs with drawn adapters or a board port and the 31 planned
peripheral programs are in [contact maps](contact-maps.md); 20 vehicle, lighting and building bus programs are in the [field bus proposals](planned-field.md).

[The map](../hardware/next-board/planned/parallel.json) (written by hand, with the sources and their pages) · [One row per signal](../hardware/next-board/planned/parallel.csv) (generated) ·
[Check](../hardware/next-board/planned_maps.py) · [Its tests](../hardware/test_planned_maps.py)

[What was found](#what-was-found) · [Paths](#paths) · [Builds](#builds) · [What each path still needs](#what-each-path-still-needs) · [Hand-off](#hand-off-to-the-capacity-and-mating-check) · [Format](#format) · [Check](#check) · [Evidence](#evidence)

## What was found

- **Nine of the 13 programs have a proposed path. Four do not:** `iso7816` on its listed connector, `ibm3270`, `ibm5250` and `camac`.
  Two alternatives are counted apart: a card-shaped paddle for `iso7816`, proposed, and the Apple Disk II drive's own plug for `disk_ii`, unavailable.
- **GPIB takes all 12 lines.** Eight data outputs on UO0 to UO7, NRFD and NDAC on UI0 and UI1, DAV and EOI open drain on UIO0 and UIO1.
  The two TI transceivers pass levels without inversion, so the program's complemented data and its low-true handshake fit as they are.
  ATN, IFC, REN and SRQ are left to the transceiver's own pull-ups: a private two-device bus with no controller, and a listener that stretches
  the handshake is required equipment.
- **Centronics and EPP share a 25-pin D socket but not a build.** Centronics sends data on eight push-pull outputs and one open-drain strobe, and
  reads BUSY and nACK: no byte turnaround. EPP turns the data bus round, so it uses the eight two-way pins, a '245 on the adapter turned by
  nWRITE, WAIT on one input and three strobe outputs. Its five result bits (UO3 to UO7) stay on the board.
- **A two-way push-pull signal is open drain at the board pin.** The routing logic has no direction signal, so the EPP data lines and the SD
  command line rise through a pull-up. Their rise time is the first thing to check.
- **HUB75 has 13 lines and no official standard.** UO6 is CLK, UO7 is LAT, UIO0 to UIO3 are A to D and UIO4 is nOE. The emulator names UO0 to UO5
  only as RGB1/2; this map takes them as R1, G1, B1, B2, G2, R2, to be confirmed. Two community drawings disagree on the order of the last four pairs, and some panels swap green and blue.
  The panel's supply never comes from the board; nOE is pulled up to the panel's own 5 V so it stays blanked whenever the board is off.
- **SD and ISO 7816 cards are different sockets.** The SD card has nine contacts and takes 3.3 V from the board. The ISO 7816 card has eight
  contacts and is supplied, reset and clocked by the reader. The `iso7816` program *is* the card: it sends the answer to reset and has one signal,
  so a card socket for a real card cannot serve it. The alternative is a card-shaped paddle in a reader.
- **The 34-pin ribbon wants pulses, and the floppy programs give a level.** WRITE DATA is a negative pulse input of 0.1 to 1.1 µs on the TEAC
  drive and a one-to-zero transition on the Shugart drive, while `disk_ii`, `c1541` and `fm` toggle UO0 at every flux reversal. The interface is an
  edge detector, an inverter and an open-drain sink. READ DATA comes back as negative pulses of 0.15 to 0.8 µs on an open collector, and `mfm`
  waits for a high, so the routing logic inverts it.
- **No floppy program controls the drive.** There is no select, motor, step or write-gate output. The adapter selects the drive by a jumper, starts
  the motor by a switch, and (for the write programs) closes WRITE GATE by a switch. The drive erases the track while that switch is closed: blank disks only.
- **IBM terminals have no transceiver.** The 3270 document read gives frames, not the coax level. IBM gives the twinax levels at the driver (1.8 V
  and 0.32 V) and a 54.9 Ω termination, and no part with a datasheet was found for them. Both programs send one frame and never read.
- **CAMAC's read lines are not at the control station.** They run between the normal stations; the control station carries the 24 station-number and
  24 look-at-me lines instead. A controller that reads R1 to R8 must also occupy a normal station, which is why crate controllers are double-width.
  No such two-station edge board exists here, and the KEK tables give the order of the 86 contacts but not their numbers.
- **Four programs do not fit in the emulator:** `sd_1bit` (704 words), `disk_ii` (363), `c1541` (945) and `fm` (423). A contact proposal does not change that.

### Never connect

- **A panel's or a drive's power to the board.** HUB75 panels draw amperes at 5 V and floppy drives need +12 V and +5 V of their own. The board's
  5V_SW gives 500 mA. The adapter carries only the nOE pull-up current from the panel supply, and nothing from the drive's supply.
- **A second controller.** On GPIB the talker ignores ATN, IFC and REN, so a controller that addresses devices will not be obeyed. On CAMAC the
  Dataway allows one crate controller: the board may take that place only when the real one is absent or passive, because the board gives the
  pull-up current that the controller normally gives.
- **A disk with data.** The write programs overwrite a track from the moment WRITE GATE is closed, and keep writing a steady state until it is opened.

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
| `iso7816` | primary: Smart card | UIO0 I/O → fast 5 → none | unavailable | fits | not established |
| `iso7816` | alternative: Smart card, card-shaped paddle | UIO0 I/O → fast 5 → J2.7 | proposed | fits | not established |
| `hub75` | primary: LED panel | UO0 R1 → fast 17 → J2.1<br>UO1 G1 → fast 18 → J2.2<br>UO2 B1 → fast 19 → J2.3<br>UO3 B2 → fast 20 → J2.7<br>UO4 G2 → fast 23 → J2.6<br>UO5 R2 → fast 24 → J2.5<br>UO6 CLK → fast 25 → J2.13<br>UO7 LAT → fast 26 → J2.14<br>UIO0 A → fast 5 → J2.9<br>UIO1 B → fast 6 → J2.10<br>UIO2 C → fast 7 → J2.11<br>UIO3 D → fast 8 → J2.12<br>UIO4 nOE → fast 11 → J2.15 | proposed | fits | not established |
| `sd_1bit` | primary: SD card socket | UIO2 CLK → fast 7 → J2.5<br>UIO1 CMD ↔ fast 6 ↔ J2.2<br>UIO0 DAT0 ← fast 5 ← J2.7 | proposed | refused, 704 words | not established |
| `gpib` | primary: GPIB talker | UO0 DIO1 → fast 17 → J2.1<br>UO1 DIO2 → fast 18 → J2.2<br>UO2 DIO3 → fast 19 → J2.3<br>UO3 DIO4 → fast 20 → J2.4<br>UO4 DIO5 → fast 23 → J2.13<br>UO5 DIO6 → fast 24 → J2.14<br>UO6 DIO7 → fast 25 → J2.15<br>UO7 DIO8 → fast 26 → J2.16<br>UI0 NRFD ← fast 29 ← J2.7<br>UI1 NDAC ← fast 30 ← J2.8<br>UIO0 DAV → fast 5 → J2.6<br>UIO1 EOI → fast 6 → J2.5 | proposed | fits | not established |
| `camac` | primary: CAMAC | UO0 B → fast 17 → none<br>UO1 N1 → fast 18 → none<br>UO2 S1 → fast 19 → none<br>UO3 S2 → fast 20 → none<br>UI0 R1 ← fast 29 ← none<br>UI1 R2 ← fast 30 ← none<br>UI2 R3 ← fast 31 ← none<br>UI3 R4 ← fast 32 ← none<br>UI4 R5 ← fast 35 ← none<br>UI5 R6 ← fast 36 ← none<br>UI6 R7 ← fast 37 ← none<br>UI7 R8 ← fast 38 ← none | unavailable | fits | not established |
| `centronics` | primary: Centronics host | UO0 D0 → fast 17 → J2.2<br>UO1 D1 → fast 18 → J2.3<br>UO2 D2 → fast 19 → J2.4<br>UO3 D3 → fast 20 → J2.5<br>UO4 D4 → fast 23 → J2.6<br>UO5 D5 → fast 24 → J2.7<br>UO6 D6 → fast 25 → J2.8<br>UO7 D7 → fast 26 → J2.9<br>UI0 BUSY ← fast 29 ← J2.11<br>UI1 nACK ← fast 30 ← J2.10<br>UIO0 nSTROBE → fast 5 → J2.1 | proposed | fits | not established |
| `epp` | primary: EPP host | UIO0 D0 ↔ fast 5 ↔ J2.2<br>UIO1 D1 ↔ fast 6 ↔ J2.3<br>UIO2 D2 ↔ fast 7 ↔ J2.4<br>UIO3 D3 ↔ fast 8 ↔ J2.5<br>UIO4 D4 ↔ fast 11 ↔ J2.6<br>UIO5 D5 ↔ fast 12 ↔ J2.7<br>UIO6 D6 ↔ fast 13 ↔ J2.8<br>UIO7 D7 ↔ fast 14 ↔ J2.9<br>UI0 WAIT ← fast 29 ← J2.11<br>UO0 nWrite → fast 17 → J2.1<br>UO1 nAddrStrobe → fast 18 → J2.17<br>UO2 nDataStrobe → fast 19 → J2.14 | proposed | fits | not established |
| `ibm3270` | primary: IBM terminals | UO0 biphase → fast 17 → none<br>UO1 enable → fast 18 → none | unavailable | fits | not established |
| `ibm5250` | primary: IBM terminals | UO0 biphase → fast 17 → none<br>UO1 enable → fast 18 → none | unavailable | fits | not established |
| `disk_ii` | primary: Floppy, 34-pin write | UO0 flux polarity → fast 17 → J2.22 | proposed | refused, 363 words | not established |
| `disk_ii` | alternative: Floppy drives | UO0 flux polarity → fast 17 → none | unavailable | refused, 363 words | not established |
| `c1541` | primary: Floppy, 34-pin write | UI0 zone 0 ← fast 29 ← J3.1<br>UI1 zone 1 ← fast 30 ← J3.2<br>UO0 flux polarity → fast 17 → J2.22 | proposed | refused, 945 words | not established |
| `mfm` | primary: Floppy, 34-pin read | UI0 read pulses inverted ← fast 29 ← J2.30 | proposed | fits | not established |
| `fm` | primary: Floppy, 34-pin write | UO0 flux polarity → fast 17 → J2.22 | proposed | refused, 423 words | not established |
<!-- end -->

## Builds

A build is one version of an adapter. J2.3 is contact 3 of connector J2. The converters, pin numbers and resistors are in [the map](../hardware/next-board/planned/parallel.json).
The parallel printer and the floppy drives each have two builds, because their programs use the same plug with different pins.

<!-- builds -->
| Build | Connector, and the view of its contacts | Supplies | Header ground; ID contacts | Pulls and termination | Isolation | Released |
|---|---|---|---|---|---|---|
| GPIB talker | J2: 24-pin IEEE 488 receptacle. Facing the receptacle's contacts. Contact numbers are the moulded ones. 9 IFC, 10 SRQ, 11 ATN and 17 REN are the management lines, which this talker does not use. Contacts: 1 DIO1, 2 DIO2, 3 DIO3, 4 DIO4, 5 EOI, 6 DAV, 7 NRFD, 8 NDAC, 9 open, 10 open, 11 open, 12 GND, 13 DIO5, 14 DIO6, 15 DIO7, 16 DIO8, 17 open, 18 GND, 19 GND, 20 GND, 21 GND, 22 GND, 23 GND, 24 GND | VCC_IO, 5V_SW | fast 3 4 9 10 15 21 22 27 28 33 34 40 48; ID fast 41 43 47 | DAV and EOI driver inputs (U2 D, pins 6 and 7) 10 kΩ to 5V_SW, so both lines are released when the board is off. TE (U1.1 and U2.1), DC (U2.11) and the SRQ driver input (U2.9) to 5V_SW, PE (U1.11) to ground: talker, single controller, passive pull-ups, SRQ released. ATN, IFC and REN are pulled up by U2's own terminations. Termination: None fitted. U1 and U2 carry the specified pull-up on every bus line. The listener has its own | None on the adapter. J2.12 is the cable shield and J2.18 to J2.24 the signal grounds: all target-side ground | OUT_EN low: U1 and U2 stay fed, the D inputs are pulled high, so the data lines carry no 1 and DAV and EOI are released |
| Centronics host | J2: 25-pin D socket, wired as a computer's parallel port. Facing the socket's contacts. Contact numbers are the moulded ones. A standard printer cable joins it to the peripheral. 10 is nACK or Interrupt, 12 Paper Out, 13 Select, 14 nAUTOFEED or Data Strobe, 15 nERROR, 16 nINIT or Reset, 17 nSELECT IN or Address Strobe. Contacts: 1 nSTROBE, 2 Data 0, 3 Data 1, 4 Data 2, 5 Data 3, 6 Data 4, 7 Data 5, 8 Data 6, 9 Data 7, 10 nACK, 11 BUSY, 12 open, 13 open, 14 open, 15 open, 16 open, 17 open, 18 GND, 19 GND, 20 GND, 21 GND, 22 GND, 23 GND, 24 GND, 25 GND | VCC_IO | fast 3 4 9 10 15 21 22 27 28 33 34 40 48; ID fast 41 44 45 | nSTROBE 10 kΩ to VCC_IO, so it is inactive while the board is off. nAUTOFEED (14), nINIT (16) and nSELECT IN (17) 10 kΩ to VCC_IO: inactive, as on a computer. Termination: None. A printer cable of 2 m or less; the program waits 960 ns between data and strobe | None on the adapter. J2.18 to J2.25 are target-side ground | OUT_EN low: the data lines float and nSTROBE rises, so the printer sees no strobe |
| EPP host | J2: 25-pin D socket, wired as a computer's parallel port. Facing the socket's contacts. Contact numbers are the moulded ones. A standard printer cable joins it to the peripheral. 10 is nACK or Interrupt, 12 Paper Out, 13 Select, 14 nAUTOFEED or Data Strobe, 15 nERROR, 16 nINIT or Reset, 17 nSELECT IN or Address Strobe. Contacts: 1 nWRITE, 2 Data 0, 3 Data 1, 4 Data 2, 5 Data 3, 6 Data 4, 7 Data 5, 8 Data 6, 9 Data 7, 10 open, 11 WAIT, 12 open, 13 open, 14 nDATASTROBE, 15 open, 16 open, 17 nADDRSTROBE, 18 GND, 19 GND, 20 GND, 21 GND, 22 GND, 23 GND, 24 GND, 25 GND | VCC_IO, 5V_SW | fast 3 4 9 10 15 21 22 27 28 33 34 40 48; ID fast 41 44 45 | nWRITE, nDATASTROBE, nADDRSTROBE and RESET (16) 10 kΩ to VCC_IO, so all four are inactive while the board is off. U1's /OE (19) to ground. Termination: None. A parallel cable of 2 m or less | None on the adapter. J2.18 to J2.25 are target-side ground | OUT_EN low: the strobes and nWRITE rise, so U1 turns toward the board and the data lines float |
| LED panel | J2: HUB75 16-pin input socket. Facing the panel's input socket. Contacts follow the emulator's reference, which puts A to D on 9 to 12 and CLK, LAT and OE on 13 to 15. There is no official standard. Contacts: 1 R1, 2 G1, 3 B1, 4 GND, 5 R2, 6 G2, 7 B2, 8 GND, 9 A, 10 B, 11 C, 12 D, 13 CLK, 14 LAT, 15 OE, 16 GND<br>J3: 2 screw terminals for the panel's 5 V and ground. Wires enter from the front, numbered from the left. Only the nOE pull-up current flows through them. Contacts: 1 external, 2 GND | VCC_IO | fast 3 4 9 10 15 21 22 27 28 33 34 40 48; ID fast 41 44 46 | nOE 4.7 kΩ to the panel's 5 V at J3.1. Termination: None | None on the adapter. The panel's ground and J3.2 are target-side ground | OUT_EN low: nOE rises through its pull-up and the panel is blanked |
| SD card socket | J2: Full-size SD card socket. The card's nine contacts as the socket sees them, in the order of the reference: 1 CD/DAT3, 2 CMD, 3 VSS1, 4 VDD, 5 CLK, 6 VSS2, 7 DAT0, 8 DAT1, 9 DAT2. The three unused data contacts are pulled up and nothing more. Check contact 1 against the socket's drawing. Contacts: 1 open, 2 CMD, 3 GND, 4 VCC_IO, 5 CLK, 6 GND, 7 DAT0, 8 open, 9 open | VCC_IO | fast 3 4 9 10 15 21 22 27 28 33 34 40 48; ID fast 41 44 47 | CMD, DAT0, CD/DAT3, DAT1 and DAT2 10 kΩ to VCC_IO. CD/DAT3 high selects the SD bus and not SPI. Termination: None | None on the adapter. J2.3 and J2.6 are target-side ground | OUT_EN low: CLK and CMD float. The pull-ups hold CMD high and the card sees no clock |
| Smart card, card-shaped paddle | J2: ID-1 card-shaped paddle with the eight ISO 7816 contacts. The contacts as a reader's socket sees them: two columns of four, counted down the left column then the right. C1 VCC, C2 RST, C3 CLK, C4 RFU, C5 GND, C6 VPP, C7 I/O, C8 RFU. Contacts: 1 external, 2 open, 3 open, 4 open, 5 GND, 6 open, 7 I/O, 8 open | VCC_IO | fast 3 4 9 10 15 21 22 27 28 33 34 40 48; ID fast 41 45 46 | None on the paddle. The reader pulls I/O up to VCC. Termination: None | None on the paddle. The reader's ground is target-side ground | OUT_EN low: I/O is released and the reader sees its idle high |
| Floppy, 34-pin write | J2: 34-pin ribbon socket for one floppy drive. Facing the socket's contacts. Contact 1 is marked and odd contacts are ground. The even contacts follow the TEAC 3.5-inch drive: DRIVE SELECT 0 (10) is grounded by a jumper and MOTOR ON (16) by a switch. WRITE GATE (24) is grounded by a switch that the user closes before the run and opens after it. Contacts: 1 GND, 2 open, 3 GND, 4 open, 5 GND, 6 open, 7 GND, 8 open, 9 GND, 10 GND, 11 GND, 12 open, 13 GND, 14 open, 15 GND, 16 GND, 17 GND, 18 open, 19 GND, 20 open, 21 GND, 22 WRITE DATA, 23 GND, 24 GND, 25 GND, 26 open, 27 GND, 28 open, 29 GND, 30 open, 31 GND, 32 open, 33 GND, 34 open<br>J3: 2 screw terminals for the zone jumpers. Wires enter from the front, numbered from the left. Contacts: 1 zone 0, 2 zone 1 | VCC_IO | fast 3 4 9 10 15 21 22 27 28 33 34 40 48; ID fast 42 45 46 | Q1 gate 100 kΩ to ground, so WRITE DATA is released while the board is off. U1's delayed input: 10 kΩ and 68 pF. Termination: None. The drive terminates its inputs: 1 kΩ on the TEAC drive, 150 Ω on the Shugart 455 and 465 | None on the adapter. Odd contacts are target-side ground | OUT_EN low: no more pulses. WRITE GATE stays closed until the user opens its switch, and the drive writes a steady state meanwhile |
| Floppy, 34-pin read | J2: 34-pin ribbon socket for one floppy drive. Facing the socket's contacts. Contact 1 is marked and odd contacts are ground. The even contacts follow the TEAC 3.5-inch drive: DRIVE SELECT 0 (10) is grounded by a jumper and MOTOR ON (16) by a switch. WRITE GATE (24) is left to the drive's pull-up. Contacts: 1 GND, 2 open, 3 GND, 4 open, 5 GND, 6 open, 7 GND, 8 open, 9 GND, 10 GND, 11 GND, 12 open, 13 GND, 14 open, 15 GND, 16 GND, 17 GND, 18 open, 19 GND, 20 open, 21 GND, 22 open, 23 GND, 24 open, 25 GND, 26 open, 27 GND, 28 open, 29 GND, 30 READ DATA, 31 GND, 32 open, 33 GND, 34 open | VCC_IO, 5V_SW | fast 3 4 9 10 15 21 22 27 28 33 34 40 48; ID fast 42 45 46 | READ DATA 1.5 kΩ to 5V_SW. Termination: None beyond the pull-up | None on the adapter. Odd contacts are target-side ground | OUT_EN low: the input is disconnected. The drive keeps running while its switch is closed |
<!-- end -->

## What each path still needs

Everything in the last column must exist before the path can be called usable.

<!-- needs -->
| Program | What it does | Equipment | Why not, or how it differs | Still missing |
|---|---|---|---|---|
| `iso7816` | Emits the card's answer to reset in the inverse convention at 9600 baud: TS 0x3F, T0 0x00 and the guard time. It never reads, and it gets no reset or clock | None on a card socket: the program is the card | The program sends the answer to reset as a card and has one signal: no clock, reset or supply for a real card in the socket | A reader-side circuit: VCC, CLK and RST outputs and a receive path, none of which the program or the board provides<br>Another image that reads: with a real card, the answer to reset would have to come in, and this one only sends |
| `iso7816`, alternative | As the primary path: the board answers a reset like a card | An ISO 7816 reader on the paddle (J2) that resets the card, supplies the clock and reads the answer to reset. VCC_IO on for the reference; the board takes nothing from the reader | Connector: a card-shaped paddle that goes into a reader, instead of a card socket that takes a real card | A schematic and a simulation of the paddle: an ID-1 board 0.76 mm thick with eight contacts at the ISO 7816-2 positions, which were not read<br>The reader's class (A 5 V, B 3 V, C 1.8 V) and its I/O pull-up: the paddle's low is the board's open drain through its series resistors, which must stay under the reader's low-level limit (ISO 7816-3, not read)<br>A reader that tolerates a card drawing no VCC current<br>The clock: the timing assumes 9600 baud, so a reader with another clock misreads the answer<br>A receive path for the reader's commands; the program has none |
| `hub75` | One 32 x 32 RGB bit-plane scan: 16 row pairs of 32 columns in vertical stripes, shifted at 10 MHz while nOE is high (blanked), latched, then lit for 5 µs with nOE low. One bit plane, then it halts | A 32 x 32 HUB75 panel with its own 5 V supply (up to a few amperes: never from the board) on J2, and the panel's 5 V and ground also on J3 for the nOE pull-up. VCC_IO at 5 V |  | A schematic and a simulation of the adapter<br>The panel's own contact order: there is no official standard. Adafruit's 32x32 panels put CLK, LAT and OE on 9 to 11 and A to D on 13 to 16, where this reference puts A to D on 9 to 12 and CLK, LAT and OE on 13 to 15. Read the labels on the panel<br>Some panels swap green and blue, and 1/32-scan panels use contact 8 for address E<br>Skew between CLK, the six data lines and LAT through the isolators, routing logic, pins and the adapter, against the 40 ns setup<br>Logic level: 74HC inputs at 5 V need a high of 3.5 V, so VCC_IO must be 5 V<br>Blanking at power-up and reset: nOE comes from the panel's supply through 4.7 kΩ and does not depend on the board<br>Which output is which colour: the emulator names UO0 to UO5 only as RGB1/2, and the program lights bit 0 with 5, 1 with 4 and 2 with 3. This map takes UO0 to UO2 as R1, G1, B1 and UO3 to UO5 as B2, G2, R2: confirm it against the source |
| `sd_1bit` | One CMD17 block read on a card that is already initialised, selected and block-addressed: sends the command with CRC-7, checks the R1 index, takes 512 bytes and checks the CRC-16, and shows a status on UO. No initialisation and no card detection | An SDHC or SDXC card that another host has brought to the transfer state and then released, in the socket. VCC_IO at 3.3 V | 704 words, and the loader takes 256 | A schematic and a simulation of the adapter<br>Contact numbers: the nine contacts come from an encyclopedia table. The SD Association's specification (version 7.10, as the emulator cites) was not read: its download asks for the terms to be accepted<br>Pull-up values, the card's own pull-ups and its supply current, from that specification<br>An initialised card: the program has no CMD0, CMD8, ACMD41, CMD2, CMD3 or CMD7, so another host must initialise the card and then let go of CMD and CLK<br>The CMD high level: open drain at the board pin, so the high rises through 10 kΩ. Check it against the 100 ns half period at 5 MHz<br>A shorter program |
| `gpib` | Sends *IDN? and a line feed as an addressed talker: eight data lines active low, DAV low to validate each byte, waits for NDAC high, and EOI low with the last byte. It reads NRFD and NDAC and nothing else: no ATN, IFC or REN, no addressing, no receive | One GPIB listener that is already addressed, such as an instrument in listen-only mode or a bus analyser, on J2 with its own cable. A private two-device bus with no controller. 5V_SW on and the pin level 5 V |  | A schematic and a simulation of the adapter<br>5V_SW current: by the datasheet limits the two transceivers may take about 230 mA (8 channels of 72 mW each in each) before any pull-up current, and 5V_SW gives 500 mA<br>A listener that answers: the program waits for NRFD high and for NDAC low before every byte and never times out<br>The management lines: ATN, IFC and REN stay inactive only because nothing else is on the bus<br>The receptacle's moulded contact numbers against the actual part |
| `camac` | Three fixed reads of station 1, subaddress 0, function 0 at 1 Mtransfer/s: holds B and N1, pulses S1 and S2, reads R1 to R8 at S1 and shows the complemented byte on UIO. It does not drive A or F and never reads Q or X | A CAMAC crate with a module in station 1 that answers N(1) A(0) F(0) on R1 to R8, and no crate controller driving the Dataway | The Dataway's read lines end at the normal stations, and the control station carries the station-number and look-at-me lines instead: a controller that reads R1 to R8 must also occupy a normal station, and no such two-station edge board has been designed | A two-station edge board: the control station's contacts for B, N1, S1 and S2 and a normal station's for R1 to R8. The KEK tables give the order of the 86 contacts but do not print their numbers<br>Pull-up current for B, S1, S2, A, F and R1 to R8: the crate controller normally gives it (2.5 mA at 3.5 V per line, LeCroy 1434A manual 2.10), so this board must<br>A and F must read 0 at every module: tie them, or rely on an absent controller's terminations<br>Strobe widths: S1 lasts about 140 ns in the program and S2 about 200 ns; check them against the Dataway timing (KEK 80-3, Appendix 1)<br>Drivers with wired-OR outputs at the Dataway's negative logic, and receivers for UI0 to UI7 |
| `centronics` | Prints OK, CR and LF: puts each byte on the data lines, waits 960 ns, pulls nSTROBE low for 960 ns, then waits for nACK to pulse and BUSY to drop. It drives no other control line | A Centronics printer with a standard printer cable (36-way plug to 25-way socket) on J2. VCC_IO at 5 V |  | A schematic and a simulation of the adapter<br>A printer that needs no nAUTOFEED, nINIT or nSELECT IN: the adapter pulls them up as a computer does<br>Pull-ups on BUSY and nACK: older printers have open-collector outputs, and the board's 10 kΩ may be the only pull-up<br>The strobe's high level: open drain through the board's 4.7 kΩ pull-up, a rise time to check against the printer's strobe width of 0.5 µs or more |
| `epp` | One address write of 0x31 and one data read: waits for WAIT low, asserts nADDRSTROBE, waits for WAIT high, releases the bus and raises nWRITE, asserts nDATASTROBE, reads at WAIT high and shows the byte on UO3 to UO7. One cycle of each: no interrupt and no reset | A verified EPP peripheral on J2 with a 2 m cable. VCC_IO at 5 V and 5V_SW on |  | A schematic and a simulation of the adapter<br>Byte turnaround: the emulator releases the data bus about 40 ns before nWRITE rises; U1 must turn round without driving against the peripheral<br>Data setup and hold through the open-drain board pins and U1: the program gives about 100 ns from data to strobe and 40 ns from strobe to release<br>A peripheral that starts without a reset pulse on contact 16: the program gives none, and the adapter pulls RESET up<br>The read path: 5 V TTL from the peripheral, 5 V from U1 onto board pins set to 5 V |
| `ibm3270` | Emits one TT/AR response: five quiesce ones, a code violation, a frame of even parity and the ending sequence at 2.3587 Mbit/s, with UO1 high during the send. Reads nothing | An IBM 3274, 3276 or 3174 control unit line, or an analyser, on the BNC | No coax driver has been chosen: the IBM document read describes the frames and not the line, and no document with the coax levels and the BNC's contact numbering was found | A driver: a source for the 75 Ω coax at the display station's level. The IBM 3270 Connection Technical Reference (April 1987) gives the frames and a 5 µs response time, not the levels<br>The BNC's contact numbering from a connector drawing<br>A receiver for the control unit's commands and a program for the whole protocol: this is one response |
| `ibm5250` | Emits one system-unit Poll to station 3: bit sync 1010101010, frame sync 111000, a 16-bit frame with even parity and the end sequence at 1 Mbit/s, with UO1 high during the send. Reads nothing | An AS/400, System/36 or System/38 work station controller port, or an analyser, on the twinax pair | No twinax driver has been chosen: IBM gives 1.8 V and 0.32 V at the driver and a 54.9 Ω termination, and no part with a datasheet was found for them | A driver for 1.8 V and 0.32 V on each conductor of the twinax pair, and 54.9 Ω from each conductor to the shield at the end of the line (IBM, October 1989, 1.0 and Figure 1)<br>The twinax plug: Figure 2 shows the female connector with A, B and shield, and no numbered plug drawing was found<br>Timing: the controller expects the response within its poll window, and the program sends once<br>A receiver for the controller's frames |
| `disk_ii` | Writes one 256-byte 6-and-2 GCR data field with self-sync, prologue and checksum at 4 µs cells on one track, once, then halts | A 5.25-inch double-density drive at 300 rpm on J2 with a blank disk: DRIVE SELECT jumpered, MOTOR ON switched on, WRITE GATE switched on after the motor is up to speed and off after the run | 363 words, and the loader takes 256 | The Apple Disk II drive has a 20-pin interface, not this 34-pin one. This path writes the same cells through a PC-type 5.25-inch drive<br>A schematic and a simulation of the adapter<br>WRITE GATE is a manual switch: the drive erases the track while it is closed, and the program has no output to release it. Use a blank disk<br>Drive control: select is a jumper, the motor a switch, and the head stays where the drive's power-on recalibration left it<br>The write data pulse: 0.5 µs nominal from the converter against 0.1 to 1.1 µs allowed on the TEAC drive. On a Shugart 455 or 465 the input hangs from 150 Ω at 33 mA: check Q1's low level there<br>A shorter program |
| `disk_ii`, alternative | As the primary path | An Apple Disk II drive | 363 words, and the loader takes 256; no connector document for the Apple Disk II drive's 20-pin interface was read. Connector: the Apple Disk II drive's own 20-pin ribbon, which the program was written for | The 20-pin contact numbers and the drive's write data input: a level, as the program sends, or a pulse<br>Power (+12 V and +5 V) and the drive's own enable and step lines<br>A shorter program |
| `c1541` | Writes one 4-to-5 GCR sector header for one of four density zones, chosen by two jumpers, on one track at 300 rpm, once, then halts | A 5.25-inch double-density drive at 300 rpm on J2 with a blank disk: DRIVE SELECT jumpered, MOTOR ON and WRITE GATE switched on as for a data field, and the zone on J3 | 945 words, and the loader takes 256 | A schematic and a simulation of the adapter<br>WRITE GATE is a manual switch: the drive erases the track while it is closed, and the program has no output to release it. Use a blank disk<br>Drive control: select is a jumper, the motor a switch, and the head stays where the drive's power-on recalibration left it<br>The write data pulse: 0.5 µs nominal from the converter against 0.1 to 1.1 µs allowed on the TEAC drive. On a Shugart 455 or 465 the input hangs from 150 Ω at 33 mA: check Q1's low level there<br>A shorter program |
| `mfm` | Reads raw MFM at 500 kbit/s (1 µs cells): waits for a pulse, re-phases on every reversal, decodes the 2T, 3T and 4T intervals, and shows each byte on UO with a strobe on UIO0. It never selects, spins or steps the drive | A 3.5-inch high-density drive on J2 with a formatted MFM disk: DRIVE SELECT jumpered, MOTOR ON switched on and left on, the head on a track by the drive's own power-on recalibration or by hand. The drive has its own power connector. 5V_SW on for the READ DATA pull-up |  | A schematic and a simulation of the adapter<br>Drive control: the program has no select, motor or step output, so the drive is selected by a jumper and started by a switch<br>Pulse width and rise: READ DATA pulses of 0.15 to 0.8 µs through 1.5 kΩ and the ribbon cable, and the program polls for a high<br>A 5.25-inch drive numbers contacts 10, 14 and 16 differently from the TEAC 3.5-inch drive; its jumpers must be set to suit<br>Track 0 only, unless the head is moved by other means |
| `fm` | Writes an FM sync field, the missing-clock ID address mark 0xFE with track 3, head 0, sector 7, size 0 and CRC-16 at 4 µs cells (125 kbit/s), once | A 5.25-inch double-density drive that still writes single density, at 300 rpm on J2 with a blank disk, switched as for a data field. An 8-inch drive turns faster and has another connector: not covered | 423 words, and the loader takes 256 | A schematic and a simulation of the adapter<br>WRITE GATE is a manual switch: the drive erases the track while it is closed, and the program has no output to release it. Use a blank disk<br>Drive control: select is a jumper, the motor a switch, and the head stays where the drive's power-on recalibration left it<br>The write data pulse: 0.5 µs nominal from the converter against 0.1 to 1.1 µs allowed on the TEAC drive. On a Shugart 455 or 465 the input hangs from 150 Ω at 33 mA: check Q1's low level there<br>A shorter program<br>Single density: many 3.5-inch drives do not write FM; check the drive |
<!-- end -->

## Hand-off to the capacity and mating check

For [#103](https://github.com/2AMLogic/workbench-io/issues/103). Paths, contacts and sources are in the CSV and JSON files. These points need a decision or a check there:

| Point | Programs |
|---|---|
| 12 fast pins on one adapter: all eight outputs, two inputs and two two-way pins as open-drain outputs. About 230 mA from 5V_SW for the two transceivers before any pull-up current, against the 500 mA the board gives | `gpib` |
| One adapter ID for two builds (Centronics, EPP). The software cannot tell which is fitted. Count 11 fast pins for Centronics and 12 for EPP, with eight two-way pins used as open-drain outputs in the write phase | `centronics`, `epp` |
| Byte turnaround for EPP: a '245 turned by nWRITE, with the emulator releasing the bus 40 ns before nWRITE rises. Check data setup and hold through the open-drain pins | `epp` |
| 13 fast outputs on one adapter: every output pin and five two-way pins. 5 V logic. Confirm the panel's contact order against its labels | `hub75` |
| 3.3 V only, with the card on VCC_IO. CMD rises through 10 kΩ after an open-drain low: check it at 5 MHz. An initialised card is equipment | `sd_1bit` |
| A card-shaped paddle: an ID-1 board with eight contacts, inserted into a reader. No supply from the board. The reader's class decides the I/O level | `iso7816` |
| One adapter ID for two builds (write, read) and four programs. Jumpers for drive select and zone, switches for motor and write gate, a manual head position. The write-gate switch is the only thing that stops the drive from erasing | `disk_ii`, `c1541`, `fm`, `mfm` |
| A coax driver and a twinax driver with cited levels, and plugs with numbered contacts | `ibm3270`, `ibm5250` |
| A two-station Dataway edge board, the pull-up current for six driven and eight read lines, and the contact numbers of the 86 contacts | `camac` |
| Programs longer than 256 words | `sd_1bit`, `disk_ii`, `c1541`, `fm` |
| Programs that send one frame and never read a reply | `gpib` (it reads only the handshake), `ibm3270`, `ibm5250`, `disk_ii`, `fm` |
| Equipment outside the board: a GPIB listener; a printer; an EPP peripheral; a panel with its supply; an initialised SD card; a smart-card reader; a floppy drive with its supply and a blank disk; a control unit line or analyser; a crate with a module at station 1 | all 13 |

**Reconciliation.** adapters.csv gives these eight adapters 13 programs. The map has 13 keys: none missing, extra or twice. Nine wait and four are
refused, as in [routes.csv](../hardware/next-board/routes.csv). The 38 programs of the USB, audio, timing and sensor adapters are not covered here.

## Format

The [field bus format](planned-field.md#format) applies, with these additions for this batch:

- `planned/parallel.json` has 8 builds and 13 programs, with 2 alternatives.
- A build may ground a contact through a jumper or a switch. The floppy builds ground DRIVE SELECT 0 (contact 10) by a jumper and MOTOR ON
  (16) by a switch, and the write build also WRITE GATE (24) by a switch. Their role is `GND`; the connector's `view` says so.
- A contact that the program neither drives nor reads is `open`, even when a pull-up sits on it or the connector's own name for it is given in `view`.
  The management lines of GPIB, the status lines of the parallel port and the unused data contacts of the SD card are recorded that way.
- A signal name may be absent from [protocols.md](protocols.md) when that row gives one word for a range of pins, such as `→UIO0–7 data`.
  The map then names each pin after the emulator source. Where the row names each pin (`→UO0–3 B/N1/S1/S2`, `←UI0–7 R1–8`), the check compares them.
- A bidirectional push-pull signal (`direction: both`, `drive: push-pull`) is routed in the two-way mode of the routing logic: pull low and release.
  The check requires the same mode for every such signal.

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
- a signal's direction differs from [protocols.md](protocols.md), a named signal carries another name, or the routing logic cannot make the path
- a header, ground or ID contact is wrong, or a connector contact has no role or two
- a channel, rail, return, feed or switched supply is on a contact with another role in the mating view
- a build uses a header or supply that neither adapters.csv nor the path's exact `permission` allows
- two signals use the same board pin, a program signal is there twice, or a switched supply lacks an enable
- a control follows data, a line is held high, or a signal is on the wrong channel or wrongly inverted
- a wide pin would have to send a pulse shorter than 6.25 µs, and the path is not blocked
- a reason, source or prerequisite is missing, or a written file is out of date

**A proposal cannot count as more.** `contact_maps.py` keeps these programs outside the drawn and peripheral maps. `routes.py` keeps them waiting or refused, with an empty route.
When an adapter gets a schematic, its programs move to the contact maps.

## Evidence

| Method | What it covers |
|---|---|
| Schematic | The next board's header only. None for these adapters |
| Connector documents | The 24-pin GPIB receptacle (NI manual), the 25-pin D socket (BeyondLogic pages), the HUB75 socket (one of two community orders in use), the SD card (an encyclopedia table; the SD Association's specification was not read), the ISO 7816 card (an application note's figure; the standard was not read) and the 34-pin floppy ribbon (TEAC and Shugart manuals from an archive). The CAMAC order is from a scan read by text recognition, without contact numbers |
| Data sheets and specifications | Transceiver pins, levels and limits: SN75160B, SN75161B, SN74HCT245, SN74LVC1G04, SN74LVC1G86, the TEAC drive, the Shugart drive, the IBM twinax levels |
| Calculation | Bit times, pulse widths and the 5V_SW budget of the GPIB transceivers |
| Logic simulation | The proposed settings pass both levels in the right direction through `router.v`. No timing, no levels and no protocol |
| Electrical simulation | None for the adapters. [`next_pins.py`](../hardware/sim/next_pins.py) has the pin cells alone |
| Measurement | None |
