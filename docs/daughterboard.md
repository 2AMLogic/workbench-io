# Emulator daughterboard

The contract between the emulator daughterboard and the main board. **Design only, 2026-12-27: nothing has been built or
tested.** Dimensions are in mm. Emulator facts are from commit
[`267ac84`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/tree/267ac84e199e9c166766bb65046255d6f75231f1).

| Daughterboard edge | Main board slot |
|---|---|
| ![Daughterboard edge](images/daughterboard-edge.png) | ![Main board slot](images/daughterboard-slot.png) |

## Contacts

Seen from above, with the cut corner at top left. Numbers run down the left side and up the right, like a DIP chip.
"Icepi pin" is the 40-pin header pin on an Icepi Zero that carries the same signal. A dash means no connection.

<!-- contacts:begin -->
| Left | Signal | Icepi pin | | Right | Signal | Icepi pin |
|---:|---|---|---|---:|---|---|
| 1 | `3V3` | - | | 40 | `KEY` | - |
| 2 | `GND` | GND | | 39 | `UO7` | 10 |
| 3 | `CLK` | - | | 38 | `UO6` | 8 |
| 4 | `RST_N` | - | | 37 | `GND` | GND |
| 5 | `ENA` | - | | 36 | `UIO7` | 16 |
| 6 | `SEL_RST_N` | - | | 35 | `UIO6` | 15 |
| 7 | `GND` | GND | | 34 | `UIO5` | 40 |
| 8 | `UI0` | 27 | | 33 | `UIO4` | 38 |
| 9 | `UI1` | 28 | | 32 | `GND` | GND |
| 10 | `UI2` | 3 | | 31 | `UIO3` | 35 |
| 11 | `UI3` | 5 | | 30 | `UIO2` | 12 |
| 12 | `GND` | GND | | 29 | `UIO1` | 11 |
| 13 | `UI4` | 7 | | 28 | `UIO0` | 36 |
| 14 | `UI5` | 29 | | 27 | `GND` | GND |
| 15 | `UI6` | 31 | | 26 | `UO5` | 33 |
| 16 | `UI7` | 26 | | 25 | `UO4` | 32 |
| 17 | `GND` | GND | | 24 | `UO3` | 23 |
| 18 | `UO0` | 24 | | 23 | `UO2` | 19 |
| 19 | `UO1` | 21 | | 22 | `GND` | GND |
| 20 | `SEL_INC` | - | | 21 | `3V3` | - |
<!-- contacts:end -->

| Signals | Direction, seen from the daughterboard | Use |
|---|---|---|
| `UI0`-`UI7` | in | Emulator inputs. `UI0` is program data and `UI7` is program mode while loading; `UI5` and `UI6` are start-up straps |
| `UO0`-`UO7` | out | Emulator outputs. Always driven, so they are never a safe "off" |
| `UIO0`-`UIO7` | both | Two-way pins. The shipped SPI, I2C, SWD and JTAG programs use `UIO0`-`UIO3` |
| `CLK`, `RST_N` | in | 50 MHz clock, and reset (active low) |
| `ENA`, `SEL_RST_N`, `SEL_INC` | in | Picks our design on a shared Tiny Tapeout chip: its `ctrl_ena`, `ctrl_sel_rst_n` and `ctrl_sel_inc` ([how they work](https://tinytapeout.com/guides/get-started-had-gf0p2/), described there for another run). An FPGA version may ignore them |
| `3V3`, `GND` | power | Everything else the chip needs, such as its core supply, is made on the daughterboard |
| `KEY` | none | Missing on purpose |

- **Fast lines** are `CLK`, `UO0`-`UO7` and `UIO0`-`UIO7`. Each is at most two contacts from a `GND` in
  its own row.
- **The main board pulls `RST_N`, `ENA` and `SEL_RST_N` low**, so the emulator stays in reset until the controller starts it.
- All signals are 3.3 V.

## Shape

| | Value |
|---|---|
| Outline | 26.0 × 54.0, 1.6 thick, 1.4 corner cut beside contact 1 |
| Contacts | 39, in two rows of 20 positions at 2.54 pitch. Position 40 is empty |
| Half holes on the edge | 0.8 hole centred on the outline, 1.5 pad, top and bottom |
| Full holes | 1.0 hole, 1.7 pad, rows 22.86 (0.9 inch) apart |
| Main board land | 2.4 × 1.7, reaching 1.6 beyond the daughterboard's edge |
| Clear width between the rows | 21.1 |

**Two ways to fit it**

- **Soldered flat** on the lands. The underside must stay flat, with no parts.
- **On pins**, through the full holes into two 20-way sockets.

**Fitting it backwards**

- **On pins:** leave position 40 of the daughterboard without a pin and plug position 40 of the main board's socket. A
  board turned round puts the pin of contact 20 against the plug, so it does not go in.
- **Soldered flat:** nothing blocks it. The cut corner matches the outline printed on the main board, and the empty
  position is next to the word KEY.
- As a backstop, `3V3` and `GND` sit where a board turned round finds `3V3` and `GND` again, so the supply is not
  shorted. Signals would still meet the wrong ones.

## Board maker rules

Pages read 2026-12-27.

| | This design | [JLCPCB capabilities](https://jlcpcb.com/capabilities/pcb-capabilities) | [JLCPCB guide](https://jlcpcb.com/blog/142-castellated-pcbs-introduction-and-design-requirements), updated 2026-12-07 | [PCBWay guide](https://pcbway.com/pcb_prototype/What_are_Plated_Half_Holes_Castellated_Holes_.html) | [Eurocircuits](https://www.eurocircuits.com/blog/castellations-on-a-pcb/) |
|---|---|---|---|---|---|
| Half-hole size | 0.8 | at least 0.5 | at least 0.6 | at least 0.4, usually 0.6 | at least 0.5, 0.8 advised |
| Gap between half holes | 1.74 | at least 0.5 | at least 0.6 | at least 0.55 | not stated |
| Pad | 1.5 (0.35 ring) | not stated for half holes | 0.25 ring advised | as for a normal hole | hole + 0.70 = 1.5 |
| Half hole to the end of the board, or to the cut corner | 2.47, or 1.07 | at least 1 | at least 1.0 | not stated | not stated |
| Smallest board | 26 × 54 | 10 × 10 | 10 × 10 | not stated | not stated |

The half hole and the full hole behind it are 0.67 apart, edge to edge. JLCPCB's two pages disagree on the minimum size;
this design meets both. Ask the chosen maker to confirm before ordering, and choose ENIG finish, which Eurocircuits
advises for half holes.

## The three versions

All parts go on the top side, between the rows.

| Version | Fit | Not known yet |
|---|---|---|
| A: FPGA | The Icepi Zero's FPGA is an `LFE5U-25F-6BG256C`. Its body has to fit the 21.1 clear width with room for flash, clock and supplies | Which FPGA. Body size to be taken from its datasheet |
| B: packaged chip | Tiny Tapeout [expects its chips in QFN packages](https://tinytapeout.com/specs/pcb/) (written for earlier runs) | Package, pin list and supplies for this run |
| C: bare die | Bonded to pads on the top and covered. The underside stays flat | Whether bare dies are available, die size, bond pads and the height of the cover |

## Icepi Zero stand-in

The adapter plugs onto the Icepi Zero's 40-pin header and brings its signals to this slot. The pins above were checked
against the published v1.3 and v1.4 board files at
[`c40cd7d`](https://github.com/cheyao/icepi-zero/tree/c40cd7db8f5d5fe89fabb62617a3a542e867a83c) and the emulator's
`icepi_zero.lpf`.

**All 24 emulator signals reach the header, so the FPGA wrapper needs no change for this use.** The stand-in does not
follow the whole contract, though:

| Contract | On the Icepi Zero |
|---|---|
| Main board supplies `CLK`, `RST_N`, `ENA` | It uses its own crystal, resets from its USB link, and is always enabled. The adapter leaves these contacts open |
| Main board loads programs | Programs load over the Icepi Zero's own USB port |
| `UI0`-`UI7` come from the main board | Only while a program runs, and only the bits released with the host's `host_mask` setting. All are held by the USB link at power-up |
| Main board supplies 3.3 V | The Icepi Zero powers itself. The adapter joins `GND` only, and leaves header pins 1, 2, 4 and 17 open so two supplies never meet |

**What the main board and adapter must do because of this**

1. **One side can be powered without the other.** Put a series resistor in each `UI` line on the adapter, 1 kΩ to start
   (about 3 mA at most, calculated). The parts facing `UO` and `UIO` on the main board must accept a signal while they
   have no power.
2. **The main board cannot see a program load on the stand-in.** Header pin 22 carries the emulator's reset and pin 18
   goes high once a program is running. Bring both to a small header on the adapter, so the main board can keep its
   outputs off until pin 18 is high. A chip has no such signal, but there the main board does the loading itself.

## Files and checks

`hardware/daughterboard/contacts.csv` is the source. `generate.py` writes the KiCad symbol, both footprints, the check
boards and the table above; `generate.py --check` fails if any of them is out of date.

| Check, 2026-12-27 | Result |
|---|---|
| `kicad-cli` 10.0.9 design rules, both check boards | No violations. 8 unconnected items on each: the repeated `3V3` and `GND` contacts, because the check boards have no traces |
| `kicad-cli` 10.0.9 electrical rules, symbol | No violations. Every pin is marked unconnected, so this checks the symbol, not a circuit |
| `kct` 0.37.0 `validate-footprints`, slot | 39 reports, waived: each contact's land and hole overlap by 0.08. They have the same number and are meant to be one piece of copper |
| `kct` 0.37.0 `footprint check-fit` | Not run to a result: it needs a project file with a maker's quotation |
| `hardware/check_pinouts.py`, 2026-12-28 | Passes. All 40 contacts agree with `contacts.csv`, contact by contact, in both symbols and both footprints, on both sides: the typed symbol and the slot on the main board, the passive symbol and the edge on the adapter. Documents only. Result in [schematics.md](schematics.md#symbols-against-the-datasheets-2026-12-28) |

Contact 40 is in the symbol and in the main board's footprint, but has no pad on the daughterboard.
