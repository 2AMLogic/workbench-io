# Card outline and plug clearance · unbuilt

[Dimensioned blank drawing, SVG](blank.svg) · [Main board coordinates](../ports.md#fit)

![Blank card, looking down through the component side onto M1 and M2](blank.svg)

All dimensions in mm. This is a proposed mechanical interface and an envelope check.
No purchased connector, cable tolerance stack, PCB routing or enclosure fit is qualified.

## Maker dimensions

* Rectangular FR-4 blank 74 × 70 × 1.6, square corners, perimeter routing tolerance ±0.15.
  Rear left is (0,0), on the main board at (53,0). +x right, +y toward the bottom edge.
  Nominal occupied x = 53…127 within 52…128. Allocate ±0.5 to location. Leave the rear
  at y = 0 flush through the case. A removable split rear panel allows vertical mating.
* Four Ø2.7 nonplated mounting holes on centres x = 3,71 and y = 4,66. Ø5.5 copper and
  component keep-outs. Use insulated M2.5 supports. No copper within 0.5 of cut edge.
  Locate by the socket guides before tightening. The asymmetric M1/M2 shrouds have keys
  on the pin-one ends, with different ribs. Require shutter and cover interlock. Verify
  reverse, offset or partial entry is blocked before touching any powered pin.
* Underside, 1.27 square pitch, vertical, 12 mated height **assumed**. M1 pin 1 at
  (8,60), M2 pin 1 at (51,60). Position of n = (x1 + 1.27 floor((n−1)/2),
  60 + 1.27 ((n−1) mod 2)). Thus 59/60 at x = 44.83 and 23/24 at 64.97.
  Reserve full shrouds including keys and tool clearance in [5.8,48] and [49,68] ×
  [56,65], both faces. Leave last twelve positions empty in non-sourcing M2.
  Require paired connectors with ≥30 V DC working and [current ratings](power.md).
  These are pattern constraints, **do not drill from this study**.
* Blank J1 faces rear at x = 37, fit one opening ≤44 wide and ≤20 high, body y = 0…16,
  cable straight back. Reserve y = 17…27 for protection and banks, y = 54…56 for fanout.
  Prototype field x = 14…60, y = 28…54, 18 × 10 holes Ø1.0 on 2.54 grid, first centre
  (15.41,29.57). Keep other components outside. Side strips for ID, power and interlock.
  A wide build may consume the entire field. Check actual placement before approving a map.

## Mating sweep

Limit the **complete** rear assembly, including latch movement, screws, sleeves and fingers
or tools, as below. Use a panel-mounted connector and short harness if the body is too deep.
These are imposed maximum envelopes for mating samples, not vendor dimensions.

| Build at board x = 90 | Body width × depth inside | Plug sweep width × height outside | Clear depth behind case |
|---|---:|---:|---:|
| CAN, terminals, two-wire | 32 × 20 | 44 × 24 | 60, unplug for screw access |
| Mini-DIN, USB-A, DIN, TRS | 26 × 26 | 40 × 24 | 60 |
| XLR-5 | 34 × 35 | 46 × 32 including latch access | 110 |
| D-sub | 42 × 24 | 56 × 24 including screw tool | 75 |
| Blank | 44 × 16 | 60 × 24 | 75 |
| GPIB, no stacking | 62 × 28 | Offset below, 24 high | 60 plus straight tool access |

First five spans lie in x = 60…120 or narrower. At GPIB the body spans 59…121.
Use [NI 183285B-XX rev 1 sheet 1, 30-Apr-1999](https://www.ni.com/content/dam/web/dimensional-drawings/1999/183285b-xx.pdf),
P3, with strain relief to the right as installed. The 72.4 max hood clears at
53.8…126.2. Including relief, 53.8…142.7 inside 52…144. Allow ±1 total offset.
The 20.8 height leaves 1.6 each side within 24. M3.5 × 0.6 screws at 46.79 centres
put axes at x = 66.605 and 113.395. Keep Ø10 straight access bores clear through the
sweep and another 80 behind for a narrow driver. Verify actual screw seating and tool.
Exit right along negative y, with lead kept at least 6 behind the rear wall until past
the header (starts at y = 6). No bend through adjacent plug lanes.

Reserve 12 under the card, no main-board components above 9 in the overlap.
At estimated connector axis height 24 above main PCB, the largest sweep needs z = 8…40
in a case about 45 high. Check rear lip cutouts, shield bonds, underside components,
deck loading and plug moments, and increase free depth for actual strain relief and bend
radius. A connector failing any of these checks is excluded.
