# Power over Ethernet output: feasibility study

**Feasibility study, 2027-01-01. The PoE circuit is an idea with estimates. Nothing has been designed, simulated, built
or tested for it.** Every figure below is a datasheet value, a calculation or a labelled assumption. The [first
board](concept.md), its firmware, the emulator and the contest entry are unchanged. No parts have been ordered.

The idea is to let the RJ45 port of a later board supply Power over Ethernet (PoE), so the instrument can power a PoE
device and send it 10BASE-T frames over the same cable. This is the study part of
[#68](https://github.com/2AMLogic/workbench-io/issues/68). The bench test and the decision to fit it are still open.

**Two limits apply wherever this is described:**

- **The emulator transmits 10BASE-T frames only.** It has no receiver and sends no link pulses, so a device may power up
  and still ignore the frames. At emulator commit
  [`8095fec`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/tree/8095fecfdb23d6aa564e96ae9c09ef3f31c05885),
  the one in `firmware/emulator.sha`, TD+ is `UO0` and TD− is `UIO0`, both need a 60 MHz clock, and decision record 0029
  says "Link pulses are not sent". The first board's controller divides 150 MHz by a whole number, so it cannot make 60
  MHz.
- **The PoE controller chip handles detection and power.** The emulator has no part in it.

## Findings

1. **The port needs its own isolated 54 V supply and isolated control lines.** A plain boost converter from 24 V would
   put the PoE return on the same ground as every target pin, the DC jack and the cards. Isolating the computer does not
   change that. See [Isolation](#isolation).
2. **"15 W" is read as 15.4 W at the RJ45, which leaves 12.95 W at the device** after the longest cable. It takes a
   calculated 19.0 W from the DC jack. The whole box then needs 25.6 W with low-voltage pins, which fits the 25–30 W
   estimate, and 41.3 W with every rail granted, which does not. See [Power](#power).
3. **"30 W" is read as 30 W at the RJ45 and 25.5 W at the device.** It takes a calculated 36.8 W from the DC jack and 43
   to 59 W for the whole box. That is more than the 1.5 A adapter in the front-end proposal can give.
4. **The candidate controller, TPS23861, powers a valid device by itself as shipped, and tries again after a fault.**
   Both conflict with "off by default". Hardware outside the chip has to prevent them. See [Off by
   default](#off-by-default-and-the-order-of-operations).
5. **The IEEE 802.3 text was not read.** No clause or table of the standard is cited here. That is the largest
   [gap](#gaps).

## Sources

| Source | Revision | Read for |
|---|---|---|
| [TPS23861 datasheet](https://www.ti.com/lit/ds/symlink/tps23861.pdf) | TI SLUSBX9J, March 2014, revised October 2026 | Every controller limit. Page numbers are printed pages |
| [TPS23861 Power-On Considerations](https://www.ti.com/lit/pdf/slva723) | TI SLVA723, July 2015 | Reset and supply order |
| [TPS23861EVM-612 user's guide](https://www.ti.com/lit/pdf/sluuay8) | TI SLUUAY8E, revised April 2018 | How TI's own board isolates and supplies the chip |
| [Low-power Ethernet PHYs for building automation](https://www.ti.com/lit/pdf/sszt530) | TI SSZT530, February 2019, Table 1 (p2) | Power, voltage, current and cable resistance for each type |
| Emulator `firmware/asm/eth_10bt_p.asm`, `eth_10bt_n.asm` and `spec/decision-records/0029-10base-t-transmit-in-firmware.md` | commit `8095fec` | Pins, clock and link limits |

**IEEE Std 802.3 was not read, in any edition.** The active edition is [IEEE Std
802.3-2022](https://standards.ieee.org/ieee/802.3/10422/), published 2022-07-29, with two later corrigenda. IEEE offers
it through its GET Program on IEEE Xplore. Xplore gave this work an empty reply (HTTP 202), and no IEEE account was
available. IEEE's own PDF of the 2012 edition, Section Two, is
[archived](http://web.archive.org/web/20170831001411/http://standards.ieee.org/getieee802/download/802.3-2012_section2.pdf),
but the archive refused the download (HTTP 429). TI names IEEE Std 802.3at-2009 as the specification (SLUSBX9J p84) and
tested its board with a "Clause #33 PSE Conformance Test Suite" (SLUUAY8E p3). **Wherever this study says what the
standard requires, it repeats TI.** Before any design starts, someone has to read Clause 33 for isolation, voltage,
detection, classification and power removal, for Type 1 and Type 2, and the 10BASE-T clause for link pulses.

## Assumed arrangement

None of these is settled, and none is built.

- **Grounds.** Robb's [proposed reading of
  2027-01-01](https://github.com/2AMLogic/workbench-io/pull/64#issuecomment-8288721553): the isolation barrier sits
  between the emulator and the pin circuits. The computer, main controller and emulator are on one side. The 24 pin
  circuits, the I/O controller, all ports and cards and the 24 V input share one isolated ground on the other, called
  `GND_I` in [PR #64](https://github.com/2AMLogic/workbench-io/pull/64). That pull request, read at `f90e921`, still
  draws the barrier at USB. Both put the DC input and every target pin on `GND_I`, and this study depends only on that.
- **DC input.** Robb's [power direction](https://github.com/2AMLogic/workbench-io/pull/64#issuecomment-8288437278): 24 V
  enters on the isolated side through a fuse, reverse-polarity protection and a current limiter, from an adapter whose
  output is not connected to mains earth. With USB alone, a boost converter makes a low-power 24 V rail.
- **Target power.** [#72](https://github.com/2AMLogic/workbench-io/issues/72) as opened on 2027-01-01: its five steps
  and "Keep PoE off on USB alone".
- **RJ45.** [#66](https://github.com/2AMLogic/workbench-io/issues/66) owns the connector, the transformer, the pair
  mapping and protection against power coming in from a switch.

`GND_P` is a name proposed here for the ground of the PoE section.

## Where the pairs, power and control run

```text
computer side          target side, GND_I                                   PoE island, GND_P           cable
                       24 V jack ─ fuse ─ reverse block ─┬─ limiter ─ 24 V bus ─ pin and target rails
                                                         └─ isolated converter ═══ 54 V ─ controller, FET ── power pairs
USB ─ main controller ═ I/O controller ─ PoE latch ─┬─ enable ─┘                           │
                                                    └─ reset, shutdown, I2C, status ═══ isolators
emulator UO0, UIO0 ════ pin circuits ─ drive network ─ Ethernet transformer ════════════════════════════ data pair
```

`═` crosses an isolation barrier.

| Path | Crosses by | Ends at |
|---|---|---|
| Frame data from `UO0` and `UIO0` | The front-end barrier, then the Ethernet transformer | One data pair at the RJ45 |
| PoE power from the 24 V jack | An isolated converter | The 54 V rail on `GND_P`, then the power pairs |
| PoE control from the latch and the I/O controller | About eight isolator channels: reset, shutdown, I2C clock, I2C data each way, interrupt and two sense lines | The PoE controller on `GND_P` |
| USB and the computer | The front-end barrier | Nothing on `GND_P` |
| Other pins, cards and the target supply | Nothing | They never reach `GND_P` |

**Which pairs carry power is open.** Power on the data pairs is Alternative A, and power on the spare pairs is
Alternative B, "thereby separating data and power" (SSZT530 p2). With Alternative A the Ethernet transformer must be
rated for the port's DC current (SLUSBX9J p90). With Alternative B no DC flows in it, which suits a port that sends on
one pair and leaves the spare pairs unused. Whether the standard allows that choice for this port was not read. TI's
evaluation board uses Alternative A (SLUUAY8E p4).

## Isolation

**Read sources.** TI's evaluation board "provides galvanic isolation between PoE power side and host side using digital
isolators" and keeps spacing between its two grounds and earth (SLUUAY8E p4, p29). The chip has separate I2C data input
and output pins "to allow optoisolated I2C interface" (SLUSBX9J p21) and an unconnected pin "to effect regulatory
voltage-spacing compliance" (p3). TI ties the cable terminations to chassis through a capacitor of "usually 1000pF to
4700pF at 2kV" (p90). None of these states the test voltage or spacing the standard requires.

**Analysis, not taken from the standard.**

- **A boost converter from 24 V shares `GND_I`.** The power pairs would then be joined to every target pin, the DC jack,
  the screw terminals and the cards. Those are conductors a user can touch and wire to other equipment. Isolating the
  computer separates the computer from `GND_I`. It does not separate the connectors on `GND_I` from each other.
- **The device under test may be wired to the other pins as well.** Take a PoE board whose UART is also connected to the
  instrument. If its PoE input is not isolated, its ground sits one switch or diode away from the PoE return. A second
  ground path through the signal wires would carry supply current around that switch. With a floating PoE section there
  is no second path.
- **So plan for an isolated 24 V to 54 V converter and isolated control lines.** The proposal's "boost converter" has to
  become an isolated one.
- **The data pair is already separated from `GND_I` by the Ethernet transformer.** Its rating belongs to #66.
- **Earth.** The adapter is unearthed and the case is printed plastic, so there is no chassis for TI's termination
  capacitor to return to. Where it returns instead is open.

**Gap.** The required withstand voltage, the creepage and clearance across the converter, the isolators and the board,
and any product-safety limit on a 54 to 57 V circuit all come from standards that were not read.

## What each level needs, and the candidate

"Reported" means reported by TI for the standard. The candidate is the TPS23861 with one of its four ports used. Unused
ports have their sense pin grounded and their gate left open (SLUSBX9J p85). Single-port controllers were not compared.

| | Type 1, the 15 W level | Type 2, the 30 W level | Candidate, or gap |
|---|---|---|---|
| Power, reported | 15.4 W at the source, 12.95 W at the device | 30 W and 25.5 W | SSZT530 Table 1 |
| Source voltage, reported | 44 to 57 V | 50 to 57 V | A 54 V rail suits both (SLUSBX9J p95, SLUUAY8E p3). The chip works from 44 to 57 V and survives 70 V (p4). With an assumed ±3% rail the RJ45 sees about 51.4 to 55.6 V (calculated). The converter is not designed, and its overshoot must stay under 57 V |
| Current, reported | 350 mA | 600 mA | Overload threshold 374 mA or 645 mA, ±5% (p95) |
| Cable resistance, reported | 20 Ω | 12.5 Ω | Used in [Power](#power) |
| Detection | Same for both | | Four-point. Probes with 145 to 585 µA and at most 22 V open circuit. Accepts 19 to 26.5 kΩ, rejects 15 kΩ or less and 33 kΩ or more (p5). Waits up to 400 ms for the port to fall below 2.8 V first (p22). One detection takes 275 to 500 ms (p10) |
| Classification | One event. Classes 0 to 3 | Two events with a 7 to 10 V mark between. Class 4 | 15.5 to 20.5 V, limited to 90 mA at most (p5). Thresholds on p6. In Semi-Auto Mode the host sets the overload threshold and the limit curve from the class (p38) |
| Turn-on | Same for both | | Within 400 ms of a valid detection (p38). Inrush limited to 400 to 450 mA for 50 to 70 ms. Still limiting at the end turns the port off with a start fault (p7, p10, p92) |
| Overload | Limit 400 to 450 mA | Limit 1.02 to 1.12 A | Above the threshold for 50 to 70 ms turns the port off (p10, p93). Both limits fold back to 59 to 122 mA as the port voltage collapses, and a short pulls the gate below 1 V within 2 µs (p7) |
| Power removal on unplug | Same for both | | Below 5 to 10 mA for 300 to 400 ms turns the port off (p7, p10, p25). It must be enabled by the host (p57) |
| Isolation | Same for both | | Gap. See [Isolation](#isolation) |

Currents are the datasheet's sense voltages divided by the 0.255 Ω sense resistor (p7, p89).

**Two open questions for Type 2.** The port has no receiver, so it cannot exchange LLDP frames with the device. Whether
a Type 2 source may rely on two-event classification alone was not read. And a device that draws less than 5 to 10 mA
would be switched off as unplugged.

## Power

A calculation. `python3 hardware/sim/poe_budget.py` prints every table in this section, and `--check` compares them with
this page.

**Which end each goal refers to.** The goals are read as the standard types, so both are measured at the source, which
is the RJ45 of this instrument. TI's three figures agree if its cable resistance is the loop resistance: 44 V × 0.35 A
is 15.4 W, and 0.35 A squared × 20 Ω is 2.45 W. From a 54 V rail the same device draws less current, so less is lost in
the cable.

| Type | Point | At the source | Cable loss | At the device |
|---|---|---:|---:|---:|
| 1 | 44 V, 350 mA, 20 Ω | 15.40 W | 2.45 W | 12.95 W |
| 1 | 54 V rail, 270 mA, 20 Ω | 14.41 W | 1.46 W | 12.95 W |
| 2 | 50 V, 600 mA, 12.5 Ω | 30.00 W | 4.50 W | 25.50 W |
| 2 | 54 V rail, 551 mA, 12.5 Ω | 29.30 W | 3.80 W | 25.50 W |

**From the RJ45 back to the DC jack.**

| Stage | Figure | Status |
|---|---|---|
| Sense resistor | 0.255 Ω | SLUSBX9J p89 |
| Port FET | 0.100 Ω | Assumed. TI asks for 50 to 150 mΩ (p89) |
| Port fuse | 0.180 Ω | Assumed. TI asks for less than 200 mΩ (p89) |
| Connector, copper and any choke | 0.100 Ω | Assumed |
| Blocking diode in the positive lead | 0.5 V | Assumed. See [Backfeed](#backfeed-54-v-and-restart) |
| Controller | 7 mA at 54 V and 6 mA at 3.3 V | Maximum supply currents (p5) |
| Isolators and the island's 3.3 V regulator | 0.1 W | Assumed |
| Isolated 24 V to 54 V converter | 85% | Assumed. No part chosen |
| Jack, fuse, reverse-polarity FET and switch | 0.150 Ω | Assumed |
| DC input | 22.8 V | 24 V less an assumed 5% |

| Case | Port current | At the RJ45 | From the 54 V rail | At the DC jack | DC current | Heat in the box |
|---|---:|---:|---:|---:|---:|---:|
| Type 1 device at 12.95 W through 20 Ω | 270 mA | 14.4 W | 15.1 W | 17.8 W | 0.78 A | 3.4 W |
| Type 1 rated output, 15.4 W at the RJ45 | 289 mA | 15.4 W | 16.1 W | 19.0 W | 0.84 A | 3.6 W |
| Type 1 held at the overload threshold | 393 mA | 20.9 W | 21.7 W | 25.7 W | 1.13 A | 4.8 W |
| Type 2 device at 25.5 W through 12.5 Ω | 551 mA | 29.3 W | 30.3 W | 36.0 W | 1.58 A | 6.7 W |
| Type 2 rated output, 30 W at the RJ45 | 565 mA | 30.0 W | 31.0 W | 36.8 W | 1.62 A | 6.8 W |
| Type 2 held at the overload threshold | 677 mA | 35.9 W | 37.1 W | 44.2 W | 1.94 A | 8.2 W |

"Held at the overload threshold" is the most the port passes without timing out: 374 or 645 mA plus 5%. Size the
converter, the input path and the cooling for that row.

- **Heat.** About four fifths of it is converter loss. The [housing](housing.md) has air slots and no heat calculation,
  and it was drawn for the first board. Type 2 adds 7 to 8 W inside a small printed case. That needs a thermal check
  before a decision to fit.
- **Peaks.** A Type 2 port may pass 1.02 to 1.12 A for up to 70 ms before it turns off (p7, p10). The rail capacitor and
  the converter's own limit must carry that without the rail falling to 25 to 28 V, where the chip turns every port off
  (p5). TI asks for at least 47 µF (p90). Nothing here is sized.

| Converter efficiency | Type 1 rated, at the DC jack | Type 2 rated, at the DC jack |
|---|---:|---:|
| 80% | 20.2 W | 39.2 W |
| 85% | 19.0 W | 36.8 W |
| 90% | 18.0 W | 34.8 W |

**The whole box.** The PoE load is kept apart from the load without PoE, so #72 can add its own. Both base loads come
from the unmerged front-end proposal at `f90e921` and are assumptions here. The first is its 0.8 A on the 3.3 V rail at
up to 3.45 V plus a 5 V, 0.5 A target supply, at 80% conversion. The second is its own total with every rail and module
granted.

| Load without PoE | PoE case | Whole box | DC current | Adapter for 20% reserve |
|---|---|---:|---:|---:|
| low-voltage pins and a 5 V, 0.5 A target, 6.6 W | Type 1 rated output, 15.4 W at the RJ45 | 25.6 W | 1.12 A | 32 W |
| low-voltage pins and a 5 V, 0.5 A target, 6.6 W | Type 1 held at the overload threshold | 32.3 W | 1.42 A | 40 W |
| low-voltage pins and a 5 V, 0.5 A target, 6.6 W | Type 2 rated output, 30 W at the RJ45 | 43.4 W | 1.90 A | 54 W |
| low-voltage pins and a 5 V, 0.5 A target, 6.6 W | Type 2 held at the overload threshold | 50.7 W | 2.23 A | 63 W |
| every rail and module granted, 22.3 W | Type 1 rated output, 15.4 W at the RJ45 | 41.3 W | 1.81 A | 52 W |
| every rail and module granted, 22.3 W | Type 1 held at the overload threshold | 48.0 W | 2.11 A | 60 W |
| every rail and module granted, 22.3 W | Type 2 rated output, 30 W at the RJ45 | 59.1 W | 2.59 A | 74 W |
| every rail and module granted, 22.3 W | Type 2 held at the overload threshold | 66.5 W | 2.92 A | 83 W |

- **The 25–30 W estimate holds for a typical PoE session and is low for the worst case.** It is 25.6 W with low-voltage
  pins and a 5 V target. It is 41.3 W if every rail and module is granted as well, and 48.0 W at the overload threshold.
  Either budget for that, or have the controller refuse the 11.5 V and 23 V rails and the module supplies while PoE is
  granted.
- **Margin.** A 24 V, 60 W adapter covers every Type 1 row with 20% to spare. Type 2 needs up to 83 W. The front-end
  proposal has a 1.5 A adapter and a 1.1 to 1.3 A limiter, so the PoE branch must leave before that limiter, and the
  jack and its fuse must carry up to 2.9 A. No jack or adapter is chosen.

## Off by default, and the order of operations

Everything in this section is proposed hardware, not designed or simulated. It follows the first board's
[lock-out](parts.md#the-lock-out): a latch that any unsafe condition clears and only a fresh arming pulse sets.

**The PoE latch.** It is on `GND_I`, powers up cleared, and is set only by an arming pulse from the main controller
after the user grants PoE for this session. The I/O controller cannot set it. While it is cleared, the converter's
enable is pulled low, so there is no 54 V, and the chip's reset pin is forced low through an isolator. While it is set,
the I/O controller may release reset.

| Condition | What keeps the port off |
|---|---|
| USB alone | The converter is fed only from the DC jack, ahead of the point where the USB-made 24 V joins. A comparator on the jack voltage also clears the latch |
| Start-up | The latch powers up cleared. TI requires reset to stay low until both of the chip's supplies are up (SLUSBX9J p89). An isolator powered from the chip's 3.3 V cannot hold it low before then, so that regulator must start only after the 54 V supply has passed 18.5 V (SLVA723 p1–p3) |
| Reset or a program loading | The signals that clear `OUT_OK` on the first board also clear the latch. So reloading a program switches the device off. Keeping power through a reload would relax safety rule 1 and needs Robb's decision |
| No permission | Nothing but the arming pulse sets the latch |
| A chip as shipped | Without 54 V it can do nothing. See [the candidate's automatic behavior](#the-candidates-automatic-behavior) |

**#72's five steps, applied to PoE.**

1. **Measure the port first.** With the latch cleared, a high-impedance sense across the power pairs, on the cable side
   of the blocking diode, reports a port that is already live, and arming is refused. At 2 MΩ it would make a 25 kΩ
   device look like 24.7 kΩ, inside the 19 to 26.5 kΩ the chip accepts (p5). This circuit is not designed, and how it is
   powered while the island is off is open.
2. **Start with little energy.** After arming, the 54 V rail rises and the host takes the chip out of Off Mode.
   Detection and classification come first, at no more than 22 V and 90 mA (p5). Power follows only for a valid
   resistance and a class the grant allows. Inrush is limited to 400 to 450 mA for 50 to 70 ms, and a port that is still
   limiting then is turned off as a possible short (p92).
3. **Move to the granted limit and measure.** The grant names the highest type. The host sets 374 or 645 mA to match
   (p93) and refuses a device that classifies higher. The chip reports port voltage within 3.5% and current within 2.5%
   from 50 to 770 mA (p7). The power-good bit shows that the port voltage rose (p56).
4. **Only then send frames.** The 10BASE-T program starts after power is good. The device still gets no link pulses.
5. **To stop, frames first, then power, then discharge.** Clearing the latch pulls reset low, which turns off every port
   (p20), and stops the converter. The chip's 80 to 190 kΩ across an idle port (p6) discharges TI's 0.1 µF port
   capacitor (p89) in about 0.1 s, taken as five time constants. Anything on the cable side of the blocking diode
   discharges only through the device and the 2 MΩ sense. With an assumed 0.1 µF there, that takes 1 s. On a fault the
   chip removes power within its own timers, before software can stop the frames. A transformer-coupled pair then faces
   an unpowered device, as on any Ethernet port.

| Event | The chip's response | Then |
|---|---|---|
| Overload | Off after 50 to 70 ms above the threshold (p10, p93) | The port-on sense falls and clears the latch. A new grant is needed |
| Short | Gate below 1 V within 2 µs, then foldback, off after 50 to 70 ms (p7, p10, p94) | The same |
| Unplug | Off after 300 to 400 ms below 5 to 10 mA (p7, p10) | The same. A device plugged in later is not powered |
| The user revokes, or the run ends | None by itself | The latch is cleared: reset low and converter off |
| DC input lost | Ports off once its 54 V supply falls to 25 to 28 V (p5) | The jack comparator clears the latch |
| The island's 3.3 V lost | Port off below 2.0 to 2.4 V (p5) | The port-on sense falls and clears the latch |
| The I/O controller hangs | I2C watchdog, 1.1 to 3.3 s. It is masked after reset, so the host must enable it each session (p9, p77) | Not covered by hardware yet |
| Too hot | Shutdown at 143 to 161 °C (p8) | The port-on sense falls and clears the latch |

**The shutdown pin is not enough by itself.** It turns a port off in 1 to 5 µs (p10), but only a port whose priority bit
is set, and that bit is clear after reset once automatic operation is disabled (p44, p59). Reset does not depend on a
register. The datasheet gives no turn-off time from reset, so measure it. After the converter stops, a 47 µF rail
capacitor takes a calculated 0.17 to 0.35 s to fall from 54 V to 28 V at the chip's 3.5 to 7 mA (p5). Reset has to hold
the port off for that time.

### Backfeed, 54 V and restart

- **One power-on for each grant.** A second high-impedance sense reports "port on" across the barrier. Once the port has
  been on, the first time it goes off clears the latch. This does not depend on the chip's registers, so it covers every
  row of the table above where the chip turns the port off. Nothing turns the port on again without a new arming pulse.
- **Backfeed from the cable.** TI's circuit ties the positive power lead straight to the 54 V rail and switches the
  negative lead with an N-channel FET (p1, p84). By analysis, a voltage applied from the cable could then charge the
  rail through the FET's body diode and wake the chip. A blocking diode in the positive lead prevents it. Its effect on
  detection and on the port-voltage reading is untested. With the polarity reversed, by the same analysis, TI's port
  clamp diode conducts forward and the port fuse has to open (p84, p89).
- **Backfeed into the 24 V input.** The isolated converter must not pass power backwards. That is a requirement on a
  part not yet chosen.
- **54 V is never a pin supply.** The rail exists only on `GND_P`. Its only links to the rest of the board are the
  converter's transformer, the isolators and the RJ45 power pairs. No switch or selector connects it to a pin circuit,
  so no setting can select it. Keep the island, its copper and the RJ45 together at one edge, at the isolation spacing
  from the pin circuits proposed for up to 24 V. That spacing is part of the isolation gap.

### The candidate's automatic behavior

| | As shipped | With automatic operation disabled | What the board adds |
|---|---|---|---|
| After power-on or reset | It "starts in Auto Mode": it detects, classifies and powers a valid device with no host (p1, p39) | Every port starts in Off Mode and does nothing until the host writes to it (p37, p44, p57) | No 54 V without the latch |
| After an overload, short or failed start | Waits 0.8 to 1.2 s, detects again and powers again (p10, p39) | In Semi-Auto Mode it detects again, but power needs a new host command (p38) | One power-on for each grant |
| After an unplug | Detects again and powers the next valid device (p39) | Detects again only (p38) | The same |

- **Automatic operation is a bit in the chip's EEPROM, set as shipped** (p56). It is read only after power-on or reset
  (p31). Clearing it needs an unlock code and 40 to 57 V on the chip, and the EEPROM is rated for 25 write cycles (p8,
  p32). Clear it once at assembly with nothing plugged in.
- **Check it every session.** Before taking a port out of Off Mode, the host reads the bit back and refuses PoE if it is
  set.
- **Use Semi-Auto Mode,** where detection and classification run by themselves and power needs a host command (p38).

## First hardware test

Not done. Use a commercial PoE injector between the instrument's RJ45 transmitter and the device. That tests whether the
device accepts frames while something else powers it, before any PoE circuit is fitted. It cannot qualify an onboard
source. No board with an RJ45 exists yet, and the first board cannot supply the 60 MHz clock.

Record the transmitter revision and clock, the injector and device models, the cable, the frame sent and how the result
was observed. Report power, link indication and frame receipt separately, with evidence from the receiving side. A
device that powers up and ignores the frame is a result. If no frame arrives, check the setup with a known-good sender.

## Gaps

1. **IEEE Std 802.3 unread.** Isolation, voltage, detection, classification and power removal for each type, the choice
   of pairs, and whether Type 2 needs LLDP.
2. **Isolation ratings.** Withstand voltage, creepage and clearance, and the product-safety view of 54 to 57 V.
3. **No parts chosen** for the isolated converter, isolators, FET, fuse, diodes, transformer, jack or adapter. Their
   figures above are assumptions.
4. **Circuits not designed:** the PoE latch, both sense lines, the blocking diode and the hang watchdog.
5. **No thermal check** of 3.4 to 8.2 W more in the case.
6. **Base load unsettled.** It comes from an unmerged proposal, and #72 has no budget yet.
7. **Frame acceptance unknown.** No PoE device has been shown to accept frames without link pulses.

## Decision

Open. Whether to fit the section, reserve space for it or omit it is the operator's decision, after the bench test. This
study does not make it.
