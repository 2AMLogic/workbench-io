# Controller firmware

Runs on the main board's RP2350B. It loads a program into the emulator, measures the target, chooses the clock, turns the
outputs on and watches for faults. **Tested only in simulation. No board exists yet, and the part that touches the
RP2350's registers has only been compiled.**

| Folder | Contents |
|---|---|
| `core/` | The logic, in plain C. `session.c` is the whole sequence |
| `rp2350/` | Pins, clock output and voltage measurement on the real chip |
| `test/` | A simulated main board that checks the [firmware rules](../docs/schematics.md) on every pin change, and the tests |

## How a program starts

1. Everything off. Load the program with the emulator's clock driven by hand, and check it. The hardware keeps the outputs
   off while loading.
2. Stop the clock before the program's first instruction.
3. Wait until the target's voltage has been in range for 50 ms, then measure it.
4. Choose the clock. SWD runs the emulator at 150 / 7 MHz, or 150 / 9 MHz when the measured voltage is above 3.8 V. The
   limits come from [pull request 12](https://github.com/2AMLogic/workbench-io/pull/12).
5. Turn on only the buffers this bus uses, set the output latch, wait 1 ms, turn on the receivers, start the clock.

`session_poll()` stops everything if the hardware turned the outputs off, or if the voltage rises enough to need a slower
clock. The hardware does not wait for it: outputs go off without the firmware.

## Tests

| Command | What it does |
|---|---|
| `make test` | Every bus, SWD's clock from 1.72 to 5.29 V with the measurement up to 4% wrong, targets plugged in or pulled out at 401 moments during a start, every single-bit loading error, and broken hardware. Needs a C compiler and Python |
| `make test-rtl EMULATOR=<path>` | The same simulated board with the emulator's real design inside. Loads the shipped `swd_probe` program and checks the SWD signals that come out. Needs Verilator and a clone of the [emulator](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator), checked at `267ac84` |
| `cmake -S rp2350 -B build/rp2350 -DPICO_SDK_PATH=<path>` then `cmake --build build/rp2350` | Compiles for the chip with pico-sdk 2.3.1 |

## Known limits

- **There is no link to the computer yet,** so nothing can ask for a program to be run. That is the next step.
- **A loading error in the last 8 words of a full program can be missed.** The emulator shows its checksum on eight pins,
  but the main board sees only `UO0`. Reading it after every word catches any error followed by at least 8 more words.
  Shorter programs are padded, so they are covered completely. `swd_probe` fills all 256 words, so it is not.
- **The 4% measurement error is an assumption.** It has to cover the 3.3 V supply, the divider resistors and the converter.
- SWD targets with a low clock limit or a long setup time need a slower clock or another program. Neither can be chosen yet.
- The Icepi Zero stand-in is not supported: it loads its own programs and makes its own clock.
- The analog outputs stay off.
