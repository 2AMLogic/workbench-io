# Schematics

**Design only, 2026-12-27.** These results come from electrical rule checks, calculation and simulation. **Nothing has been
built or tested on hardware.** Parts and limits are in [parts.md](parts.md). The emulator is at commit
[`267ac84`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/tree/267ac84e199e9c166766bb65046255d6f75231f1).

| Board | PDF | KiCad project |
|---|---|---|
| Main board, 8 sheets | [main-board.pdf](schematics/main-board.pdf) | `hardware/main-board` |
| Icepi Zero adapter | [icepi-adapter.pdf](schematics/icepi-adapter.pdf) | `hardware/icepi-adapter` |

`hardware/generate_schematics.py` writes both from the contact list and the part choices. Change the script, not the KiCad
files.

## How each safety rule is met

Part references are from the main board. `T_` nets are on the target connectors.

| Rule in [concept.md](concept.md) | Circuit |
|---|---|
| 1. Outputs off at power-up, in reset and while loading | U5, U6 and U7 pull `OUT_OK` low. That clears latch U9 through U8. Its output `OUT_EN` gates every sending buffer (U11-U14, U16-U19, U21-U24), the two-way switch (U6 to U29) and the analog switches (U33). Each also has its own select line with a pull-down |
| 2. Outputs wait for the target's voltage | U5 compares `VT` with both limits. A 10 kΩ resistor stops leakage from looking like a target when nothing is attached |
| 3. An unpowered target is not powered through its pins | Sending buffers U10, U15, U20 and U25, analog buffer U32 and analog switches U33 run from `VT`. The target-side pull-ups are outputs of U20 and U25. The DAC reaches U32 through 100 kΩ |
| 4. Current limit and ESD protection on every line | 100 Ω to 3.3 kΩ in every path that drives a line, 220 Ω in every path that reads one, and ESD arrays U34-U38 |
| 5. The target supplies its own power | `VT` comes only from pin 1 of J3, through fuse F2 |

## Power-up order

| Case | Sending buffers and pull-ups | Two-way switch | Analog |
|---|---|---|---|
| Target first, or host missing | Off. Enables are pulled up to `VT` and U11-U24 have no supply to pull them low | Off. No 5 V to bias its enable | Off. `OUT_EN` and `SEL_AN` are held low by resistors |
| Host first, or target missing | Off. No supply | Off. U5 holds `OUT_OK` low, so U6 holds the enable low | Off. No supply |
| Both present, not armed | Off. The latch is clear | Off | Off |
| Both present, then either fault or reset | Off, until the controller arms again | Off | Off |

If only the 3.3 V regulator fails, the two-way switch loses its lock-out but its reference falls to zero as well, so it
passes nothing above a few tenths of a volt.

## Rules for the controller's firmware

These are not enforced in hardware:

1. Leave `UI1`, `UI2` and `UI4` undriven while their receiving buffers are on. 1 kΩ resistors limit the damage if not.
2. Never turn on a receiving buffer for `UIO2` or `UIO3` together with the two-way switch.
3. Turn receiving buffers on only when `OUT_OK` is high. With the stand-in, that also proves the Icepi Zero has power.
4. Keep the DAC at zero until `VT` is in range.
5. Wait 50 ms after turning on the two-way switch. Its enable rises slowly (200 kΩ and 100 nF).

**Jumpers JP1 and JP2:** fit both for a chip or FPGA daughterboard. Remove both for the Icepi Zero stand-in, and connect the
adapter's J3 to the main board's J6. If they are left on, a connected adapter still wins. With no cable, the run signal
would wrongly read as good.

## Parts added here

| Part | Job | Source |
|---|---|---|
| SN74LVC1G74 and SN74LVC1G17 | Latch, and a clean edge to clear it | [parts.md](parts.md) |
| TLV9062 with BAT54A | Sets the two-way switch's reference to the lower of `VT` and 3.3 V | BAT54A datasheet not checked |
| [AP7361C-33E](https://www.diodes.com/assets/Datasheets/AP7361C.pdf) | 3.3 V supply. 1 A, 2.2 to 6 V input (p4) | DS37274 Rev. 5-2 |
| USBLC6-2SC6, USB4105 | USB protection and connector | Datasheets not checked |
| W25Q32JV, 12 MHz crystal, 3.3 µH inductor and nearby values | RP2350 core circuit | [Hardware design with RP2350](https://datasheets.raspberrypi.com/rp2350/hardware-design-with-rp2350.pdf). The guide uses the 128 Mbit flash from the same family |

The regulator turns 1.7 V into heat, and its package is rated for 1.1 W at most (p4). That is about 0.6 A in ideal
conditions, less on a real board.

## Checks, 2026-12-27

| Check | Result |
|---|---|
| `kicad-cli` 10.0.9 electrical rules, all severities, both boards | 0 violations, nothing waived |
| `kct` 0.37.0 `erc`, both boards | 0 errors, 0 warnings |
| `hardware/check_safety.py` | Passes. It reads KiCad's netlist, checks the rules above and every daughterboard contact, then works out which outputs are on in 512 combinations of supplies, controls and faults |
| Eleven deliberate wiring faults | `check_safety.py` caught all eleven |
| `hardware/sim/reference.py --check` | Within 50 mV of the lower supply from 1.61 to 5.42 V |
| `hardware/generate_schematics.py --check` | Files are up to date |

**Limits of these checks**

- The rule checks and `check_safety.py` cover connections, not timing or layout.
- The reference simulation uses simple amplifier models, not the maker's.
- Several symbols are drawn in this repo from the datasheet pin tables. Check them again before ordering.
- `UO3`-`UO7` are not connected on the main board. Programs that need them have to wait for a later version.
