# Schematics

**Design only, 2026-12-27.** These results come from electrical rule checks, calculation and simulation. **Nothing has been
built or tested on hardware.** Parts and limits are in [parts.md](parts.md). The emulator is at commit
[`267ac84`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/tree/267ac84e199e9c166766bb65046255d6f75231f1).

| Board | PDF | KiCad project |
|---|---|---|
| Main board, 11 sheets | [main-board.pdf](schematics/main-board.pdf) | `hardware/main-board` |
| Icepi Zero adapter | [icepi-adapter.pdf](schematics/icepi-adapter.pdf) | `hardware/icepi-adapter` |

`hardware/generate_schematics.py` writes both from the contact list and the part choices. Change the script, not the KiCad
files.

## How each safety rule is met

Part references are from the main board. `T_` nets are on the target connectors.

| Rule in [concept.md](concept.md) | Circuit |
|---|---|
| 1. Outputs off at power-up, in reset and while loading | U5, U6 and U7 pull `OUT_OK` low. That clears latch U9 through U8. Its output `OUT_EN` gates every sending buffer (U11-U14, U16-U19, U21-U24), the two-way switch (U6 to U29) and the analog switches (U33). Each also has its own select line with a pull-down. Supervisor U40 holds the two-way switch off while 3.3 V is down. The controller reads `OUT_OK` and `OUT_EN` through 2.2 kΩ (R194, R195), so firmware that drives them by mistake cannot hold them high |
| 2. Outputs wait for the target's voltage | U5 compares `VT` with both limits. A 10 kΩ resistor stops leakage from looking like a target when nothing is attached |
| 3. An unpowered target is not powered through its pins | Sending buffers U10, U15, U20 and U25, analog buffer U32 and analog switches U33 run from `VT`. The target-side pull-ups are outputs of U20 and U25. The DAC reaches U32 through 100 kΩ. See [Independent supplies](#independent-supplies) for this board being off |
| 4. Current limit and ESD protection on every line | 220 Ω at each directional buffer, 221 Ω at the PCA9306, 120 Ω at the I2C repeater, 270 Ω on analog outputs, and ESD arrays U34-U38 |
| 5. The target supplies its own power | `VT` comes only from pin 1 of J3, through fuse F2 |
| 1–5 for the I2C branch ([#71](https://github.com/2AMLogic/workbench-io/issues/71), [study](i2c-pullups.md#trace-to-the-five-safety-rules)) | **Off at power-up, reset and load:** every port of expander U62 is an input after reset, so its pull-downs hold the requests low; Q (U47) stays cleared unless `OUT_OK` and `I2C_MODE` are both high, and `OUT_OK` is low whenever U5, U6, U7 or the new U48 (host supplies, practice target) pulls. Q alone drives relay coils K1-K3 through Q4-Q6, so at rest K1 keeps the old path, K2 keeps U29 on the emulator lines and K3 opens `VT_P`. Every pull, probe and hold switch needs Q, plus `OUT_EN` for the pulls and the link, or `OUT_EN` low for the probes; U9's D is gated the same way in I2C mode. **Voltage first:** the ADC's T reading narrows U5's window at the bottom and cannot override it; even a probe needs Q after qualification. **No power through signals:** host alone gives no `VT_P`, Q or link; target alone leaves K1-K3 at rest and U39 cuts the ADC off without 3.3 V; the repeater has high-impedance I/O with either supply absent; no host pull is wired to A, which `check_safety.py` checks. **Current limit:** U34 stays at J3 ahead of K1, every A path goes through 120 Ω, and each load has its own 0.1% resistor. **Self-power:** `VT_P` is `VT` through K3 only, and H (switch logic) is host 5 V through 33 Ω and a diode. |

`check_safety.py` works these out from the netlist: the wiring of every new part, the interlocks' truth table over all
2<sup>13</sup> request combinations, the probe enable conditions, and the lock-out table with the practice target joined.
`test_check_safety.py` wires in a bypassed enable, a host pull on A, a relay contact on the wrong side and a gate input moved
to 3.3 V, and expects each to fail. Not shown: relay welding, power-down timing and fault currents, which need hardware.

## Bring-up aids

Sheets `lights` and `headers`. They hang on the emulator's side or on this board's own rails, never on a `T_` net. Values and
limits are in [parts.md](parts.md#lights-practice-target-and-test-headers), and use is in [firmware/README.md](../firmware/README.md#lights).

| Block | Circuit |
|---|---|
| Hardware lights | `5V` D29 and `3V3` D30 on their rails. `OUTPUTS ON` D2 and `EMU RUN` D32 on buffer U44, which reads `OUT_EN` and `RST_N`. `TARGET OK` D31 has a voltage window of its own: comparator U45 with R191 to R193 on `VT`. It shorts the light out when `VT` is below about 1.67 V or above 5.36 V. It touches no safety net, so it cannot disturb the lock-out, and it may differ from it by a few percent. No light current flows in `OUT_OK`, `OUT_EN` or `RST_N` |
| Taps on safety nets | 1 kΩ each at the net: R186 on `OUT_OK`, R187 and R189 on `OUT_EN`, R188 on `RST_N`. U43 and U44 have pins at 0.5 and 0.65 mm pitch. A solder bridge there cannot move `OUT_OK` or `OUT_EN`: the parts that hold them low win against 1 kΩ. `RST_N` is different. During a controller reset only its 8.2 kΩ pull-down holds it, so a bridge from its tap to 3.3 V lifts it and the emulator may leave reset. Outputs still stay off, because `ARM` is low then and holds `OUT_OK` low |
| Light array | D5 to D28, 8 columns by 3 rows, scanned by microcontroller U41 through R157 to R165 and Q1 to Q3. Pull-downs keep the rows off until its firmware runs |
| Light link | U41 pin 14 on `UO3_MON`, the controller's side of R136, through R190 (1 kΩ). The emulator sends through R136. The controller can send only while `RST_N` is low. The Icepi Zero stand-in does not follow `RST_N`, so its adapter has 1 kΩ of its own in the line |
| Practice target | U43 has two switches in series on each line. The first follows `OUT_EN` and the second `PRAC_OFF`, which R149 pulls high. They join U41 to `UIO2` and `UIO3` only while `OUT_EN` is low and U41 drives `PRAC_OFF` low. If 3.3 V fails, U41's brown-out reset releases `PRAC_OFF` at 2.70 V or above, before U43 reaches its 2.3 V minimum. See [parts.md](parts.md#practice-switch) |
| Test headers | J7 to J21, each behind its own resistor. J22 programs U41, with its reset behind 1 kΩ (R185) |

## Power-up order

| Case | Sending buffers and pull-ups | Two-way switch | Analog |
|---|---|---|---|
| Target first, or host missing | Off. Enables are pulled up to `VT` and U11-U24 have no supply to pull them low | Off. No 5 V to bias its enable | Off. `OUT_EN` and `SEL_AN` are held low by resistors |
| Host first, or target missing | Off. No supply | Off. U5 holds `OUT_OK` low, so U6 holds the enable low | Off. No supply |
| Both present, not armed | Off. The latch is clear | Off | Off |
| Both present, then either fault or reset | Off, until the controller arms again | Off | Off |
| USB weak or F1 drop excessive, even with a good target | Off. U60 pulls `HOST_OK` low and U48 vetoes `OUT_OK` for **every bus** | Off | Off |
| 5 V present, 3.3 V down | Off | Off. U40 holds the enable low | Off |

U59 and U60 supervise 3.3 V and **post-F1** 5 V respectively. U60 can trip on a falling rail at
4.557–4.743 V. Rising voltage must also clear hysteresis and the reset delay
([TPS3808 SBVS050N pp3,6–7](https://www.ti.com/lit/ds/symlink/tps3808.pdf#page=6)).
[Include the relay load and F1 drop](parts.md#host-supply-and-relay-release) even if the controller itself still runs.
Once either supervisor trips, recovering the supply alone cannot set Q or arm the outputs.
A controller-only reset leaves U62 powered. Firmware drops ARM first and clears U62's retained requests
after the 30 ms wait, including the mode bit that masks the SWD select.

U40 is powered from 5 V and watches 3.3 V. It holds the switch's enable low below about 3.07 V, and releases it 12 to
28 ms after 3.3 V is good (TPS3808 p3 and p7). `check_safety.py` switches the 5 V and 3.3 V rails separately.

## Independent supplies

The target and the Icepi Zero can be powered while this board is off.

| Path into this board | What limits it |
|---|---|
| Icepi Zero's `UIO2` and `UIO3` to the 3.3 V rail, through the emulator-side pull-ups | Diodes D4. Reverse leakage is at most 2 µA each (BAT54A p2, at 25 °C). Without them the two 2.2 kΩ resistors could feed about 1.4 mA each |
| Icepi Zero's `UO0`-`UO7` and `UIO7` to controller pins `GPIO0`-`GPIO8` and U41, through 470 Ω each | Fault-tolerant pads, which accept 3.3 V unpowered (RP2350 p14). U41's pins are 5 V tolerant and accept up to 4 V above its supply (DS13867 p41) |
| Icepi Zero's `UIO0`-`UIO6` to the lights | 1 kΩ each to the same kind of pin on U41, and U42 on `UIO2` and `UIO3`, which takes at most 0.6 µA unpowered (SN74AUP2G17 p5) |
| Icepi Zero's `UIO2` and `UIO3` to the practice switch U43 | Rated for -0.5 to 7 V whatever its supply (SN74CB3Q3125 p4), and leaks at most 1 µA unpowered (p5) |
| Controller's `UO3_MON` to an unpowered Icepi Zero's `UO3` | 470 Ω here and 1 kΩ in the adapter, so at most 2.4 mA |
| `VT` to controller pin `GPIO44`, the voltage measurement | U39, a TMUX1511 powered from 3.3 V. Unpowered, it blocks up to 3.6 V and leaks at most 2 µA (p1 and p6). The divider gives at most 2.75 V at 5.5 V |
| `VT` to the reference amplifier's input, through 100 kΩ | About 55 µA into the 5 V rail at most. The 220 pF capacitor passes only edges |

Pins `GPIO40`-`GPIO47` are analog pads, rated to 0.5 V above their supply only. `check_safety.py` allows just this
board's own 3.3 V signals and U39 on them. If JP1 and JP2 are left fitted with the stand-in connected, the Icepi Zero can
also feed up to 0.3 mA into each through 10 kΩ, so remove them.

## Results from the emulator

Programs send result bytes on `UO0`-`UO7` with a strobe on `UIO7`. All nine lines go to neighbouring controller pins, and to the light microcontroller. While a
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
8. Keep analog off unless the measured `VT` is at least 1.895 V, and turn it off when a channel's setting is above 96% of `VT`
   (`VT` below 3125 mV for 3000 mV) or `VT` is below 1.875 V. The buffer needs 1.8 V ([parts.md](parts.md)). The margins cover the measurement error, which
   is assumed to be 4%.
9. Turn the trigger lines on only for a program that asked for them, and stop when a poll finds its first result byte: `UO2` is
   bit 2 of the result, so the trigger output can change before that poll.
10. Drive `UO3_MON` only while `RST_N` is low. The emulator's `UO3` is a push-pull output. R136 limits a conflict to 7.4 mA.
    With the stand-in this rule does not prevent a conflict, so its adapter adds 1 kΩ: 2.4 mA.
11. For the practice target, keep `ARM` low and leave the receivers and the two-way switch off.

[`firmware/`](../firmware/README.md) follows them, and its simulated board checks 1 to 5, 7, 10 and 11 on every pin change, and 8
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
| [USBLC6-2SC6](https://www.st.com/resource/en/datasheet/usblc6-2.pdf) | USB data-line protection | DS4260 Rev. 7, December 2021 |
| [USB4105-GF-A](https://gct.co/files/drawings/usb4105.pdf) | USB-C receptacle | GCT drawing USB4105 Rev. B, 18 December 2023 |
| W25Q32JV, 12 MHz crystal, 3.3 µH inductor and nearby values | RP2350 core circuit | [Hardware design with RP2350](https://datasheets.raspberrypi.com/rp2350/hardware-design-with-rp2350.pdf). The guide uses the 128 Mbit flash from the same family |

The regulator turns 1.7 V into heat, and its package is rated for 1.1 W at most (p4). That is about 0.6 A in ideal
conditions, less on a real board.

## Symbols against the datasheets, 2026-12-28

The symbols drawn in this repo, their footprints and the daughterboard contacts were compared with the full datasheets by
someone other than the person who drew them. **Documents only: nothing was measured, and this does not approve an
order.** Pages are PDF pages of the datasheets as downloaded on 2026-12-28. Four of the chips number their pins
differently in other packages (SN74LVC1G38, TLV6700, TMUX1511 and TPS3808), so each comparison is for the package named
by the ordering code, not for the first diagram in the datasheet. [hardware/check_pinouts.py](../hardware/check_pinouts.py)
holds the same tables and compares them with the committed symbols, footprints and both netlists, so a later change to a
pin, a pad or a contact fails that check.

| Part and ordering code | Datasheet | Pin table | Package drawing | Result |
|---|---|---|---|---|
| SN74LVC1G38DBV: U7, U11-U14, U16-U19, U21-U24 | SCES538H, August 2026 | p3, DBV and DCK: 1 A, 2 B, 3 GND, 4 Y, 5 VCC. A and B are inputs and Y an open-drain output. DRY and DSF have VCC on 6 | p24 DBV0005A: SOT-23, 5 leads at 0.95 mm, pins 1 to 3 down the left from pin 1 at top left and 4, 5 up the right. p17: DBV is SOT-23 with 5 pins | Pass. The symbol matches. On every instance Y drives the buffer's `OE` from `OUT_EN` and its select, except U7, which has both inputs on `UI7` and Y on `OUT_OK`. `SOT-23-5` has the same pads and pitch |
| SN74LVC07APW: U6 | SCAS595W, October 2016 | p4: 1A 1, 1Y 2, 2A 3, 2Y 4, 3A 5, 3Y 6, GND 7, 4Y 8, 4A 9, 5Y 10, 5A 11, 6Y 12, 6A 13, VCC 14. Inputs, open-drain outputs | p27 PW0014A: TSSOP, 14 leads at 0.65 mm, pins 1 to 7 down the left and 8 to 14 up the right. p17: PW is TSSOP with 14 pins | Pass. The symbol matches. Each output follows its own input: `OUT_OK` from `ARM`, `RST_N`, `RUN_OK` and `STANDIN_RST_N`, and `TW_EN` from `OUT_EN` and `SEL_TW`. `TSSOP-14_4.4x5mm_P0.65mm` has the same pads and pitch |
| SN74LVC1G74DCU: U9 | SCES794G, September 2021 | p4: 1 CLK, 2 D, 3 Q̅, 4 GND, 5 Q, 6 CLR̅, 7 PRE̅, 8 VCC. CLK, D, CLR̅ and PRE̅ are inputs, Q and Q̅ outputs. The same in DCT, DCU, DQE and RSE | p22 DCU0008A: VSSOP, 8 leads at 0.5 mm, pins 1 to 4 down the left and 5 to 8 up the right. p15: DCU is VSSOP with 8 pins | Pass. The symbol matches. CLK is `ARM_CLK`, D and PRE̅ are 3.3 V, CLR̅ is `OUT_OK_B`, Q is `OUT_EN` and Q̅ is open. `VSSOP-8_2.3x2mm_P0.5mm` has the same pads and pitch |
| TLV6700DDC: U5 | SNVSAV2B, November 2019 | p3, DDC: 1 OUTA, 2 GND, 3 INA+, 4 INB-, 5 VDD, 6 OUTB. Inputs and open-drain outputs. The WSON-6 (DSE) has them the other way round: OUTB 1, VDD 2, INB- 3, INA+ 4, GND 5, OUTA 6 | p25 DDC0006A: SOT-23, 6 leads at 0.95 mm. p23: DDC is SOT-23-THIN | Pass. The symbol matches. INA+ is `UV_IN` and INB- is `OV_IN`, so OUTA goes low below the window and OUTB above it. Both outputs are on `OUT_OK`. `SOT-23-6` has the same pads and pitch |
| TMUX1511PW: U33 and U39 | SCDS390B, March 2025 | p3, PW: 1 SEL1, 2 S1, 3 D1, 4 SEL2, 5 S2, 6 D2, 7 GND, 8 D3, 9 S3, 10 SEL3, 11 D4, 12 S4, 13 SEL4, 14 VDD. S and D are I/O, SEL inputs. The QFN and X2QFN packages number them differently | p42 PW0014A: as SN74LVC07A. p31: PW is TSSOP with 14 pins | Pass. The symbol matches. U39: S1 `VT_DIV` to D1 `VT_SENSE` with SEL1 on 3.3 V; the other three switches open. U33: `BUF_A` to `MID_A` to `SW_A` and `BUF_B` to `MID_B` to `SW_B`, switches 1 and 2 selected by `OUT_EN`, switches 3 and 4 by `SEL_AN`, VDD `VT`. Both use the TSSOP footprint above |
| TPS3808G33DBV: U40 | SBVS050N, August 2026 | p4, DBV: 1 RESET̅, 2 GND, 3 MR̅, 4 CT, 5 SENSE, 6 VDD. SENSE and MR̅ inputs, RESET̅ open drain. The WSON (DRV) has them the other way round. p3: the G33 threshold is 3.07 V | p36 DBV0006A: SOT-23, 6 leads at 0.95 mm. p22: DBV is SOT-23 with 6 pins | Pass. The symbol matches. RESET̅ is `TW_EN`, SENSE is 3.3 V, VDD is 5 V, MR̅ and CT are open. `SOT-23-6` has the same pads and pitch |
| PCA9306DCU: U29 | SCPS113O, September 2023 | p4, DCU: 1 GND, 2 VREF1, 3 SCL1, 4 SDA1, 5 SDA2, 6 SCL2, 7 VREF2, 8 EN. SCL and SDA are I/O, the others inputs. The same in DCT and DQE; the DSBGA (YZT) differs | p31 DCU0008A: as SN74LVC1G74. p24: DCU is VSSOP with 8 pins | Pass. The symbol matches. SCL1 `UIO2`, SDA1 `UIO3`, VREF1 `TW_REF`, SCL2 `TW_UIO2`, SDA2 `TW_UIO3`, EN and VREF2 `TW_EN`, GND. The footprint is the VSSOP above |
| USBLC6-2SC6: U2, KiCad's symbol | ST DS4260 Rev. 7, December 2021 | p1, top view: I/O1 on 1 and 6, GND 2, I/O2 on 3 and 4, VBUS 5 | p12 SOT23-6L: 6 leads at 0.95 mm; p13 land pattern. p18: SC6 is SOT23-6L | Pass. Pin 1 `USB_DP_C` and 6 `USB_DP`, 3 `USB_DM_C` and 4 `USB_DM`, 2 GND, 5 `VBUS`. `SOT-23-6` has the same pitch |
| USB4105-GF-A: J1, KiCad's symbol | GCT drawing USB4105 Rev. B, 18 December 2023 | Sheet 1: A1, A12, B1, B12 and the shell GND; A4, A9, B4, B9 VBUS; A5 CC1, B5 CC2; A6 Dp1, B6 Dp2; A7 Dn1, B7 Dn2; A8 SBU1, B8 SBU2 | Sheet 1, PCB layout from the component side: 12 pads in the order A1 with B12, A4 with B9, B8, A5, B7, A6, A7, B6, A8, B5, B4 with A9, B1 with A12, 3.68 mm from the board edge, two Ø0.65 mm locating holes and four shell stakes. Ordering grid: GF gold flash, A tape and reel, no suffix for the 0.95 mm stake | Pass. The symbol has the same 16 signals. A6 and B6 go to `USB_DP_C`, A7 and B7 to `USB_DM_C`, A8 and B8 are open. The footprint's pads, holes and stakes follow the drawing |
| Emulator daughterboard contacts: J2 on both boards | No datasheet: compared with `contacts.csv` | All 40 contacts: number, signal and type in both symbols | Both footprints, `Emulator_Daughterboard_Edge` and `Emulator_Daughterboard_Slot` | Pass. The main board's symbol has the CSV's types; the adapter's is passive except the key. Contacts 1 to 20 run down the left and 21 to 40 up the right, so 1 faces 40 and 20 faces 21, in both symbols and both footprints. The edge has pads 1 to 39, the slot 1 to 40. Each slot land, 12.2 to 14.6 mm from the centre, lies under the edge's half hole at 13.0 mm, and the full holes line up at 11.43 mm |

No mistake was found, so no generator, board or fabrication file changed.

**The parts of the bring-up aids were checked too, but by the person who drew their symbols.** Someone else should repeat it
before an order: STM32C031C6T6 (DS13867 Rev 4, LQFP48), SN74AUP2G17DCK (SCES750A p1), the second TLV6700DDC (U45, as U5 above), SN74LVC3G17DCU (SCES470F p3),
SN74CB3Q3125PW (SCDS143E p3) and DMG2302UK (DS38439 Rev. 2-2). `check_pinouts.py` holds their tables as well.

## Checks, 2026-12-27

| Check | Result |
|---|---|
| `kicad-cli` 10.0.9 electrical rules, all severities, both boards | 0 violations, nothing waived |
| `kct` 0.37.0 `erc`, both boards | 0 errors, 0 warnings |
| `hardware/check_safety.py` | Passes. It compares every control net, line and target net with the exact list of pins and resistors in `hardware/exact_nets.txt`, checks that every supply pin is on the rail listed for its part and that the resistors of the voltage windows are 0.1%, finds connectors by footprint, and that 5.5 V on all test headers lifts `VT` to 0.93 V at most. It reads KiCad's netlist, checks the rules above and every daughterboard contact, then works out which outputs are on in 1024 combinations of supplies, controls and faults |
| `python3 -m unittest discover -s hardware -p test_check_safety.py` | Passes all 41 fault tests, including a missing or miswired hold-up capacitor. Each is made in a copy of the netlist, for example a row transistor on `TW_EN`, a header on `ARM`, a resistor from U41 to `UV_IN`, a light the wrong way round a buffer without ground, a part on the wrong supply, a light microcontroller without its brown-out reset, or a 1% resistor in the voltage window, and `check_safety.py` must reject it |
| Deliberate wiring faults | `check_safety.py` caught all eleven first tried, and six more aimed at the supply isolation and the analog current limit. Ten more were aimed at the result lines, the shared `UIO4`-`UIO7` controls and the receivers. Two got past, both on receiver enables, so a check for those was added and now catches them |
| `hardware/sim/reference.py --check` | Within 50 mV of the lower supply from 1.61 to 5.42 V. With one signal switch, the target pin stays within 0.26 V of `VT` while `VT` falls from 5 V in 10 µs |
| `hardware/sim/two_way_path.py --check`, 2027-01-02 | All 7,200 SWD cases and 3,680 I2C transients within limits. SWD runs at five U3 voltages, ideal and [loaded F2](parts.md#voltage-drop-across-f2) supplies and both pull-up tolerance limits. Both SWDIO edges checked at the receiver with controller dividers 10, 9 and 11 or an independent 3.3 V Icepi at 10 MHz |
| `hardware/sim/pullup_study.py --check`, 2027-01-02 | 1,840 I2C bounds, 3,680 transients and 21,600 SWD cases within the [design budgets](parts.md#two-way-path-simulation) |
| `python3 -m unittest discover -s hardware -p test_two_way_path.py` | Checks the clock limits and the U3, F2 and pull-up choices against the BOM. Rejects insufficient setup under load, late replies, excessive supply mismatch and missing edges (requires ngspice) |
| `hardware/generate_schematics.py --check` | Files are up to date |
| `hardware/check_pinouts.py`, added 2026-12-28 | Passes: 26 ordering codes and 306 pins, 40 contacts on two symbols and two footprints, 460 checks. It reads the netlists, the symbol libraries and the footprint files, and compares them with the tables in the script, which were copied from the datasheets as recorded above. Thirteen deliberate faults were each caught: a pin moved to another package's numbering (twice), an open-drain output drawn as push-pull, a wrong footprint on two parts, a renamed contact in each symbol and in `contacts.csv`, a contact missing from a symbol, a daughterboard edge numbered from the bottom, a pad added at contact 40, and a slot contact moved one row or left out |

**Limits of these checks**

- The rule checks and `check_safety.py` cover connections, not timing or layout. `exact_nets.txt` was taken from the netlist and
  then read through, so it guards against later changes more than against a mistake that was in the design on that day.
- The reference simulation uses simple amplifier and switch models, not the maker's.
- **A faster fall of `VT` is not covered.** In the same model, a fall in 1 µs puts the target pin up to 1.3 V above `VT`.
- The symbols drawn in this repo, their footprints and the daughterboard contacts were checked against the datasheets on
  2026-12-28, from the documents only, and `check_pinouts.py` repeats that comparison. It does not read the datasheets,
  so a new datasheet revision needs the tables checked again by hand. KiCad's other library symbols, such as the buffers,
  the inverter, the amplifiers and the DAC, were not part of that check. It compares pad numbers, sides and pitch, not
  pad sizes with the maker's land pattern.
- `UO3`-`UO7` reach the controller but not the target connector. Programs that drive a target with them have to wait for
  a later version.
