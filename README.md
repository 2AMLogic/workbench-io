# workbench-io

An open-hardware instrument design for I2C, SPI, SWD, JTAG and logic-level UART, plus slow analog output.
The digital design targets 1.8 V to 5 V logic. The controller has been tested in simulation only.

**Status: schematics and layouts done, nothing built.** Both designs pass KiCad's checks. **No board has been ordered, built
or tested.** Every result here is a calculation, a simulation or a design check.

**Next board, design and simulation only.** USB, the main controller and the emulator share computer
ground. [Isolation at the pins](docs/front-end.md) puts the routing FPGA, I/O controller, 24 cells,
cards and optional DC input on one target ground. The user sets levels after a voltage survey. Only
one port may run, with no 12–24 V logic port. At 4.5 V even higher-current USB needs a self-powered target.

**Target power is planned for the next main board.** The first board requires a self-powered target. The proposed
[switched 3.3 V and 5 V supply](docs/target-power.md) is off by default. Its limits are estimates and simulation
results pending a build and measurements.

The design uses our [protocol emulator](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator).
Four small CPUs drive pins under program control. The emulator would sit on a daughterboard with
0.1 inch castellated edges. The plan is to start with an FPGA while there is no silicon.

**[Which programs can reach a target?](docs/protocols.md)** The first board routes 14 of 24 digital signals.
The table checks 154 program identifiers against those routes and the loader. Interfaces such as CAN,
RS-485 and GPIB need future modules or external equipment. Some programs remain unsupported.

**[Which connector would each program use?](docs/ports.md)** A proposal for the next board: an RJ45 for 10BASE-T
transmit only, Qwiic, the Arm debug connector, a Pmod, screw terminals, a 26-way header and plug-in cards, with only
one target port connected at a time and an optional DC input. Every row of the program table names a port. Planned
and untested: nothing has been built.

- [docs/concept.md](docs/concept.md): what it does, how it is built, open questions and build order
- [docs/ports.md](docs/ports.md): the next board's connectors, which program goes where, one active port, the DC
  input, target power per port and the RJ45. A design proposal, not built or tested
- [docs/daughterboard.md](docs/daughterboard.md): contacts, shape and footprints of the emulator daughterboard
- [firmware/](firmware/README.md): the main board's controller code, tested in simulation only
- [software/mockup/](software/mockup/README.md): clickable mockup of the control software
- [docs/parts.md](docs/parts.md): main board parts, safety lock-out and calculated speeds
- [The I2C pull-up study](docs/i2c-pullups.md) simulates proposed line sensing and pull-up selection before a transaction.
- [docs/schematics.md](docs/schematics.md): schematics, how each safety rule is met, and the checks
- [docs/layout.md](docs/layout.md): board placement, design rules, ground returns and rule-check results
- [docs/housing.md](docs/housing.md): printed case, checked against the board's 3D model
- [docs/front-end.md](docs/front-end.md): future front-end proposal for a later board, with isolated I/O, one
  configurable circuit for every pin and plug-in modules
- [docs/poe.md](docs/poe.md): feasibility study of an optional Power over Ethernet output for a later board. An idea with
  estimates: not designed, simulated or built. The emulator only transmits 10BASE-T frames, with no receiver and no link
  pulses, and a separate controller chip would handle PoE detection and power
- [WORK_PLAN.md](WORK_PLAN.md) summarizes backlog status, and [WORK_LOG.md](WORK_LOG.md) records completed work.

It is meant to sit beside a logic analyzer on the [Agent Workbench](https://workbench.2amlogic.com). The instrument
would drive the target while the analyzer independently records what happened.

## License

Apache License 2.0. See [LICENSE](LICENSE).
