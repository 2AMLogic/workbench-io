# Adapter IDs and grants

**Design and logic simulation only. Nothing has been built or measured.** A grant is the user's permission, for one run, to turn on
outputs and target supplies on the [next board](next-board.md). This page says what a grant may contain, and what ends it.

[The rules](../hardware/next-board/grants.py) · [One row per path](../hardware/next-board/grants.csv) (generated) ·
[Guard](../hardware/next-board/gateware/guard.v) · [Tests](../hardware/test_grants.py)

**An adapter's ID turns nothing on.** Every grant names one *entry*: one adapter with one exact program. The table has 47 entries for
the drawn adapters and the RJ45, and 37 for the same programs on loose wires. The other 115 paths have no entry, so they cannot be granted.

## Two checks

1. **The guard** compares the request with the entry: adapter codes, mode, supplies, level and load. It then looks at the board itself.
2. **The routing logic** compares its whole settings table with the entry's route, byte for byte. So every pin, direction, drive mode and
   inversion is fixed. A correct checksum is not enough. When the user arms the outputs, it sends the number of its entry to the guard over the
   existing GO wire. Another number, or none, ends the grant.

Both tables come from the same file. The message also carries a one-byte check of that file, so a guard and routing logic from different
versions refuse to work together (255 times in 256).

## Which paths have an entry

A path needs all of these. `grants.py --check` fails if one is missing:

- a drawn adapter, or the RJ45, and contacts that are *traced* in the [contact maps](contact-maps.md)
- a program that fits in the emulator's 256 words, with a [route](../hardware/next-board/routes.csv)
- no known electrical limit that blocks it. 1 Mbaud on RS-232 has one
- a number, given by hand in `grants.py`. A new map or route alone never makes a path available

`ibutton` stays out because its contacts are only partly traced. An entry does not mean that the path works: no path has an electrical result yet.

## What a request says

| Field | Rule |
|---|---|
| Entry | Must exist. Bit 7 means loose wires |
| Serial number | One more than the last request. A repeated message is refused |
| Mode | *Board*: the board supplies `VCC_IO`, which is also the reference. *External*: the target powers itself and gives the reference on fast contact 39. *Mark*: the RS-232 idle level stands in for the reference |
| Level | In 0.1 V steps, inside the entry's range. Board: never below 2.5 V. External: 1.2 to 5 V |
| Target load | In mA, for `VCC_IO` and `5V_SW` separately. The guard adds the adapter's own load |
| Adapter codes | Both headers. They must match the entry and what the guard reads |
| Supplies | Only those asked for turn on. External and mark mode keep all of them off |

| Adapter | Modes and levels | Supplies | Adapter's own load | Largest target load, with charger | On USB alone |
|---|---|---|---|---|---|
| Labelled breakout | Board 2.5–5 V, external 1.2–5 V. `ws2812` and `sdi12`: 5 V only | `VCC_IO`, `5V_SW` | none | 380 and 475 mA, 500 mA together | 135 or 155 mA |
| RS-485 and RS-422 | Board 3–5 V | `VCC_IO` | 126 mA | none: no supply on its connector | none |
| CAN | Board 2.5–5 V | `VCC_IO` and `5V_SW`, both needed | 1 and 130 mA | none: no supply on its connector | none |
| 1-Wire | Board 3–5 V | `VCC_IO` | 2 mA | 378 mA | 133 mA |
| Pmod, Qwiic | Board 3.3 V | `VCC_IO` | none | 380 mA | 135 mA |
| Arm debug | External 1.2–5 V | none | none | none | none |
| RS-232 | Mark | none | none | none | none |
| RJ45 | External 3.3 V | none | none | none | none |
| Loose wires | External 1.2–5 V | none | none | none | none |

Loose wires are for programs whose adapter is a plain wire. Nothing tells the guard what is connected, so the 3.3 V limit of Pmod and Qwiic does not apply.

## Supply limits

| Limit | Adopted | Evidence |
|---|---:|---|
| `VCC_IO` | 380 mA | Datasheet: lowest current limit of the TPS22950C with 2.21 kΩ. It may be 380 to 620 mA (SLVSFJ2B, February 2023, p6) |
| `5V_SW` | 475 mA | Datasheet: lowest current limit of the TPS2553-1 with 49.9 kΩ. It may be 475 to 565 mA (SLVS841G, October 2026, p7) |
| Both together, with a charger | 500 mA | [Robb's proposal](https://github.com/2AMLogic/workbench-io/issues/92#issuecomment-8298459001): a shared budget. The [power budget](next-board.md#power) (calculation) has room for 500 mA on each, so this is the stricter of the two |
| Both together, on USB alone | 155 mA from the 5 V supply | Calculation in `check.py`. `VCC_IO` counts as 1.14 times its current, for the converter's estimated 88%. With RS-232 running only 50 mA are left, but no entry runs both |
| `VCC_HV` | not available | One contact on the wide header, and the proposal asks for two. See [decisions](#decisions-for-robb) |

Adapter loads are datasheet maxima:

- **RS-485:** two THVD1450 at 3 mA each (SLLSEY3E, May 2019, p10), plus 60 mA each into the bus (p9).
- **CAN:** TCAN1044V, 130 mA with a shorted bus and 0.3 mA on its logic supply (SLLSFG2, December 2019, p5), plus 0.5 mA in a 10 kΩ resistor.
- **1-Wire:** 1.1 mA in the 4.7 kΩ pull-up at 5 V.

## What each ID reading does

A contact is a 1 when the adapter grounds it. The guard reads all 14 every 128 clocks, which is 21 µs. A reading counts after four equal ones.

| Reading | New request | During a grant |
|---|---|---|
| No contact grounded | Only loose wires or the RJ45, and no supply | Any grounded contact ends it |
| A drawn adapter's code | Only that adapter's entries | Any change ends it |
| A planned adapter's code | Refused | Ends it |
| A code nobody has | Refused | Ends it |
| Another adapter than the request names | Refused | Ends it |
| Changing or unsteady | Refused | Ends it, also when no new code is ever steady |
| Adapters on both headers | Refused | The second one ends it |
| One code for several plugs (planned groups) | Refused: the ID cannot tell a 3.3 V plug from a 5 V one | Ends it |

**Detection window: 400 guard clocks.** That is 67 µs at the nominal 6 MHz, or 83 µs if the oscillator is 20% slow (Lattice
FPGA-DS-02008-2.4, February 2025, p34). The slowest case in the simulation took 64 µs. The outputs go off first and the supplies 2 µs later. The grant stays off
when the code comes back, until a new request.

Two bad readings in four end a grant. One alone is taken as noise, so a change shorter than about two readings (43 µs) can pass unseen.

**Two adapters.** Pairing rules: none. Building buses and Vintage keyboards use one code on both headers. The guard would see the same with two
unrelated adapters of that group, so a pair stays unavailable.

### What a broken contact can look like

- **One contact.** No single change turns one adapter into another. But an adapter that grounds one contact then looks like **no adapter**:
  codes 01, 04, 08, 10 and 40 on the fast header, 02 and 20 on the wide one. Of the drawn ones these are the breakout, RS-485, CAN, 1-Wire and RS-232.
  The grant ends. After that only loose wires can be asked for, by name and without supplies.
  The reverse also holds: one shorted contact can make loose wires look like one of these adapters.
- **An adapter that already lost its only contact** before the request is invisible. It can sit on one header while the other has a grant. That grant leaves its pins and supply off.
- **Two contacts.** This can give another assigned code: 254 pairs of fast codes and 5 pairs of wide codes differ by two. Among the drawn adapters
  12 pairs do. For example, a Pmod adapter (64) that loses contacts 5 and 6 reads as RS-485 (04), which may have 5 V. During a grant any such change ends it.
  Before a grant only the request protects the user, because it must name the RS-485 adapter.

## What this does not cover

- **The guard cannot see which program is in the emulator.** The computer must load the program that the entry names, at the recorded
  [emulator commit](protocols.txt), and check it. That software is not written.
- **Level and load are statements in the request.** The guard has only coarse checks of the real voltage: it refuses `VCC_IO` when the pin supply is below a
  threshold between 2.19 and 2.36 V (calculated), and more than 3.6 V for Pmod and Qwiic. The I/O controller must measure the rest.
- **Overload.** The supply switches limit at their own fixed values, not at the granted load. On USB alone nothing stops a target at 155 mA.
- **The reference selector, pull-ups, wide-pin levels and the eight supply settings** belong to the I/O controller's firmware. The guard does not check them.
- **The I/O controller loads the routing logic.** The route check catches wrong settings, not replaced gateware.
- **A serial number does not prove that a person asked.** It stops repeated messages. The computer must send a new number only after the user's action.
- Turn-off in real circuits and supply sequencing belong to [#86](https://github.com/2AMLogic/workbench-io/issues/86) and
  [#87](https://github.com/2AMLogic/workbench-io/issues/87).

## Decisions for Robb

1. **`VCC_HV` contacts.** Use a ground contact of the wide header as a second one, which changes the board, or accept one contact after checking its rating at
   100 mA. Until then `grants.py` refuses any entry with this supply. Today no path needs it: the 12 and 24 V adapters are not drawn.
2. **Fast supplies together.** The adopted limit is 500 mA in total. The calculated budget would allow more with a charger, up to the two limits above.
   Nothing waits for this decision.

## Checks

```sh
python3 hardware/next-board/grants.py --check   # rules, evidence, and the written files
python3 hardware/test_grants.py                 # the same with faults put in, and both gateware tables in simulation
python3 hardware/test_next_board.py             # guard and routing logic together
```

| Question | Method | Result |
|---|---|---|
| Which contacts does a path use? | Schematic and connector trace, in the [contact maps](contact-maps.md) | 47 traced paths |
| Does the guard allow only what the table says? | Logic simulation, expected results written by hand: 128 codes on each header, 256 entry numbers with each adapter, all modes and supplies, each limit and 1 above it, two adapters | Passes |
| Does a changed contact end the grant? | Logic simulation: each of the 14 contacts during a grant for each adapter, the code restored, the old request repeated, then a fresh one | Passes |
| Does the routing logic accept only the entry's route? | Logic simulation: every entry with every route, and each route with each single bit changed | Passes |
| Do both work together? | Logic simulation of the real guard and routing logic | Passes |
| Would a missing check be noticed? | 23 checks in the guard removed or broken one at a time in the table tests, and more in the combined tests | Each one fails a test |
| Can it be made into logic? | Synthesis with Yosys: 537 lookup tables in the guard (306 before), 2622 in the routing logic (2527 before) | Synthesis passes. No place and route, so fit and timing are not shown |
| Do voltages and currents behave? | Not simulated here, not measured | Not established |
