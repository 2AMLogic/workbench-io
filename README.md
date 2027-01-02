# workbench-io

An open-hardware instrument design for I2C, SPI, SWD, JTAG and logic-level UART, plus slow analog output.
The digital design targets 1.8 V to 5 V logic. The controller has been tested in simulation only.

**Status: schematics and layouts done, nothing built.** Both designs pass KiCad's checks. **No board has been ordered, built
or tested.** Every result here is a calculation, a simulation or a design check.

**[The next board](docs/next-board.md) is designed, not built or tested.** It plans a connector for each of the 154 protocol programs:
24 fast pins at 1.2 to 5 V, four wide pins at −12 to +24 V with real RS-232 levels, and labelled adapters that
identify themselves. The computer and emulator are isolated from the target. It can power a target when the user asks.

![The next board, drawn by KiCad](docs/images/next-board-top.png)

The design uses our [protocol emulator](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator).
Four small CPUs drive pins under program control. The emulator would sit on a daughterboard with
0.1 inch castellated edges. The plan is to start with an FPGA while there is no silicon.

**[Which programs can reach a target?](docs/protocols.md)** The first board routes 14 of 24 digital signals.
The table checks 154 program identifiers against those routes and the loader. Interfaces such as CAN,
RS-485 and GPIB need future modules or external equipment. Some programs remain unsupported.

The [next board](docs/next-board.md#adapters) lists the adapter or port for each of the 154.

- [docs/concept.md](docs/concept.md): what it does, how it is built, open questions and build order
- [docs/next-board.md](docs/next-board.md): the next board: pins, headers, adapters, power, safety and what is not settled
- [Contact maps](docs/contact-maps.md) trace the drawn adapters and list proposed peripheral contacts and missing prerequisites
- [Field bus proposals](docs/planned-field.md) cover 20 vehicle, lighting, building bus and external equipment programs
- [Parallel bus proposals](docs/planned-parallel.md) cover 13 GPIB, parallel port, LED panel, SD and smart card, floppy, IBM terminal and CAMAC programs
- [USB, audio, timing and sensor maps](docs/planned-maps.md) cover 38 programs across eight more planned adapters
- [docs/daughterboard.md](docs/daughterboard.md): contacts, shape and footprints of the emulator daughterboard
- [firmware/](firmware/README.md): the main board's controller code, tested in simulation only
- [software/mockup/](software/mockup/README.md): clickable mockup of the control software
- [docs/parts.md](docs/parts.md): main board parts, safety lock-out and calculated speeds
- [The I2C pull-up study](docs/i2c-pullups.md) simulates proposed line sensing and pull-up selection before a transaction.
- [docs/schematics.md](docs/schematics.md): schematics, how each safety rule is met, and the checks
- [docs/layout.md](docs/layout.md): board placement, design rules, ground returns and rule-check results
- [docs/housing.md](docs/housing.md): printed case, checked against the board's 3D model
- Earlier studies for the next board, now superseded: [front end](docs/front-end.md), [ports](docs/ports.md),
  [target power](docs/target-power.md), [cards](docs/cards/README.md) and [Power over Ethernet](docs/poe.md)
- [WORK_PLAN.md](WORK_PLAN.md) summarizes backlog status, and [WORK_LOG.md](WORK_LOG.md) records completed work.

It is meant to sit beside a logic analyzer on the [Agent Workbench](https://workbench.2amlogic.com). The instrument
would drive the target while the analyzer independently records what happened.

## License

Apache License 2.0. See [LICENSE](LICENSE).
