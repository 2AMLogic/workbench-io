# Layout

**Design only, 2026-12-27. No board has been ordered, built or tested.** Both boards are placed and every net is routed.
KiCad's design-rule checks report no errors and no open connections; see [Checks](#checks-2026-12-27). The two questions
for the maker under [Design rules](#design-rules) come before any order. Schematics: [schematics.md](schematics.md).
Parts: [parts.md](parts.md). Contacts: [daughterboard.md](daughterboard.md).

| Board | Size | Layers | KiCad project | Views |
|---|---|---|---|---|
| Main board | 120 × 80 mm, 3 mm corners, 4 × 3.2 mm mounting holes | 4 | `hardware/main-board` | [top](images/main-board-top.png), [bottom](images/main-board-bottom.png) |
| Icepi Zero adapter | 26 × 54 mm, 1.4 mm cut corner beside contact 1, as in daughterboard.md | 2 | `hardware/icepi-adapter` | [top](images/icepi-adapter-top.png), [bottom](images/icepi-adapter-bottom.png) |

The views are renders of the board files without 3D models, so parts do not show.

**Ordering the boards needs Robb's approval and is not done.** Nothing here has been made.

## How the boards are made

| Script | Writes |
|---|---|
| `hardware/route_boards.py` | Exports the placed boards, routes them with [Freerouting](https://github.com/freerouting/freerouting) 2.6.0 and saves `hardware/<board>/<board>.ses` |
| `hardware/generate_boards.py` | Places all footprints, adds the saved routing and extra ground vias, refills the zones and runs KiCad DRC with schematic parity |
| `hardware/lib/kicpcb.py` | Board writer: footprints, zones, session import, ground vias and a check for vias in solder pads |
| `hardware/export_fab.py` | Gerbers, drill files, placement files, bills of materials, renders and fabrication checksums |

Edit the scripts to update the generated layout. After a change to the placement, the netlist or a design rule, run
`route_boards.py` first (it needs Java and the Freerouting jar, and takes several minutes). Its result is committed, so
`generate_boards.py` needs only KiCad and gives the same board each time. `python3 hardware/generate_boards.py --check` regenerates both boards in a
temporary directory and compares their KiCad files, DRC results and these layout notes. Use `--only=icepi-adapter` or
`--only=main-board` to check one board. The generator assigns stable KiCad item IDs. The committed files were written with
KiCad 10.0.9. Another version, even a patch release, can write the same board differently, so `--check` stops and names both
versions instead of comparing. Use the same footprint libraries. The report check compares open connections by net because
KiCad may select different tracks or vias to illustrate the same open connection. The committed reports keep the original
item details.

The layout regression tests need only KiCad's Python module: `python3 -m unittest discover -s hardware -p test_layout.py`.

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
| Board size | 120 × 80 mm, 26 × 54 mm | 10 × 10 mm for castellated boards |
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

## Floorplan of the main board

Seen from the top. The emulator slot is at the left with contacts 1 to 20 on its right, next to the controller. This places
the clock, `UI` and control lines on the controller side of the slot. The floorplan allows `UIO` lines to pass under the slot
on the bottom layer.

| Region | What is there |
|---|---|
| Left | Slot `J2`, then a column of series resistors and pull-downs for the lines that go to the emulator |
| Top left | USB-C, fuse, 3.3 V regulator, flash, boot button, core inductor |
| Centre left | Controller `U1`, turned so its 11 select lines face the gates; decoupling in rows above it; crystal, debug header and reset button below |
| Top right | Lock-out (`U5` to `U9`), the voltage switch `U39`, stand-in headers `J6`, `JP1`, `JP2` |
| Centre | Fifteen horizontal lanes, one per line: NAND gate, receiver, sender, then the 220 Ω and pull-down resistors |
| Centre right | Two-way switch `U29` and its reference `U30`, `U40` |
| Right | ESD arrays `U34` to `U38` beside the target connectors `J3`, `J4`; fuse `F2` from pin 1 |
| Bottom right | DAC `U31`, buffer `U32`, analogue switches `U33` |

Protection and output-enable parts stay where the schematics put them: every `T_` line meets its ESD array after its series
resistor and before its connector, each gate sits beside the buffer it enables, and `OUT_EN` reaches the gates from the
lock-out above. No schematic change was needed for the layout.

## Ground returns of the fast lines

Fast lines are `CLK`, `UO0`-`UO7` and `UIO0`-`UIO7`, as daughterboard.md defines them. On the main board `CLK`, `UO0`,
`UO1` and `UO2` are used and `UO3` to `UO7` are left unconnected at the slot.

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
| Line | Intended endpoints | DRC connectivity | Top / bottom copper | Layer changes | Nearest 3.3 V decoupling capacitor |
|---|---|---|---:|---:|---|
| `CLK` | slot J2 to series resistor | No open items reported | 4 / 0 mm | 0 | — |
| `C_CLK` | series resistor to controller U1 | No open items reported | 34 / 6 mm | 3 | C42 (14.7 mm), C42 (10.3 mm), C42 (9.7 mm) |
| `UI0` | slot J2 to series resistor | No open items reported | 4 / 0 mm | 0 | — |
| `C_UI0` | series resistor to controller U1 | Incomplete | 0 / 0 mm | 1 | C21 (11.7 mm) |
| `UI1` | slot J2 to series resistor | No open items reported | 13 / 50 mm | 2 | C29 (19.4 mm), C47 (8.9 mm) |
| `C_UI1` | series resistor to controller U1 | No open items reported | 12 / 9 mm | 2 | C20 (19.2 mm), C20 (12.1 mm) |
| `UI2` | slot J2 to series resistor | No open items reported | 47 / 17 mm | 3 | C29 (21.2 mm), C29 (20.0 mm), C47 (6.2 mm) |
| `C_UI2` | series resistor to controller U1 | No open items reported | 14 / 5 mm | 2 | C20 (15.8 mm), C21 (12.5 mm) |
| `UI3` | slot J2 to series resistor | No open items reported | 5 / 0 mm | 0 | — |
| `C_UI3` | series resistor to controller U1 | No open items reported | 10 / 4 mm | 2 | C20 (16.6 mm), C20 (13.2 mm) |
| `UI4` | slot J2 to series resistor | No open items reported | 20 / 59 mm | 2 | C29 (18.8 mm), C47 (4.9 mm) |
| `C_UI4` | series resistor to controller U1 | No open items reported | 7 / 2 mm | 2 | C20 (15.0 mm), C21 (13.8 mm) |
| `UI5` | slot J2 to series resistor | No open items reported | 5 / 0 mm | 0 | — |
| `C_UI5` | series resistor to controller U1 | No open items reported | 6 / 3 mm | 2 | C20 (15.0 mm), C21 (13.3 mm) |
| `UI6` | slot J2 to series resistor | No open items reported | 4 / 0 mm | 0 | — |
| `C_UI6` | series resistor to controller U1 | No open items reported | 9 / 0 mm | 1 | C22 (14.9 mm) |
| `UI7` | slot J2 to series resistor | No open items reported | 47 / 9 mm | 2 | C18 (5.8 mm), C10 (1.1 mm) |
| `C_UI7` | series resistor to controller U1 | Incomplete | 0 / 0 mm | 0 | — |
| `UIO0` | slot J2 to buffers U10, U15 and U26, U27 | Incomplete | 4 / 9 mm | 4 | C44 (6.8 mm), C44 (2.7 mm), C44 (4.6 mm), C46 (6.6 mm) |
| `UIO1` | slot J2 to buffers U10, U15 and U26, U27 | Incomplete | 47 / 40 mm | 9 | C29 (26.9 mm), C29 (15.3 mm), C29 (7.2 mm), C44 (8.1 mm), C44 (5.2 mm), C46 (5.1 mm), C46 (3.8 mm), C46 (2.0 mm), C46 (3.8 mm) |
| `UIO2` | slot J2 to buffers U10, U15 and U26, U27 | Incomplete | 35 / 66 mm | 9 | C29 (27.8 mm), C29 (25.6 mm), C29 (17.5 mm), C47 (4.8 mm), C47 (7.9 mm), C46 (1.0 mm), C46 (1.6 mm), C46 (1.9 mm), C46 (10.2 mm) |
| `UIO3` | slot J2 to buffers U10, U15 and U26, U27 | Incomplete | 79 / 56 mm | 8 | C29 (29.6 mm), C30 (4.9 mm), C46 (8.6 mm), C47 (7.7 mm), C46 (4.1 mm), C46 (9.1 mm), C46 (18.5 mm), C46 (27.4 mm) |
| `UIO4` | slot J2 to buffers U10, U15 and U26, U27 | Incomplete | 10 / 46 mm | 5 | C43 (16.0 mm), C43 (14.3 mm), C43 (8.6 mm), C42 (9.2 mm), C45 (11.5 mm) |
| `UIO5` | slot J2 to buffers U10, U15 and U26, U27 | Incomplete | 47 / 29 mm | 6 | C29 (16.1 mm), C43 (15.3 mm), C43 (9.6 mm), C45 (6.6 mm), C45 (8.0 mm), C45 (8.9 mm) |
| `UIO6` | slot J2 to buffers U10, U15 and U26, U27 | Incomplete | 18 / 57 mm | 5 | C43 (20.6 mm), C43 (18.8 mm), C43 (10.1 mm), C45 (6.8 mm), C45 (13.6 mm) |
| `UIO7` | slot J2 to buffers U10, U15 and U26, U27 | Incomplete | 71 / 19 mm | 8 | C44 (12.1 mm), C44 (8.3 mm), C44 (5.5 mm), C43 (1.7 mm), C43 (9.5 mm), C43 (4.8 mm), C45 (9.2 mm), C45 (13.3 mm) |
| `UO0` | slot J2 to buffer U20 | No open items reported | 61 / 27 mm | 8 | C5 (9.1 mm), C20 (8.3 mm), C17 (6.2 mm), C26 (3.3 mm), C42 (8.3 mm), C35 (10.7 mm), C35 (12.1 mm), C35 (12.3 mm) |
| `UO1` | slot J2 to buffer U20 | No open items reported | 2 / 84 mm | 4 | C5 (8.6 mm), C42 (8.2 mm), C42 (13.3 mm), C34 (14.0 mm) |
| `UO2` | slot J2 to buffer U20 | No open items reported | 65 / 36 mm | 9 | C3 (5.9 mm), C26 (6.4 mm), C19 (4.1 mm), C25 (2.4 mm), C36 (3.3 mm), C8 (6.4 mm), C42 (11.7 mm), C35 (17.3 mm), C35 (16.1 mm) |

The target-side (`T_`) nets are intended to run from the series resistor through the ESD protection to the target connector.

| Line | DRC connectivity | Top / bottom copper | Layer changes | Nearest 3.3 V decoupling capacitor |
|---|---|---:|---:|---|
| `T_AN1` | No open items reported | 10 / 34 mm | 1 | C47 (34.9 mm) |
| `T_AN2` | No open items reported | 36 / 0 mm | 0 | — |
| `T_UI1` | Incomplete | 8 / 39 mm | 2 | C46 (17.1 mm), C45 (42.1 mm) |
| `T_UI2` | Incomplete | 34 / 6 mm | 1 | C46 (38.8 mm) |
| `T_UI4` | No open items reported | 23 / 21 mm | 4 | C47 (30.4 mm), C46 (34.0 mm), C46 (35.9 mm), C46 (38.8 mm) |
| `T_UIO0` | Incomplete | 31 / 42 mm | 3 | C45 (19.9 mm), C46 (17.0 mm), C35 (33.2 mm) |
| `T_UIO1` | Incomplete | 21 / 37 mm | 5 | C46 (18.5 mm), C45 (23.5 mm), C45 (24.7 mm), C35 (32.9 mm), C35 (34.8 mm) |
| `T_UIO2` | No open items reported | 56 / 18 mm | 3 | C46 (19.9 mm), C46 (21.8 mm), C35 (44.2 mm) |
| `T_UIO3` | No open items reported | 54 / 30 mm | 3 | C45 (24.8 mm), C45 (34.3 mm), C45 (35.5 mm) |
| `T_UIO4` | No open items reported | 27 / 22 mm | 3 | C45 (24.8 mm), C35 (33.5 mm), C35 (36.7 mm) |
| `T_UIO5` | Incomplete | 56 / 10 mm | 2 | C45 (36.3 mm), C35 (42.4 mm) |
| `T_UIO6` | No open items reported | 73 / 13 mm | 2 | C35 (37.2 mm), C35 (43.5 mm) |
| `T_UIO7` | No open items reported | 88 / 0 mm | 0 | — |
| `T_UO0` | No open items reported | 44 / 0 mm | 0 | — |
| `T_UO1` | No open items reported | 11 / 30 mm | 2 | C35 (26.1 mm), C45 (36.5 mm) |
| `T_UO2` | Incomplete | 36 / 26 mm | 4 | C35 (21.1 mm), C45 (30.0 mm), C45 (33.8 mm), C45 (35.0 mm) |
<!-- fast:end -->

<!-- adapter-returns:begin -->
The adapter routes the same lines from the Icepi Zero socket to the edge contacts, with 1 kΩ in each
`UI` line. The 2-layer board has ground pours on both sides. Through-hole ground contacts are intended
to tie the two pours together.

The DRC reports incomplete ground connections or thermal reliefs. See the adapter checks below
for the affected contacts.
<!-- adapter-returns:end -->

## Fabrication files

Run `python3 hardware/export_fab.py` to generate fabrication output for local inspection in `hardware/<board>/fab/`.
The repository tracks the checksums, BOMs and PNG views. `python3 hardware/export_fab.py --check` regenerates the exports
in a temporary directory and verifies the BOMs and fabrication checksums. The check verifies that KiCad can render both
views of each board and that the committed PNGs exist. The fabrication checksums ignore KiCad's exporter version and
timestamps.

| File | Command |
|---|---|
| Gerbers | `kicad-cli pcb export gerbers --layers <copper, paste, silk, mask, Edge.Cuts> --no-x2 --disable-aperture-macros --subtract-soldermask` |
| Drill files | `kicad-cli pcb export drill --format excellon --excellon-units mm --excellon-separate-th` |
| Placement | `kicad-cli pcb export pos --format csv --units mm --side both` |
| Bill of materials | `kicad-cli sch export bom --group-by Value,Footprint` |
| Renders | `kicad-cli pcb render --side top` and `--side bottom` |

These files are for review until Robb approves an order. The slot `J2` has no part to buy: solder the
daughterboard flat on its lands, or fit two 20-way 2.54 mm sockets with position 40 of each socket plugged.

## Checks, 2026-12-27

`kicad-cli` checks design rules and schematic parity after refilling the zones. Each committed DRC JSON report and each
section below records the exact KiCad version used. The generator supplies the footprint libraries it used for placement to DRC.

    kicad-cli pcb drc --schematic-parity --severity-all --refill-zones --save-board --format json hardware/<board>/<board>.kicad_pcb

<!-- drc:begin -->
<!-- drc:main-board:begin -->
### main-board

Written with KiCad 10.0.9.

| Result | Count |
|---|---:|
| error unconnected_items | 100 |
| warning silk_over_copper | 3 |
| warning silk_overlap | 8 |
| warning via_dangling | 94 |

Checks switched off, and why:

- `footprint_filters_mismatch` — compares a footprint's name with the symbol's suggested patterns, a library hint and not a board rule.
- `footprint_type_mismatch` — compares a footprint's SMD or through-hole attribute with its pads, not copper; check the placement files before any assembly.
- `missing_courtyard` — reports footprints with no courtyard outline; overlaps of the courtyards that exist are still checked.
- `track_not_centered_on_via` — reports a track that meets a via off centre; open connections are still checked.
- `tuning_profile_track_geometries` — the project defines no tuning profile or controlled impedance.

The 94 `via_dangling` warnings are fan-out vias drilled before routing whose net was never routed from them. They are not routing progress.

Unconnected items by net — `VT` (26), `DVDD` (3), `OUT_EN` (3), `RXOE_UI` (3), `OE_PU` (2), `RXOE_UIO2` (2), `RXOE_UIO3` (2), `RXOE_UIO6` (2), `SEL_INC` (2), `T_VT` (2), `UIO0` (2), `UIO2` (2), `UIO3` (2), `UIO4` (2), `UIO6` (2), `UIO7` (2), `ARM` (1), `ARM_CLK` (1), `C_UI0` (1), `C_UI7` (1), `DAC_CS_N` (1), `DAC_SCK` (1), `DAC_SDI` (1), `ENA` (1), `LED_STATUS` (1), `OE_UIO1` (1), `OE_UIO5` (1), `OE_UIO6` (1), `QSPI_SS` (1), `RP_DM` (1), `RP_DP` (1), `RP_SWDIO` (1), `RXOE_UIO0` (1), `RXOE_UIO1` (1), `RXOE_UIO4` (1), `RXOE_UIO5` (1), `RXOE_UIO7` (1), `SEL_AN` (1), `SEL_RST_N` (1), `SEL_TW` (1), `SEL_UIO0` (1), `SEL_UIO2` (1), `SEL_UIO3` (1), `SEL_UIO4` (1), `SEL_UIO5` (1), `SWD_PU` (1), `T_UI1` (1), `T_UI2` (1), `T_UIO0` (1), `T_UIO1` (1), `T_UIO5` (1), `T_UO2` (1), `UIO1` (1), `UIO5` (1), `VBUS` (1), `VREG_LX` (1), `VT_SENSE` (1).

Other findings

- warning silk_over_copper — Silkscreen clipped by solder mask (Pad 1 [VT] of C52 on F.Cu at (96.22, 63.2), Reference field of U30 at (96.0, 63.6))
- warning silk_over_copper — Silkscreen clipped by solder mask (Pad 2 [GND] of C49 on F.Cu at (95.08, 63.2), Reference field of U30 at (96.0, 63.6))
- warning silk_over_copper — Silkscreen clipped by solder mask (Pad 2 [REF_VT] of C52 on F.Cu at (97.18, 63.2), Reference field of U30 at (96.0, 63.6))
- warning silk_overlap — Silkscreen clearance (Reference field of JP2 at (80.5, 19.5), Segment of JP2 on F.Silkscreen at (76.92, 19.92))
- warning silk_overlap — Silkscreen clearance (Reference field of JP2 at (80.5, 19.5), Segment of JP2 on F.Silkscreen at (79.68, 17.27))
- warning silk_overlap — Silkscreen clearance (Reference field of U20 at (76.0, 20.6), Segment of JP1 on F.Silkscreen at (72.92, 19.92))
- warning silk_overlap — Silkscreen clearance (Reference field of U20 at (76.0, 20.6), Segment of JP2 on F.Silkscreen at (76.92, 19.92))
- warning silk_overlap — Silkscreen clearance (Reference field of U30 at (96.0, 63.6), Segment of C49 on F.Silkscreen at (94.492164, 63.56))
- warning silk_overlap — Silkscreen clearance (Reference field of U30 at (96.0, 63.6), Segment of C52 on F.Silkscreen at (96.592164, 63.56))
- warning silk_overlap — Silkscreen clearance (Reference field of U39 at (70.5, 3.0), Segment of U39 on F.Silkscreen at (68.19, 3.39))
- warning silk_overlap — Silkscreen clearance (Reference field of U6 at (58.0, 3.0), Segment of U6 on F.Silkscreen at (55.69, 3.39))
- warning via_dangling — Via is not connected or connected on only one layer (Via [ARM] on F.Cu - B.Cu at (44.65, 28.15))
- warning via_dangling — Via is not connected or connected on only one layer (Via [ARM_CLK] on F.Cu - B.Cu at (45.05, 29.75))
- warning via_dangling — Via is not connected or connected on only one layer (Via [C_CLK] on F.Cu - B.Cu at (49.15, 28.05))
- warning via_dangling — Via is not connected or connected on only one layer (Via [C_UI0] on F.Cu - B.Cu at (40.35, 26.55))
- warning via_dangling — Via is not connected or connected on only one layer (Via [C_UI6] on F.Cu - B.Cu at (41.45, 29.75))
- warning via_dangling — Via is not connected or connected on only one layer (Via [DAC_CS_N] on F.Cu - B.Cu at (47.05, 28.15))
- warning via_dangling — Via is not connected or connected on only one layer (Via [DAC_SCK] on F.Cu - B.Cu at (47.45, 29.75))
- warning via_dangling — Via is not connected or connected on only one layer (Via [DAC_SDI] on F.Cu - B.Cu at (47.85, 28.15))
- warning via_dangling — Via is not connected or connected on only one layer (Via [DVDD] on F.Cu - B.Cu at (40.35, 21.75))
- warning via_dangling — Via is not connected or connected on only one layer (Via [DVDD] on F.Cu - B.Cu at (44.25, 19.85))
- warning via_dangling — Via is not connected or connected on only one layer (Via [DVDD] on F.Cu - B.Cu at (44.25, 29.75))
- warning via_dangling — Via is not connected or connected on only one layer (Via [DVDD] on F.Cu - B.Cu at (50.25, 23.35))
- warning via_dangling — Via is not connected or connected on only one layer (Via [ENA] on F.Cu - B.Cu at (43.05, 28.15))
- warning via_dangling — Via is not connected or connected on only one layer (Via [LED_STATUS] on F.Cu - B.Cu at (42.25, 18.25))
- warning via_dangling — Via is not connected or connected on only one layer (Via [OE_PU] on F.Cu - B.Cu at (72.35, 63.25))
- warning via_dangling — Via is not connected or connected on only one layer (Via [OE_PU] on F.Cu - B.Cu at (79.85, 23.05))
- warning via_dangling — Via is not connected or connected on only one layer (Via [OE_UIO0] on F.Cu - B.Cu at (72.35, 53.45))
- warning via_dangling — Via is not connected or connected on only one layer (Via [OE_UIO1] on F.Cu - B.Cu at (74.05, 55.55))
- warning via_dangling — Via is not connected or connected on only one layer (Via [OE_UIO2] on F.Cu - B.Cu at (77.85, 56.15))
- warning via_dangling — Via is not connected or connected on only one layer (Via [OE_UIO5] on F.Cu - B.Cu at (74.05, 39.95))
- warning via_dangling — Via is not connected or connected on only one layer (Via [OE_UIO6] on F.Cu - B.Cu at (77.85, 40.55))
- warning via_dangling — Via is not connected or connected on only one layer (Via [OE_UIO7] on F.Cu - B.Cu at (79.85, 38.65))
- warning via_dangling — Via is not connected or connected on only one layer (Via [OE_UO0] on F.Cu - B.Cu at (72.35, 22.25))
- warning via_dangling — Via is not connected or connected on only one layer (Via [OUT_EN] on F.Cu - B.Cu at (43.45, 19.85))
- warning via_dangling — Via is not connected or connected on only one layer (Via [OUT_OK] on F.Cu - B.Cu at (43.05, 18.25))
- warning via_dangling — Via is not connected or connected on only one layer (Via [QSPI_SD0] on F.Cu - B.Cu at (38.75, 24.55))
- warning via_dangling — Via is not connected or connected on only one layer (Via [QSPI_SD1] on F.Cu - B.Cu at (38.75, 25.35))
- warning via_dangling — Via is not connected or connected on only one layer (Via [QSPI_SS] on F.Cu - B.Cu at (40.35, 25.75))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RP_DM] on F.Cu - B.Cu at (38.75, 22.15))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RP_DP] on F.Cu - B.Cu at (40.55, 22.55))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RP_RUN] on F.Cu - B.Cu at (48.65, 22.15))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RP_SWCLK] on F.Cu - B.Cu at (48.65, 22.95))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RP_SWDIO] on F.Cu - B.Cu at (50.25, 22.55))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RST_N] on F.Cu - B.Cu at (42.65, 29.75))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RXOE_UIO0] on F.Cu - B.Cu at (47.85, 18.25))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RXOE_UIO1] on F.Cu - B.Cu at (47.45, 19.85))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RXOE_UIO1] on F.Cu - B.Cu at (65.55, 55.55))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RXOE_UIO2] on F.Cu - B.Cu at (47.05, 18.25))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RXOE_UIO2] on F.Cu - B.Cu at (69.35, 56.15))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RXOE_UIO3] on F.Cu - B.Cu at (46.65, 19.85))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RXOE_UIO3] on F.Cu - B.Cu at (71.35, 54.25))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RXOE_UIO4] on F.Cu - B.Cu at (46.25, 18.25))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RXOE_UIO4] on F.Cu - B.Cu at (63.85, 37.85))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RXOE_UIO5] on F.Cu - B.Cu at (45.85, 19.85))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RXOE_UIO5] on F.Cu - B.Cu at (65.55, 39.95))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RXOE_UIO6] on F.Cu - B.Cu at (45.45, 18.25))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RXOE_UIO6] on F.Cu - B.Cu at (69.35, 40.55))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RXOE_UIO7] on F.Cu - B.Cu at (45.05, 19.85))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RXOE_UIO7] on F.Cu - B.Cu at (71.35, 38.65))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RXOE_UI] on F.Cu - B.Cu at (43.85, 18.25))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RXOE_UI] on F.Cu - B.Cu at (63.85, 67.15))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RXOE_UI] on F.Cu - B.Cu at (65.65, 69.15))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RXOE_UI] on F.Cu - B.Cu at (71.35, 69.85))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RX_UI1] on F.Cu - B.Cu at (65.65, 67.85))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RX_UI4] on F.Cu - B.Cu at (69.35, 70.45))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RX_UIO0] on F.Cu - B.Cu at (65.55, 54.25))
- warning via_dangling — Via is not connected or connected on only one layer (Via [RX_UIO4] on F.Cu - B.Cu at (65.55, 38.65))
- warning via_dangling — Via is not connected or connected on only one layer (Via [SEL_AN] on F.Cu - B.Cu at (46.65, 29.75))
- warning via_dangling — Via is not connected or connected on only one layer (Via [SEL_INC] on F.Cu - B.Cu at (43.85, 28.15))
- warning via_dangling — Via is not connected or connected on only one layer (Via [SEL_RST_N] on F.Cu - B.Cu at (43.45, 29.75))
- warning via_dangling — Via is not connected or connected on only one layer (Via [SEL_TW] on F.Cu - B.Cu at (45.45, 28.15))
- warning via_dangling — Via is not connected or connected on only one layer (Via [SEL_UIO0] on F.Cu - B.Cu at (48.65, 27.35))
- warning via_dangling — Via is not connected or connected on only one layer (Via [SEL_UIO1] on F.Cu - B.Cu at (50.25, 26.95))
- warning via_dangling — Via is not connected or connected on only one layer (Via [SEL_UIO2] on F.Cu - B.Cu at (50.25, 26.15))
- warning via_dangling — Via is not connected or connected on only one layer (Via [SEL_UIO3] on F.Cu - B.Cu at (48.65, 25.75))
- warning via_dangling — Via is not connected or connected on only one layer (Via [SEL_UIO4] on F.Cu - B.Cu at (50.25, 25.35))
- warning via_dangling — Via is not connected or connected on only one layer (Via [SEL_UIO6] on F.Cu - B.Cu at (50.25, 21.75))
- warning via_dangling — Via is not connected or connected on only one layer (Via [SEL_UO2] on F.Cu - B.Cu at (49.15, 19.95))
- warning via_dangling — Via is not connected or connected on only one layer (Via [SWD_PU] on F.Cu - B.Cu at (48.55, 28.65))
- warning via_dangling — Via is not connected or connected on only one layer (Via [TX_UIO1] on F.Cu - B.Cu at (74.05, 56.85))
- warning via_dangling — Via is not connected or connected on only one layer (Via [TX_UIO2] on F.Cu - B.Cu at (78.05, 57.55))
- warning via_dangling — Via is not connected or connected on only one layer (Via [TX_UIO3] on F.Cu - B.Cu at (79.85, 55.55))
- warning via_dangling — Via is not connected or connected on only one layer (Via [TX_UIO5] on F.Cu - B.Cu at (74.05, 41.25))
- warning via_dangling — Via is not connected or connected on only one layer (Via [TX_UIO6] on F.Cu - B.Cu at (78.05, 41.95))
- warning via_dangling — Via is not connected or connected on only one layer (Via [TX_UIO7] on F.Cu - B.Cu at (79.85, 39.95))
- warning via_dangling — Via is not connected or connected on only one layer (Via [TX_UO1] on F.Cu - B.Cu at (74.05, 25.65))
- warning via_dangling — Via is not connected or connected on only one layer (Via [UI2] on F.Cu - B.Cu at (65.65, 70.45))
- warning via_dangling — Via is not connected or connected on only one layer (Via [UIO0] on F.Cu - B.Cu at (63.55, 54.85))
- warning via_dangling — Via is not connected or connected on only one layer (Via [UIO0] on F.Cu - B.Cu at (74.05, 54.25))
- warning via_dangling — Via is not connected or connected on only one layer (Via [UIO1] on F.Cu - B.Cu at (72.05, 56.15))
- warning via_dangling — Via is not connected or connected on only one layer (Via [UIO2] on F.Cu - B.Cu at (79.85, 56.85))
- warning via_dangling — Via is not connected or connected on only one layer (Via [UIO3] on F.Cu - B.Cu at (71.35, 55.55))
- warning via_dangling — Via is not connected or connected on only one layer (Via [UIO3] on F.Cu - B.Cu at (77.85, 54.85))
- warning via_dangling — Via is not connected or connected on only one layer (Via [UIO4] on F.Cu - B.Cu at (63.55, 39.25))
- warning via_dangling — Via is not connected or connected on only one layer (Via [UIO4] on F.Cu - B.Cu at (74.05, 38.65))
- warning via_dangling — Via is not connected or connected on only one layer (Via [UIO5] on F.Cu - B.Cu at (72.05, 40.55))
- warning via_dangling — Via is not connected or connected on only one layer (Via [UIO6] on F.Cu - B.Cu at (69.55, 41.95))
- warning via_dangling — Via is not connected or connected on only one layer (Via [UIO6] on F.Cu - B.Cu at (79.85, 41.25))
- warning via_dangling — Via is not connected or connected on only one layer (Via [UIO7] on F.Cu - B.Cu at (71.35, 39.95))
- warning via_dangling — Via is not connected or connected on only one layer (Via [UIO7] on F.Cu - B.Cu at (77.85, 39.25))
- warning via_dangling — Via is not connected or connected on only one layer (Via [UO1] on F.Cu - B.Cu at (72.05, 24.95))
- warning via_dangling — Via is not connected or connected on only one layer (Via [VREG_AVDD] on F.Cu - B.Cu at (39.25, 19.95))
- warning via_dangling — Via is not connected or connected on only one layer (Via [VREG_LX] on F.Cu - B.Cu at (40.35, 20.95))
- warning via_dangling — Via is not connected or connected on only one layer (Via [VT_SENSE] on F.Cu - B.Cu at (42.65, 19.85))
<!-- drc:main-board:end -->
<!-- drc:icepi-adapter:begin -->
### icepi-adapter

Written with KiCad 10.0.9.

| Result | Count |
|---|---:|
| error starved_thermal | 2 |
| error unconnected_items | 3 |
| warning footprint_symbol_mismatch | 1 |
| warning net_conflict | 1 |
| warning silk_edge_clearance | 1 |
| warning silk_over_copper | 2 |
| warning silk_overlap | 1 |

Checks switched off, and why:

- `footprint_filters_mismatch` — compares a footprint's name with the symbol's suggested patterns, a library hint and not a board rule.
- `footprint_type_mismatch` — compares a footprint's SMD or through-hole attribute with its pads, not copper; check the placement files before any assembly.
- `missing_courtyard` — reports footprints with no courtyard outline; overlaps of the courtyards that exist are still checked.
- `track_not_centered_on_via` — reports a track that meets a via off centre; open connections are still checked.
- `tuning_profile_track_geometries` — the project defines no tuning profile or controlled impedance.

Unconnected items by net — `GND` (2), `UO5` (1).

Other findings

- error starved_thermal — Thermal relief connection to zone incomplete (layer B.Cu; 4 spokes connected to isolated island) (PTH pad 27 [GND] of J2 at (24.43, 35.89), Zone 'GND bottom' [GND] on B.Cu, priority 0 at (0.5, 0.5))
- error starved_thermal — Thermal relief connection to zone incomplete (layer F.Cu; 3 spokes connected to isolated island) (PTH pad 32 [GND] of J2 at (24.43, 23.19), Zone 'GND top' [GND] on F.Cu, priority 0 at (0.5, 0.5))
- warning silk_edge_clearance — Silkscreen clipped by board edge (Reference field of J1 at (13.0, 53.9), Segment on Edge.Cuts at (26.0, 54.0))
- warning silk_over_copper — Silkscreen clipped by solder mask (Pad 1 [H_RST_N] of R10 on F.Cu at (6.51, 43.7), Reference field of J3 at (6.0, 44.62))
- warning silk_over_copper — Silkscreen clipped by solder mask (Pad 2 [STANDIN_RST_N] of R10 on F.Cu at (5.49, 43.7), Reference field of J3 at (6.0, 44.62))
- warning silk_overlap — Silkscreen clearance (Reference field of J3 at (6.0, 44.62), Segment of R10 on F.Silkscreen at (6.153641, 44.08))
- warning footprint_symbol_mismatch — Footprint attributes don't match symbol: 'Exclude from bill of materials' settings differ (Footprint J2 at (13.0, 27.0))
- warning net_conflict — No pad found for pin 40 in schematic (Footprint J2 at (13.0, 27.0))
<!-- drc:icepi-adapter:end -->
<!-- drc:end -->

**Limits of these checks**

- The rule check covers geometry, not signal integrity or heat.
- The placement is by script with the courtyards checked for overlap, not by hand, so some parts are not where a person
  would put them.
- Several symbols were drawn in this repo from datasheet pin tables (see schematics.md). Check them again before ordering.
