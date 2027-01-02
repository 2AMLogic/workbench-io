# Controller firmware

Runs on the main board's RP2350B. It takes commands from a computer over USB, loads a program into the emulator, measures the target, chooses the clock, turns the
outputs on and watches for faults. **Tested only in simulation. No board exists yet, and the part that touches the
RP2350's registers has only been compiled.**

The five bus settings cover I2C, SPI, SWD, JTAG and logic-level UART in the design. The
[program table](../docs/protocols.md) checks wiring and image length separately. Other interfaces
need further work or external equipment. The inventory commit is independent of the RTL test pin.

| Folder | Contents |
|---|---|
| `core/` | The logic, in plain C. `session.c` is the whole start sequence, `link.c` reads the commands, `lights.c` is the light line |
| `lights/` | Firmware for the light microcontroller, `U41`: `panel.c` (what the lights show), `practice.c` (practice target) and `main.c` (the chip) |
| `host/` | `workbench_io.py`, the tool for the computer. Python only, macOS and Linux |
| `rp2350/` | Pins, clock output and voltage measurement on the real chip |
| `test/` | A simulated main board that checks the [firmware rules](../docs/schematics.md) on every pin change, simulated I2C, SWD, SPI, JTAG and UART targets, and the tests |

## How a program starts

1. Everything off. Load the program, or [one for each engine used](#more-than-one-engine), with the emulator's clock driven
   by hand, and check it. The hardware keeps the outputs off while loading.
2. Stop the clock before the first instruction.
3. Wait until the target's voltage has been in range for 50 ms, then measure it.
4. Choose the smallest integer divider of 150 MHz that keeps the emulator clock within the bus limit for the measured
   voltage and the requested clock cap.
   The default dividers are 6 for SPI and 3 for JTAG, I2C and UART. For SWD the controller uses 10 below
   1900 mV measured, 9 from 1900 through 3800 mV, and 11 above 3800 mV. Practice SWD always defaults to 9
   because the external path is off. See the [timing simulation](../docs/parts.md#two-way-path-simulation).
5. Turn on only the buffers this bus uses, set the output latch, wait 1 ms, turn on the receivers, start the clock. With
   `trigger`, the trigger lines are among them.

### I2C pull-up checks

An I2C run does not turn on the two-way switch. Between steps 3 and 5 it runs the sequence of
[docs/i2c-pullups.md](../docs/i2c-pullups.md#hardware-interlocks-and-startup) through the expander (TCA9539) and the ADC (ADS1115) on
GPIO31 and GPIO35, in `core/sense.c`:

1. Set `I2C_MODE`. Read the target supply T before F2. Its uncertainty interval must lie inside 1.71 to 5.42 V, and `VT_SENSE`
   must agree with it (4%, plus the 75 mV F2 can drop). Otherwise `i2c_supply`, before any probe.
2. Clock Q. After 10 ms the expander must read Q and the idle indication (K3's contact and both emulator lines released), with
   `OUT_EN` low. Otherwise `i2c_sense`.
3. Two passes of SCL idle, down and up, then T again. `sense_line()` decides SCL from the resistance interval, the one-path
   consistency check and the setting bands of the study, over the full uncertainty intervals. An unsafe SCL ends here, before any load
   reaches SDA. A held line is `i2c_scl`; a pull with no safe setting is `i2c_unsupported`.
4. Hold SCL low by the 330 Ω switch. The low must be valid at J3 and not only at the sense node, else `i2c_scl`. Then the same two
   passes and decision for SDA (`i2c_sda`), with SCL held throughout. Both passes must agree, with T as read before and after them.
5. With SCL still held, write both selections and read the pins back, then pulse `ARM_CLK` (in I2C mode its D comes from Q and the
   requests). Require `OUT_EN`. SDA must rise, then the hold goes and SCL must rise. Request the link, wait 1 ms, and check Q, the idle
   indication, both lines and T. `OUT_EN` and `OUT_OK` are read once more immediately before the clock starts.

A reading may take 3 ms and steps 2 to 5 up to arming 100 ms, by elapsed time. A 200 ms watchdog covers a hang. While the program runs,
Q and T are checked every 10 ms: `i2c_supply` if a setting is no longer safe at the present voltage, `i2c_sense` if the latch or the bus
is lost. Every stop, and every start of the controller, clears the expander's requests and reads them back, because the expander keeps
them through a controller reset and `I2C_MODE` would keep every other bus from arming. A reset inside a read can also leave a chip
holding SDA low: each transfer first clocks such a chip free (`core/i2c_bus.c`). If the clear is not confirmed, `status` reports
`reason=i2c_sense` and so does a start whose latch does not set. Every later stop tries again. Without a valid calibration record the run is refused before step 1 with `i2c_calibration`. **Nothing writes that record yet.**

On any refusal everything is dropped and the reason is one of `i2c_calibration`, `i2c_supply`, `i2c_scl`, `i2c_sda`, `i2c_unsupported`, `i2c_sense`.
The replies and `status` of a running I2C program carry `pulls=scl:<off|weak|strong>,sda:<...>`. The practice target does not
run the checks and reports no setting. SWD, SPI, JTAG and UART keep the old path; the relays only add their closed contacts.

`session_poll()` stops everything if the hardware turned the outputs off, or if the voltage changes enough to need a slower
clock. The hardware latch cuts outputs independently for faults outside its voltage window. During a USB reply the
controller keeps polling, including when the computer stops accepting bytes.

A run starts with the analog outputs off, because loading a program clears the output latch in hardware. `analog` turns them
on afterwards, with or without a program.

## Commands

The board appears as a USB serial port. Each command is one line of text, and gets one line back that starts with `ok` or
`error`.

| Command | Answer |
|---|---|
| `info` | Name, protocol version, buses and the largest program |
| `status` | `state=running` with the bus and the emulator's clock, `state=analog` when only an analog output is on, or `state=stopped` with the reason. All three give the target's voltage, both analog channels as `an1=` and `an2=` (millivolts, or `off`) and `trigger=on` or `off` |
| `run <bus> <program> [engine<n>=<program> ...] [trigger] [max_khz=N]` | Loads and starts a program for `spi`, `jtag`, `swd`, `i2c` or `uart`, with four hex digits per word. The first program is Engine 0's. `engine1=`, `engine2=` and `engine3=` load [the other engines](#more-than-one-engine): any of them, each once, in any order. Another number, a repeat or a bad form is refused with `bad_engine`. `trigger` enables the trigger lines. The optional cap applies to this run only. The reply and `status` give the selected emulator frequency in `clock_khz`, rounded down to whole kHz. For UART, `baud` gives the whole baud rate for the shipped 50-cycle-per-bit programs |
| `analog <channel> <millivolts>` | Sets analog channel `1` or `2` and connects it. Answers like `status`, or refuses with `bad_analog`, `analog_range` or `analog_vt` |
| `analog <channel> <millivolts> run` | The same, only while a program is running. Otherwise it turns nothing on and answers `error` with the reason the program stopped. `workbench_io.py run --analog` uses this |
| `analog off` | Disconnects both analog channels. A running program keeps running |
| `result` | The bytes the program has sent, in hex. They stay readable after it stops, until the next successful `run` |
| `run <i2c or swd> <program> practice [max_khz=N]` | Runs the program against the board's own [practice target](#practice-target). Engine 0 only: `engine<n>=` is refused with `bad_practice`. The outputs to the target connector stay off and no target is needed. `status` adds `target=practice`. Not with `trigger`, and `analog` is refused meanwhile |
| `lights` | What the lights were last asked to show, and the result lines: `source=` (`none`, `controller` or `emulator`), `on=` (names, or `none`), `frames=` (valid frames from the emulator), `uo=` and `uio7=` (levels now), `uo_changed=` and `uio7_changed=` (changed since the last `lights`), and `measured=no` |
| `lights <names>` or `lights off` | Shows these lights: `i2c`, `spi`, `swd`, `jtag`, `uart`, `busy`, `pass`, `fail`, joined by commas. `test` turns on the whole array. Refused with `running` while a program or an analog output is on |
| `stop` | Turns everything off |

- **Sending a result:** a program puts a byte on `UO0`-`UO7`, then pulses `UIO7` high for one clock. The emulator's
  `host_txn.py` builds I2C and SWD programs that do this, and decodes the bytes. The older fixed programs, such as
  `swd_probe`, give no pulse, so nothing is captured from them. The board returns up to 4096 bytes. At 4096 the reply
  has `full=1`. Only a further strobe sets `overflow=1`, which makes `Board.result()` report truncation. The CLI stops the
  emulator clock before reading the final result. A host can also call `Board.result()` while the clock is running.
- A running program keeps its outputs on after it finishes, until `stop`, a fault, or the computer closing the port.
- A command that cannot be read does not disturb a running program.

### Choosing a clock cap

`max_khz` takes a decimal integer from 3 to 150000 kHz. The RP2350's clock output can divide by up to 65536,
so 3 kHz (divider 50000) is the lowest whole-kHz cap. Omit the cap to use the bus and voltage default.
A malformed or out-of-range cap leaves the current run and its outputs alone.

At 5 V, SWD runs at 150 / 11 MHz (`clock_khz=13636`) even with `max_khz=15000`.
That keeps the [simulated setup margin with a loaded fuse and low main rail](../docs/parts.md#voltage-drop-across-f2).
The Icepi Zero uses its own FPGA clock. Neither this default nor `max_khz` controls it.

Use the shortest SWCLK period in the program to convert a target's maximum SWCLK to an emulator cap.
The shipped `swd_probe` takes nine emulator cycles per SWCLK period during requests and writes, but only four
during line reset and idle. For a 2 MHz target, use 4 × 2 MHz = 8 MHz, or `max_khz=8000`. Divider 18 would
exceed the cap, so the controller selects 19 and reports `clock_khz=7894`.

```sh
python3 host/workbench_io.py run swd swd_probe.hex --max-khz 8000
python3 host/workbench_io.py run swd swd_probe.hex --practice --max-khz 8000
```

In Python, use `board.run("swd", words, max_khz=8000)` or `board.practice("swd", words, max_khz=8000)`.

## More than one engine

The emulator has four engines, each with its own 256 words of program memory. `run` always loads Engine 0, and can load any
of Engines 1 to 3 as well, including Engine 3 alone. **Tested in simulation only,** on the simulated board with the RTL at
the commit in [`emulator.sha`](emulator.sha).

```sh
python3 host/workbench_io.py run spi main.hex --engine 1 lights.hex
python3 host/workbench_io.py run spi main.hex --engine 3 other.hex --engine 1 lights.hex
```

```python
board.run("spi", main_words, engines={1: light_words})
```

**Loading.** After ten clocks in reset, the controller releases `RST_N` with `UI7` high. For each program, from Engine 0
upwards, it puts the engine's number on `UI3` and `UI2`, then shifts 256 words in on `UI0`, most significant bit first. A
short program is padded with `HALT`. Each bank has its own CRC-16/XMODEM, starting at zero. After every word the controller
reads the CRC on `UO`, low byte and then high byte as selected by `UI1`, and compares it. The emulator shows the CRC of the
bank that last took a word. One mismatch in any bank ends the run with `load_failed`, with everything off. After the last
bank, `UI0` to `UI3` and `UI7` go low and one more clock ends the load. Each bank takes about 9 ms to load (calculated from
the firmware's 1 µs waits).

**Omitted engines.** The reset marks every bank as not loaded, and the emulator does not run an engine whose bank is not
loaded. So an engine left out of a request does nothing, even if Engine 0 tries to enable it and its memory still holds an
earlier program.

**Engine 0's program has to start the others.** After reset only Engine 0 runs, and it owns every `UO` and `UIO` pin. The
firmware does not change that. Engine 0's program does it with the emulator's control registers:

1. `WCTL ENG_CTRL` with the engine's number in bits 5 and 4, to choose which engine the next masks are for. Bit 7 set
   changes only that choice.
2. `WCTL PIN_UO_MASK` and `WCTL PIN_UIO_MASK` with the pins that engine drives. They are taken from the other engines.
3. `WCTL ENG_CTRL` again, with bits 3 to 1 set for Engines 3 to 1 that are to run.

The engine that owns a `UIO` pin sets its direction. [`test_rtl.cpp`](test/test_rtl.cpp) has a short example of both
programs. Which buffers the board turns on still depends on the bus alone.

## Lights

| Lights | Driven by | Needs firmware |
|---|---|---|
| `5V`, `3V3`, `TARGET OK`, `OUTPUTS ON`, `EMU RUN` | Hardware. `TARGET OK` means the target's voltage is between about 1.67 and 5.36 V. It does not wait for the controller | No |
| `STATUS` | The controller, `GPIO45` | The controller's |
| `UIO0`-`UIO7`, `UO0`-`UO7` | The light microcontroller watches the lines. A light follows its line, and an edge shows as a 50 ms flicker, however short the pulse was | The light microcontroller's |
| `I2C`, `SPI`, `SWD`, `JTAG`, `UART`, `BUSY`, `PASS`, `FAIL` | The light microcontroller shows the last valid light frame | The light microcontroller's, and a frame |

**The `lights` command reports what was requested. Nothing on the board measures the light itself,** and the controller
does not hear from the light microcontroller. The controller has no pin on `UIO0` to `UIO6`, so it cannot report those.

The controller shows the protocol and `BUSY` before it loads a program, turns `BUSY` off at a stop, and shows `FAIL` after
a fault. While the program runs, the emulator can send its own frames.

### Light frame

One way, on `UO3`: **115,200 baud, 8 data bits, no parity, 1 stop bit, least significant bit first, idle high.** Four bytes.

| Byte | Content |
|---|---|
| 0 | `C5` |
| 1, protocol | bit 0 I2C, 1 SPI, 2 SWD, 3 JTAG, 4 UART. Bits 5 to 7 are 0 |
| 2, state | bit 0 BUSY, 1 PASS, 2 FAIL, 3 TEST (all lights on), 4 PRACTICE, 5 CONTROLLER. Bits 6 and 7 are 0 |
| 3 | CRC-8 of bytes 0 to 2: polynomial `07`, initial value 0, no reflection, no final XOR |

- Example: `C5 04 02 17` is SWD with PASS.
- **Bits 4 and 5 belong to the controller, by convention only.** The emulator sends 0 in both. Both senders share one wire, so
  the light microcontroller cannot tell who sent a frame. **A program that sets both bits is believed.** This is not a
  protection. What it can do is under [Practice target](#practice-target). PRACTICE without CONTROLLER is ignored.
- PASS and FAIL together are ignored. So are frames with a reserved bit set or a wrong check byte.
- A gap of more than 2 ms, a break or a bad stop bit ends an unfinished frame, at both receivers.
- `UO3` also carries bit 3 of each result byte. The receiver looks for a valid frame in the last four bytes, so
  other traffic before a frame does no harm. In 4 million random bytes, 3 passed as frames. About 1 was expected from the
  check byte and the start byte. A wrong light lasts until the next frame, so send frames again now and then.

**The controller uses the same line** through its 470 Ω monitor resistor, `R136`, and only while `RST_N` is low. The
emulator's `UO3` is a push-pull output that sits at 0 in reset, so at most 7.4 mA flows (calculated:
3.465 V over 470 Ω less 1%), and less with the driver's own resistance. The light microcontroller listens on the
controller's side of the resistor, through 1 kΩ of its own (`R190`), so a wrong pin setting in either one does no harm. **The
Icepi Zero stand-in is different:** its own reset is not `RST_N`, so its `UO3` may drive while the controller sends. The 1 kΩ in the
adapter keeps that below 2.4 mA (calculated: 3.465 V over 1,470 Ω less 1%), also into an unpowered Icepi Zero. The RP2350 gives at least 2.62 V at 8 mA (p1337), against the 2.31 V the
microcontroller needs (0.7 × 3.3 V, DS13867 Rev 4 p65). This works with an empty slot and with an emulator that does not run yet.

### Practice target

A known-good target on the board, for a first test with nothing connected. The light microcontroller joins the emulator's
side of `UIO2` and `UIO3` through switch `U43`. Hardware opens that switch whenever `OUT_EN` is high, and `practice` never
arms the outputs.

| Bus | What answers |
|---|---|
| I2C | Address `2A`. Registers `00`-`02` read `57 42 01`, `03` and `04` give the protocol and state bytes on show, `10`-`1F` are scratch. The register counts up after each byte. It may hold `SCL` low, so the program must wait for it |
| SWD | The microcontroller's own debug port, a Cortex-M0+ |

A frame from the controller selects it, and the next `run` or `stop` parks it again.

**It needs the brown-out reset option**, set when the part is [programmed](#programming-the-light-microcontroller). The firmware reads the
option at start. If it is not set, the practice target never joins, and `FAIL` lights when a frame asks for it. The link has no way back, so
the controller cannot tell: the program runs and gets no answer.

**An emulator program can forge that frame.** The switch still stays open while `OUT_EN` is high, so it cannot disturb a normal
run. If `OUT_EN` then falls by itself, the practice target may join `UIO2` and `UIO3` until the controller sees the fault
and sends its own frame. All outputs to the target are off by then. A receiver that is still on can drive against the practice
target through 220 Ω, which is harmless.

### Programming the light microcontroller

`make lights` builds `build/lights.hex`. Program it through `J22`, `LIGHTS SWD`: `CK`, `G`, `IO`, `RST`, with the board powered from USB. It is an STM32C031C6T6
(datasheet DS13867 Rev 4, manual RM0490 Rev 6). **Its image has only been compiled.** Connect `RST` too and use
connect-under-reset: a blank part starts ST's own loader, which drives `PA9`, and `PA9` meets `CK` through 440 Ω. The probe's
100 Ω wins (0.61 V for a low, against a limit of 0.99 V, calculated), but reset avoids the contest. Until it is programmed the array is
dark: its pins are inputs, and resistors hold the rows and the practice switch off. The five hardware lights work anyway.

**Also set the brown-out reset, once per part.** In the option bytes (`FLASH_OPTR`, RM0490 p83-85) set `BOR_EN` = 1, with `BORF_LEV` = 3 and
`BORR_LEV` = 3, which is level 4. New parts have both levels at 3 already and `BOR_EN` at 0 (p66). Bits 12 to 8 then read `11111`. Leave the
other options alone. Do it on a steady supply, because a failure on the way can lock the part (p68), then switch the power off and on so
the options load. The lights work without this, but the practice target stays off. [Why](../docs/parts.md#practice-switch).

### What the emulator still needs

The emulator side is not written. The tests use a model that sends the frames. In the emulator repo:

1. A UART transmitter on `UO3` with the settings above. One bit is 434 emulator clocks at 50 MHz.
   At the SWD defaults it takes 130 clocks below 1.9 V, 145 from 1.9 through 3.8 V and 118 above 3.8 V.
2. It runs on a spare engine that owns `UO3` only (`UO` mask `08`), while Engine 0 works on the target.
3. Set `UO3` high as soon as it starts, since `UO` resets to 0, and wait 100 µs or more before the first frame.
4. State bits 4 and 5 are always 0.
5. Programs that send result bytes write all of `UO0`-`UO7`, bit 3 included. Engine 0 must take `UO3` back for a result
   byte, or the light engine must stay quiet around it. A result strobe during a light frame spoils the byte and the frame.
6. Engine 0 loads nothing for it: the host sends the light program as another engine's, as described under
   [More than one engine](#more-than-one-engine), and Engine 0's program enables it.

`i2s_tx` uses `UO5`-`UO7`, and `ws2812` and `nec_ir` use `UO7`, so none of them conflicts with `UO3`.

## Analog outputs

The controller drives the DAC80502 itself. **Simulation results: no board exists.** Datasheet references are DAC80502
SBAS793A, April 2020, as listed in [parts.md](../docs/parts.md).

- `analog 1 2500` sets channel 1 to 2.500 V and connects it. `analog 2 1000` sets channel 2. `analog 1 0` sets channel 1 to
  0 V, and `analog off` disconnects both.
- **One switch connects both channels.** While either is above 0 V, the other is connected too: at its setting, or driven
  to 0 V. `status` reports a 0 V channel as `off`. Only `analog off`, or both channels at 0 V, disconnects them.
- **The DAC is written first, then the switch closes.** Both channels are written whenever analog turns on, so an output
  never shows an earlier value. The DAC has no reset line and keeps its registers while its own 5 V stays up (p22), so the
  firmware writes zero to both channels at start-up and assumes nothing. It waits 1 ms after the last frame before closing
  the switch. The datasheet gives only typical values for settling (5 µs) and slew rate (2 V/µs, p7), so this is a margin.
- **Analog turns off with everything else.** `stop`, a fault, a new `run`, the computer closing the port and a reset all
  open the switch and forget the settings. The next `analog` command finds the other channel at 0 V.
- **With no program running,** `analog` arms the outputs first, as a run does but without loading a program: it waits for
  the target's voltage to be steady, then sets the latch. `status` then says `state=analog`.
- **Limits.** A setting is refused with `analog_vt` above 95% of the measured target voltage, or when that reads below
  1.895 V. While analog is on, it turns off, with reason `analog_vt`, when the voltage falls below a setting divided by 0.96 (3125 mV
  for a 3000 mV setting) or below 1.875 V. The buffer needs 1.8 V, and these margins cover a measurement that reads up to 4% high, so no channel stays on
  above the target's real voltage. `analog_range` is a setting above 5000 mV, the top of the DAC's range.
- **The firmware reports what it commanded.** The DAC's read-back is not wired, so `status` cannot see its output.
- **DAC setup.** Gain 2 on both channels, the internal 2.5 V reference and no reference divider give 0 to 5 V. That is also
  the power-up default (p31). A frame is the register address, then 16 bits: `0x08` and `0x09` for the two channels (p27),
  sampled on SCLK's falling edge (p3) and taken when CS rises (p23). The code is millivolts × 65536 / 5000 (p21).
- **The top of the range depends on the 5 V rail.** The DAC's recommended conditions allow the undivided 2.5 V reference only
  with a supply of 5.0 V or more (p4). With less headroom its reference alarm can take the outputs to 0 V (p21, p32). USB
  does not guarantee a 5.0 V rail and the firmware cannot measure it, so on some hosts an output may sit at 0 V. The
  output also stays up to 0.3 V below its supply at 10 mA (p6); each analog output draws at most 2 mA.

## Trigger

`run` with `trigger` turns the trigger lines on for that program only. `UO2` reaches the target through its sending buffer,
and the `UI4` receiver is enabled so the target can drive the emulator's `UI4`. Both come on only after arming, and go off
with `stop` and faults like every other output. `UI4` shares its receiver with `UI1` and `UI2`, so the controller stops
driving all three before the receiver is enabled, as UART already does for `UI1`.

**Trigger out is bit 2 of the result byte**, so a program cannot use both. The firmware stops everything, with reason
`trigger_result`, when a poll finds that a program has sent a result byte while trigger out is on. That is after the fact:
the trigger output follows bit 2 of the result from the moment the program writes it, so **result bits can make edges on the
trigger line** until that poll. Do not trust a trigger edge from a run that ended with `trigger_result`. A program that
sends results cannot have trigger out. The emulator's `host_txn.py` builds such programs.

## Tests

The [`checks` workflow](../.github/workflows/checks.yml) runs on every pull request and every push to `main`, in three
jobs: the firmware and host-tool tests with both microcontrollers' builds, the two RTL targets, and the board checks.
From the repository's root, `npm test` runs `make test` and the [offline coverage check](../docs/protocols.md#checking-coverage). CI checks out the emulator at the full
commit SHA in [`emulator.sha`](emulator.sha); to change it, edit that file and run both RTL targets. These are host
tests and simulations, not hardware tests.

CI also compiles the controller image for the RP2350B against pico-sdk 2.3.1, pinned by commit in the workflow, with
warnings in this repo's sources treated as errors. It builds without `picotool`, so it makes no `.uf2`. A successful
build is a compile result only.

The commands below run in `firmware/`.

| Command | What it does |
|---|---|
| `make test` | Every bus, SWD's clock from 1.72 to 5.29 V with the measurement up to 4% wrong, targets plugged in or pulled out at 401 moments during a start, every single-bit loading error, and broken hardware. For Engines 1 to 3: sparse and full selections, a corrupted bit in each of the four banks, and invalid input. The analog outputs: every limit, both channels written before the switch closes, a reset while the DAC holds a value, and the target changing at 401 moments while analog turns on. The trigger lines for every bus, with and without results. For each rule of the simulated board, a deliberate violation that it catches. The sensing bus bit by bit, with a controller reset at every pin change of a read and of a write, and lines that stay low. Then the Python tool against the firmware and the simulated board, through a virtual serial port. For the lights: the frame parser with garbage, result bytes, breaks and gaps, every light's place, short pulses, both senders of frames, and the practice target's registers. The simulated board runs the light microcontroller's `panel.c` and `practice.c` behind a serial receiver on `UO3`: a frame timed bit by bit from each sender, practice selected and parked, refused with `FAIL` when the brown-out reset is unset, and `U43` answering only while closed. Needs a C compiler and Python |
| `make lights` | Compiles the light microcontroller's image. Needs `arm-none-eabi-gcc` |
| `make test-rtl EMULATOR=<path>` | The same simulated board with the emulator's real design inside. Loads the shipped `swd_probe` program and checks the SWD signals that come out, captures the bytes of a small program, then turns on an analog channel with no program. Loads a second engine, in each of banks 1 to 3, and checks that each program's signal is on its own pin and that an omitted engine gives none. Needs Verilator and a clone of the [emulator](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator), checked at the commit in [`emulator.sha`](emulator.sha) |
| `make test-targets EMULATOR=<path>` | Whole transactions with simulated targets. I2C and SWD: the emulator's `host_txn.py` builds a program, the Python tool sends it, the emulator's real design runs it against a simulated target, and the answer is decoded. SPI, JTAG and UART: the shipped `spi_mode0` to `spi_mode3`, `jtag_probe`, `uart_tx` and `uart_rx` images run unchanged, and the tests look at what each target received and at the emulator's output pins. Each SPI mode's MOSI bursts, echoed MISO byte and 2-cycle SCLK half-periods; the tap's reset, IDCODE and BYPASS scans bit by bit on `UO`, with 1-cycle TCK pulses; the UART frames, their 50 cycles per bit, and a byte coming back through `UI1`. The practice target: `host_txn.py`'s I2C programs read and write the registers of `lights/practice.c` through a simulated `U43` with no target voltage, and get no answer with the brown-out reset unset or in a normal run. Each bus on the connector must also fail when the target is removed, the board's buffers are backwards or its data wires are swapped, and the UART tests must fail with a wrong emulator clock. Needs the emulator's `host_txn.py` and `firmware/build/*.hex`, checked at the commit in [`emulator.sha`](emulator.sha) |
| `cmake -S rp2350 -B build/rp2350 -DPICO_SDK_PATH=<path>` then `cmake --build build/rp2350` | Compiles for the chip with pico-sdk 2.3.1: `.elf`, `.bin` and `.hex`, and `.uf2` with `picotool`, which the SDK downloads if none is installed. Needs `arm-none-eabi-gcc` with newlib and libstdc++; the SDK's `lib/tinyusb` submodule must be checked out |

## Known limits

- **The I2C pull-up checks are tested against the model only.** `test/board_model.c` answers on the sensing bus with perfect
  readings after the time a 100 kHz bus and the ADC take: the ADS1115 and TCA9539 at register level, the gates, the relays and the divider equation of the study. The
  bit-banged bus in `core/i2c_bus.c` runs against simulated slaves that follow each edge, without rise times or clock stretching. That a
  real TCA9539 and ADS1115 let go of SDA in the same way needs a bench test. The RP2350 code is compiled only. The controller's checks add no
  accuracy of their own: the study's 1% + 3 mV error budget holds only after a bench calibration, whose record no tool writes yet. The
  branch is not routed or built.
- **The load check does not show which bank took the words.** A broken bank selector line (`UI2` or `UI3`) could put a whole
  program into another bank that is still empty, and its CRC would match. The intended engine would then not run.
- **The lights and the practice target are tested in simulation only.** `panel.c` and `practice.c` are the real code, but
  `main.c` and the chip are not simulated. In place of the STM32's I2C peripheral is a simple bit-level model that answers
  at once, so the peripheral, its interrupts and its timing are untested, including `SCL` held low. The SWD practice
  target, the Cortex-M0+ debug port, is not modelled. The serial receiver has perfect timing, the line lights are not
  fed, and the frames from the emulator come from test programs: the emulator's own light engine is not written.
- **SWD reads and writes may fail on real chips.** The emulator's program skips three steps that Arm's specification asks
  for, so the simulated target that follows the specification refuses it. That test is marked as an expected failure. Only
  a lenient target passes. See the [emulator issue](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/issues/1060).
- The simulated targets answer at once and have perfect edges. They do not test signal timing. The SPI and JTAG targets
  check setup times only to one emulator cycle, and they ignore the lines until the emulator's clock starts, so the
  levels the buffers drive before a program configures its pins are not checked.
- The UART target keeps real time at 1 Mbaud, so a wrong emulator clock is caught. A baud error of a few percent is not.
- The USB part and the capture hardware (PIO and DMA) are compiled only. It uses the Raspberry Pi SDK's USB identity, so the board still needs its own.
- **The 4% measurement error is an assumption.** It has to cover the 3.3 V supply, the divider resistors and the converter.
- Clock selection has been verified in simulation only, including a decoded SWD read at 150 / 19 MHz.
  A slower clock gives more absolute setup time. Targets that need a larger fraction of each SWCLK period for setup
  may still need a different program. See the [SWD timing estimates](../docs/parts.md#speed).
- The Icepi Zero stand-in is not supported: it loads its own programs and makes its own clock.
- **Analog is not available on a 1.8 V target.** Its margins need a measured 1.895 V or more, and the 4% measurement error
  they cover is an assumption, like the one for the clock.
- **The analog range needs a 5 V rail of at least 5.0 V** (see [Analog outputs](#analog-outputs)). The firmware cannot see
  the rail or the DAC, and reports what it commanded.
- **An analog step takes about 50 µs per channel** and is timed by the controller, not by the emulator's exact clock.
- **A request made within a few milliseconds of a change in the target's voltage is judged on the old value**, because
  `VT_SENSE` is filtered with 5 ms. Starting a program, or turning analog on from off, waits for the filter first. Changing a
  channel that is already on does not.
- **A program that sends results cannot have trigger out.** The board stops it with `trigger_result`, after result bits may
  already have made edges on the trigger output.
