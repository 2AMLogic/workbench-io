# Housing

A printed case for the main board. **Design only, 2026-12-27: nothing has been printed or fitted.** Dimensions are in mm.

| Closed | Apart |
|---|---|
| ![Closed housing](images/housing.png) | ![Housing taken apart](images/housing-exploded.png) |

**Size:** 125.8 × 95.8 × 27.1. It has three parts: a base, a lid and a small cover over the emulator. STEP and print-ready STL
files are in [`hardware/housing/`](../hardware/housing). The lid STEP omits engraved lettering to keep the file small.
The lid STL includes the lettering. An STL exported from `lid.step` will lose labels such as `TARGET` and `RESET`.

## How it goes together

1. Press four M3 threaded inserts (4.0 hole, up to 8 deep) into the posts of the lid.
2. Lay the board in the base, and put the lid on. The posts hold the board down at its four corner holes.
3. Fit four M3 × 10 screws from below.
4. Drop the cover into the opening above the emulator. It lifts out with a fingernail.

## What you can reach without opening it

| Opening | For |
|---|---|
| Front cutout | USB-C at `J1` |
| Right side, open at the top and the side | Ribbon cables to `J3` (target) and `J4` (trigger and analog) |
| Emulator cover | Changing the emulator daughterboard |
| Window below the emulator cover | All 30 lights, with their names printed on the board. The window is open, so the names need no copy on the lid. The walls hide the bottom row from a low angle |
| `RUN` and `DEBUG` | Three-pin headers `J6` (stand-in run) and `J5` (controller debug) |
| `BOOT` and `RESET` | Buttons, pressed with a thin tool so they are not pressed by accident |

- The two jumpers `JP1` and `JP2` are inside on purpose. They belong to the Icepi Zero stand-in, and the lid has to come off to change them.
- The test headers `J7` to `J21` and the programming header `J22` are under the lid. Take it off to use them.
- With the stand-in, leave the cover off. The adapter comes up through the opening and the Icepi Zero sits above the lid.

The `J1` receptacle mating axis is 1.73 above the PCB seating plane. The 13.4 × 7.4 cutout is centred at 1.63 above the
board. A straight plug with the 12.85 × 7.0 maximum overmold shown in the USB Type-C drawing has 0.10 clearance on the
tighter vertical side before print tolerances. [GCT USB4105, rev. B4, sheet 1](https://gct.co/files/drawings/usb4105.pdf#page=1),
[USB Type-C Cable and Connector Specification, release 2.5, fig. 3-3 (p. 54) and fig. 3-82 (p. 147)](https://www.usb.org/document-library/usb-type-cr-cable-and-connector-specification-release-25).

## Checks

Use CadQuery 2.6.1, KiCad 10's `kicad-cli` and the KiCad 10 3D model library (`kicad-packages3d` on systems that package
it separately). If the library is installed outside KiCad's default location, set `KICAD10_3DMODEL_DIR` to the directory
that contains the `*.3dshapes` directories.

```sh
python3 hardware/housing/housing.py --check
```

The command rebuilds the parts and checks their clearance from the board and its component solids. Positions come from
the PCB file. The check prints KiCad's export diagnostics if models fail to load. It also requires at least as many
component solids as footprints with a model entry.

The KiCad model library lacks the exact package models for `U1` and `U31`. The PCB references local STEP clearance
envelopes centred on those two footprints and seated on the board surface. The board generator,
[`hardware/generate_boards.py`](../hardware/generate_boards.py), writes these two model paths (`MODELS`), so change them
there and not in the PCB file.

| Part | Envelope | Source |
|---|---|---|
| `U1` RP2350B | 10.10 × 10.10 × 0.90, with 0.10 added to each nominal body dimension in the board plane | [RP2350 datasheet, release 9, §14.2, fig. 149 (p. 1326)](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf#page=1327) |
| `U31` DAC80502DRX | 2.60 × 2.60 × 0.80, maximum package dimensions | [TI DRX0010A drawing, 4223856/B, January 2020, p. 1](https://www.ti.com/lit/ml/mpss105a/mpss105a.pdf#page=1) |

Results below use KiCad and its 3D model library version 10.0.9 with CadQuery 2.6.1. The STEP export includes all
361 footprints that have model entries on the saved board. A repeat with the [new I2C placement](layout.md#i2c-placement)
included all 467 footprints with model entries. The closest gaps were 1.11 mm to the base and 0.53 mm to the lid.

| Check | Result |
|---|---|
| Each part is one valid solid, and no two parts overlap | Pass |
| Gap to the modeled parts on the board, at least 0.4 | Smallest 0.53 |
| Room for a daughterboard on pins, 15.6 tall | 1.82 to spare |
| Room for ribbon plugs in `J3` and `J4` | 0.60 to spare |

Run the regression tests with `python3 -m unittest hardware.housing.test_housing`. The light-window test adds a protrusion
to the lid that clips a modeled LED while the daughterboard and ribbon plug checks still pass.

**Not checked**

- The fit of printed parts. Gaps are 0.15 to 0.5, and a printer may need other values.
- Socket (8.5) and pin strip (2.5) heights are typical values, and the ribbon plugs are simple blocks. Check them against the parts that are bought.
- The Icepi Zero above the lid. No model of it was used.
- Strength, heat and electrical shielding. There are air slots over the controller and in the base, but no heat calculation.
