# Concept

Draft, 2026-12-27. **The schematics are drawn ([schematics.md](schematics.md)) and both boards are laid out ([layout.md](layout.md)); nothing has
been built, bought or tested.** Figures are targets unless a source is given.
Part names are candidates. Check every one against its full datasheet before using it.

## First board design

| Job | First version |
|---|---|
| Digital buses | I2C, SPI, SWD, JTAG and logic-level UART. Controller tests are simulation only |
| Voltage | Follows the target board. Goal: 1.8 V to 5 V |
| Analog output | One or two slow channels from an external DAC, for bias and test levels |
| Trigger | One input and one output, to line up with a logic analyzer |
| Host link | USB-C |

On this first board USB and target share ground. The controller selects the bus before starting the program.
A [future front-end proposal](front-end.md) explores isolation between the emulator and its pins, one configurable circuit for
every pin and plug-in modules on a later board.

Open tools such as the Bus Pirate and Glasgow already work in this area. What is different here is the engine: every
instruction takes a fixed number of clock cycles, so the time of each pin change can be read from the program.

## Hardware plan

**The emulator sits on a small daughterboard with 0.1 inch castellated edges** (Robb, 2026-12-27). We do not know yet how
the chip will be packaged. With a daughterboard, only that small board has to change: the main board works with any
package, or with a bare die bonded straight to the daughterboard.

```
computer ── USB-C ── main board ─────────────────────────── target board
                       │
                       ├ slot for the emulator daughterboard
                       ├ small controller: loads programs, supplies clock and reset
                       ├ level shifters, powered from the target's voltage
                       ├ output enable, off by default
                       ├ protection on every line
                       ├ DAC and buffer
                       └ trigger in and out
```

| Daughterboard | Carries | When |
|---|---|---|
| A | An FPGA running the unmodified emulator design | First, because it needs no silicon |
| B | The packaged chip | If the chip is made, once its package is known |
| C | A bare die, bonded and covered (chip on board) | An option if bare dies can be had |

**Rules for the daughterboard**

- Edge contacts are plated holes cut in half at 0.1 inch pitch, with a full hole behind each one. It can be soldered
  flat, or fitted with pin headers so it unplugs during development.
- The underside stays flat: no parts there.
- It holds everything specific to its chip, such as core supplies, decoupling and any design-select pins. The main board
  supplies 3.3 V, ground, clock and reset.
- Every version uses the same contacts, fixed in [daughterboard.md](daughterboard.md): the emulator's 24 signals, clock, reset,
  enable, power and several grounds.

**For early tests,** an [Icepi Zero](https://github.com/cheyao/icepi-zero) can stand in for daughterboard A, through a
simple adapter from its 40-pin header.

## Safety rules

Driving a board can damage it. Rules 1–4 apply to both main boards. For rule 2, the allowed range depends on the output.
The next board must measure an unpowered port before sourcing power, then a valid operating voltage before driving signals.

1. Every output is off at power-up, during reset and while a program is loading. This has to be done in hardware,
   because the emulator's `uo_out` pins are driven and reset to 0.
2. Outputs turn on only after the target's voltage has been measured and is in range.
3. An unpowered target must not be powered through its signal pins.
4. Every line has a current limit and ESD protection.
5. **First board.** The target supplies its own power. This tool does not power it.

**Rule 5 for the next board only** (Robb, 2027-01-01). The tool may power one target only when the user requests it
for that run and hardware measures the port as unpowered. The output defaults off at power-up, reset, program load
and after a fault. It limits current, blocks reverse current and monitors voltage and current while on. A fault
requires a fresh user action. A self-powered target can still run with the supply output off.

The [target supply proposal](target-power.md) covers the circuit, power budget and simulation. This is planned work.
Neither the supply nor the first board has been built or measured.

## Known limits

- The emulator has 8 two-way pins, 8 outputs and 8 inputs. Only 14 reach J3 and J4. SPI, JTAG, I2C
  and SWD overlap and the controller selects one bus setting per run, even with multiple engines.
- The [program table](protocols.md) separates routing, electrical requirements and the 256-word
  limit per engine. CAN, RS-485, higher-voltage buses and GPIB are proposals for future modules.
  Other operations require external equipment or remain unsupported.
- The fixed images and host-generated I2C and SWD transactions have different result handling.
  A strict simulated SWD target rejects the connection sequence. See the [simulation limits](../firmware/README.md#known-limits).
- The emulator has no analog pins. A 16-bit DAC on its fastest SPI program (12.5 MHz) could not pass about 0.8 million
  samples per second, and the real rate will be lower.

### Next board

The [proposed front end](front-end.md) leaves USB, the main controller and the emulator on
computer ground. A separate I/O controller, routing and protection FPGA, 24 identical cells,
cards and the target supply share one isolated return. A voltage survey advises the user, who
sets levels and confirms any above-reference choice for one run within hardware limits.
Only 1.2–5 V logic reaches the cell ports. Default USB needs DC to run. At 4.5 V a 1.5 A
offer permits a limited profile with a self-powered target. All estimates await measurement.

The connectors of a later board are a [proposal](ports.md), planned and untested. It would add an RJ45 for 10BASE-T
transmit only, Qwiic, the Arm debug connector, a Pmod, screw terminals, a 26-way header and plug-in cards, with only
one target port connected at a time. Robb decided on 2027-01-01 that it may also power a target, switched and off by
default, under [#72](https://github.com/2AMLogic/workbench-io/issues/72), and take an optional 24 V input. Rule 5 above
still applies to the first board. An optional PoE output is a [study](poe.md).

## Open questions

1. **Daughterboard contacts.** Answered in [daughterboard.md](daughterboard.md).
2. **Direction control, controller, target connector and DAC range.** Answered in [parts.md](parts.md).
3. **Which FPGA for daughterboard A,** and whether designing it is worth it for the first version, or the Icepi Zero
   adapter is enough.

## Build order

| Stage | Work | Done when |
|---|---|---|
| 1 | Fix the daughterboard contacts, then answer the other open questions from datasheets | Each choice is written down with its source |
| 2 | Schematics of the main board and the Icepi Zero adapter | Electrical checks pass and each safety rule is traced to a circuit |
| 3 | Layout of both boards | Design-rule checks pass and the files are ready to order |
| 4 | Order and test | An I2C read and an SWD read work on a real board at 1.8 V, 3.3 V and 5 V |

## Contest

The emulator is our entry to the
[Jane Street protocol emulator competition](https://blog.janestreet.com/protocol-emulator-asic-competition/), due
2027-01-18. This design is a companion to that entry and shows what the chip is for.

- Target: stages 1 to 3 by **2027-01-10**. Whatever is finished by then can be linked from the entry.
- The entry does not depend on this repo. Nothing here may delay or change it.
- Anything not built or tested must say so.
