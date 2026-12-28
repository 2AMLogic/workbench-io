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
| 1. Outputs off at power-up, in reset and while loading | U5, U6 and U7 pull `OUT_OK` low. That clears latch U9 through U8. Its output `OUT_EN` gates every sending buffer (U11-U14, U16-U19, U21-U24), the two-way switch (U6 to U29) and the analog switches (U33). Each also has its own select line with a pull-down. Supervisor U40 holds the two-way switch off while 3.3 V is down |
| 2. Outputs wait for the target's voltage | U5 compares `VT` with both limits. A 10 kΩ resistor stops leakage from looking like a target when nothing is attached |
| 3. An unpowered target is not powered through its pins | Sending buffers U10, U15, U20 and U25, analog buffer U32 and analog switches U33 run from `VT`. The target-side pull-ups are outputs of U20 and U25. The DAC reaches U32 through 100 kΩ. See [Independent supplies](#independent-supplies) for this board being off |
| 4. Current limit and ESD protection on every line | 220 Ω to 2.7 kΩ in every path that drives a line, 220 Ω in every path that reads one, and ESD arrays U34-U38 |
| 5. The target supplies its own power | `VT` comes only from pin 1 of J3, through fuse F2 |

## Power-up order

| Case | Sending buffers and pull-ups | Two-way switch | Analog |
|---|---|---|---|
| Target first, or host missing | Off. Enables are pulled up to `VT` and U11-U24 have no supply to pull them low | Off. No 5 V to bias its enable | Off. `OUT_EN` and `SEL_AN` are held low by resistors |
| Host first, or target missing | Off. No supply | Off. U5 holds `OUT_OK` low, so U6 holds the enable low | Off. No supply |
| Both present, not armed | Off. The latch is clear | Off | Off |
| Both present, then either fault or reset | Off, until the controller arms again | Off | Off |
| 5 V present, 3.3 V down | Off | Off. U40 holds the enable low | Off |

U40 is powered from 5 V and watches 3.3 V. It holds the switch's enable low below about 3.07 V, and releases it 12 to
28 ms after 3.3 V is good (TPS3808 p3 and p7). `check_safety.py` switches the 5 V and 3.3 V rails separately.

## Independent supplies

The target and the Icepi Zero can be powered while this board is off.

| Path into this board | What limits it |
|---|---|
| Icepi Zero's `UIO2` and `UIO3` to the 3.3 V rail, through the emulator-side pull-ups | Diodes D4. Reverse leakage is at most 2 µA each (BAT54A p2, at 25 °C). Without them the two 3.3 kΩ resistors could feed about 1 mA each |
| Icepi Zero's `UO0`-`UO7` and `UIO7` to controller pins `GPIO0`-`GPIO8`, through 470 Ω each | Fault-tolerant pads, which accept 3.3 V unpowered (RP2350 p14) |
| `VT` to controller pin `GPIO44`, the voltage measurement | U39, a TMUX1511 powered from 3.3 V. Unpowered, it blocks up to 3.6 V and leaks at most 2 µA (p1 and p6). The divider gives at most 2.75 V at 5.5 V |
| `VT` to the reference amplifier's input, through 100 kΩ | About 55 µA into the 5 V rail at most. The 220 pF capacitor passes only edges |

Pins `GPIO40`-`GPIO47` are analog pads, rated to 0.5 V above their supply only. `check_safety.py` allows just this
board's own 3.3 V signals and U39 on them. If JP1 and JP2 are left fitted with the stand-in connected, the Icepi Zero can
also feed up to 0.3 mA into each through 10 kΩ, so remove them.

## Results from the emulator

Programs send result bytes on `UO0`-`UO7` with a strobe on `UIO7`. All nine lines go to neighbouring controller pins. While a
program loads, the same pins show the emulator's checksum, so the controller can check every word. R38 pulls the released
strobe low. Its 4.7 kΩ in series with the 470 Ω monitor resistor gives GPIO8 a 5.17 kΩ path to ground, within the
8.2 kΩ limit for RP2350 A2. [RP2350 datasheet, erratum E9](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf#page=1359)

## Rules for the controller's firmware

These are not enforced in hardware:

1. Leave `UI1`, `UI2` and `UI4` undriven while their receiving buffers are on. 1 kΩ resistors limit the damage if not.
2. Never turn on a receiving buffer for `UIO2` or `UIO3` together with the two-way switch.
3. Turn receiving buffers on only when `OUT_OK` is high. With the stand-in, that also proves the Icepi Zero has power.
4. Keep the DAC at zero until `VT` is in range.
5. Wait 30 ms after start-up, for U40, and 1 ms after turning on the two-way switch.
6. Measure `VT` only after `OUT_OK` has been high for 50 ms. The filter on `VT_SENSE` settles with a 5 ms time constant
   (50 kΩ and 100 nF), so a target that was just plugged in reads too low.
7. Close the analog switch only after both DAC channels have been written since it last opened, and never arm while it is
   closed. A fault clears `OUT_EN` in hardware but not `SEL_AN`, so the firmware opens the switch itself.
8. Keep analog off unless the measured `VT` is at least 1.895 V, and turn it off when `VT` falls below 96% of a channel's
   setting or below 1.875 V. The buffer needs 1.8 V ([parts.md](parts.md)). The margins cover the measurement error, which
   is assumed to be 4%.
9. Turn the trigger lines on only for a program that asked for them, and stop at its first result byte: `UO2` is bit 2 of
   the result.

[`firmware/`](../firmware/README.md) follows them, and its simulated board checks 1 to 5 and 7 on every pin change, and 8
within the settling time of `VT_SENSE`.

**Jumpers JP1 and JP2:** fit both for a chip or FPGA daughterboard. Remove both for the Icepi Zero stand-in, and connect the
adapter's J3 to the main board's J6. If they are left on, a connected adapter still wins. With no cable, the run signal
would wrongly read as good.

## Parts added here

| Part | Job | Source |
|---|---|---|
| SN74LVC1G74 and SN74LVC1G17 | Latch, and a clean edge to clear it | [parts.md](parts.md) |
| TLV9062 with BAT54A | Sets the two-way switch's reference to the lower of `VT` and 3.3 V | [BAT54A](https://www.diodes.com/assets/Datasheets/ds11005.pdf), DS11005 Rev. 35-2 |
| [TPS3808G33](https://www.ti.com/lit/ds/symlink/tps3808.pdf) | Holds the two-way switch off while 3.3 V is down. Open-drain, threshold 3.07 V | SBVS050N |
| BAT54A, second one | Stops the Icepi Zero feeding the 3.3 V rail | as above |
| TMUX1511, second one | Cuts the voltage measurement off while 3.3 V is down | [parts.md](parts.md) |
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
| `hardware/check_safety.py` | Passes. It reads KiCad's netlist, checks the rules above and every daughterboard contact, then works out which outputs are on in 1024 combinations of supplies, controls and faults |
| Deliberate wiring faults | `check_safety.py` caught all eleven first tried, and six more aimed at the supply isolation and the analog current limit. Ten more were aimed at the result lines, the shared `UIO4`-`UIO7` controls and the receivers. Two got past, both on receiver enables, so a check for those was added and now catches them |
| `hardware/sim/reference.py --check` | Within 50 mV of the lower supply from 1.61 to 5.42 V. With one signal switch, the target pin stays within 0.26 V of `VT` while `VT` falls from 5 V in 10 µs |
| `hardware/sim/two_way_path.py --check` | All 252 cases within limits. Both SWDIO edges are checked at the receiving pin with a 150 MHz clock divided by 7 through 4 V and by 9 above 4 V |
| `python3 -m unittest discover -s hardware -p test_two_way_path.py` | Checks the clock dividers and rejects insufficient send setup, late replies and missing edges (requires ngspice) |
| `hardware/generate_schematics.py --check` | Files are up to date |

**Limits of these checks**

- The rule checks and `check_safety.py` cover connections, not timing or layout.
- The reference simulation uses simple amplifier and switch models, not the maker's.
- **A faster fall of `VT` is not covered.** In the same model, a fall in 1 µs puts the target pin up to 1.3 V above `VT`.
- Several symbols are drawn in this repo from the datasheet pin tables. Check them again before ordering.
- `UO3`-`UO7` reach the controller but not the target connector. Programs that drive a target with them have to wait for
  a later version.
