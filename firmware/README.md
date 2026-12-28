# Controller firmware

Runs on the main board's RP2350B. It takes commands from a computer over USB, loads a program into the emulator, measures the target, chooses the clock, turns the
outputs on and watches for faults. **Tested only in simulation. No board exists yet, and the part that touches the
RP2350's registers has only been compiled.**

| Folder | Contents |
|---|---|
| `core/` | The logic, in plain C. `session.c` is the whole start sequence, `link.c` reads the commands |
| `host/` | `workbench_io.py`, the tool for the computer. Python only, macOS and Linux |
| `rp2350/` | Pins, clock output and voltage measurement on the real chip |
| `test/` | A simulated main board that checks the [firmware rules](../docs/schematics.md) on every pin change, simulated I2C, SWD, SPI, JTAG and UART targets, and the tests |

## How a program starts

1. Everything off. Load the program with the emulator's clock driven by hand, and check it. The hardware keeps the outputs
   off while loading.
2. Stop the clock before the program's first instruction.
3. Wait until the target's voltage has been in range for 50 ms, then measure it.
4. Choose the clock. SWD runs the emulator at 150 / 7 MHz, or 150 / 9 MHz when the measured voltage is above 3.8 V. The
   limits come from [pull request 12](https://github.com/2AMLogic/workbench-io/pull/12).
5. Turn on only the buffers this bus uses, set the output latch, wait 1 ms, turn on the receivers, start the clock.

`session_poll()` stops everything if the hardware turned the outputs off, or if the voltage rises enough to need a slower
clock. The hardware latch cuts outputs independently for faults outside its voltage window. During a USB reply the
controller keeps polling, including when the computer stops accepting bytes.

## Commands

The board appears as a USB serial port. Each command is one line of text, and gets one line back that starts with `ok` or
`error`.

| Command | Answer |
|---|---|
| `info` | Name, protocol version, buses and the largest program |
| `status` | `state=running` with the bus and the emulator's clock, or `state=stopped` with the reason. Both give the target's voltage |
| `run <bus> <program>` | Loads and starts a program: `spi`, `jtag`, `swd`, `i2c` or `uart`, then four hex digits for each word. Answers once it is running, or gives the reason it is not |
| `result` | The bytes the program has sent, in hex. They stay readable after it stops, until the next successful `run` |
| `stop` | Turns everything off |

- **Sending a result:** a program puts a byte on `UO0`-`UO7`, then pulses `UIO7` high for one clock. The emulator's
  `host_txn.py` builds I2C and SWD programs that do this, and decodes the bytes. The older fixed programs, such as
  `swd_probe`, give no pulse, so nothing is captured from them. The board returns up to 4096 bytes. At 4096 the reply
  has `full=1`. Only a further strobe sets `overflow=1`, which makes `Board.result()` report truncation. The CLI stops the
  emulator clock before reading the final result. A host can also call `Board.result()` while the clock is running.
- A running program keeps its outputs on after it finishes, until `stop`, a fault, or the computer closing the port.
- A command that cannot be read does not disturb a running program.

`host/workbench_io.py run swd swd_probe.hex` does the whole sequence, and can be imported as a Python module.

## Tests

| Command | What it does |
|---|---|
| `make test` | Every bus, SWD's clock from 1.72 to 5.29 V with the measurement up to 4% wrong, targets plugged in or pulled out at 401 moments during a start, every single-bit loading error, and broken hardware. Then the Python tool against the firmware and the simulated board, through a virtual serial port. Needs a C compiler and Python |
| `make test-rtl EMULATOR=<path>` | The same simulated board with the emulator's real design inside. Loads the shipped `swd_probe` program and checks the SWD signals that come out, then captures the bytes of a small program. Needs Verilator and a clone of the [emulator](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator), checked at `267ac84` |
| `make test-targets EMULATOR=<path>` | Whole transactions with simulated targets. I2C and SWD: the emulator's `host_txn.py` builds a program, the Python tool sends it, the emulator's real design runs it against a simulated target, and the answer is decoded. SPI, JTAG and UART: the shipped `spi_mode0` to `spi_mode3`, `jtag_probe`, `uart_tx` and `uart_rx` images run unchanged, and the tests look at what each target received and at the emulator's output pins. Each SPI mode's MOSI bursts, echoed MISO byte and 2-cycle SCLK half-periods; the tap's reset, IDCODE and BYPASS scans bit by bit on `UO`, with 1-cycle TCK pulses; the UART frames, their 50 cycles per bit, and a byte coming back through `UI1`. Each bus must also fail when the target is removed, the board's buffers are backwards or its data wires are swapped, and the UART tests must fail with a wrong emulator clock. Needs the emulator's `host_txn.py` and `firmware/build/*.hex`, checked at `012de2c` |
| `cmake -S rp2350 -B build/rp2350 -DPICO_SDK_PATH=<path>` then `cmake --build build/rp2350` | Compiles for the chip with pico-sdk 2.3.1 |

## Known limits

- **SWD reads and writes may fail on real chips.** The emulator's program skips three steps that Arm's specification asks
  for, so the simulated target that follows the specification refuses it. That test is marked as an expected failure. Only
  a lenient target passes. See the [emulator issue](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/issues/1060).
- The simulated targets answer at once and have perfect edges. They do not test signal timing. The SPI and JTAG targets
  check setup times only to one emulator cycle, and they ignore the lines until the emulator's clock starts, so the
  levels the buffers drive before a program configures its pins are not checked.
- The UART target keeps real time at 1 Mbaud, so a wrong emulator clock is caught. A baud error of a few percent is not.
- The USB part and the capture hardware (PIO and DMA) are compiled only. It uses the Raspberry Pi SDK's USB identity, so the board still needs its own.
- **The 4% measurement error is an assumption.** It has to cover the 3.3 V supply, the divider resistors and the converter.
- SWD targets with a low clock limit or a long setup time need a slower clock or another program. Neither can be chosen yet.
- The Icepi Zero stand-in is not supported: it loads its own programs and makes its own clock.
- The analog outputs stay off.
