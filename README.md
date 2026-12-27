# workbench-io

An open-hardware instrument that talks to a circuit board: I2C, SPI, SWD, JTAG and UART at the board's own voltage, plus
slow analog output.

**Status: concept.** Nothing here has been designed, built or tested yet.

It is built around our [protocol emulator](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator), a chip with no
fixed peripherals. Four small CPUs drive the pins with exact timing, and every protocol is a program. Loading another
program gives the same pins another protocol. The emulator sits on a small daughterboard with
0.1 inch castellated edges, so the main board works with any chip package. There is no silicon yet, so the first version
runs the same design on an FPGA.

- [docs/concept.md](docs/concept.md): what it does, how it is built, open questions and build order
- [docs/daughterboard.md](docs/daughterboard.md): contacts, shape and footprints of the emulator daughterboard
- [docs/parts.md](docs/parts.md): main board parts, safety lock-out and calculated speeds
- [docs/schematics.md](docs/schematics.md): schematics, how each safety rule is met, and the checks

It is meant to sit beside a logic analyzer on the [Agent Workbench](https://workbench.2amlogic.com). This tool drives
the board, and the analyzer independently records what happened.

## License

Apache License 2.0. See [LICENSE](LICENSE).
