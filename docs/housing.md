# Housing

A printed case for the main board. **Design only, 2026-12-27: nothing has been printed or fitted.** Dimensions are in mm.

| Closed | Apart |
|---|---|
| ![Closed housing](images/housing.png) | ![Housing taken apart](images/housing-exploded.png) |

**Size:** 125.8 × 85.8 × 27.1. It has three parts: a base, a lid and a small cover over the emulator. STEP and print-ready STL
files are in [`hardware/housing/`](../hardware/housing).

## How it goes together

1. Press four M3 threaded inserts (4.0 hole, up to 8 deep) into the posts of the lid.
2. Lay the board in the base, and put the lid on. The posts hold the board down at its four corner holes.
3. Fit four M3 × 10 screws from below.
4. Drop the cover into the opening above the emulator. It lifts out with a fingernail.

## What you can reach without opening it

| Opening | For |
|---|---|
| Right side, open at the top and the side | Ribbon cables to `J3` (target) and `J4` (trigger and analog) |
| Emulator cover | Changing the emulator daughterboard |
| Flared well | The `STATUS` and `OUTPUTS ON` lights. It is wide so that `OUTPUTS ON` can be seen from the side |
| `RUN` and `DEBUG` | Three-pin headers `J6` (stand-in run) and `J5` (controller debug) |
| `BOOT` and `RESET` | Buttons, pressed with a thin tool so they are not pressed by accident |

- The two jumpers `JP1` and `JP2` are inside on purpose. They belong to the Icepi Zero stand-in, and the lid has to come off to change them.
- With the stand-in, leave the cover off. The adapter comes up through the opening and the Icepi Zero sits above the lid.

## Checks

`hardware/housing/housing.py --check` rebuilds the parts and tests them against the 3D model exported from the KiCad board.
Positions come from the board file, so the housing follows a layout change.

| Check | Result |
|---|---|
| Each part is one valid solid, and no two parts overlap | Pass |
| Gap to any part on the board, at least 0.4 | Smallest 1.05 |
| Room for a daughterboard on pins, 15.6 tall | 1.82 to spare |
| Room for ribbon plugs in `J3` and `J4` | 0.60 to spare |

Three faults made on purpose were all caught: a lid 6.5 too low, a base 3.5 too shallow and a cable opening 2.6 too narrow.

**Not checked**

- The fit of printed parts. Gaps are 0.15 to 0.5, and a printer may need other values.
- Socket (8.5) and pin strip (2.5) heights are typical values, and the ribbon plugs are simple blocks. Check them against the parts that are bought.
- The Icepi Zero above the lid. No model of it was used.
- Strength, heat and electrical shielding. There are air slots over the controller and in the base, but no heat calculation.
