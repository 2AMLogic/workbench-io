# workbench-io

An open-hardware instrument that talks to a circuit board: I2C, SPI, SWD, JTAG and UART at the board's own voltage, plus
slow analog output.

**Status: schematics and layouts done, nothing built.** Both designs pass KiCad's checks. **No board has been ordered, built
or tested.** Every result here is a calculation, a simulation or a design check.

**Target power is planned for the next main board.** The first board requires a self-powered target. The proposed
[switched 3.3 V and 5 V supply](docs/target-power.md) is off by default. Its limits are estimates and simulation
results pending a build and measurements.

It is built around our [protocol emulator](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator), a chip with no
fixed peripherals. Four small CPUs drive the pins with exact timing, and every protocol is a program. Loading another
program gives the same pins another protocol. The emulator sits on a small daughterboard with
0.1 inch castellated edges, so the main board works with any chip package. There is no silicon yet, so the first version
runs the same design on an FPGA.

- [docs/concept.md](docs/concept.md): what it does, how it is built, open questions and build order
- [docs/daughterboard.md](docs/daughterboard.md): contacts, shape and footprints of the emulator daughterboard
- [firmware/](firmware/README.md): the main board's controller code, tested in simulation only
- [software/mockup/](software/mockup/README.md): clickable mockup of the control software
- [docs/parts.md](docs/parts.md): main board parts, safety lock-out and calculated speeds
- [docs/schematics.md](docs/schematics.md): schematics, how each safety rule is met, and the checks
- [docs/layout.md](docs/layout.md): board placement, design rules, ground returns and rule-check results
- [docs/housing.md](docs/housing.md): printed case, checked against the board's 3D model
- [WORK_PLAN.md](WORK_PLAN.md) summarizes backlog status, and [WORK_LOG.md](WORK_LOG.md) records completed work.

It is meant to sit beside a logic analyzer on the [Agent Workbench](https://workbench.2amlogic.com). This tool drives
the board, and the analyzer independently records what happened.

## License

Apache License 2.0. See [LICENSE](LICENSE).
