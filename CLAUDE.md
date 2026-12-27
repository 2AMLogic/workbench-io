# workbench-io: agent instructions

An open-hardware instrument that drives I2C, SPI, SWD, JTAG, UART and slow analog signals on a target board. It is built
around the protocol emulator. Read [README.md](README.md), then [docs/concept.md](docs/concept.md).

- **This repo is public.** Everything here, issues and history included, can be read by anyone. Put no costs, margins,
  supplier conversations or unannounced ideas here. A new idea for the product that is not already in `docs/` needs
  Robb's approval before it is written here.
- **Do not claim a feature works before it has been built and tested.** Say whether a result is a calculation, a
  simulation, an FPGA test or a hardware test.
- **Ordering boards or parts needs Robb's approval.** So does contacting a supplier.
- **The safety rules in `docs/concept.md` are requirements.** Do not relax one to make a design pass.
- **The emulator is a separate repo.** Record the exact commit used. Changes to its design or firmware go through issues
  in [`sg13cmos5l-protocol-emulator`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator). Nothing here may delay or
  change its contest entry, due 2027-01-18.
- **Cite a datasheet for every electrical limit you rely on**, with its revision and page. A search extract is not enough.
- **Use KiCad with [`kicad-tools`](https://github.com/2AMLogic/kicad-tools) (`kct`).** When the tool is missing something
  or awkward, file a generic issue there.
