# Planned contact maps

**Design proposals only. None of these adapters is drawn, built or tested.** A planned map says how one emulator program could reach
its target through an adapter that the [next board](next-board.md#adapters) lists but that has no schematic. It gives board contacts,
target contacts where a document supports them, and what is still missing. The [contact map guide](contact-maps.md) covers the drawn adapters,
the RJ45 and the separate set of planned peripherals.

[The maps](../hardware/next-board/planned/usb-audio-timing.json) (written by hand) · [One row per signal](../hardware/next-board/planned/usb-audio-timing.csv) (generated) ·
[Check](../hardware/next-board/planned_maps.py) · [Variant checks](../hardware/next-board/planned_variants.py) · [Tests](../hardware/test_planned_variants.py)

[What was found](#what-was-found) · [Results](#usb-audio-timing-and-sensors) · [Card and tape readers](#card-and-tape-readers-data-on-ui7) · [Format](#format) · [Check](#check) · [Evidence](#evidence)

## What was found

| Program | Finding | Effect |
|---|---|---|
| `card`, `paper` | No reader is named, so there is no connector, level or strobe timing. All eight UI pins are free for data on the next board | **Unavailable.** [Details](#card-and-tape-readers-data-on-ui7) |
| `rtty` | It sends slow on and off levels. The audio jack has a series capacitor and cannot carry them | **Unavailable** on the jack. Needs a logic contact and a named keyer |
| `usb_ls_tx.asm` | The adapter list does not limit this adapter to 3.3 V, and USB lines must not be driven above 3.6 V | The line drivers get their own 3.3 V on the adapter |
| `usb_ls_tx.asm` | Both outputs are low before the program's first write. On USB that is SE0, not idle | The drivers must stay off until the program has set J |
| USB, audio | The fast header has no contact that says "armed". The older card studies used one to mute | An adapter can only react to floating pins or a missing supply |
| Programs that read UIO | At rest the board returns only a weak low to an emulator UIO pin | Firmware must turn on the full-strength return for each of these inputs |
| `nim` | Fast NIM is a negative current into 50 Ω. A fast pin gives 0 to 5 V | Use external converters, or positive NIM logic at 5 V |
| Timing inputs and outputs | The four logic-level BNC jacks use [switched VCC_IO](next-board.md#power) as the reference and leave VREF disconnected | Match the equipment to VCC_IO at 2.5 to 5 V. Lower levels would need a separate reference from the equipment on VREF |
| Timing outputs | 161 Ω in series. A 50 Ω input would see about a quarter of the level (calculated) | Inputs of 1 kΩ or more only |
| `digimatic` | REQ needs [a pull-up on each side of the isolator](#digimatic-request-release) | Keep `HOLD0` and `PPEN0_N` high during open-drain operation |
| `digimatic` | The ID-C manual gives inconsistent units for the DATA and CK output current | Leave the board's 10 kΩ input pull-ups off until the maker confirms the load limit |
| `caliper` | Its data and clock contacts are also button inputs, and it runs from a 1.5 V cell | Pull-ups and switched supplies stay off. Battery positive on J2.4 supplies VREF on fast contact 39 |
| Isolated switch | A loop wired in parallel with the camera jack could put the loop voltage on the camera even with the board disarmed | [Fit either the camera jack or the loop terminals](#camera-and-simulator-connections) |
| `camera` | The focus and shutter contacts of the 2.5 mm jack come from a hobby drawing | Confirm on the camera or with the maker |
| `spdif` | Half-bits are 8.14 clock cycles long, so edges move by up to 10 ns (calculated) | Check against the standard, which was not read |

## USB, audio, timing and sensors

Contact numbers after an arrow are on the fast header. The next ones are on the adapter. "Board pins" counts the positions a program occupies.
Results that a program shows on its other emulator outputs go to no contact, so they are not counted.

<!-- planned usb-audio-timing -->
38 programs (35 proposed, 3 unavailable) and 5 alternatives (0 proposed, 5 unavailable). Loader: 32 waiting, 6 refused.

| Planned adapter | Programs | Waiting | Loader refused |
|---|---:|---:|---:|
| USB low speed | 1 | 1 | 0 |
| Infrared | 4 | 3 | 1 |
| Audio | 8 | 4 | 4 |
| Digital audio | 1 | 0 | 1 |
| Timing and pulses | 15 | 15 | 0 |
| Isolated switch | 5 | 5 | 0 |
| Measuring tools | 2 | 2 | 0 |
| Punched card and tape | 2 | 2 | 0 |

| Program | Variant | Emulator signal, header contact, target contacts | Board pins | Contacts | Loader |
|---|---|---|---|---|---|
| `usb_ls_tx.asm` | USB-A, VBUS open | UO0 D+ → 17 → J2.3<br>UO1 D- → 18 → J2.2 | UO 2 | proposed | fits |
| `usb_ls_tx.asm` | USB-A, VBUS powered (alternative) | UO0 D+ → 17 → J2.3<br>UO1 D- → 18 → J2.2 | UO 2 | unavailable | fits |
| `nec_ir.asm` | Infrared LED and receiver | UO7 carrier → 17 → D1.light | UO 1 | proposed | fits |
| `nec_ir_rx.asm` | Infrared LED and receiver | UI4 envelope ← 29 ← U2.light inverted | UI 1 | proposed | fits |
| `spdif` | Coaxial S/PDIF | UO0 biphase → 17 → J2.1 | UO 1 | proposed | refused, 693 words |
| `spdif` | Optical S/PDIF (alternative) | UO0 biphase → 17 → none yet | UO 1 | unavailable | refused, 693 words |
| `rc5` | Infrared LED and receiver | UO0 carrier → 17 → D1.light | UO 1 | proposed | fits |
| `digimatic` | Digimatic, ID-C indicator | UI0 CK ← 29 ← J2.3<br>UI1 DATA ← 30 ← J2.2<br>UIO0 REQ → 5 → J2.5 | UI 2, UIO 1 | proposed | fits |
| `digimatic` | Digimatic, other gauges (alternative) | UI0 CK ← 29 ← none yet<br>UI1 DATA ← 30 ← none yet<br>UIO0 REQ → 5 → none yet | UI 2, UIO 1 | unavailable | fits |
| `caliper` | Caliper edge contacts | UI0 clock ← 29 ← J2.3<br>UI1 data ← 30 ← J2.2 | UI 2 | proposed | fits |
| `nim` | Four BNC jacks, logic levels | UI0 pulse A ← 29 ← J2.1<br>UI1 pulse B ← 30 ← J3.1<br>UO0 gate → 17 → J4.1 | UI 2, UO 1 | proposed | fits |
| `nim` | BNC jacks, fast NIM levels (alternative) | UI0 pulse A ← 29 ← none yet<br>UI1 pulse B ← 30 ← none yet<br>UO0 gate → 17 → none yet | UI 2, UO 1 | unavailable | fits |
| `camera` | Camera relays on a 2.5 mm jack | UI0 trigger ← 29 ← J4.1<br>UO0 focus → 17 → J2.R<br>UO1 shutter → 18 → J2.T | UI 1, UO 2 | proposed | fits |
| `camera` | Relay contacts on a Canon N3 plug (alternative) | UI0 trigger ← 29 ← none yet<br>UO0 focus → 17 → none yet<br>UO1 shutter → 18 → none yet | UI 1, UO 2 | unavailable | fits |
| `irig_b` | Four BNC jacks, logic levels | UI0 time code ← 29 ← J2.1 | UI 1 | proposed | fits |
| `irig_a` | Four BNC jacks, logic levels | UI0 time code ← 29 ← J2.1 | UI 1 | proposed | fits |
| `ltc` | 3.5 mm jack, filtered audio | UO0 square wave → 17 → J2.T | UO 1 | proposed | refused, 967 words |
| `photon` | Four BNC jacks, logic levels | UIO0 pulse ← 29 ← J2.1 | UI 1 | proposed | fits |
| `coincidence` | Four BNC jacks, logic levels | UIO0 pulse A ← 29 ← J2.1<br>UIO1 pulse B ← 30 ← J3.1 | UI 2 | proposed | fits |
| `reciprocal` | Four BNC jacks, logic levels | UIO0 pulse ← 29 ← J2.1 | UI 1 | proposed | fits |
| `pulse_width` | Four BNC jacks, logic levels | UIO0 pulse ← 29 ← J2.1 | UI 1 | proposed | fits |
| `interval` | Four BNC jacks, logic levels | UIO0 start ← 29 ← J2.1<br>UIO1 stop ← 30 ← J3.1 | UI 2 | proposed | fits |
| `delay` | Four BNC jacks, logic levels | UIO0 trigger ← 29 ← J2.1<br>UO0 pulse → 17 → J4.1 | UI 1, UO 1 | proposed | fits |
| `pulse_train` | Four BNC jacks, logic levels | UO0 pulse → 17 → J4.1 | UO 1 | proposed | fits |
| `geiger` | Four BNC jacks, logic levels | UIO0 pulse ← 29 ← J2.1 | UI 1 | proposed | fits |
| `laser_sync` | Four BNC jacks, logic levels | UIO0 trigger ← 29 ← J2.1<br>UIO1 gate ← 30 ← J3.1<br>UO0 sync → 17 → J4.1 | UI 2, UO 1 | proposed | fits |
| `lock_in` | Four BNC jacks, logic levels | UO0 I → 17 → J4.1<br>UO1 Q → 18 → J5.1 | UO 2 | proposed | fits |
| `manchester` | Four BNC jacks, logic levels | UIO0 signal ← 29 ← J2.1 | UI 1 | proposed | fits |
| `divider` | Four BNC jacks, logic levels | UIO0 clock ← 29 ← J2.1<br>UO0 divided clock → 17 → J4.1 | UI 1, UO 1 | proposed | fits |
| `hp_ir` | Infrared LED and receiver | UO0 carrier → 17 → D1.light | UO 1 | proposed | refused, 886 words |
| `morse` | Simulator relay on screw terminals | UO0 key → 17 → J3.1 | UO 1 | proposed | fits |
| `american_morse` | Simulator relay on screw terminals | UO0 key → 17 → J3.1 | UO 1 | proposed | fits |
| `ita2` | Simulator relay on screw terminals | UO0 key → 17 → J3.1 | UO 1 | proposed | fits |
| `rtty` | Logic output for a keyer | UO0 keying → 17 → none yet | UO 1 | unavailable | fits |
| `bell103` | 3.5 mm jack, filtered audio | UO0 square wave → 17 → J2.T | UO 1 | proposed | refused, 273 words |
| `bell202` | 3.5 mm jack, filtered audio | UO0 square wave → 17 → J2.T | UO 1 | proposed | fits |
| `caller_id` | 3.5 mm jack, filtered audio | UO0 square wave → 17 → J2.T | UO 1 | proposed | refused, 299 words |
| `kansas` | 3.5 mm jack, filtered audio | UO0 square wave → 17 → J2.T | UO 1 | proposed | refused, 302 words |
| `bbc_tape` | 3.5 mm jack, filtered audio | UO0 square wave → 17 → J2.T | UO 1 | proposed | fits |
| `spectrum` | 3.5 mm jack, filtered audio | UO0 square wave → 17 → J2.T | UO 1 | proposed | fits |
| `rotary` | Simulator relay on screw terminals | UO0 break inverted → 17 → J3.1 | UO 1 | proposed | fits |
| `card` | Card reader | UI0 row line 1 ← 29 ← none yet<br>UI1 row line 2 ← 30 ← none yet<br>UI2 row line 3 ← 31 ← none yet<br>UI3 row line 4 ← 32 ← none yet<br>UI4 row line 5 ← 35 ← none yet<br>UI5 row line 6 ← 36 ← none yet<br>UI6 row line 7 ← 37 ← none yet<br>UI7 row line 8 ← 38 ← none yet<br>UIO0 row line 9 ← 5 ← none yet<br>UIO1 row line 10 ← 6 ← none yet<br>UIO2 row line 11 ← 7 ← none yet<br>UIO3 row line 12 ← 8 ← none yet<br>UIO7 column strobe ← 14 ← none yet | UI 8, UIO 5 | unavailable | fits |
| `paper` | Paper tape reader | UI0 data 1 ← 29 ← none yet<br>UI1 data 2 ← 30 ← none yet<br>UI2 data 3 ← 31 ← none yet<br>UI3 data 4 ← 32 ← none yet<br>UI4 data 5 ← 35 ← none yet<br>UI5 data 6 ← 36 ← none yet<br>UI6 data 7 ← 37 ← none yet<br>UI7 data 8 ← 38 ← none yet<br>UIO7 sprocket ← 14 ← none yet | UI 8, UIO 1 | unavailable | fits |
<!-- end -->

**Waiting** and **refused** come from [routes.csv](../hardware/next-board/routes.csv) and are about the adapter drawing and the loader.
**Proposed** and **unavailable** are about contacts. Neither depends on the other: a refused program can have a proposed path. No path has an electrical result.

Each program has one fixed set of board pins per adapter, so the routing logic moves the signals. For example `geiger` listens on
emulator UIO0, and the BNC jack IN A is on board UI0, contact 29.

### Equipment that must be external

| Program | What it needs |
|---|---|
| `geiger` | A detector with its own high-voltage supply and an isolated logic output, active high, matching VCC_IO at 2.5 to 5 V. Only that output goes to IN A and on to emulator UIO0. No high voltage on this board |
| `laser_sync` | A simulated trigger on IN A (emulator UIO0) and a simulated gate on IN B (UIO1). Sync comes out on OUT A (UO0). It is not an interlock |
| `caller_id` | A Bell 202 receiver on the bench as modem simulator. The program sends the 12-bit channel seizure prefix and nothing more. No telephone line |
| `morse`, `american_morse`, `ita2`, `rotary` | A simulator with an isolated supply of 48 V DC or less on the [J3 build](#camera-and-simulator-connections). No telephone line, historic loop or transmitter |
| `usb_ls_tx.asm` | A passive packet analyzer. The program never listens, resets or enumerates |

### Camera and simulator connections

**Never connect a camera and an externally powered loop together.** The five primary paths use two separate builds of the isolated switch.

- For `camera`, fit J2 and the board-side trigger J4. Omit J3. K1 closes focus (ring) and K2 closes shutter (tip) to the common sleeve.
- For `morse`, `american_morse`, `ita2` and `rotary`, fit only J3. K1 switches the loop between J3.1 and J3.2. Omit the camera jack J2.
  Check the terminal ratings for the loop voltage and current.

Each [G3VM-61A1 relay](https://omronfs.omron.com/en_US/ecb/products/pdf/en-g3vm_61a1_d1.pdf) isolates its control input from
one normally open contact (p. 1). Wiring J2 and J3 in parallel would tie J2.R to J3.1 and J2.S to J3.2. Even with K1 open,
the loop could then apply its full voltage across the camera's focus input. The 48 V DC limit comes from the relay's
recommended operating conditions (p. 2). The adapter still needs electrical qualification.

#### Controller timing for J3

K1 is open while disarmed. The [emulator](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/rtl/protocol_core.v#L119-L120)
holds its last output at `HALT`. The [guard](../hardware/next-board/gateware/guard.v#L130-L150) does not see `HALT`,
so the controller must explicitly disarm to drop `OUT_EN` and open the loop.

- **`rotary`** starts with a [break](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/examples/protocols/telegraph.py#L180-L181)
  on [edge 3](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/examples/protocols/engine.py#L96-L101), only 60 ns into a 50 MHz run.
  After loading, leave reset released and the emulator clock stopped. Arm with emulator UO0 low so the
  [inverted route](../hardware/next-board/gateware/router.v#L74-L98) drives K1 on. Once `OUT_EN` rises, allow time for K1 to close
  and for the simulator to recognize the closed idle loop. Starting the clock sooner can cause the simulator to miss the first of three breaks.
  After the last break, UO0 stays low. Keep K1 closed until the simulator registers the digit, then disarm.
- **`ita2`** needs a simulator that accepts space (an open loop) before the first mark and after disarm.
  The [program](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/examples/protocols/telegraph.py#L23-L25)
  returns to mark after the next start bit. UO0 stays high through `HALT`, driving K1 closed. Let the simulator recognize that final mark before disarming.

### Digimatic request release

Both Digimatic paths need the same controller settings. Keep `HOLD0` high to pull emulator UIO0 up through 2.2 kΩ
and `PPEN0_N` high to disable the strong return throughout open-drain operation.
The [emulator](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/examples/protocols/instruments.py#L68-L84)
stops pulling UIO0 low when it detects the first falling edge of CK. Without the local pull-up the
[slot comparator](../hardware/next-board/generate.py#L315-L345) can still report a low and the
[router](../hardware/next-board/gateware/router.v#L74-L98) can keep driving REQ low on fast contact 5.
The [routing test](../hardware/next-board/routes.py#L138-L169) supplies the comparator output directly.

Once the router releases the line, the ID-C's own pull-up raises REQ on J2.5. It cannot raise the emulator pad across the isolator.
REQ must rise before the last clock pulse ends ([ID-C manual, pp. 89–91](https://manual.mitutoyo.co.jp/download/pdf?id=169578&type=web#page=101)).
For other gauges the pull-up and timing still need confirmation.

## Card and tape readers: data on UI7

`card` needs 13 inputs: row lines on UI0 to UI7 and UIO0 to UIO3, and the column strobe on UIO7. `paper` needs nine: data on UI0 to UI7 and the sprocket on UIO7.
Both read data on emulator UI7, which is also the pin that selects program loading.

| | First board | Next board |
|---|---|---|
| A high UI7 during a run | [Clears the output latch](parts.md#the-lock-out). UI7 cannot carry data, so [protocols.md](protocols.md) calls both programs unsupported | Not seen by the [guard](../hardware/next-board/gateware/guard.v), which has no UI signal. The [routing logic](../hardware/next-board/gateware/router.v) can send contact 38 to UI7 |
| What means "loading" | UI7 itself | OE_UI_N, the enable of the buffer in front of all eight UI pins. While it is high the target is disconnected and [HOST_OK is low](../hardware/next-board/generate.py#L283-L313), so the guard allows no output |
| UI7 in the emulator | | [Read only when reset is released](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/src/protocol_program_memory.v#L34-L37). Raising it during a run does nothing |

The first board's limit is unchanged. On the next board's netlist, one buffer carries all eight UI pins with both enables on OE_UI_N ([tested](../hardware/test_planned_variants.py)),
and [check.py](../hardware/next-board/check.py) requires that OE_UI_N holds HOST_OK low.
That covers loading. Three things are open, for both readers:

- **Reset.** Only the main controller drives OE_UI_N. A resistor holds it high, but reset does not. If firmware left it low, a hole on UI7 at the end of
  reset would start a load, with the reader's data on UI0. The guard keeps outputs off in reset, but that does not protect the program memory. This firmware is not written.
- **Two drivers.** The controller reaches the same UI pins through 1 kΩ. It must let go before the reader is connected.
- **UIO inputs are not gated.** The returns to UIO0 to UIO3 and UIO7 are always connected. The loader does not use them.

## Format

Each variant file in `hardware/next-board/planned/` covers whole adapters from [adapters.csv](../hardware/next-board/adapters.csv), named in `groups`.
An adapter can be in one file only. The [field bus](planned-field.md#format) and [parallel bus](planned-parallel.md#format) proposals use a build format in `field.json` and `parallel.json`.
The [planned peripherals](contact-maps.md#planned-peripherals) already have entries in `contact-maps.json`.
Paths, signals and sources follow the [contact map format](contact-maps.md#format) with these differences:

| Field of a path | Meaning |
|---|---|
| `variant` | One way to build the adapter, from `variants`. Several programs can use the same variant |
| `disposition` | `waiting` or `refused`, as in routes.csv |
| `contacts`, `missing` | `proposed`: every signal has a numbered target contact. `unavailable`: `missing` says what is lacking. Never `traced` |
| `prerequisites` | What has to exist before the path can be used |
| `differs` | Alternatives only: `connector`, `physical layer` or `permission` |

| Field of a variant | Meaning |
|---|---|
| `connectors` | Name, mating `view` and a role for each contact number in `contacts`. The optional `optical` flag must be a JSON boolean. Only `true` exempts a light path from the return requirement. Empty if nothing is settled |
| `channels` | For each board pin: header `contact`, `direction`, `conversion` and `targets`. `+` follows the board pin, `-` is the inverse. For a relay contact, `+` is closed while the pin is high |
| `grant` | The switched supplies needed internally or at target contacts. The adapter list must allow them |
| `rails`, `returns`, `commons`, `open` | Supplies, board ground, returns apart from board ground, and unused contacts |
| `pulls`, `termination`, `reference`, `pull_ups`, `release` | Proposed resistors, and how the pins get their level and let go |

For each rail that `adapters.csv` allows the board to supply (`supply: true`), set `internal` to true if the variant
uses it for a reference or local circuitry and false otherwise. Both USB variants need `VCC_IO` for the reference and
`5V_SW` for the line drivers, even with VBUS open. A reference supplied by the target on `VREF` needs no grant.

Each wired signal connector needs its own `GND` in `returns` or isolated `common` in `commons`. A grounded `shield` also
belongs in `returns`, but cannot carry the signal return by itself. Use the rail name for a supply or reference contact and
`open` for an unused contact. For example, USB contact 4 is `GND` on both variants. Contact 1 (VBUS) is `open` on the
primary and a `5V_SW` target on the powered alternative.

To add a batch: write its file, add a `<!-- planned name -->` marker pair here, and run the script. When an adapter is drawn, move its programs to `contact-maps.json`.

## Check

```sh
python3 hardware/next-board/planned_maps.py --check   # only the batches in planned/, no KiCad
python3 hardware/next-board/contact_maps.py --check   # drawn and planned maps, needs KiCad 10
python3 hardware/test_planned_variants.py             # variant, controller and supply checks
python3 hardware/test_planned_maps.py                 # field and parallel bus checks
```

It stops with exit status 1 if:

- the folder has no map files or an adapter group appears in more than one file
- a program of these adapters is missing, there twice (with or without `.asm`) or from another adapter
- a length, direction, header contact, supply permission or loader result differs from its source
- a grant omits a required supply or includes an unused one
- a proposed path gives the [reference selector](../hardware/next-board/generate.py#L479-L481) no source (a VREF contact, switched VCC_IO or divided VCC_HV)
- a path lacks a field, or a proposed path lacks a target contact or a return
- a connector contact is used twice, has no entry, or its return, supply, reference or open role disagrees with the mating view
- the routing logic would need other settings, or the simulation reports a failure or ends without a `PASS` line

If Icarus Verilog is missing, the checker reports that it skipped simulation.

The USB test checks VBUS, D+, D− and GND against the contact numbers in USB 2.0 Table 6-1. The checker cannot verify the
transcriptions against the original documents or a physical connector.

## Evidence

| Question | Method | Result |
|---|---|---|
| Which board contact? | Comparison with [design.py](../hardware/next-board/design.py) | Checked for all paths |
| Which target contact? | Documents in `sources`. For the caliper and the camera jack these are hobby pages, and their pictures were read by text recognition. RCA, BNC, caliper and terminal numbers are our own | Read, not confirmed on hardware |
| Does the routing logic pass each signal? | Logic simulation of the gateware with each proposal's settings. The routing test supplies the signal levels directly | Passes for all paths, refused ones included |
| Do levels, edges and timing work? | Arithmetic where marked. No electrical simulation of any adapter | Not established |
| Does it work? | No measurement | Nothing has been built |
