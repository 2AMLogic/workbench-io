# Layout

This page covers the first board and its Icepi adapter. The next board has [its own layout section](next-board.md#layout).

**Design only, 2026-12-27. No board has been ordered, built or tested.** Both boards are placed and every net is routed.
KiCad's design-rule checks report no errors and no open connections, and one accepted warning on the adapter. See [Checks](#checks-2027-01-01). The two questions
for the maker under [Design rules](#design-rules) come before any order. Schematics: [schematics.md](schematics.md).
Parts: [parts.md](parts.md). Contacts: [daughterboard.md](daughterboard.md).

| Board | Size | Layers | KiCad project | Views |
|---|---|---|---|---|
| Main board | 120 × 90 mm, 3 mm corners, 4 × 3.2 mm mounting holes | 4 | `hardware/main-board` | [top](images/main-board-top.png), [bottom](images/main-board-bottom.png) |
| Icepi Zero adapter | 26 × 54 mm, 1.4 mm cut corner beside contact 1, as in daughterboard.md | 2 | `hardware/icepi-adapter` | [top](images/icepi-adapter-top.png), [bottom](images/icepi-adapter-bottom.png) |

The views are computer renders of the board files, not photos. A part shows only where KiCad has a 3D model for it.

**Ordering the boards needs Robb's approval and is not done.** Nothing here has been made.

## How the boards are made

| Script | Writes |
|---|---|
| `hardware/route_boards.py` | Exports the placed boards, routes them with [Freerouting](https://github.com/freerouting/freerouting) 2.6.0 and saves `hardware/<board>/<board>.ses` |
| `hardware/generate_boards.py` | Places all footprints, adds the saved routing and extra ground vias, refills the zones and runs KiCad DRC with schematic parity |
| `hardware/lib/kicpcb.py` | Board writer: footprints, fiducials, zones, session import, ground vias, and checks for vias in solder pads and for the fiducials |
| `hardware/export_fab.py` | Gerbers, drill files, placement files, bills of materials, renders and fabrication checksums |

Edit the scripts to update the generated layout. After a change to the placement, the netlist or a design rule, run
`route_boards.py` first (it needs Java and the Freerouting jar, and takes about 15 minutes). The result is committed, so
`generate_boards.py` needs only KiCad and gives the same board each time. `python3 hardware/generate_boards.py --check` regenerates both boards in a
temporary directory and compares their KiCad files, DRC results and these layout notes. Use `--only=icepi-adapter` or
`--only=main-board` to check one board. The generator assigns stable KiCad item IDs. The committed files were written with
KiCad 10.0.9. Another version, even a patch release, can write the same board differently, so `--check` stops and names both
versions instead of comparing. **It passes on the machine that wrote the files. On another machine with KiCad 10.0.9 a reviewer saw
it fail, because some zone fills came out with slightly different outlines.** We do not know why. If that happens, compare the rest: the
placement, tracks and DRC counts are fixed by the script and the saved routing. Use the same footprint libraries. The report check compares open connections by net because
KiCad may select different tracks or vias to illustrate the same open connection. The committed reports keep the original
item details.

The layout regression tests need only KiCad, with its Python module and footprints: `python3 -m unittest discover -s hardware -p test_layout.py`.

KiCad does not report vias in surface-mount pads, where solder would drain into the hole. `generate_boards.py` stops if it
finds one. The exception is the controller's thermal pad, which needs its nine vias.

## Design rules

The maker is [JLCPCB](https://jlcpcb.com/capabilities/pcb-capabilities); its figures below were read on 2026-12-27.

| Rule | This design | JLCPCB's minimum |
|---|---|---|
| Signal track and clearance | 0.15 mm, 0.15 mm | 0.15 mm / 0.15 mm, 1 oz copper, under solder mask |
| Supply tracks | 0.3 mm, and 0.5 mm for USB `VBUS`; down to 0.15 mm where one enters a fine-pitch pad | as above |
| Plated hole to track | 0.28 mm, by a custom rule in `*.kicad_dru` | 0.28 mm, 0.35 mm advised |
| Via | main board 0.2 mm hole, 0.45 mm pad; adapter 0.3 mm, 0.6 mm | 0.15 mm / 0.25 mm; 0.2 mm hole preferred; a 0.2 mm hole costs more only with a pad under 0.45 mm |
| Hole to hole | 0.45 mm for pads; 0.25 mm between vias, by a custom rule | 0.2 mm between vias, 0.45 mm between pad holes |
| Copper to board edge | 0.3 mm | 0.2 mm |
| Non-plated hole to copper | 0.19 mm | 0.2 mm, see the note below |
| Layer count, thickness | 4 and 2; 1.6 mm | 1 to 32; 0.4 to 4.5 mm |
| Board size | 120 × 90 mm, 26 × 54 mm | 10 × 10 mm for castellated boards |
| Castellated half holes | 0.8 mm hole, 1.5 mm pad, 2.54 mm pitch | 0.5 mm hole, 0.5 mm hole to hole |
| Silkscreen to pad | checked; clipped to the solder mask in the Gerbers | 0.15 mm |

Notes:

- **Ask the maker about the controller before ordering.** The RP2350B's pads are 0.2 mm wide at 0.4 mm pitch. JLCPCB's page
  lists a minimum SMD pad of 0.25 × 0.25 mm under component spacing, which may refer to assembly rather than to making the
  board.
- **The USB-C receptacle footprint has 0.19 mm between its locating holes and the adjacent ground pads.** That is fixed by
  the connector (GCT USB4105) and is 0.01 mm under JLCPCB's figure for a non-plated hole. The board's hole clearance rule is
  set to 0.19 mm for this reason.
- ENIG finish, as daughterboard.md advises for half holes.

**Stackup of the main board:** layer 1 signal, layer 2 ground plane, layer 3 3.3 V plane with a strip of `VT` under
the sending buffers, layer 4 signal. 1.6 mm, 1 oz outer and 0.5 oz inner copper, JLCPCB's standard 4-layer build. The current
layout has no specified impedance.

## Fiducials

An assembly machine's camera aligns a board to round copper marks. **No machine has used these.** The marks sit on the boards
themselves, not on the rails of a panel. They have no solder paste and no place in the parts or placement lists. The global marks are KiCad's
own footprint. The local ones are ours, in `hardware/lib/workbench_io.pretty`, because KiCad's 0.5 mm footprint calls its pad global in the Gerber files.

| Mark | Bare copper | Solder mask opening | Other copper, silkscreen, parts and paste stay |
|---|---:|---:|---|
| Global, `FID1` to `FID3` | 1 mm | 2 mm | 1.1 mm from the centre: 0.6 mm from the mark's copper, 0.1 mm outside the opening |
| Local, `FID4` and `FID5` | 0.5 mm | 1 mm | 0.6 mm from the centre: 0.35 mm from the mark's copper, 0.1 mm outside the opening |

A pad's paste counts at its exported size, including any solder paste margin.

The three global marks are near three corners. The triangle's sides differ by at least 2 mm, so the marks do not match a board that is turned. Each mark is at least 5 mm from the line through the other two.

| Board | Side a machine places | Global marks, x and y in mm from the top left | Local marks |
|---|---|---|---|
| Main board | Top. It has no parts underneath | (4, 9.5), (110, 4), (4, 77) | (50.7, 17.1) and (37.5, 31.8), at opposite corners of `U1`, which has 0.4 mm pitch |
| Icepi adapter | Top. It has no parts underneath | (4, 4), (22, 4.75), (22, 50) | None |
| Next board's eight adapters | Top. `J1` underneath is soldered by hand | [next-board.md](next-board.md#assembly-of-the-adapters) | None |

`generate_boards.py`, `next-board/adapter_boards.py` and the layout tests use the same check, `mark_faults` in `hardware/lib/kicpcb.py`. It fails when a mark is
missing, covered, outside the board or marked with the wrong role, when the global marks are nearly in a line, and when a board gets a surface-mount part underneath without marks there. The router does not know the
marks' clearance, so a new routing can pass too close. The generator then stops and names the track. Our sizes and distances are
a choice, not the maker's figures. Ask the maker about its own, and about the distance to the board edge, before any order.

## Floorplan of the main board

Seen from the top. The emulator slot is at the left with contacts 1 to 20 on its right, next to the controller. This places
the clock, `UI` and control lines on the controller side of the slot. The floorplan allows `UIO` lines to pass under the slot
on the bottom layer.

| Region | What is there |
|---|---|
| Left | Slot `J2`, then a column of series resistors and pull-downs for the lines that go to the emulator |
| Top left | USB-C, fuse, 3.3 V regulator, flash, boot button. The supply path between them is drawn by the script, 0.5 to 0.8 mm wide, and locked before routing |
| Centre left | Controller `U1`, turned so its 11 select lines face the gates. A capacitor within 3.4 mm of each 3.3 V pin, the core regulator's inductor and capacitors beside its pins, the crystal below right; debug header and reset button below |
| Top right | Lock-out (`U5` to `U9`), the voltage switch `U39`, stand-in headers `J6`, `JP1`, `JP2` |
| Centre | Fifteen horizontal lanes, one per line: NAND gate, receiver, sender, then the 220 Ω and pull-down resistors |
| Centre right | Two-way switch `U29` and its reference `U30`, `U40` |
| Right | ESD arrays `U34` to `U38` beside the target connectors `J3`, `J4`; fuse `F2` from pin 1 |
| Bottom left | Light array with its names, below the slot |
| Bottom centre | Light microcontroller `U41`, below the lanes. Its programming header `J22`, and the headers `+5V` and `+3V3`, above the lights |
| Below the debug header | Practice switch `U43`, on the way of `UIO2` and `UIO3` from the slot |
| Bottom, and top right | Test headers in rows, each with the signal name above and `G` below. The board is 10 mm taller than before for these and the lights |
| Bottom right | DAC `U31`, buffer `U32`, analogue switches `U33` |

Protection and output-enable parts stay where the schematics put them: every `T_` line meets its ESD array after its series
resistor and before its connector, each gate sits beside the buffer it enables, and `OUT_EN` reaches the gates from the
lock-out above. No schematic change was needed for the layout.

## Ground returns of the fast lines

Fast lines are `CLK`, `UO0`-`UO7` and `UIO0`-`UIO7`, as daughterboard.md defines them. On the main board `UO3` to
`UO7` go only to the controller.

- **At the connectors** — The slot places each fast line within two contacts of ground, and the even pins of `J3`
  provide adjacent ground contacts.
- **Along the route** — Layer 2 is an unbroken ground plane apart from the holes through it, next to the top layer in
  the maker's standard build. The bottom layer faces the 3.3 V and `VT` plane, so its ground return is the ground copper
  that fills the free space on the bottom layer beside the tracks. The top layer has the same fill.
- **At a layer change** — The script adds a ground via beside each via of a fast line where one fits within 2 mm and none
  is there already. The last column gives the distance for the worst via of the line.

`Incomplete` in the table marks a net that the rule check reports as open. Lengths add up every track of the net, branches
included, so they are longer than the path of one signal. The `C_` rows are the controller side of the series resistors.

<!-- fast:begin -->
| Line | Between | In the rule check | Top / bottom copper | Layer changes | Farthest from a ground via |
|---|---|---|---:|---:|---:|
| `CLK` | slot J2 to series resistor | Connected | 4 / 0 mm | 0 | — |
| `C_CLK` | series resistor to controller U1 | Connected | 19 / 33 mm | 4 | 3.7 mm |
| `UI0` | slot J2 to series resistor | Connected | 2 / 0 mm | 0 | — |
| `C_UI0` | series resistor to controller U1 | Connected | 28 / 19 mm | 8 | 3.3 mm |
| `UI1` | slot J2 to series resistor | Connected | 35 / 27 mm | 1 | 0.7 mm |
| `C_UI1` | series resistor to controller U1 | Connected | 8 / 22 mm | 2 | 1.8 mm |
| `UI2` | slot J2 to series resistor | Connected | 35 / 30 mm | 3 | 1.0 mm |
| `C_UI2` | series resistor to controller U1 | Connected | 10 / 18 mm | 4 | 4.7 mm |
| `UI3` | slot J2 to series resistor | Connected | 2 / 0 mm | 0 | — |
| `C_UI3` | series resistor to controller U1 | Connected | 14 / 30 mm | 6 | 2.6 mm |
| `UI4` | slot J2 to series resistor | Connected | 16 / 92 mm | 3 | 3.5 mm |
| `C_UI4` | series resistor to controller U1 | Connected | 8 / 11 mm | 2 | 2.1 mm |
| `UI5` | slot J2 to series resistor | Connected | 2 / 0 mm | 0 | — |
| `C_UI5` | series resistor to controller U1 | Connected | 10 / 25 mm | 4 | 4.4 mm |
| `UI6` | slot J2 to series resistor | Connected | 2 / 0 mm | 0 | — |
| `C_UI6` | series resistor to controller U1 | Connected | 11 / 4 mm | 4 | 1.6 mm |
| `UI7` | slot J2 to series resistor | Connected | 37 / 14 mm | 1 | 1.0 mm |
| `C_UI7` | series resistor to controller U1 | Connected | 14 / 3 mm | 2 | 2.6 mm |
| `UIO0` | slot J2 to buffers U10, U15 and U26, U27 | Connected | 59 / 39 mm | 3 | 1.7 mm |
| `UIO1` | slot J2 to buffers U10, U15 and U26, U27 | Connected | 85 / 4 mm | 2 | 1.7 mm |
| `UIO2` | slot J2 to buffers U10, U15 and U26, U27 | Connected | 57 / 64 mm | 7 | 4.9 mm |
| `UIO3` | slot J2 to buffers U10, U15 and U26, U27 | Connected | 67 / 54 mm | 7 | 4.6 mm |
| `UIO4` | slot J2 to buffers U10, U15 and U26, U27 | Connected | 59 / 39 mm | 6 | 2.7 mm |
| `UIO5` | slot J2 to buffers U10, U15 and U26, U27 | Connected | 63 / 14 mm | 6 | 2.6 mm |
| `UIO6` | slot J2 to buffers U10, U15 and U26, U27 | Connected | 65 / 50 mm | 7 | 1.9 mm |
| `UIO7` | slot J2 to buffers U10, U15 and U26, U27 | Connected | 77 / 18 mm | 3 | 1.2 mm |
| `UO0` | slot J2 to controller resistor and buffer U20 | Connected | 44 / 24 mm | 4 | 1.6 mm |
| `UO1` | slot J2 to controller resistor and buffer U20 | Connected | 15 / 73 mm | 4 | 2.0 mm |
| `UO2` | slot J2 to controller resistor and buffer U20 | Connected | 43 / 93 mm | 2 | 1.7 mm |
| `UO3` | slot J2 to controller resistor | Connected | 36 / 0 mm | 0 | — |
| `UO4` | slot J2 to controller resistor | Connected | 36 / 0 mm | 0 | — |
| `UO5` | slot J2 to controller resistor | Connected | 36 / 0 mm | 0 | — |
| `UO6` | slot J2 to controller resistor | Connected | 24 / 20 mm | 1 | 1.0 mm |
| `UO7` | slot J2 to controller resistor | Connected | 33 / 13 mm | 2 | 5.1 mm |

The target-side (`T_`) nets run from the series resistor through the ESD protection to the target connector.

| Line | In the rule check | Top / bottom copper | Layer changes | Farthest from a ground via |
|---|---|---:|---:|---:|
| `T_AN1` | Connected | 11 / 36 mm | 1 | 5.3 mm |
| `T_AN2` | Connected | 13 / 19 mm | 2 | 7.4 mm |
| `T_UI1` | Connected | 17 / 37 mm | 2 | 1.7 mm |
| `T_UI2` | Connected | 18 / 26 mm | 3 | 1.0 mm |
| `T_UI4` | Connected | 22 / 16 mm | 2 | 0.7 mm |
| `T_UIO0` | Connected | 15 / 51 mm | 2 | 1.6 mm |
| `T_UIO1` | Connected | 30 / 36 mm | 2 | 0.7 mm |
| `T_UIO2` | Connected | 14 / 48 mm | 2 | 1.0 mm |
| `T_UIO3` | Connected | 22 / 56 mm | 3 | 1.3 mm |
| `T_UIO4` | Connected | 15 / 29 mm | 2 | 1.8 mm |
| `T_UIO5` | Connected | 28 / 13 mm | 2 | 0.7 mm |
| `T_UIO6` | Connected | 34 / 11 mm | 1 | 0.7 mm |
| `T_UIO7` | Connected | 36 / 3 mm | 1 | 0.7 mm |
| `T_UO0` | Connected | 37 / 8 mm | 1 | 1.2 mm |
| `T_UO1` | Connected | 22 / 23 mm | 2 | 0.7 mm |
| `T_UO2` | Connected | 12 / 57 mm | 4 | 1.7 mm |
<!-- fast:end -->

**Compared with the layout before the bring-up aids**, which was 10 mm shorter, and with the first version of these aids. Length is
all copper of the net, branches included.

| Line | Length: before / first version / now | Layer changes: before / first version / now |
|---|---:|---:|
| `CLK` | 2 / 40 / 4 mm | 0 / 1 / 0 |
| `C_CLK` | 40 / 50 / 52 mm | 2 / 4 / 4 |
| `UIO0` | 91 / 124 / 98 mm | 1 / 5 / 3 |
| `UIO1` | 85 / 147 / 89 mm | 6 / 4 / 2 |
| `UIO2` | 126 / 129 / 121 mm | 1 / 4 / 7 |
| `UIO3` | 137 / 120 / 121 mm | 4 / 6 / 7 |
| `UIO4` | 78 / 105 / 98 mm | 3 / 5 / 6 |
| `UIO5` | 83 / 102 / 78 mm | 2 / 3 / 6 |
| `UIO6` | 92 / 99 / 115 mm | 3 / 9 / 7 |
| `UIO7` | 90 / 92 / 95 mm | 4 / 8 / 3 |
| `UO0` | 62 / 72 / 69 mm | 4 / 3 / 4 |
| `UO1` | 72 / 68 / 88 mm | 3 / 4 / 4 |
| `UO2` | 99 / 98 / 136 mm | 3 / 3 / 2 |

The eight `UIO` lines add up to 782, 919 and 816 mm, with 24, 44 and 41 layer changes. What changed since the first version:

- The light microcontroller moved out from between the slot and the lanes, where every `UIO` line passes, to below the lanes.
- The headers `UIO0` and `UIO1` hang on the light's resistor, so each line has one tap instead of two. The tap of `CLK` sits beside
  R15 and no longer hangs on a 37 mm branch.
- The router routes `UIO0` to `UIO3` first.

**`UIO0` to `UIO3`, `UIO5` and `UIO7` are now at most 7 mm longer than before the aids, or shorter.** `UIO4` and `UIO6` are 20 and
23 mm longer, `UO2` 37 mm, `UO1` 16 mm and `C_CLK` 12 mm. At 5.9 ps/mm (calculated) the worst of these is 0.2 ns. Most lines still change layers more
often than before: the board carries 113 more footprints. The table above shows how far the nearest ground via is.
This respin took six router runs with different seeds and priorities. One finished and is used here. The other five were stopped
early, with 8 to 25 connections still open, so a better routing may exist.

R194 and R195 came after that run. A script split `OUT_OK` and `OUT_EN` beside the controller in `main-board.ses`, and no other track
moved. A new run of `route_boards.py` replaces this.

<!-- adapter-returns:begin -->
The adapter routes the same lines from the Icepi Zero socket to the edge contacts, with 1 kΩ in each
`UI` line and in `UO3`. The 2-layer board has ground pours on both sides. The through-hole ground contacts and the
ground vias join the two pours.
<!-- adapter-returns:end -->

## Fabrication files

Run `python3 hardware/export_fab.py` to generate fabrication output for local inspection in `hardware/<board>/fab/`, and for the
next board's eight adapters in `hardware/next-board/adapters/<name>/fab/`. The adapters get Gerbers, drill files and placement
files, but no BOM or views. The views need KiCad's 3D model library. Without it KiCad leaves out the parts and reports no error.
The repository tracks the checksums, BOMs and PNG views. `python3 hardware/export_fab.py --check` regenerates the exports
in a temporary directory and verifies the BOMs and fabrication checksums. The check verifies that KiCad can render both
views of each board and that the committed PNGs exist. It renders those views at 200 × 140 and discards them, because it
compares no pixels; a normal export writes the 2000 × 1400 views. The fabrication checksums ignore KiCad's exporter
version and timestamps.

| File | Command |
|---|---|
| Gerbers | `kicad-cli pcb export gerbers --layers <copper, paste, silk, mask, Edge.Cuts> --no-x2 --disable-aperture-macros --subtract-soldermask` |
| Drill files | `kicad-cli pcb export drill --format excellon --excellon-units mm --excellon-separate-th` |
| Placement | `kicad-cli pcb export pos --format csv --units mm --side both` |
| Bill of materials | `kicad-cli sch export bom --group-by Value,Tolerance,Footprint,MPN,DNP`. The seven voltage-window resistors and two target pull-ups have separate 0.1% rows |
| Renders | `kicad-cli pcb render --side top` and `--side bottom` |

Both boards exclude `J2` from the BOM. The main board provides the lands and the adapter provides the edge contacts.
Contact 40 is the key. Solder the daughterboard flat or fit two optional 20-way 2.54 mm sockets with position 40 blocked.
The check reports the board and references for any missing manufacturer part number on a populated BOM row.
See [parts and stock](parts.md#ordering-parts) before review. Robb approves any order.

## Checks, 2027-01-01

`kicad-cli` checks design rules and schematic parity after refilling the zones. Each committed DRC JSON report and each
section below records the exact KiCad version used. The generator supplies the footprint libraries it used for placement to DRC.

    kicad-cli pcb drc --schematic-parity --severity-all --refill-zones --save-board --format json hardware/<board>/<board>.kicad_pcb

<!-- drc:begin -->
<!-- drc:main-board:begin -->
### main-board

Written with KiCad 10.0.9.

| Result | Count |
|---|---:|
| Errors and warnings | 0 |

Checks switched off, and why:

- `footprint_filters_mismatch` — compares a footprint's name with the symbol's suggested patterns, a library hint and not a board rule.
- `footprint_type_mismatch` — compares a footprint's SMD or through-hole attribute with its pads, not copper; check the placement files before any assembly.
- `missing_courtyard` — reports footprints with no courtyard outline; overlaps of the courtyards that exist are still checked.
- `track_not_centered_on_via` — reports a track that meets a via off centre; open connections are still checked.
- `tuning_profile_track_geometries` — the project defines no tuning profile or controlled impedance.

<!-- drc:main-board:end -->
<!-- drc:icepi-adapter:begin -->
### icepi-adapter

Written with KiCad 10.0.9.

| Result | Count |
|---|---:|
| warning net_conflict | 1 |

Checks switched off, and why:

- `footprint_filters_mismatch` — compares a footprint's name with the symbol's suggested patterns, a library hint and not a board rule.
- `footprint_type_mismatch` — compares a footprint's SMD or through-hole attribute with its pads, not copper; check the placement files before any assembly.
- `missing_courtyard` — reports footprints with no courtyard outline; overlaps of the courtyards that exist are still checked.
- `track_not_centered_on_via` — reports a track that meets a via off centre; open connections are still checked.
- `tuning_profile_track_geometries` — the project defines no tuning profile or controlled impedance.

Other findings

- warning net_conflict — No pad found for pin 40 in schematic (Footprint J2 at (13.0, 27.0)). Accepted: contact 40 is the key position of daughterboard.md; it has no copper on purpose.
<!-- drc:icepi-adapter:end -->
<!-- drc:end -->

**Limits of these checks**

- The rule check covers geometry, not signal integrity or heat.
- A second checker, `kct check --mfr jlcpcb` 0.37.0, still reports findings. The ones about copper and holes: the controller's
  0.2 mm pads (see the first note under Design rules); via holes 0.40 to 0.50 mm apart, where it wants 0.5 mm and the maker's page
  says 0.2 mm; and thin gaps between copper of the same net, mostly a via close to its own pad. No finding was a gap between
  different nets. The rest are mostly about the printed text.
- Some vias sit only 0.01 to 0.1 mm from the pad they serve. They are covered with
  solder mask. Ask the maker whether that is acceptable.
- `UIO2` and `UIO3` are the longest lines, over 100 mm of track with branches. That suits the speeds in parts.md; it has
  not been simulated.
- The placement is by script with the courtyards checked for overlap, not by hand, so some parts are not where a person
  would put them.
- Several symbols were drawn in this repo from datasheet pin tables (see schematics.md). Check them again before ordering.
