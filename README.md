# workbench-io

An open-hardware instrument that talks to a circuit board: I2C, SPI, SWD, JTAG and UART at the board's own voltage, plus
slow analog output.

**Status: schematics and layouts done, nothing built.** Both designs pass KiCad's checks. **No board has been ordered, built
or tested.** Every result here is a calculation, a simulation or a design check.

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
- [docs/poe.md](docs/poe.md): feasibility study of an optional Power over Ethernet output for a later board. An idea with
  estimates: not designed, simulated or built. The emulator only transmits 10BASE-T frames, with no receiver and no link
  pulses, and a separate controller chip would handle PoE detection and power
- [WORK_PLAN.md](WORK_PLAN.md) summarizes backlog status, and [WORK_LOG.md](WORK_LOG.md) records completed work.

It is meant to sit beside a logic analyzer on the [Agent Workbench](https://workbench.2amlogic.com). This tool drives
the board, and the analyzer independently records what happened.

## License

Apache License 2.0. See [LICENSE](LICENSE).
