# Layout

**In progress, design only, 2026-12-27. Do not order these boards.** Both boards are placed and routed by a script, but the
router is too simple for the main board: it leaves nets unconnected, so the rule check still reports unconnected items (see
[Checks](#checks-2026-12-27)). **Nothing has been built or tested.** Schematics: [schematics.md](schematics.md). Parts:
[parts.md](parts.md). Contacts: [daughterboard.md](daughterboard.md).

| Board | Size | Layers | KiCad project | Views |
|---|---|---|---|---|
| Main board | 120 × 80 mm, 3 mm corners, 4 × 3.2 mm mounting holes | 4 | `hardware/main-board` | [top](images/main-board-top.png), [bottom](images/main-board-bottom.png) |
| Icepi Zero adapter | 26 × 54 mm, 1.4 mm cut corner beside contact 1, as in daughterboard.md | 2 | `hardware/icepi-adapter` | [top](images/icepi-adapter-top.png), [bottom](images/icepi-adapter-bottom.png) |

The views are renders of the board files without 3D models, so parts do not show.

**Ordering the boards needs Robb's approval and is not done.** Nothing here has been made.

## How the boards are made

| Script | Writes |
|---|---|
| `hardware/generate_boards.py` | Places every footprint of each schematic's netlist, routes every net, writes the zone, then refills the zones and runs the rule check through `kicad-cli` |
| `hardware/lib/kicpcb.py` | The router: a 0.1 mm grid maze router on the two outer layers, and a via from each ground and 3.3 V pad into its plane |
| `hardware/export_fab.py` | Gerbers, drill files, placement files, bills of materials and the renders |

Change the scripts, not the KiCad files. `--check` on each script fails if a committed file is out of date. Nothing is random,
so the files come out the same each time.

**What is missing.** The router takes the nets shortest first and never rips one up. On the main board the first routes
wall in the controller's 0.4 mm pitch pads, and after that most connections to `U1` fail. Finishing the layout needs either a
proper autorouter (KiCad exports Specctra DSN and imports SES for Free Routing) or hand routing in KiCad on top of this
placement. The placement, the design rules, the planes and the documentation below are ready to build on.

## Design rules

The maker is [JLCPCB](https://jlcpcb.com/capabilities/pcb-capabilities); its figures below were read on 2026-12-27.

| Rule | This design | JLCPCB's minimum |
|---|---|---|
| Signal track and clearance | 0.15 mm, 0.15 mm | 0.15 mm / 0.15 mm, 1 oz copper, under solder mask |
| Power tracks | 0.3 mm (3.3 V core, DAC), 0.4 mm (`VT`), 0.5 mm (USB `VBUS`, +5 V) | as above |
| Plated hole to track | 0.28 mm, by a custom rule in `*.kicad_dru` | 0.28 mm, 0.35 mm advised |
| Via | 0.3 mm hole, 0.6 mm pad | 0.15 mm / 0.25 mm; 0.2 mm hole preferred |
| Hole to hole | 0.45 mm | 0.2 mm between vias, 0.45 mm between pad holes |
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

**Stackup of the main board:** layer 1 signal, layer 2 solid ground plane, layer 3 3.3 V plane with a strip of `VT` under
the sending buffers, layer 4 signal. 1.6 mm, 1 oz outer and 0.5 oz inner copper, JLCPCB's standard 4-layer build. No
impedance is specified: the fastest line is the 50 MHz clock, and no line is a transmission line at this size.

## Floorplan of the main board

Seen from the top. The emulator slot is at the left with contacts 1 to 20 on its right, next to the controller, so the
clock, the `UI` lines and the control lines never cross under the slot. The `UIO` lines pass under it on the bottom layer.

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

- **At the connectors:** every fast line is at most two contacts from a ground at the slot, and every even pin of `J3` is
  ground beside its signal. These ground pins are through-hole and reach the ground plane on layer 2 through their barrels.
- **Along the route:** every trace on the top layer has the ground plane 0.2 mm beneath it, so its return current flows
  directly under it. A trace on the bottom layer has the 3.3 V plane beneath it; its return current crosses to ground
  through the plane capacitance and the nearest decoupling capacitor. The router was told to keep fast lines on the top
  layer, and the table lists every layer change.

<!-- fast:begin -->
| Line | Runs from | Top / bottom length | Layer changes | Nearest 3.3 V decoupling capacitor to each layer change |
|---|---|---:|---:|---|
| `CLK` | slot J2 to controller U1 | 6 / 0 mm | 0 | none, whole line on top over ground |
| `UI0` | slot J2 to controller U1 | 6 / 0 mm | 0 | none, whole line on top over ground |
| `UI1` | slot J2 to controller U1 | 55 / 0 mm | 0 | none, whole line on top over ground |
| `UI2` | slot J2 to controller U1 | 43 / 14 mm | 2 | C29, 11.0 mm; C29, 21.4 mm |
| `UI3` | slot J2 to controller U1 | 6 / 0 mm | 0 | none, whole line on top over ground |
| `UI4` | slot J2 to controller U1 | 35 / 31 mm | 2 | C47, 6.0 mm; C43, 13.7 mm |
| `UI5` | slot J2 to controller U1 | 6 / 0 mm | 0 | none, whole line on top over ground |
| `UI6` | slot J2 to controller U1 | 6 / 0 mm | 0 | none, whole line on top over ground |
| `UI7` | slot J2 to controller U1 | 37 / 12 mm | 2 | C22, 3.3 mm; C20, 12.8 mm |
| `UIO0` | slot J2 to buffers U10, U15 and U26, U27 | 51 / 46 mm | 6 | C29, 26.1 mm; C44, 3.1 mm; C29, 11.4 mm; C44, 4.5 mm; C44, 10.2 mm; C29, 7.1 mm |
| `UIO1` | slot J2 to buffers U10, U15 and U26, U27 | 52 / 24 mm | 3 | C29, 7.5 mm; C29, 11.4 mm; C29, 25.5 mm |
| `UIO2` | slot J2 to buffers U10, U15 and U26, U27 | 89 / 95 mm | 7 | C45, 5.4 mm; C29, 30.2 mm; C46, 13.9 mm; C44, 12.7 mm; C20, 16.2 mm; C45, 5.5 mm; C29, 4.0 mm |
| `UIO3` | slot J2 to buffers U10, U15 and U26, U27 | 50 / 94 mm | 8 | C29, 13.1 mm; C46, 4.5 mm; C29, 13.2 mm; C29, 29.4 mm; C46, 27.3 mm; C46, 5.1 mm; C46, 3.2 mm; C46, 7.9 mm |
| `UIO4` | slot J2 to buffers U10, U15 and U26, U27 | 45 / 32 mm | 3 | C43, 9.3 mm; C42, 9.6 mm; C29, 14.2 mm |
| `UIO5` | slot J2 to buffers U10, U15 and U26, U27 | 10 / 76 mm | 2 | C45, 8.9 mm; C43, 8.7 mm |
| `UIO6` | slot J2 to buffers U10, U15 and U26, U27 | 25 / 73 mm | 5 | C45, 6.9 mm; C43, 10.9 mm; C43, 11.8 mm; C43, 12.0 mm; C43, 15.0 mm |
| `UIO7` | slot J2 to buffers U10, U15 and U26, U27 | 77 / 15 mm | 8 | C42, 14.9 mm; C29, 28.4 mm; C45, 15.4 mm; C29, 28.8 mm; C42, 10.2 mm; C20, 24.0 mm; C42, 24.0 mm; C45, 16.4 mm |
| `UO0` | slot J2 to buffer U20 | 48 / 39 mm | 3 | C8, 8.4 mm; C21, 12.3 mm; C20, 7.2 mm |
| `UO1` | slot J2 to buffer U20 | 22 / 13 mm | 2 | C20, 7.4 mm; C25, 10.9 mm |
| `UO2` | slot J2 to buffer U20 | 21 / 42 mm | 1 | C23, 3.3 mm |

Lines on the target side (`T_` nets) run from the 220 Ω resistor to the ESD array and `J3`, see the table below.

| Line | Top / bottom length | Layer changes | Nearest decoupling capacitor |
|---|---:|---:|---|
| `T_AN1` | 9 / 0 mm | 0 | none |
| `T_AN2` | 9 / 0 mm | 0 | none |
| `T_UI1` | 38 / 14 mm | 3 | C46, 18.5 mm; C46, 23.7 mm; C45, 42.6 mm |
| `T_UI2` | 42 / 8 mm | 1 | C46, 35.4 mm |
| `T_UI4` | 25 / 58 mm | 3 | C46, 34.5 mm; C47, 30.3 mm; C47, 5.7 mm |
| `T_UIO0` | 14 / 68 mm | 6 | C46, 18.1 mm; C35, 37.8 mm; C45, 23.4 mm; C46, 18.7 mm; C46, 15.8 mm; C45, 28.4 mm |
| `T_UIO1` | 38 / 32 mm | 6 | C35, 34.4 mm; C35, 32.8 mm; C46, 18.8 mm; C35, 38.0 mm; C45, 24.7 mm; C45, 22.1 mm |
| `T_UIO2` | 27 / 43 mm | 6 | C35, 33.4 mm; C35, 34.8 mm; C35, 32.8 mm; C45, 24.9 mm; C46, 19.9 mm; C46, 23.0 mm |
| `T_UIO3` | 49 / 31 mm | 3 | C45, 35.5 mm; C45, 34.2 mm; C45, 24.1 mm |
| `T_UIO4` | 58 / 20 mm | 2 | C35, 36.0 mm; C35, 44.3 mm |
| `T_UIO5` | 58 / 19 mm | 3 | C45, 36.2 mm; C35, 42.2 mm; C35, 36.4 mm |
| `T_UIO6` | 74 / 13 mm | 2 | C35, 43.5 mm; C35, 37.1 mm |
| `T_UIO7` | 89 / 0 mm | 0 | none |
| `T_UO0` | 44 / 0 mm | 0 | none |
| `T_UO1` | 11 / 37 mm | 2 | C35, 26.0 mm; C45, 36.7 mm |
| `T_UO2` | 8 / 59 mm | 1 | C35, 21.1 mm |
<!-- fast:end -->

## Fabrication files

`hardware/export_fab.py` runs these for each board and writes into `hardware/<board>/fab/` and `docs/images/`:

| File | Command |
|---|---|
| Gerbers, one zip for the maker | `kicad-cli pcb export gerbers --layers <copper, paste, silk, mask, Edge.Cuts> --no-x2 --disable-aperture-macros --subtract-soldermask` |
| Drill files | `kicad-cli pcb export drill --format excellon --excellon-units mm --excellon-separate-th` |
| Placement | `kicad-cli pcb export pos --format csv --units mm --side both` |
| Bill of materials | `kicad-cli sch export bom --group-by Value,Footprint` |
| Renders | `kicad-cli pcb render --side top` and `--side bottom` |

These files are for review only until the boards route completely. The slot `J2` has no part to buy: solder the
daughterboard flat on its lands, or fit two 20-way 2.54 mm sockets with position 40 of each socket plugged.

## Checks, 2026-12-27

`kicad-cli` 10.0.8 design rules with schematic parity, all severities, zones refilled:

    kicad-cli pcb drc --schematic-parity --severity-all --refill-zones --save-board --format json hardware/<board>/<board>.kicad_pcb

<!-- drc:begin -->
<!-- drc:main-board:begin -->
### main-board

| Result | Count |
|---|---:|
| Unconnected items | 351 |
| error clearance | 1 |
| error unconnected_items | 351 |
| warning hole_to_hole | 1 |
| warning lib_footprint_issues | 199 |
| warning silk_over_copper | 3 |
| warning silk_overlap | 8 |
| warning track_dangling | 24 |

Checks the project switches off: missing_courtyard, track_not_centered_on_via, tuning_profile_track_geometries, footprint_filters_mismatch, footprint_type_mismatch.

199 warnings of type lib_footprint_issues are not listed: the project's library table does not name KiCad's standard libraries, which is where the script took the footprints from.

Unconnected items by net: `GND` (318), `+3V3` (170), `VT` (52), `DVDD` (8), `OUT_EN` (6), `UIO2` (4), `RXOE_UIO2` (2), `VREG_LX` (2), `RXOE_UIO4` (2), `UIO4` (2), `RXOE_UIO5` (2), `UIO5` (2), `UIO6` (2), `RXOE_UIO6` (2), `UIO7` (2), `RXOE_UIO7` (2), `C_UI5` (2), `C_CLK` (2), `SW_A` (2), `SEL_AN` (2), `SW_B` (2), `+5V` (2), `SEL_UIO4` (2), `SEL_INC` (2), `T_AN2` (2), `T_UO2` (2), `RP_RUN` (2), `OUT_OK` (2), `UIO3` (2), `ARM_CLK` (2), `SEL_UIO1` (2), `QSPI_SS` (2), `VT_SENSE` (2), `XOUT` (2), `ENA` (2), `SEL_UIO7` (2), `C_UI1` (2), `T_AN1` (2), `SEL_UIO3` (2), `RXOE_UIO0` (2), `UIO0` (2), `RXOE_UIO1` (2), `UIO1` (2), `RXOE_UIO3` (2), `DAC_SCK` (2), `DAC_CS_N` (2), `DAC_SDI` (2), `RST_N` (2), `XIN` (2), `SEL_TW` (2), `SEL_UIO0` (2), `ARM` (2), `SEL_RST_N` (2), `SEL_UO1` (2), `SEL_UIO2` (2), `SEL_UIO6` (2), `VBUS` (2), `USB_DM_C` (2), `C_UI6` (2), `C_UI7` (2), `UO0_MON` (2), `SEL_UIO5` (2), `RP_SWCLK` (2), `RP_SWDIO` (2), `SEL_UO0` (2), `RXOE_UI` (2), `LED_STATUS` (2), `RP_DM` (2), `RP_DP` (2), `QSPI_SD3` (2), `QSPI_SCLK` (2), `QSPI_SD0` (2), `QSPI_SD2` (2), `QSPI_SD1` (2), `C_UI0` (2), `C_UI2` (2), `UO1` (2), `UO2` (2).

Every other violation:

- error clearance: Clearance violation (netclass 'Power' clearance 0.1500 mm; actual 0.1250 mm) — Track [+5V] on F.Cu, length 0.5398 mm at (89.6125, 68.0); Pad 2 [DAC_A] of U31 on F.Cu at (89.6125, 68.5)
- warning silk_overlap: Silkscreen clearance — Reference field of U39 at (70.5, 3.0); Segment of U39 on F.Silkscreen at (68.19, 3.39)
- warning silk_overlap: Silkscreen clearance — Segment of U6 on F.Silkscreen at (55.69, 3.39); Reference field of U6 at (58.0, 3.0)
- warning silk_overlap: Silkscreen clearance — Segment of JP1 on F.Silkscreen at (72.92, 19.92); Reference field of U20 at (76.0, 20.6)
- warning silk_overlap: Silkscreen clearance — Segment of JP2 on F.Silkscreen at (76.92, 19.92); Reference field of U20 at (76.0, 20.6)
- warning silk_overlap: Silkscreen clearance — Segment of C49 on F.Silkscreen at (94.492164, 63.56); Reference field of U30 at (96.0, 63.6)
- warning silk_overlap: Silkscreen clearance — Segment of C52 on F.Silkscreen at (96.592164, 63.56); Reference field of U30 at (96.0, 63.6)
- warning silk_overlap: Silkscreen clearance — Segment of JP2 on F.Silkscreen at (79.68, 17.27); Reference field of JP2 at (80.5, 19.5)
- warning silk_overlap: Silkscreen clearance — Segment of JP2 on F.Silkscreen at (76.92, 19.92); Reference field of JP2 at (80.5, 19.5)
- warning silk_over_copper: Silkscreen clipped by solder mask — Reference field of U30 at (96.0, 63.6); Pad 2 [GND] of C49 on F.Cu at (95.08, 63.2)
- warning silk_over_copper: Silkscreen clipped by solder mask — Reference field of U30 at (96.0, 63.6); Pad 1 [VT] of C52 on F.Cu at (96.22, 63.2)
- warning silk_over_copper: Silkscreen clipped by solder mask — Reference field of U30 at (96.0, 63.6); Pad 2 [REF_VT] of C52 on F.Cu at (97.18, 63.2)
- warning hole_to_hole: Drilled hole too close to other hole (board setup constraints min 0.4500 mm; actual 0.4071 mm) — Via [+5V] on F.Cu - B.Cu at (98.85, 50.35); Via [+5V] on F.Cu - B.Cu at (99.35, 49.85)
- warning track_dangling: Track has unconnected end — Track [+3V3] on F.Cu, length 0.2000 mm at (48.35, 18.75)
- warning track_dangling: Track has unconnected end — Track [+3V3] on F.Cu, length 0.1000 mm at (25.45, 7.65)
- warning track_dangling: Track has unconnected end — Track [+3V3] on F.Cu, length 0.5000 mm at (63.55, 10.75)
- warning track_dangling: Track has unconnected end — Track [GND] on F.Cu, length 0.5000 mm at (104.95, 11.45)
- warning track_dangling: Track has unconnected end — Track [GND] on F.Cu, length 0.3000 mm at (74.05, 6.65)
- warning track_dangling: Track has unconnected end — Track [GND] on F.Cu, length 0.3000 mm at (71.05, 68.55)
- warning track_dangling: Track has unconnected end — Track [GND] on F.Cu, length 0.5000 mm at (104.95, 59.95)
- warning track_dangling: Track has unconnected end — Track [GND] on F.Cu, length 0.3000 mm at (72.45, 65.95)
- warning track_dangling: Track has unconnected end — Track [GND] on F.Cu, length 0.4000 mm at (78.25, 64.65)
- warning track_dangling: Track has unconnected end — Track [GND] on F.Cu, length 0.5000 mm at (106.05, 20.35)
- warning track_dangling: Track has unconnected end — Track [GND] on F.Cu, length 0.4000 mm at (66.95, 5.95)
- warning track_dangling: Track has unconnected end — Track [GND] on F.Cu, length 0.5000 mm at (78.25, 66.55)
- warning track_dangling: Track has unconnected end — Track [GND] on F.Cu, length 0.5000 mm at (104.95, 20.35)
- warning track_dangling: Track has unconnected end — Track [GND] on F.Cu, length 0.5000 mm at (104.95, 40.95)
- warning track_dangling: Track has unconnected end — Track [GND] on F.Cu, length 0.1000 mm at (43.75, 32.65)
- warning track_dangling: Track has unconnected end — Track [GND] on F.Cu, length 0.5000 mm at (106.05, 40.95)
- warning track_dangling: Track has unconnected end — Track [GND] on F.Cu, length 0.1000 mm at (25.45, 5.35)
- warning track_dangling: Track has unconnected end — Track [GND] on F.Cu, length 0.1000 mm at (45.95, 34.35)
- warning track_dangling: Track has unconnected end — Track [GND] on F.Cu, length 0.5000 mm at (106.05, 11.45)
- warning track_dangling: Track has unconnected end — Track [GND] on F.Cu, length 0.5000 mm at (104.95, 30.45)
- warning track_dangling: Track has unconnected end — Track [VT] on F.Cu, length 0.5000 mm at (73.75, 65.25)
- warning track_dangling: Track has unconnected end — Track [VT] on F.Cu, length 0.5000 mm at (73.75, 63.95)
- warning track_dangling: Track has unconnected end — Track [VT] on F.Cu, length 0.4000 mm at (78.25, 65.95)
- warning track_dangling: Track has unconnected end — Track [VT] on F.Cu, length 0.5000 mm at (78.25, 23.65)
<!-- drc:main-board:end -->
<!-- drc:icepi-adapter:begin -->
### icepi-adapter

| Result | Count |
|---|---:|
| Unconnected items | 3 |
| error starved_thermal | 1 |
| error unconnected_items | 3 |
| warning footprint_symbol_mismatch | 1 |
| warning lib_footprint_issues | 12 |
| warning net_conflict | 1 |
| warning silk_edge_clearance | 1 |
| warning silk_over_copper | 2 |
| warning silk_overlap | 1 |

Checks the project switches off: missing_courtyard, track_not_centered_on_via, tuning_profile_track_geometries, footprint_filters_mismatch, footprint_type_mismatch.

12 warnings of type lib_footprint_issues are not listed: the project's library table does not name KiCad's standard libraries, which is where the script took the footprints from.

Unconnected items by net: `GND` (4), `UO5` (2).

Every other violation:

- error starved_thermal: Thermal relief connection to zone incomplete (layer B.Cu; 4 spokes connected to isolated island) — Zone 'GND bottom' [GND] on B.Cu, priority 0 at (0.5, 0.5); PTH pad 27 [GND] of J2 at (24.43, 35.89)
- warning silk_overlap: Silkscreen clearance — Segment of R10 on F.Silkscreen at (6.153641, 44.08); Reference field of J3 at (6.0, 44.62)
- warning silk_over_copper: Silkscreen clipped by solder mask — Reference field of J3 at (6.0, 44.62); Pad 2 [STANDIN_RST_N] of R10 on F.Cu at (5.49, 43.7)
- warning silk_over_copper: Silkscreen clipped by solder mask — Reference field of J3 at (6.0, 44.62); Pad 1 [H_RST_N] of R10 on F.Cu at (6.51, 43.7)
- warning silk_edge_clearance: Silkscreen clipped by board edge — Segment on Edge.Cuts at (26.0, 54.0); Reference field of J1 at (13.0, 53.9)
- warning footprint_symbol_mismatch: Footprint attributes don't match symbol: 'Exclude from bill of materials' settings differ — Footprint J2 at (13.0, 27.0)
- warning net_conflict: No pad found for pin 40 in schematic — Footprint J2 at (13.0, 27.0)
<!-- drc:icepi-adapter:end -->
<!-- drc:end -->

**Limits of these checks**

- The rule check covers geometry, not signal integrity or heat.
- The placement is by script with the courtyards checked for overlap, not by hand, so some parts are not where a person
  would put them.
- Several symbols were drawn in this repo from datasheet pin tables (see schematics.md). Check them again before ordering.
