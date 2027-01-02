# Which programs can reach a target?

**Design review only. No board has been ordered, built or tested.** Of 154 identifiers, 19 implement
one of the five first-version buses on the pins and directions the controller selects. Those are
the **First** rows below. Even for those rows, check the target, timing and how to get the result.
Of the other 135, **29 also exceed the loader limit**. A module alone cannot fix those images.

[README programs](#readme-programs) · [Sensors](#sensors-and-buses) · [Instruments](#instruments) ·
[Measurement](#measurement) · [Controllers](#controllers) · [Keyboards](#keyboards-and-serial-peripherals) ·
[Parallel](#parallel-and-terminal-links) · [Storage](#storage-and-peripherals) ·
[Telegraphy](#telegraphy-and-time) · [Industrial](#industrial) ·
[Voltage references](#voltage-references) · [Cards](#card-designs) · [Connector](#module-connector) ·
[Ports](ports.md) · [Build order](#module-priorities) · [Coverage check](#checking-coverage)

## Reading a row

- **Words** is the length as supplied. **×** means the controller rejects the image. An unmarked length
  fits one engine's 256-word budget. Four engines cannot load four pages of one program this way.
  Check the ISA and timing too, especially the cycle counter in the timestamp examples.
  See [PROGRAM_WORDS](../firmware/core/session.h), [bad_program and load](../firmware/core/session.c)
  and [the command parser](../firmware/core/link.c).
- **Lines** counts distinct emulator pins for this operation, including control inputs and driver
  enables. → sends, ← receives, ↔ changes direction. **OD** means pull low or release (open drain).
  Other sends are logic outputs. The count excludes power, returns, programming pins used only during
  loading and **extra outputs** used to observe the result. Bare UO or UIO in that column denotes the
  whole eight-bit port. Keep unused drivers isolated, including bits overwritten by a port write.
- For direct logic, each target signal takes one wire. For a converter, the arrows stop at its logic
  pins. The last column describes the conversion or external equipment. For instance, three logic
  pins for Modbus control **two** bus wires. The Ethernet rows together drive one pair.
- **V** points to [limits and missing evidence](#voltage-references). **L** and **T** mean a **1.8–5 V
  target supply goal** on the buffered and two-way paths respectively. **?** means no defensible
  target range. **L/?** or **T/?** gives the board-side goal only. Other codes identify specific
  parts or bus levels. No code is a guarantee that the combination works.
- Only **First** identifies a first-version design path. Other names refer to [proposed modules](#module-priorities),
  required external equipment or unsupported operations. None has a matching dedicated setting.
  “Absent” means no J3/J4 route. “Disabled” means wired but never selected for that use.
  A single output on UO0, for example, could use the UART send path electrically. That would also
  enable receivers and report UART timing. It does not provide a verified mode for that program.
- **Port** names where the next board would carry the operation, from the [port table](ports.md#the-kept-ports).
  It is a proposal: nothing has been built. `External` means no port here can carry it without equipment of its
  own, and `Unsupported` means it stays unsupported. **Path and reason** says why. The column does not change
  the first-board status in **Path**: that is still the `J3`/`J4` route.

## First board

The [daughterboard](../hardware/daughterboard/contacts.csv) has eight inputs, eight outputs and eight
bidirectional pins. The [target nets](../hardware/exact_nets.txt) expose only 14 digital signals, 11 on J3 and three on J4.

| Header | Routed signals in pin order | Restrictions |
|---|---|---|
| J3, odd pins 3–17 | UIO0–7 | Separate direction selects for 0–3. All of 4–7 share SEL_UIO47 and RXOE_UIO47 |
| J3, pins 19, 21, 23 | UO0, UI1, UO1 | UART enables UO0 and the UI receiver group. No setting selects UO1 |
| J4, pins 3, 5, 7 | UI2, UI4, UO2 | UI1/2/4 share RXOE_UI. Trigger adds that group and drives UO2 |

The [controller settings](../firmware/core/session.c) are fixed before the clock starts.
SPI and JTAG send on UIO0/1/3 and receive on UIO2. I2C connects **both** UIO2/3 through the
PCA9306. SWD also drives UIO2 through its buffer and adds a pull-up on UIO3. The other
buffers cannot follow an emulator pin releasing or reversing mid-message. No setting selects
UIO4–7. A matching pin count can therefore be misleading, even for a one-wire bus.
There are [no physical bus transceivers](../hardware/main-board/bom.csv) for CAN or RS-485.

**What has been simulated.** The [controller tests](../firmware/README.md#tests) use
[a separate RTL pin](../firmware/emulator.sha). They exercise the four SPI modes, JTAG and
the 1 Mbaud UART pair against simulated targets. I2C and SWD transactions use generated
programs. The fixed SWD probe also has a signal test. A strict SWD target rejects the
connection sequence. See [known limits](../firmware/README.md#known-limits).
A matching row here does not imply that this revision of the image was run.

- SPI runs with a 25 MHz core by default. Check the [speed and load budgets](parts.md#speed),
  including SWD's varying clock and the faster reset pulses, against the actual target.
- UART's reported baud assumes 50 cycles per bit. The slower variants use 434 or 5,208 cycles.
  On receive, UO0 is also result bit zero. Leave the outgoing TX disconnected.
  The [sample and error marks](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/spec/decision-records/0010-protocol-pin-roles.md#L2572-L2582)
  are internal bench signals. The images leave UIO1/2 undriven.
- [Host capture](../firmware/README.md#commands) expects UO0–7 and a UIO7 strobe. Many fixed
  programs publish raw values without that strobe. Others use UIO7 for unrelated data or only
  one of multiple strobes. Budget a separate logic capture or new result handling for those.
  [Trigger](../firmware/README.md#trigger) shares result bit two and can produce spurious edges.
- The [10BASE-T proposal](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/spec/decision-records/0029-10base-t-transmit-in-firmware.md)
  needs **both** engines synchronized at 60 MHz. No setting selects both outputs or supplies
  that clock (150 MHz divided by an integer, at most 50 MHz here). Cable drive, isolation,
  termination and skew through a line interface remain unverified.

## Inventory sources

At [emulator commit `c018ba5e9cc9c000571c1055af5f2b76cdb8d38a`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/tree/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a),
the [protocol table](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/README.md#protocols)
names 32 [assembly programs](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/tree/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/asm)
in rows 1–16, then the two transmitter halves in prose. Other companion images are outside this inventory.
The remaining 120 keys follow the [example index](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/examples/protocols/TABLE.md)
in order. Each index row links to its generator. As the [guide](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/tree/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/examples/protocols)
explains, a key can mean a single symbol or a synthetic gate. X10, WWVB, DCF77, MSF, POCSAG, RTTY and
AX.25 stop at logic inputs of external test equipment. Mains and radio transmitter circuits are out of scope.

## README programs

| Program | Words | Operation | Lines at emulator | Extra outputs | V | Path and reason | Port |
|---|---:|---|---|---|---|---|---|
| `uart_tx.asm` | 34 | UART 8N1 TX, 1 Mbaud | 1 →UO0 TX | — | L | First · UART send | Header |
| `uart_tx_115200.asm` | 177 | UART 8N1 TX, 115200 | 1 →UO0 TX | — | L | First · UART send, baud caveat | Header |
| `uart_tx_9600.asm` | 177 | UART 8N1 TX, 9600 | 1 →UO0 TX | — | L | First · UART send, baud caveat | Header |
| `uart_rx.asm` | 132 | UART 8N1 RX, 1 Mbaud | 1 ←UI1 RX | UO byte | L | First · UART receive, isolate TX | Header |
| `uart_rx_115200.asm` | 168 | UART 8N1 RX, 115200 | 1 ←UI1 RX | UO byte | L | First · UART receive, isolate TX, baud caveat | Header |
| `uart_rx_9600.asm` | 168 | UART 8N1 RX, 9600 | 1 ←UI1 RX | UO byte | L | First · UART receive, isolate TX, baud caveat | Header |
| `spi_mode0.asm` | 142 | SPI controller mode 0 | 4 →UIO0 CS, →UIO1 MOSI, ←UIO2 MISO, →UIO3 SCLK | UO echo | L | First · SPI directions match | Pmod |
| `spi_mode1.asm` | 141 | SPI controller mode 1 | 4 →UIO0 CS, →UIO1 MOSI, ←UIO2 MISO, →UIO3 SCLK | UO echo | L | First · SPI directions match | Pmod |
| `spi_mode2.asm` | 142 | SPI controller mode 2 | 4 →UIO0 CS, →UIO1 MOSI, ←UIO2 MISO, →UIO3 SCLK | UO echo | L | First · SPI directions match | Pmod |
| `spi_mode3.asm` | 141 | SPI controller mode 3 | 4 →UIO0 CS, →UIO1 MOSI, ←UIO2 MISO, →UIO3 SCLK | UO echo | L | First · SPI directions match | Pmod |
| `spi_mode0_burst3.asm` | 113 | SPI mode 0 burst | 4 →UIO0 CS, →UIO1 MOSI, ←UIO2 MISO, →UIO3 SCLK | — | L | First · SPI, samples overwritten | Pmod |
| `i2c_std.asm` | 245 | I2C standard write | 2 →UIO2 SCL, ↔UIO3 SDA, both OD | — | T | First · I2C switch, fixed clock | Qwiic |
| `i2c_fast.asm` | 245 | I2C fast write | 2 →UIO2 SCL, ↔UIO3 SDA, both OD | — | T | First · I2C switch, fixed clock | Qwiic |
| `i2c_std_sr.asm` | 152 | I2C standard repeated start | 2 →UIO2 SCL, ↔UIO3 SDA, both OD | UO byte | T | First · I2C switch, fixed clock | Qwiic |
| `i2c_std_sr_poll.asm` | 192 | I2C standard repeated start | 2 ↔UIO2 SCL, ↔UIO3 SDA, both OD | UO byte | T | First · I2C switch, polls SCL | Qwiic |
| `i2c_fast_sr.asm` | 152 | I2C fast repeated start | 2 →UIO2 SCL, ↔UIO3 SDA, both OD | UO byte | T | First · I2C switch, fixed clock | Qwiic |
| `i2c_fast_sr_poll.asm` | 192 | I2C fast repeated start | 2 ↔UIO2 SCL, ↔UIO3 SDA, both OD | UO byte | T | First · I2C switch, polls SCL | Qwiic |
| `ws2812.asm` | 60 | WS2812B LED word | 1 →UO7 DIN | — | LED | Logic · UO7 absent, check DIN threshold | Header |
| `ps2_device.asm` | 213 | PS/2 device send/receive | 2 ↔UIO2 CLK, ↔UIO3 DATA, both OD | — | T/? | Drain · pair fits, host pulls unknown | PS/2 card |
| `swd_probe.asm` | 256 | SWD request, write and read | 2 →UIO2 SWCLK, ↔UIO3 SWDIO | UO3 samples | T | First · SWD turnaround, strict target fails | Arm debug |
| `usb_ls_tx.asm` | 247 | Low-speed USB packet TX | 2 →UO0 D+, →UO1 D− | — | ? | External USB line interface · UO1 disabled, pair drive and idle bias missing | USB card |
| `can_2a.asm` | 253 | CAN 2.0A TX/RX | 2 →UO0 TXD, ←UI0 RXD | UO status shares TXD | CAN | CAN · UI0 absent, needs CANH/L pair | CAN card |
| `onewire_master.asm` | 252 | 1-Wire reset, ROM and scratchpad | 1 ↔UIO3 DQ OD | UO bytes/status | T/1W | Drain · DQ fits, check pulls and power | Terminals |
| `modbus_rtu.asm` | 236 | Modbus RTU server | 3 ←UI1 RX, →UO0 TX, →UO1 DE | — | 485 | RS-485 · DE disabled, needs A/B pair | RS-485 card |
| `dmx512_tx.asm` | 90 | DMX512 break and slots | 1 →UO0 TX | — | 485 | RS-485 · fixed send, DMX pair and isolation review | RS-485 card |
| `dmx512_rx.asm` | 158 | DMX512 channels 1–3 | 1 ←UI1 RX | UO byte, UIO5–7 strobes | 485 | RS-485 · fixed receive, DMX pair and custom capture | RS-485 card |
| `dali_master.asm` | 230 | DALI level and query | 2 →UIO0 TX, ←UIO1 RX | UO reply | DALI | Field · RX direction wrong, isolated two-wire sink/sense | Two-wire bus card |
| `midi_tx.asm` | 108 | MIDI serial messages | 1 →UO0 TX | — | L/? | Optical · needs current-loop output to isolated input | MIDI card |
| `nec_ir.asm` | 164 | NEC IR carrier bursts | 1 →UO7 TX | — | ? | Optical · UO7 absent, needs emitter driver | External |
| `nec_ir_rx.asm` | 139 | NEC IR envelope | 1 ←UI4 RX | UO address/command | L/? | Optical · needs demodulator, trigger would expose UO2 | External |
| `i2s_tx.asm` | 256 | I²S stereo TX | 3 →UO5 WS, →UO6 BCLK, →UO7 SD | — | ? | Audio · all three absent, needs digital codec input | Pmod |
| `jtag_probe.asm` | 128 | JTAG IDCODE and BYPASS | 4 →UIO0 TMS, →UIO1 TDI, ←UIO2 TDO, →UIO3 TCK | UO2 samples | L | First · JTAG directions match | Arm debug |
| `eth_10bt_p.asm` | 216 | 10BASE-T TX engine 0 | 1 →UO0 TD+ | — | ? | Line · requires N, clock and magnetics | RJ45 |
| `eth_10bt_n.asm` | 209 | 10BASE-T TX engine 1 | 1 →UIO0 TD− | — | ? | Line · requires P, clock and magnetics | RJ45 |

## Sensors and buses

| Program | Words | Operation | Lines at emulator | Extra outputs | V | Path and reason | Port |
|---|---:|---|---|---|---|---|---|
| `lin` | **333 ×** | LIN commander frame | 1 →UO0 TX | — | LIN | Field · needs single-wire LIN driver and commander pull-up | Terminals |
| `sent` | 133 | SENT fast channel | 1 →UO0 pulses | — | L/? | Logic · check sensor output stage and receiver thresholds | Terminals |
| `dshot600` | 96 | DShot600 stop command | 1 →UO0 TX | — | L/? | Logic · verify ESC input, no telemetry return | Header |
| `spdif` | **693 ×** | S/PDIF diagnostic frames | 1 →UO0 biphase | — | L/? | Audio · needs coax driver or optical transmitter | External |
| `wiegand26` | **453 ×** | Wiegand 26-bit send | 2 →UIO0 D0, →UIO1 D1, both OD | — | ? | Drain · neither output can release | Terminals |
| `wiegand34` | **598 ×** | Wiegand 34-bit send | 2 →UIO0 D0, →UIO1 D1, both OD | — | ? | Drain · neither output can release | Terminals |
| `iso7816` | 58 | ISO 7816 card ATR | 1 →UIO0 I/O OD | — | ? | Drain · no release path, needs card interface | External |
| `rc5` | 227 | RC-5 IR bursts | 1 →UO0 TX | — | L/? | Optical · needs emitter driver | External |
| `ft12` | **616 ×** | FT1.2 link frame | 1 →UO0 TX | — | L/? | Serial · select physical port and driver | Two-wire bus card |
| `lin_sync` | 177 | LIN sync and ID reader | 1 ←UIO0 RX | UO count/ID | LIN | Field · missing LIN receiver and input setup | Terminals |
| `quadrature` | 77 | Encoder count | 2 ←UI0 A, ←UI1 B | UO count, UIO0 fault | ? | Logic · UI0 absent, condition encoder outputs | Header |
| `mdio` | 238 | Clause 22 PHY read | 2 →UIO1 MDC, ↔UIO0 MDIO | UO bytes | ? | Logic · UIO0 cannot turn around, check PHY bias | Header |
| `ssi` | 183 | SSI position read | 2 →UIO1 CLK, ←UIO0 DATA | UO bytes | ? | Serial · wrong RX direction, differential option needs two pairs | RS-485 card |
| `biss_c` | **399 ×** | BiSS-C position read | 2 →UIO1 MA, ←UIO0 SLO | UO bytes/status | ? | Serial · wrong RX direction, differential clock and data pairs | RS-485 card |
| `hub75` | 185 | HUB75 bit-plane scan | 13 →UO0–5 RGB, →UO6 CLK, →UO7 LAT, →UIO0–3 A–D, →UIO4 nOE | — | ? | Wide · UO3–7 absent, grouped enables | Blank card |
| `sd_1bit` | **704 ×** | SD selected-card block check | 3 →UIO2 CLK, ↔UIO1 CMD, ←UIO0 DAT0 | UO status | ? | Logic · no CMD turnaround or DAT0 setup | Header |
| `adb` | 216 | Apple Desktop Bus Talk | 1 ↔UIO0 bus OD | UO bytes | ? | Drain · no release/readback | Header |
| `dht22` | 130 | DHT22 sample and checksum | 1 ↔UIO0 bus OD | UO bytes/status | ? | Drain · no release/readback | Terminals |

## Instruments

| Program | Words | Operation | Lines at emulator | Extra outputs | V | Path and reason | Port |
|---|---:|---|---|---|---|---|---|
| `gpib` | 117 | GPIB addressed talker | 12 →UO0–7 DIO1–8, ←UI0 NRFD, ←UI1 NDAC, →UIO0 DAV OD, →UIO1 EOI OD | — | 488 | GPIB · UI0 and UO3–7 absent, no OD on handshake | GPIB card |
| `hpil` | 231 | HP-IL two frames | 2 →UO0 positive, →UO1 negative | — | ? | Line · UO1 disabled, three-level loop driver | External |
| `digimatic` | 71 | Digimatic d1 reading | 3 ←UI0 CK, ←UI1 DATA, →UIO0 REQ OD | UO0–3 nibble, UO7 valid | ? | Drain · UI0 absent, no REQ release | Header |
| `spacewire` | 25 | SpaceWire startup NULLs | 2 →UO0 data, →UO1 strobe | — | ? | Serial · UO1 disabled, needs two LVDS pairs | External |
| `caliper` | 66 | 48-bit caliper read | 2 ←UI0 clock, ←UI1 data | UO0–3 nibble, UO7 valid | ? | Logic · UI0 absent, check low-voltage inputs | Header |
| `camac` | 52 | CAMAC fixed low-byte reads | 12 →UO0–3 B/N1/S1/S2, ←UI0–7 R1–8 | UIO byte | ? | Wide · UI7 lock-out, missing pins, needs crate interface | External |
| `nim` | 14 | NIM pulse overlap | 3 ←UI0–1 pulses, →UO0 gate | — | ? | External NIM receivers and gate converter · UI0 absent | External |
| `sdi12` | 185 | SDI-12 measurement request | 2 →UO0 inverted data, →UO1 enable | — | ? | Serial · UO1 disabled, needs one releasable data line | Terminals |
| `hart` | **282 ×** | HART ID query | 2 →UO0 data, →UO1 enable | — | ? | External FSK modem and loop coupling · UO1 disabled | External |
| `nmea0183` | **991 ×** | NMEA heading sentence | 2 →UO0 data, →UO1 enable | — | ? | Serial · UO1 disabled, differential talker pair | RS-485 card |
| `camera` | 43 | Camera contact sequence | 3 ←UI0 trigger, →UO0 focus, →UO1 shutter | — | ? | Optical · UI0 absent, two isolated closures | External |
| `irig_b` | 43 | IRIG-B DC pulse decoder | 1 ←UI0 pulse | UO0–1 symbol, UO7 valid | ? | Logic · UI0 absent, needs conditioned pulses | Header |
| `irig_a` | 40 | IRIG-A DC pulse decoder | 1 ←UI0 pulse | UO0–1 symbol, UO7 valid | ? | Logic · UI0 absent, needs conditioned pulses | Header |
| `ltc` | **967 ×** | SMPTE LTC timecode word | 1 →UO0 biphase | — | L/? | Audio · needs output level control | Audio card |
| `endat` | 63 | EnDat position request | 3 →UO0 clock, →UO1 data, →UO2 enable | — | ? | Serial · UO1 disabled, two pairs with data release, no reply read | RS-485 card |
| `teds` | 243 | TEDS DS2430A register read | 1 ↔UIO0 bus OD | UO0 data, UO7 valid | TEDS | Drain · no release/readback, digital interface only | Terminals |

## Measurement

| Program | Words | Operation | Lines at emulator | Extra outputs | V | Path and reason | Port |
|---|---:|---|---|---|---|---|---|
| `photon` | 12 | Detector pulse count | 1 ←UIO0 pulse | UO count | ? | Logic · RX setup missing, conditioned detector only | Header |
| `coincidence` | 12 | Overlap count | 2 ←UIO0–1 pulses | UO count | ? | Logic · both RX paths disabled | Header |
| `reciprocal` | 34 | Period stamps | 1 ←UIO0 pulse | UO bytes, UIO6–7 strobes | ? | Logic · RX setup and dual-strobe capture missing | Header |
| `pulse_width` | 31 | Width stamps | 1 ←UIO0 pulse | UO bytes, UIO6–7 strobes | ? | Logic · RX setup and dual-strobe capture missing | Header |
| `interval` | 32 | Interval stamps | 2 ←UIO0 start, ←UIO1 stop | UO bytes, UIO6–7 strobes | ? | Logic · RX setup and dual-strobe capture missing | Header |
| `delay` | 11 | Triggered one-shot | 2 ←UIO0 trigger, →UO0 pulse | — | ? | Logic · RX setup missing | Header |
| `pulse_train` | 8 | Periodic logic pulses | 1 →UO0 pulse | — | L/? | Logic · TX route fits, verify load and clock | Header |
| `quad_decode` | 73 | Quadrature count | 2 ←UIO0 A, ←UIO1 B | UO count | ? | Logic · both RX paths disabled | Header |
| `geiger` | 13 | Digital pulse count with holdoff | 1 ←UIO0 pulse | UO count | ? | External detector logic · RX setup missing | External |
| `laser_sync` | 11 | Gated timing pulse | 3 ←UIO0 trigger, ←UIO1 gate, →UO0 sync | — | ? | External trigger simulator · RX setup missing | External |
| `lock_in` | 13 | Quadrature reference | 2 →UO0 I, →UO1 Q | — | ? | Logic · UO1 disabled | Header |
| `spi_monitor` | 139 | Passive SPI mode 0 MOSI read | 3 ←UIO0 SCK, ←UIO1 MOSI, ←UIO2 CS | UO bytes | ? | Logic · SPI mode would drive two inputs | Header |
| `manchester` | 64 | Manchester prefix read | 1 ←UIO0 signal | UO prefix | ? | Logic · RX setup missing | Header |
| `divider` | 14 | Divide input by four | 2 ←UIO0 clock, →UO0 divided | UO1–6 upper count bits | ? | Logic · RX setup missing | Header |

## Controllers

| Program | Words | Operation | Lines at emulator | Extra outputs | V | Path and reason | Port |
|---|---:|---|---|---|---|---|---|
| `atari_joystick` | 6 | Atari contact scan | 5 ←UIO0–4 directions/fire | UO0–4 pressed | ? | Logic · needs contact bias and five receivers | Header |
| `atari_paddles` | 30 | Atari RC timing | 3 →UO7 discharge, ←UI0–1 comparators | UO0–1 levels, UIO ticks | ? | External RC and comparators · UO7 and UI0 absent | External |
| `nes` | 39 | NES eight-bit scan | 3 →UO0 clock, →UO1 latch, ←UI0 data | UIO byte, UO2 valid | ? | Logic · UI0 absent | Header |
| `snes` | 63 | SNES sixteen-bit scan | 3 →UO0 clock, →UO1 latch, ←UI0 data | UIO bytes, UO2 valid | ? | Logic · UI0 absent | Header |
| `n64_joybus` | 115 | Joybus status poll | 1 ↔UIO0 bus OD | UO bytes, UIO1 valid | ? | Drain · no release/readback | Header |
| `gamecube` | 251 | GameCube poll | 1 ↔UIO0 bus OD | UO bytes, UIO1 valid | ? | Drain · no release/readback | Header |
| `genesis3` | 35 | Three-button bank scan | 7 →UO0 select, ←UI0–5 data | UIO0–5 pressed, UO7 valid | ? | Wide · UI0/3/5 absent | Header |
| `genesis6` | 119 | Six-button phase scan | 7 →UO0 select, ←UI0–5 data | UIO0–5 banks, UO7 valid | ? | Wide · UI0/3/5 absent | Header |
| `saturn` | 63 | Saturn nibble scan | 6 →UO0–1 selects, ←UI0–3 data | UIO0–3 pressed, UO7 valid | ? | Wide · UI0/3 absent | Header |
| `dreamcast_maple` | **302 ×** | Maple device request | 2 →UO0 SDCKA, →UO1 SDCKB | — | ? | Serial · needs two-line driver, UO1 disabled | External |
| `playstation` | **603 ×** | Digital pad poll | 5 →UO0–2 CLK/CMD/ATT, ←UI7 DAT, ←UI0 ACK | UIO bytes, UO3 valid | ? | Unsupported · UI7 lock-out, UI0 absent | Unsupported |
| `gameboy` | 192 | Link Cable byte | 3 →UO0 clock, →UO1 TX, ←UI0 RX | UIO byte | ? | Logic · UI0 absent | Header |
| `gameboy_color` | 96 | Fast link byte | 3 →UO0 clock, →UO1 TX, ←UI0 RX | UIO byte | ? | Logic · UI0 absent | Header |
| `pc_engine` | 41 | Pad nibble scan | 6 →UO0 SEL, →UO1 CLR, ←UI0–3 data | UIO0–3 pressed, UO7 valid | ? | Wide · UI0/3 absent | Header |
| `neo_geo` | 18 | AES contact scan | 10 ←UI0–7 directions/buttons, ←UIO0–1 start/select | UO and UIO4–5 pressed | ? | Wide · UI7 lock-out, missing inputs and contact bias | Unsupported |
| `wii_nunchuk` | 254 | I2C report read | 2 ↔UIO0 SDA OD, →UIO1 SCL OD | UO bytes | ? | Drain · wrong pair for switch, no stretch handling | Qwiic |
| `amiga_mouse` | 75 | Mouse motion and clicks | 6 →UO0–3 axes, →UO4–5 buttons | — | ? | Wide · UO3–5 absent, adapt contact outputs | Header |
| `atari_st_mouse` | 75 | Mouse motion and clicks | 6 →UO0–3 axes, →UO4–5 buttons | — | ? | Wide · UO3–5 absent, adapt contact outputs | Header |
| `pc_gameport` | 30 | Gameport RC timing | 5 →UO7 trigger, ←UI0–3 timers | UO0–3 levels, UIO ticks | ? | External one-shots · UO7 and UI0/3 absent | External |
| `three_do` | 99 | 3DO two-pad scan | 2 →UO0 clock, ←UI0 data | UIO bytes, UO2 valid | ? | Logic · UI0 absent | Header |

## Keyboards and serial peripherals

| Program | Words | Operation | Lines at emulator | Extra outputs | V | Path and reason | Port |
|---|---:|---|---|---|---|---|---|
| `commodore_iec` | 157 | Addressed IEC listener | 2 ←UIO0 CLK, ↔UIO7 DATA OD | UO byte, UIO1–2 EOI/valid | ? | Drain · grouped DATA cannot release/read back | Header |
| `ibm_xt` | 152 | XT scan code | 2 ←UIO0 clock, ←UIO7 data | UO code, UIO1–2 valid/error | ? | Logic · missing RX setup, check pulls | PS/2 card |
| `ibm_at` | **425 ×** | AT command and reply | 2 ↔UIO0 clock, ↔UIO7 data, both OD | UO reply, UIO1–2 valid/error | ? | Drain · neither pin on switch | PS/2 card |
| `sun_type4` | 160 | Inverted reset exchange | 2 →UO0 TX, ←UI7 RX | UIO bytes, UO1–2 valid/error | ? | Unsupported · UI7 lock-out | Unsupported |
| `lk201` | 208 | LK201 lamp command | 5 ←UI0–3 mask, →UO0 TX | UO1 done | ? | Serial · UI0/3 absent, needs RS-423 driver | External |
| `amiga_keyboard` | 147 | Key decode and ACK | 2 ←UIO7 clock, ↔UIO0 data OD | UO code, UIO1 valid | ? | Drain · no data release/readback | Header |
| `mac_m0110` | 214 | M0110 model query | 2 ←UIO7 clock, ↔UIO0 data OD | UO model, UIO1 valid | ? | Drain · no data release/readback | Header |

## Parallel and terminal links

| Program | Words | Operation | Lines at emulator | Extra outputs | V | Path and reason | Port |
|---|---:|---|---|---|---|---|---|
| `centronics` | 78 | Centronics print | 11 →UO0–7 data, ←UI0 BUSY, ←UI1 nACK, →UIO0 nSTROBE OD | — | ? | Wide · UI0 and UO3–7 absent, needs OD strobe | Header |
| `epp` | 51 | IEEE 1284 address write and data read | 12 ↔UIO0–7 data, ←UI0 WAIT, →UO0–2 nWrite/nAddrStrobe/nDataStrobe | UO4–7 nibbles, UO3 valid | ? | Wide · UI0 absent, needs byte turnaround | Blank card |
| `ti_link` | 98 | Calculator DBus send | 2 ↔UIO0 tip, ↔UIO1 ring, both OD | UO0 done | ? | Drain · neither pin on switch | Header |
| `ibm3270` | 111 | 3270 response | 2 →UO0 biphase, →UO1 enable | — | ? | Line · UO1 disabled, needs coax transceiver | External |
| `ibm5250` | 120 | 5250 poll | 2 →UO0 biphase, →UO1 enable | — | ? | Line · UO1 disabled, needs twinax transceiver | External |

## Storage and peripherals

| Program | Words | Operation | Lines at emulator | Extra outputs | V | Path and reason | Port |
|---|---:|---|---|---|---|---|---|
| `disk_ii` | **363 ×** | Disk II GCR data field | 1 →UO0 flux polarity | — | L/? | External write channel · logic waveform only | External |
| `c1541` | **945 ×** | 1541 GCR header | 3 ←UI0–1 zone, →UO0 flux polarity | — | ? | External write channel · UI0 absent | External |
| `mfm` | 184 | MFM aligned pulse read | 1 ←UI0 read pulses | UO byte, UIO0 strobe | ? | External read channel · UI0 absent | External |
| `fm` | **423 ×** | FM sector header | 1 →UO0 flux polarity | — | L/? | External write channel · logic waveform only | External |
| `hp_ir` | **886 ×** | HP printer character bursts | 1 →UO0 IR TX | — | L/? | Optical · needs emitter driver | External |
| `ibutton` | 178 | DS1920 Read ROM | 1 ↔UIO0 bus OD | UO bytes/status | Button | Drain · no release/readback | Terminals |

## Telegraphy and time

| Program | Words | Operation | Lines at emulator | Extra outputs | V | Path and reason | Port |
|---|---:|---|---|---|---|---|---|
| `morse` | 216 | International Morse keying | 1 →UO0 envelope | — | L/? | External keying simulator · logic input only | External |
| `american_morse` | 41 | Landline Morse symbols | 1 →UO0 envelope | — | L/? | External telegraph simulator · no loop drive | External |
| `ita2` | 77 | ITA2 character | 1 →UO0 envelope | — | L/? | External teleprinter simulator · no loop drive | External |
| `rtty` | 78 | RTTY character | 1 →UO0 envelope | — | L/? | External decoder · logic input only | External |
| `bell103` | **273 ×** | Bell 103 FSK symbols | 1 →UO0 crossings | — | L/? | Audio · needs filtering and level control | Audio card |
| `bell202` | 95 | Bell 202 FSK symbols | 1 →UO0 crossings | — | L/? | Audio · needs filtering and level control | Audio card |
| `caller_id` | **299 ×** | Bell 202 seizure prefix | 1 →UO0 crossings | — | L/? | External modem simulator · no telephone interface | External |
| `kansas` | **302 ×** | Kansas City tape symbols | 1 →UO0 crossings | — | L/? | Audio · needs tape level matching | Audio card |
| `bbc_tape` | 111 | BBC cassette symbols | 1 →UO0 crossings | — | L/? | Audio · needs tape level matching | Audio card |
| `spectrum` | 197 | Spectrum pilot and byte | 1 →UO0 pulses | — | L/? | Audio · needs tape level matching | Audio card |
| `datasette` | **374 ×** | Datasette marker and byte | 1 →UO0 pulses | — | L/? | Logic · verify deck input and polarity | Audio card |
| `wwvb` | 30 | WWVB reduction marker | 1 →UO0 envelope | — | L/? | External time decoder · logic input only | External |
| `dcf77` | 30 | DCF77 one symbol | 1 →UO0 envelope | — | L/? | External time decoder · logic input only | External |
| `msf` | 29 | MSF minute marker | 1 →UO0 envelope | — | L/? | External time decoder · logic input only | External |
| `pocsag` | 211 | POCSAG preamble and sync | 1 →UO0 bits | — | L/? | External paging decoder · logic input only | External |
| `ax25` | **919 ×** | AX.25 UI frame | 1 →UO0 NRZI | — | L/? | External packet decoder · logic input only | External |
| `rotary` | 63 | Rotary digit pulses | 1 →UO0 envelope | — | L/? | External dialing simulator · no telephone interface | External |
| `card` | 18 | Hollerith columns | 13 ←UI0–7 rows, ←UIO0–3 rows, ←UIO7 strobe | UO bytes | ? | Wide · UI7 lock-out, needs conditioned reader | Unsupported |
| `paper` | 14 | Paper tape bytes | 9 ←UI0–7 data, ←UIO7 sprocket | UO bytes | ? | Wide · UI7 lock-out, needs conditioned reader | Unsupported |

## Industrial

| Program | Words | Operation | Lines at emulator | Extra outputs | V | Path and reason | Port |
|---|---:|---|---|---|---|---|---|
| `track2` | **522 ×** | Synthetic ABA clock/data | 2 →UO0 inverted data, →UO1 strobe | — | ? | Logic · UO1 disabled, verify reader bias | Header |
| `aiken` | 111 | F2F encoded byte | 1 →UO0 transitions | — | L/? | External decoder · no magnetic head drive | External |
| `x10` | **494 ×** | X10 synthetic timing gate | 1 →UO0 gate | — | L/? | External test simulator · logic input only | External |
| `knx` | 70 | KNX TP1 octet | 1 →UO0 pulses | — | L/? | Field · needs powered twisted-pair transceiver | Two-wire bus card |
| `bacnet` | **299 ×** | BACnet MS/TP token | 1 →UO0 TX | — | 485 | RS-485 · A/B driver and enable timing missing | RS-485 card |
| `profibus` | 143 | PROFIBUS PA preamble and delimiter | 1 →UO0 Manchester | — | L/? | Field · needs powered pair coupler | External |
| `io_link` | 38 | IO-Link COM3 request | 1 →UO0 TX | — | L/? | Field · needs master C/Q driver | Terminals |
| `mbus` | 223 | M-Bus short frame | 1 →UO0 TX | — | L/? | Field · needs two-wire master voltage modulation | Two-wire bus card |
| `opentherm` | **567 ×** | OpenTherm read request | 1 →UO0 Manchester | — | L/? | Field · needs two-wire boiler interface | External |
| `ebus` | 74 | eBUS SYN symbol | 1 →UO0 TX | — | L/? | Field · needs two-wire sink and bias | Terminals |
| `microlan` | 119 | MicroLAN presence and Skip ROM | 1 ↔UIO0 bus OD | UO status | ? | Drain · no release/readback, device unspecified | Terminals |
| `psi5` | 60 | PSI5 sensor word | 1 →UO0 TX | — | L/? | Field · needs current modulation on sensor pair | External |
| `vpw` | **455 ×** | J1850 VPW request | 1 →UO0 TX | — | L/? | Field · single-wire pulse driver missing | External |
| `pwm` | **499 ×** | J1850 PWM request | 1 →UO0 TX | — | L/? | Field · differential pulse driver missing | External |
| `kline` | **275 ×** | ISO 9141-2 request | 1 →UO0 TX | — | L/? | Field · K-line driver and bias missing | Terminals |

## Voltage references

Read these together with the row's path. Device ratings apply only under the cited test conditions.
The grounds, supplies, cable, power sequencing and protection of a completed module still need review.
Device-side voltages must stay on that side of the converter.

### First-board logic

**L** follows the target supply at J3 pin 1, less the [F2 drop](parts.md#voltage-drop-across-f2)
on the send side. The receiver runs from the [nominal 3.3 V logic rail](daughterboard.md#contacts).
At 1.8, 3.3 and 5 V the buffer's recommended source/sink magnitudes are 3, 8 and 16 mA respectively.
These are pin limits before the [220 Ω series resistors](../hardware/exact_nets.txt).
For instance 3 mA costs 0.66 V across one resistor alone. Check VOH and VOL at load against the
peer's VIH and VIL in both directions. For the 3–3.6 V receiver supply use 1.35 V minimum high and
0.75 V maximum low over the full temperature range. The buffer's recommended input range is
0–5.5 V, but its disabled output is specified only to its supply. See
[TI SN74LV4T125 Rev C, §§6.3 and 6.5, pp5–6](https://www.ti.com/lit/ds/symlink/sn74lv4t125.pdf#page=5)
and [off-state constraints](parts.md#how-a-line-works). No external termination is assumed here.

**T** adds the PCA9306 on UIO2/3. Its bus pins allow 0–5.5 V, and translation needs VREF1 at
least 1.2 V and VREF2 at least 0.6 V above VREF1. See
[TI PCA9306 Rev O, §§6.3 and 6.5, pp5–6](https://www.ti.com/lit/ds/symlink/pca9306.pdf#page=5).
Tracking the lower rail is a design assumption. The [circuit](../hardware/generate_schematics.py)
has 221 Ω series, 2.2 kΩ emulator pulls via diodes and 2.49 kΩ target pulls enabled together by
SEL_TW and OUT_EN. SWD adds 5.6 kΩ on the emulator side of UIO3. Neither the target pulls nor
the two switch channels can be selected individually. See [net values](../hardware/exact_nets.txt)
and the [switch simulation](parts.md#two-way-path-simulation).

For I2C, include target-board pulls in parallel on their own side. Sum the currents through the
switch and local pulls at the allowed low level. A second 2.7 kΩ to 5 V alone adds about 1.70 mA
at 0.4 V. The Standard/Fast reference above 2 V is 0.4 V at 3 mA. At or below 2 V check the
actual part (Fast-mode reference 0.2 × VCC at 2 mA). Check rise time as well, especially the
300 ns Fast-mode limit. See [TI SLVA689A, §2, equations 1 and 6 and Table 2-1, p3](https://www.ti.com/lit/an/slva689a/slva689a.pdf#page=3).
The simple RC calculation is for a single bus section. Recheck both sides with the switch model.

Since [#71](https://github.com/2AMLogic/workbench-io/issues/71) an I2C run no longer uses that path. Relays move both lines to a
[separate branch](i2c-pullups.md) with a TCA9517A repeater, and before any transaction the controller measures the target's supply
and the pull on each line with the probes, then commits **off**, **weak** (2.32 kΩ) or **strong** (1.82 kΩ) for SCL and SDA
independently, or refuses. `status` reports the setting for each line as `pulls=scl:<setting>,sda:<setting>`. The
[voltage and resistance ranges per setting and the current bounds](parts.md#selectable-i2c-pull-ups) are in parts.md. A line held
low is refused as `i2c_scl` or `i2c_sda`; a pull that allows no safe setting as `i2c_unsupported`; a supply below 1.71 V or
disagreeing with `VT_SENSE` as `i2c_supply`, as is a supply that leaves the safe range during a run; a board without calibration as `i2c_calibration`; and a sensing bus, expander or latch fault as `i2c_sense`. Nothing is committed on a
refusal, and the other buses are not affected. Calculation and simulation only: the branch is not routed or built.

### Specific targets and candidate transceivers

| V | Boundary and evidence | Constraint on a proposed design |
|---|---|---|
| LED | [Worldsemi WS2812B, unversioned, absolute ratings and electrical characteristics pp2–3](https://cdn-shop.adafruit.com/datasheets/WS2812B.pdf#page=2) | At an assumed 5 V, DIN high ≥3.5 V and low ≤1.5 V (0.7/0.3 × VDD). Use a level driver. The 4.5–5.5 V test span crosses the stated 5.3 V absolute ceiling. Withhold a supply range until the exact revision is known |
| 1W | [DS18B20 Rev 6, DC table p2, power p7, command notes p12](https://www.analog.com/media/en/technical-documentation/data-sheets/ds18b20.pdf#page=2) | Local supply 3–5.5 V, pull-up rail 3 V to VDD, sink 4 mA at 0.4 V. Check the [image's assumed 4.7 kΩ](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/asm/onewire_master.asm#L8-L25) against both fitted pulls. Polling during conversion requires local power. No parasite-power strong pull-up on this board |
| Button | [DS1920 Rev 8/09, DC conditions and characteristics p19, interface AC p20](https://www.analog.com/media/en/technical-documentation/data-sheets/ds1920.pdf#page=19) | I/O pull-up 2.8–6 V for ROM access. VOL ≤0.4 V at 4 mA under the DC table's narrower 4.3–6 V conditions. Check cable rise and selected pull separately |
| TEDS | [DS2430A Rev 3/26, electrical characteristics pp16–17, notes 2–3](https://www.analog.com/media/en/technical-documentation/data-sheets/ds2430a.pdf#page=16) | Pull-up 2.8–5.25 V and 0.3–2.2 kΩ subject to recovery time and load. VOL ≤0.4 V at 4 mA. Check the actual sensor interface and sink budget |
| CAN | [TI TCAN1042HV Rev D, §§7.4, 7.7 pp8–11 and §10.2.2.1 p27](https://www.ti.com/lit/ds/symlink/tcan1042h.pdf#page=8) | VCC 4.5–5.5 V, VIO 3–5.5 V. Normal receiver common mode ±30 V. Dominant differential 1.5–3 V at 50–65 Ω under the table conditions. Terminate a 120 Ω trunk at both ends only. At 60 Ω that swing implies 25–50 mA |
| 485 | [TI THVD1450 Rev E, §§7.4, 7.7 pp9–10 and Fig 31 p22](https://www.ti.com/lit/ds/symlink/thvd1450.pdf#page=9) | VCC 3–5.5 V. Bus terminal inputs −15 to +15 V. Differential drive 1.5–3.5 V at the 54 Ω test load. Respect the recommended ±60 mA driver current. Match both ends to the cable impedance. Check bias, loading, isolation and the particular DMX or RS-485 network before choosing termination |
| LIN | [TI TLIN1029-Q1 Rev F, §§7.5–7.6 pp6–7, Figs 9-1 and 10-1 pp22,27](https://www.ti.com/lit/ds/symlink/tlin1029-q1.pdf#page=6) | VSUP 4–36 V. Receiver dominant ≤0.4 × VSUP and recessive ≥0.6 × VSUP. Commander adds 1 kΩ and series diode to VSUP. Check dissipation, the RXD open-drain pull (1.5 mA at 0.4 V) and fault protection |
| DALI | [Microchip DS90003200A, §1.2, Fig 1-2 pp4–5](https://ww1.microchip.com/downloads/aemDocuments/documents/OTH/ApplicationNotes/ApplicationNotes/90003200A.pdf#page=4) | Control device low 0–4.5 V and high 10–22.5 V. Budget for a bus current limit up to 250 mA and 2 mA maximum unit consumption. Require an isolated interface and a separately supplied bus |
| 488 | [GPIB transceivers below](#gpib) | Candidate supply 4.75–5.25 V, bus low ≤0.5 V at 48 mA. Check terminal logic levels and direction interlocks |

**Missing evidence for ? rows.** There is no supported target range until the following is established
for the named endpoint. Use the same checks on any proposed replacement for a cited part.

- **Logic, Wide and unsupported ports** need the actual peer's supply, input thresholds, output levels
  under load, contact bias, fan-out, cable capacitance and timing. A logic waveform on UO0 gives no
  rating for a motor controller, detector or instrument.
- **Drain** also needs the peer's existing pull-ups and sink rating, allowable low level, rise time
  and any bus-power requirement. In particular the PS/2 host and cable are unspecified.
- **Serial, Field and Line** need the selected driver and receiver, polarity, bus swing and common mode,
  cable impedance, bias, termination, transients and isolation requirements for that physical port.
- **Optical, Audio and external equipment** need the exact logic input or output specification plus
  any loop or emitter current, isolation rating, codec levels, coupling and load. No optical power,
  analog, telephone, radio or mains interface is rated by these examples.

## Card designs

[Numbered M1 and M2](cards/README.md) · [Power and limits](cards/power.md) · [Unbuilt test plans](cards/bench.md)

These are next-board designs only. Keep the pin directions and results in the inventory
above. They describe emulator **pads**, even when the [router](cards/README.md#route-before-numbering)
remaps them. Of 28 programs naming cards, nine exceed the per-engine limit. The table
lists those nine with their word counts. Use the pinned inventory `c018ba5` for these
maps. The separate first-board RTL test pin in `firmware/emulator.sha` remains `8095fec`.

| Design | Image limits and independent equipment |
|---|---|
| [CAN card](cards/can.md) | Isolated CAN peer and arbitration fixture. Standard data demo only |
| [RS-485 card](cards/rs485.md) | Modbus master, DMX source and decoder or differential encoder fixture. Reject bacnet 299, biss_c 399 and nmea0183 991. No EnDat reply |
| [PS/2 card](cards/ps2.md) | Host and keyboard fixtures with checked pulls. Reject ibm_at 425 |
| [USB card](cards/usb.md) | Passive packet analyzer and bench load only |
| [MIDI card](cards/midi.md) | Isolated MIDI input and decoder |
| [Audio card](cards/audio.md) | Scope and decoder, no line interface. Reject bell103 273, kansas 302, datasette 374 and ltc 967 |
| [RS-232 card](cards/rs232.md) | Alternative for all six UART Header rows, one direction per run. Use an RS-232 peer. Reject 1 Mbaud with the selected driver |
| [Two-wire bus card](cards/two-wire.md) | Separately powered isolated fixtures, DALI gear first. FT1.2 uses an isolated RS-485 pair, reject ft12 616 |
| [GPIB card](cards/gpib.md) | Addressed talker needs a listener. Receive needs a new image |
| [Blank card](cards/blank.md) | Verified EPP peripheral or HUB75 panel fixture. No raw bypass |

LIN, K-line and IO-Link on Terminals need [external physical interfaces](cards/field.md).
No field voltages on logic contacts. Leave LK201 on external RS-423 and S/PDIF on
external coax or optical equipment. No first-board status changes.

## Module connector

For [#63](https://github.com/2AMLogic/workbench-io/issues/63) I recommend **all 24 signals** on the
emulator side of the translators, plus separate setup and safety lines. J3 and J4 lose UI0/3/5/6/7
and UO3–7, and even their eight UIO lines cannot all reverse. A passive header adapter cannot
recover either capability.

The following 48-position sizing exercise is superseded by the
[60 + 24 mating views](cards/README.md#mating-faces). Signal integrity, connector current,
supply capacity and pin placement have not been qualified.

| Positions | Proposed use |
|---:|---|
| 24 | UI0–7, UO0–7, UIO0–7 with independent isolation |
| 12 | Interleaved ground returns |
| 3 | Two nominal 3.3 V module power contacts and target sense. Budget any additional supply separately |
| 2 | Setup bus for ID, capabilities and static configuration |
| 4 | Clock, reset, hardware output permission and module-ready feedback |
| 3 | Key and reserves |

Keep the [safety rules](concept.md#safety-rules) in hardware. Unknown ID, reset, loading, lost
permission, missing supply or invalid target sense must leave the module disconnected. Default to self-power. Only PS/2 and USB may use the
[separate target branch](cards/power.md#target-branch) among cards. Isolate the controller's loading and strap drivers before enabling module inputs.
UI7 currently clears the [output latch](parts.md#the-lock-out) when high. Routing it to a connector
does **not** free it for data. Any future use needs separate, verified load-state interlocking.
Allow for UO3 light traffic and UIO7 capture. There are no spare [controller pins](parts.md#controller-pins)
for this proposal today.

The 24 pins do not carry separate UIO output enables. Use a qualified transparent path for OD,
or explicit direction controls and local logic for transceivers. A slow setup bus cannot schedule
mid-byte reversals. Require break-before-make timing and safe idle states before arming.

### GPIB

The [example talker](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/examples/protocols/instruments.py#L10-L44)
assumes addressing is complete. It sends a query and line feed and waits for the listener. Its
**12 signals** are eight active-low data outputs on UO0–7, two inputs on UI0/1 (NRFD/NDAC)
and two OD outputs on UIO0/1 (DAV/EOI). Even with both headers, UI0 and UO3–7 are absent.
The module must translate low/release into defined transceiver input levels, including local bias
for DAV/EOI, and put only the addressed talker on the bus. The local pull values still need a
sink-current and timing check.

Use the [card map](cards/gpib.md) for this talker. Its listener proposal uses a new
image with UI0–7 as data, UIO2/3 as DAV/EOI inputs and UIO0/1 as NRFD/NDAC outputs.
The controller example below is **a different design**.

A [complete GPIB connection](https://www.ni.com/docs/en-US/bundle/ni-488-2/page/sending-messages-across-the-gpib.html)
has 16 signal wires plus eight returns. There are eight DIO, three handshakes (DAV, NRFD, NDAC)
and five management lines (EOI, ATN, REN, IFC, SRQ). EOI is already in the 12. A controller
also has to receive data and switch roles. A **different image and module configuration** could
fit a single system controller in 21 logic signals as follows.

| Proposed pins | Role |
|---|---|
| UIO0–7 | Bidirectional DIO1–8 through an octal transceiver |
| UO0–3 and UI0–3 | Separate send and receive paths for DAV, NRFD, NDAC and EOI, locally gated onto four terminals |
| UO4–6 and UI4 | Drive ATN, REN, IFC and read SRQ |
| UO7 | Talk enable (TE). Fix direction control (DC) for a single controller. Keep static options such as pull-up mode on the module |

On transmit, drive data and DAV and sample NRFD/NDAC. On receive, release the byte first,
reverse TE with a guarded interval, sample data and DAV and drive NRFD/NDAC. Gate EOI
according to **ATN as well as TE**. The module needs level translation and independent isolation
when disarmed. TE alone selects a direction and cannot disconnect everything. This allocation
leaves UI5–7 reserved. Handing control between controllers would need another control plan.

**488 electrical budget.** Candidate [TI SN75160B Rev B, function table p1, schematic p3,
recommended and electrical tables p4](https://www.ti.com/lit/ds/symlink/sn75160b.pdf)
for data and [SN75161B Rev B, function tables p2, schematics p5, recommended and electrical
tables pp6–7](https://www.ti.com/lit/ds/symlink/sn75161b.pdf#page=2) for control use
4.75–5.25 V. Input high starts at 2 V and low ends at 0.8 V. Both specify bus VOL ≤0.5 V
at **48 mA** sink per line, well beyond the first board's recommended logic drive. Eight such
loads would mean 384 mA return current on data alone. Check package dissipation and aggregate
returns separately. The driver equivalents include nominal 1.7 kΩ through a diode to supply
and 4 kΩ to ground. Account for these distributed terminations at every node and the selected
passive/active pull-up mode. Do not add a differential end termination.

### Other wide ports

- **HUB75** uses 13 outgoing lines (six color, clock, latch, four row and blanking). It fits
  with independent output gating, a defined blanking level during reset and a panel load check.
- **Centronics** uses 11 (eight data, one OD strobe and two inputs). It fits with a separate
  strobe sink and pull-up. **EPP** uses 12 plus five result bits. The widths fit, but it needs
  interlocked byte-direction switching derived from the write/strobe sequence.
- **CAMAC**, **card**, **paper** and **Neo Geo** require all eight UI bits. Exclude them and
  the other UI7 data users while the load interlock reserves UI7. CAMAC would also need a crate
  interface. The example exercises a subset of a cycle.

## Module priorities

All names here are proposals. Preserve the first board's five logic modes as the baseline.
For each module verify inactive states, loaded levels, faults, direction changes, cable timing and
program capture before claiming support. Parts or board orders require Robb's approval.

1. **CAN and RS-485** first. Share connector, protection, isolation evaluation and switchable
   termination controls, with separate physical transceivers. Test CAN loopback during arbitration
   and keep unused UIO disconnected (the [CAN image](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/asm/can_2a.asm)
   uses direction bits as scratch). Exercise RS-485 DE turnaround with Modbus and fixed directions
   with DMX. These images fit today. BACnet also needs a loader solution.
2. **Field**, starting with higher-voltage single-wire LIN and K-line. The LIN reader fits,
   the commander and K-line examples are oversized. Reuse protection tests, with different
   bus drivers for J1850, IO-Link and the powered pairs. Keep DALI isolated.
3. **GPIB** to prove the wide connector with a short talker program before attempting controller
   turnaround. Reuse the parallel buffering work for **Wide** displays, printers and banked inputs.
4. **Logic** for independent routing, capture and peripheral timing, then **Drain** for selectable
   pulls and release sensing across more pins. **Serial** covers dedicated line drivers such as
   RS-423 and differential encoders. Choose each physical layer separately.
5. **Line** for magnetics, coax and twinax, **Optical** for infrared, isolated contacts and MIDI,
   and **Audio** for codecs and filtered signals. These need different loads, fixtures and
   measurements. Use suitable external test equipment until the electrical requirements are known.

## Checking coverage

The checker also follows the ten design links above, checks names against the port
table and matches program identifiers in code spans on the sheets to the assignments
in both directions. Use plain text for references to other programs. It checks the
RS-232 alternative for every UART even though the main table has one port column.

Run from the workbench-io root with Python 3.9 or later. `npm test` includes the first,
offline check. The first test command needs only the repository. The rest also need Git and a local emulator clone
at the inventory commit.

```sh
python3 docs/check_protocols.py
python3 docs/test_protocols.py
emulator=/path/to/sg13cmos5l-protocol-emulator
git -C "$emulator" rev-parse HEAD
head -1 docs/protocols.txt
python3 docs/check_protocols.py --emulator "$emulator"
python3 docs/test_protocols.py "$emulator"
```

[protocols.txt](protocols.txt) records the full source commit followed by source group, identifier
and word count. The offline check compares this independent list with the eight-column rows here.
It checks names, duplicates, nonempty cells, lengths, oversize marks, source links and signal counts.
It rejects reversed fixed directions and checks First rows against J3/J4 nets and the size limit.
It also reads the port names between the markers in [ports.md](ports.md) and requires every row to name one
of them, or `External` or `Unsupported`. A row with an empty port cell fails with `no port entry`, and a name that
is not in the table fails with `undefined port`. Bus settings, pin roles, timing and electrical judgments still
need human review.

`--emulator` rereads README.md (Protocols image column and Ethernet pair), counts words in
`firmware/build/*.hex` for those images and reads the keys and Words column in
`firmware/examples/protocols/TABLE.md`. It checks coverage against those inputs **and** compares
them with the snapshot. Missing lists, images or groups are errors. It never runs upstream code.

[The regression test](test_protocols.py) first verifies the complete table. Without an emulator checkout it then
empties the port cell of `uart_tx.asm` (`no port entry`), renames `RJ45` to `RJ11` (`undefined port`), removes a
row's last cell and breaks the port table's markers, and each case must exit 1 with that message. With an emulator
checkout it drops `uart_rx_9600.asm`, `eth_10bt_n.asm` and `gpib` individually and renames the upstream key
to `gpib_renamed`. Each case must exit 1 with `missing coverage` and the specific name. Removing
either source list must also exit 1 and name the file. The original checkout stays untouched.

To refresh, review a new emulator commit in a clean checkout. Run the live check to see gaps, then
`python3 docs/check_protocols.py --emulator "$emu" --refresh`. This replaces just the inventory
after validating the inputs and still returns failure for outstanding documentation gaps. Review
the diff, including changed pin assignments in the upstream sources even when names and sizes stay
the same. Update this document's rows, counts and pinned links, then repeat both checks and the
regression test. Keep [firmware/emulator.sha](../firmware/emulator.sha) separate.

## Wording for external product pages

> Workbench-io is an open-hardware instrument design for I2C, SPI, SWD, JTAG and logic-level
> UART. The digital target range of 1.8–5 V is a design goal. Controller tests are simulations.
> No board has been built or tested. CAN, RS-485 and GPIB are proposed future interfaces.
> Other emulator programs may require external equipment or remain unsupported.
> See the [program table](https://github.com/2AMLogic/workbench-io/blob/main/docs/protocols.md).
