# Contact maps

**Design only. Nothing has been built or measured.** A contact map follows one emulator program through the
[next board](next-board.md) to numbered contacts on the target connector. The eight drawn adapters and the RJ45 cover
52 programs plus six UART alternatives on RS-232. The [planned peripherals](#planned-peripherals) add 31 programs and
two alternative plugs. The [field bus proposals](planned-field.md) cover another 20 programs and two alternatives.
The [parallel bus proposals](planned-parallel.md) cover 13 programs and two alternatives.
The [USB, audio, timing and sensor maps](planned-maps.md) cover 38 programs and five alternatives.
Every program in the inventory now has an entry.

[The maps](../hardware/next-board/contact-maps.json) (written by hand) · [One row per signal](../hardware/next-board/contact-maps.csv) (generated) ·
[Check](../hardware/next-board/contact_maps.py) · [Its tests](../hardware/test_contact_maps.py)

[Results](#results) · [Planned peripherals](#planned-peripherals) · [Drawings](#what-was-found) · [Format](#format) · [Check](#check) · [Evidence](#evidence)

## Results

Each path has three separate results. None of them implies another.

- **Contacts.** Drawings are *traced* or *partial*. A planned path is *proposed* when it has a design for every signal, or *unavailable* with a named gap. Both leave the adapter planned.
- **Loader.** The program fits in 256 words, or is refused. A refused program still has a map, as a proposal.
- **Electrical.** *Not established*: no result for this path. *Blocked*: a known limit stops it. No path is qualified.

A contact such as J2.3 is contact 3 of connector J2 on that adapter. "Inverted" after a contact means that it moves against the board pin.
The first table counts planned peripheral primaries only. Waiting and refused come from the [route inventory](../hardware/next-board/routes.csv).
All their route fields remain empty. The second table includes alternatives.

<!-- maps -->
| Planned group | Primary keys | Waiting | Loader refused | Proposed | Unavailable |
|---|---|---:|---:|---:|---:|
| PC keyboard and mouse | `ps2_device`, `ibm_xt`, `ibm_at` | 2 | 1 | 3 | 0 |
| Nintendo | `nes`, `snes`, `n64_joybus`, `gamecube`, `wii_nunchuk` | 5 | 0 | 5 | 0 |
| 9-pin controllers and mice | `atari_joystick`, `atari_paddles`, `genesis3`, `genesis6`, `amiga_mouse`, `atari_st_mouse` | 6 | 0 | 6 | 0 |
| Other consoles | `saturn`, `dreamcast_maple`, `playstation`, `pc_engine`, `neo_geo`, `three_do` | 4 | 2 | 5 | 1 |
| PC game port | `pc_gameport` | 1 | 0 | 1 | 0 |
| Link cables | `gameboy`, `gameboy_color`, `ti_link` | 3 | 0 | 3 | 0 |
| Vintage keyboards | `adb`, `sun_type4`, `lk201`, `amiga_keyboard`, `mac_m0110` | 5 | 0 | 4 | 1 |
| Commodore | `commodore_iec`, `datasette` | 1 | 1 | 1 | 1 |
| Total | 31 | 27 | 4 | 28 | 3 |

The loader refuses `ibm_at` (425 words), `dreamcast_maple` (302 words), `playstation` (603 words), `datasette` (374 words).

| Program | Path | Emulator signal, header contact, target contacts | Contacts | Loader | Electrical |
|---|---|---|---|---|---|
| `uart_tx.asm` | Labelled breakout | UO0 TXD → fast 17 → J3.1, J5.4 | traced | fits | not established |
| `uart_tx.asm` | RS-232 (alternative) | UO0 TXD inverted → wide 5 → J2.3<br>high RTS → wide 9 → J2.7 | traced | fits | blocked |
| `uart_tx_115200.asm` | Labelled breakout | UO0 TXD → fast 17 → J3.1, J5.4 | traced | fits | not established |
| `uart_tx_115200.asm` | RS-232 (alternative) | UO0 TXD inverted → wide 5 → J2.3<br>high RTS → wide 9 → J2.7 | traced | fits | not established |
| `uart_tx_9600.asm` | Labelled breakout | UO0 TXD → fast 17 → J3.1, J5.4 | traced | fits | not established |
| `uart_tx_9600.asm` | RS-232 (alternative) | UO0 TXD inverted → wide 5 → J2.3<br>high RTS → wide 9 → J2.7 | traced | fits | not established |
| `uart_rx.asm` | Labelled breakout | UI1 RXD ← fast 30 ← J4.3 | traced | fits | not established |
| `uart_rx.asm` | RS-232 (alternative) | UI1 RXD inverted ← wide 7 ← J2.2<br>high RTS → wide 9 → J2.7 | traced | fits | blocked |
| `uart_rx_115200.asm` | Labelled breakout | UI1 RXD ← fast 30 ← J4.3 | traced | fits | not established |
| `uart_rx_115200.asm` | RS-232 (alternative) | UI1 RXD inverted ← wide 7 ← J2.2<br>high RTS → wide 9 → J2.7 | traced | fits | not established |
| `uart_rx_9600.asm` | Labelled breakout | UI1 RXD ← fast 30 ← J4.3 | traced | fits | not established |
| `uart_rx_9600.asm` | RS-232 (alternative) | UI1 RXD inverted ← wide 7 ← J2.2<br>high RTS → wide 9 → J2.7 | traced | fits | not established |
| `spi_mode0.asm` | Pmod | UIO0 CS → fast 5 → J2.1<br>UIO1 MOSI → fast 6 → J2.2<br>UIO2 MISO ← fast 7 ← J2.3<br>UIO3 SCLK → fast 8 → J2.4 | traced | fits | not established |
| `spi_mode1.asm` | Pmod | UIO0 CS → fast 5 → J2.1<br>UIO1 MOSI → fast 6 → J2.2<br>UIO2 MISO ← fast 7 ← J2.3<br>UIO3 SCLK → fast 8 → J2.4 | traced | fits | not established |
| `spi_mode2.asm` | Pmod | UIO0 CS → fast 5 → J2.1<br>UIO1 MOSI → fast 6 → J2.2<br>UIO2 MISO ← fast 7 ← J2.3<br>UIO3 SCLK → fast 8 → J2.4 | traced | fits | not established |
| `spi_mode3.asm` | Pmod | UIO0 CS → fast 5 → J2.1<br>UIO1 MOSI → fast 6 → J2.2<br>UIO2 MISO ← fast 7 ← J2.3<br>UIO3 SCLK → fast 8 → J2.4 | traced | fits | not established |
| `spi_mode0_burst3.asm` | Pmod | UIO0 CS → fast 5 → J2.1<br>UIO1 MOSI → fast 6 → J2.2<br>UIO2 MISO ← fast 7 ← J2.3<br>UIO3 SCLK → fast 8 → J2.4 | traced | fits | not established |
| `i2c_std.asm` | Qwiic | UIO2 SCL → fast 7 → J2.4<br>UIO3 SDA ↔ fast 8 ↔ J2.3 | traced | fits | not established |
| `i2c_fast.asm` | Qwiic | UIO2 SCL → fast 7 → J2.4<br>UIO3 SDA ↔ fast 8 ↔ J2.3 | traced | fits | not established |
| `i2c_std_sr.asm` | Qwiic | UIO2 SCL → fast 7 → J2.4<br>UIO3 SDA ↔ fast 8 ↔ J2.3 | traced | fits | not established |
| `i2c_std_sr_poll.asm` | Qwiic | UIO2 SCL ↔ fast 7 ↔ J2.4<br>UIO3 SDA ↔ fast 8 ↔ J2.3 | traced | fits | not established |
| `i2c_fast_sr.asm` | Qwiic | UIO2 SCL → fast 7 → J2.4<br>UIO3 SDA ↔ fast 8 ↔ J2.3 | traced | fits | not established |
| `i2c_fast_sr_poll.asm` | Qwiic | UIO2 SCL ↔ fast 7 ↔ J2.4<br>UIO3 SDA ↔ fast 8 ↔ J2.3 | traced | fits | not established |
| `ws2812.asm` | Labelled breakout | UO7 DIN → fast 26 → J3.15 | traced | fits | not established |
| `ps2_device.asm` | PS/2 device | UIO2 CLK ↔ fast 7 ↔ J2.5<br>UIO3 DATA ↔ fast 8 ↔ J2.1 | proposed | fits | not established |
| `swd_probe.asm` | Arm debug | UIO2 SWCLK → fast 12 → J2.4<br>UIO3 SWDIO ↔ fast 11 ↔ J2.2 | traced | fits | not established |
| `can_2a.asm` | CAN | UO0 TXD → fast 17 → J2.7 inverted, J2.2, J4.1 inverted, J4.3<br>UI0 RXD ← fast 29 ← J2.7 inverted, J2.2, J4.1 inverted, J4.3 | traced | fits | not established |
| `onewire_master.asm` | 1-Wire | UIO3 DQ ↔ fast 5 ↔ J2.3, J3.2 | traced | fits | not established |
| `modbus_rtu.asm` | RS-485 and RS-422 | UI1 RX ← fast 29 ← J4.1, J4.2 inverted<br>UO0 TX → fast 17 → J4.1, J4.2 inverted<br>UO1 DE → fast 18 → U1.3 | traced | fits | not established |
| `i2s_tx.asm` | Pmod | UO5 WS → fast 5 → J2.1<br>UO7 SD → fast 6 → J2.2<br>UO6 BCLK → fast 8 → J2.4 | traced | fits | not established |
| `jtag_probe.asm` | Arm debug | UIO0 TMS → fast 11 → J2.2<br>UIO1 TDI → fast 17 → J2.8<br>UIO2 TDO ← fast 29 ← J2.6<br>UIO3 TCK → fast 12 → J2.4 | traced | fits | not established |
| `eth_10bt_p.asm` | RJ45 | UO0 TD+ → TXP → J9.1<br>UIO0 TD- → TXN → J9.2 | traced | fits | not established |
| `eth_10bt_n.asm` | RJ45 | UO0 TD+ → TXP → J9.1<br>UIO0 TD- → TXN → J9.2 | traced | fits | not established |
| `sent` | Labelled breakout | UO0 signal → fast 17 → J3.1, J5.4 | traced | fits | not established |
| `dshot600` | Labelled breakout | UO0 signal → fast 17 → J3.1, J5.4 | traced | fits | not established |
| `wiegand26` | Labelled breakout | UIO0 D0 → fast 5 → J2.1, J5.2<br>UIO1 D1 → fast 6 → J2.3, J5.3 | traced | refused, 453 words | not established |
| `wiegand34` | Labelled breakout | UIO0 D0 → fast 5 → J2.1, J5.2<br>UIO1 D1 → fast 6 → J2.3, J5.3 | traced | refused, 598 words | not established |
| `ft12` | RS-232 | UO0 TXD inverted → wide 5 → J2.3<br>high RTS → wide 9 → J2.7 | traced | refused, 616 words | not established |
| `quadrature` | Labelled breakout | UI0 A ← fast 29 ← J4.1, J5.5<br>UI1 B ← fast 30 ← J4.3 | traced | fits | not established |
| `mdio` | Labelled breakout | UIO1 MDC → fast 6 → J2.3, J5.3<br>UIO0 MDIO ↔ fast 5 ↔ J2.1, J5.2 | traced | fits | not established |
| `ssi` | RS-485 and RS-422 | UIO1 CLK → fast 17 → J4.1, J4.2 inverted<br>high DE, pair 1 → fast 18 → U1.3<br>UIO0 DATA ← fast 30 ← J4.4, J4.5 inverted | traced | fits | not established |
| `biss_c` | RS-485 and RS-422 | UIO1 MA → fast 17 → J4.1, J4.2 inverted<br>high DE, pair 1 → fast 18 → U1.3<br>UIO0 SLO ← fast 30 ← J4.4, J4.5 inverted | traced | refused, 399 words | not established |
| `adb` | ADB | UIO0 DATA ↔ fast 5 ↔ J2.1 | proposed | fits | not established |
| `dht22` | Labelled breakout | UIO0 DATA ↔ fast 5 ↔ J2.1, J5.2 | traced | fits | not established |
| `sdi12` | Labelled breakout | UO0 DATA → fast 5 → J2.1, J5.2<br>UO1 enable<br>UI0 DATA monitor ← fast 5 ← J2.1, J5.2 | traced | fits | not established |
| `nmea0183` | RS-485 and RS-422 | UO0 data → fast 17 → J4.1, J4.2 inverted<br>UO1 DE → fast 18 → U1.3 | traced | refused, 991 words | not established |
| `endat` | RS-485 and RS-422 | UO0 CLOCK → fast 17 → J4.1, J4.2 inverted<br>high DE, pair 1 → fast 18 → U1.3<br>UO1 DATA → fast 19 → J4.4, J4.5 inverted<br>UO2 DE, pair 2 → fast 20 → U2.3 | traced | fits | not established |
| `teds` | 1-Wire | UIO0 DQ ↔ fast 5 ↔ J2.3, J3.2 | traced | fits | not established |
| `quad_decode` | Labelled breakout | UIO0 A ← fast 5 ← J2.1, J5.2<br>UIO1 B ← fast 6 ← J2.3, J5.3 | traced | fits | not established |
| `spi_monitor` | Labelled breakout | UIO0 SCK ← fast 5 ← J2.1, J5.2<br>UIO1 MOSI ← fast 6 ← J2.3, J5.3<br>UIO2 CS ← fast 7 ← J2.5 | traced | fits | not established |
| `atari_joystick` | Atari switches | UIO0 Up ← fast 5 ← J2.1<br>UIO1 Down ← fast 6 ← J2.2<br>UIO2 Left ← fast 7 ← J2.3<br>UIO3 Right ← fast 8 ← J2.4<br>UIO4 Fire ← fast 11 ← J2.6 | proposed | fits | not established |
| `atari_paddles` | Atari paddles | UO7 Dump → fast 26 → J3.1<br>UI0 Pot-A ← fast 29 ← J2.5<br>UI1 Pot-B ← fast 30 ← J2.9 | proposed | fits | not established |
| `nes` | NES pad | UO0 CLK → fast 17 → J2.2<br>UO1 LATCH → fast 18 → J2.3<br>UI0 DATA ← fast 29 ← J2.4 | proposed | fits | not established |
| `snes` | SNES pad | UO0 CLK → fast 17 → J2.2<br>UO1 LATCH → fast 18 → J2.3<br>UI0 DATA ← fast 29 ← J2.4 | proposed | fits | not established |
| `n64_joybus` | N64 Joybus | UIO0 DATA ↔ fast 5 ↔ J2.2 | proposed | fits | not established |
| `gamecube` | GameCube wired | UIO0 DATA ↔ fast 5 ↔ J2.2 | proposed | fits | not established |
| `genesis3` | Genesis 3-button | UO0 SEL → fast 17 → J2.7<br>UI0 D0 ← fast 29 ← J2.1<br>UI1 D1 ← fast 30 ← J2.2<br>UI2 D2 ← fast 31 ← J2.3<br>UI3 D3 ← fast 32 ← J2.4<br>UI4 D4 ← fast 35 ← J2.6<br>UI5 D5 ← fast 36 ← J2.9 | proposed | fits | not established |
| `genesis6` | Genesis 6-button | UO0 SEL → fast 17 → J2.7<br>UI0 D0 ← fast 29 ← J2.1<br>UI1 D1 ← fast 30 ← J2.2<br>UI2 D2 ← fast 31 ← J2.3<br>UI3 D3 ← fast 32 ← J2.4<br>UI4 D4 ← fast 35 ← J2.6<br>UI5 D5 ← fast 36 ← J2.9 | proposed | fits | not established |
| `saturn` | Saturn digital | UO0 S0 → fast 17 → J2.4<br>UO1 S1 → fast 18 → J2.5<br>UI0 D0 ← fast 29 ← J2.3<br>UI1 D1 ← fast 30 ← J2.2<br>UI2 D2 ← fast 31 ← J2.8<br>UI3 D3 ← fast 32 ← J2.7 | proposed | fits | not established |
| `dreamcast_maple` | Maple request | UO0 SDCKA → fast 17 → J2.1<br>UO1 SDCKB → fast 18 → J2.5 | unavailable | refused, 302 words | not established |
| `playstation` | PlayStation digital | UO0 CLK → fast 17 → J2.7<br>UO1 CMD → fast 18 → J2.2<br>UO2 ATT → fast 19 → J2.6<br>UI7 DAT ← fast 38 ← J2.1<br>UI0 ACK ← fast 29 ← J2.9 | proposed | refused, 603 words | not established |
| `gameboy` | Game Boy DMG | UO0 SCK → fast 17 → J2.5<br>UO1 SIN → fast 18 → J2.3<br>UI0 SOUT ← fast 29 ← J2.2 | proposed | fits | not established |
| `gameboy_color` | Game Boy Color | UO0 SCK → fast 17 → J2.5<br>UO1 SIN → fast 18 → J2.3<br>UI0 SOUT ← fast 29 ← J2.2 | proposed | fits | not established |
| `pc_engine` | PC Engine | UO0 SEL → fast 17 → J2.6<br>UO1 CLR → fast 18 → J2.7<br>UI0 D0 ← fast 29 ← J2.2<br>UI1 D1 ← fast 30 ← J2.3<br>UI2 D2 ← fast 31 ← J2.4<br>UI3 D3 ← fast 32 ← J2.5 | proposed | fits | not established |
| `pc_engine` | TurboGrafx-16 (alternative) | UO0 SEL → fast 17 → J2.6<br>UO1 CLR → fast 18 → J2.7<br>UI0 D0 ← fast 29 ← J2.2<br>UI1 D1 ← fast 30 ← J2.3<br>UI2 D2 ← fast 31 ← J2.4<br>UI3 D3 ← fast 32 ← J2.5 | proposed | fits | not established |
| `neo_geo` | Neo Geo AES | UI0 Up ← fast 29 ← J2.15<br>UI1 Down ← fast 30 ← J2.7<br>UI2 Left ← fast 31 ← J2.14<br>UI3 Right ← fast 32 ← J2.6<br>UI4 A ← fast 35 ← J2.13<br>UI5 B ← fast 36 ← J2.5<br>UI6 C ← fast 37 ← J2.12<br>UI7 D ← fast 38 ← J2.4<br>UIO0 Start ← fast 5 ← J2.11<br>UIO1 Select ← fast 6 ← J2.3 | proposed | fits | not established |
| `wii_nunchuk` | Wii extension | UIO0 SDA ↔ fast 5 ↔ J2.5<br>UIO1 SCL → fast 6 → J2.2 | proposed | fits | not established |
| `amiga_mouse` | Amiga mouse | UO0 YB → fast 17 → J2.1<br>UO1 XA → fast 18 → J2.2<br>UO2 YA → fast 19 → J2.3<br>UO3 XB → fast 20 → J2.4<br>UO4 Left → fast 23 → J2.6<br>UO5 Right → fast 24 → J2.9 | proposed | fits | not established |
| `atari_st_mouse` | Atari ST mouse | UO0 XB → fast 17 → J2.1<br>UO1 XA → fast 18 → J2.2<br>UO2 YA → fast 19 → J2.3<br>UO3 YB → fast 20 → J2.4<br>UO4 Left → fast 23 → J2.6<br>UO5 Right → fast 24 → J2.9 | proposed | fits | not established |
| `pc_gameport` | PC analogue | UO7 Trigger → fast 26 → J3.1<br>UI0 X1 ← fast 29 ← J2.3 inverted<br>UI1 Y1 ← fast 30 ← J2.6 inverted<br>UI2 X2 ← fast 31 ← J2.11 inverted<br>UI3 Y2 ← fast 32 ← J2.13 inverted | proposed | fits | not established |
| `three_do` | 3DO chain | UO0 CLK → fast 17 → J2.7<br>UI0 DIN ← fast 29 ← J2.9 | proposed | fits | not established |
| `commodore_iec` | IEC listener | UIO0 CLK ← fast 5 ← J2.4<br>UIO7 DATA ↔ fast 14 ↔ J2.5 | proposed | fits | not established |
| `ibm_xt` | XT Type 2 | UIO0 CLK ← fast 5 ← J2.1<br>UIO7 DATA ← fast 14 ← J2.2 | proposed | fits | not established |
| `ibm_at` | AT keyboard | UIO0 CLK ↔ fast 5 ↔ J2.1<br>UIO7 DATA ↔ fast 14 ↔ J2.2 | proposed | refused, 425 words | not established |
| `sun_type4` | Sun Type 4 | UO0 TX → fast 17 → J2.6<br>UI7 RX ← fast 38 ← J2.5 | proposed | fits | not established |
| `lk201` | LK201 lamps | UI0 Wait ← fast 29 ← J3.1<br>UI1 Compose ← fast 30 ← J3.2<br>UI2 Lock ← fast 31 ← J3.3<br>UI3 Hold ← fast 32 ← J3.4<br>UO0 TX → fast 17 → J2.1 inverted | unavailable | fits | not established |
| `amiga_keyboard` | Amiga A2000/A3000 | UIO7 KCLK ← fast 14 ← J2.1<br>UIO0 KDAT ↔ fast 5 ↔ J2.2 | proposed | fits | not established |
| `amiga_keyboard` | Amiga A4000 (alternative) | UIO7 KCLK ← fast 14 ← J2.5<br>UIO0 KDAT ↔ fast 5 ↔ J2.1 | proposed | fits | not established |
| `mac_m0110` | Macintosh M0110 | UIO7 CLK ← fast 14 ← J2.2<br>UIO0 DATA ↔ fast 5 ↔ J2.3 | proposed | fits | not established |
| `ti_link` | TI DBus | UIO0 Tip ↔ fast 5 ↔ J2.1<br>UIO1 Ring ↔ fast 6 ↔ J2.2 | proposed | fits | not established |
| `ibutton` | 1-Wire | UIO0 DQ ↔ fast 5 ↔ J2.3, J3.2 | partial | fits | not established |
| `datasette` | C64 cassette write | UO0 WRITE → fast 17 → J2.5 | unavailable | refused, 374 words | not established |
| `wwvb` | Labelled breakout | UO0 signal → fast 17 → J3.1, J5.4 | traced | fits | not established |
| `dcf77` | Labelled breakout | UO0 signal → fast 17 → J3.1, J5.4 | traced | fits | not established |
| `msf` | Labelled breakout | UO0 signal → fast 17 → J3.1, J5.4 | traced | fits | not established |
| `pocsag` | Labelled breakout | UO0 signal → fast 17 → J3.1, J5.4 | traced | fits | not established |
| `ax25` | Labelled breakout | UO0 signal → fast 17 → J3.1, J5.4 | traced | refused, 919 words | not established |
| `track2` | Labelled breakout | UO0 DATA → fast 17 → J3.1, J5.4<br>UO1 STROBE → fast 18 → J3.3 | traced | refused, 522 words | not established |
| `aiken` | Labelled breakout | UO0 signal → fast 17 → J3.1, J5.4 | traced | fits | not established |
| `bacnet` | RS-485 and RS-422 | UO0 TX → fast 17 → J4.1, J4.2 inverted | partial | refused, 299 words | not established |
| `microlan` | 1-Wire | UIO0 DQ ↔ fast 5 ↔ J2.3, J3.2 | traced | fits | not established |
<!-- end -->

## Planned peripherals

Each variant describes **one** plug or lead. The [map file](../hardware/next-board/contact-maps.json) gives its mating
view, returns, power, pulls, conversion and sources. Look up the program for the transaction and equipment. Look up its
`variant` for wiring. The numbered contact lists follow the named references, including their viewing side. A plug seen
from its solder side will be mirrored. Check pin 1, keying, cable continuity, shell, clearance and orientation against the
actual parts before accepting any of these for the [mating audit](https://github.com/2AMLogic/workbench-io/issues/103).

All 33 allocations use **fast J7 alone**, including the five Vintage keyboards programs. In the
[board view](next-board.md#headers), pin 1 is at the left of the near row. The mating socket must block position 16.
J7.40 carries the common return. The `grounded` list gives actual contact numbers within J7.41–47, with the rest open.
Vintage keyboards grounds 42, 44 and 46 (fast ID 0x2A). The wide header stays empty (ID 0x00). The group's `both`
assignment permits a choice of header in the current ID table. It establishes no pairing.

These maps **grant no drive or power**. The [grant policy](https://github.com/2AMLogic/workbench-io/issues/98) must
distinguish plug and program, check directions, supply, reference, adapter and target loads, and require a fresh grant.
Group ID alone cannot distinguish even the 3.3 V and 5 V Nintendo plugs. Keep ambiguous variants disabled. Any later
two-header solution needs a distinguishable pair before use.

- Set the common fast level VL to the indicated logic voltage. An internally referenced design selects switched VCC_IO
  (J7.1 and 49) in the board's reference selector. On passive switches this rail can serve as reference without reaching the plug.
- For powered peers, sense the listed logic supply at J7.39 against 40 and keep both board supply switches off.
  The GameCube fixture supplies both logic and motor rails separately. Only the logic rail reaches the sense input.
  No design here uses 5V_SW (2 and 50) or the wide supply. The board's supply contacts lack 24 V protection.
- Board outputs and switched pulls require OUT_EN. Open drain drives only low and listens after release.
  External bias can remain present on disarm. Check combined pull current, low-level margin through the board's
  series resistance, rise time and backfeed separately. No cable terminators are proposed.

### Similar plugs and incompatible assignments

| Variants | Distinction at the mating face |
|---|---|
| XT, AT and Amiga | DIN-5 clock 1 and data 2 look alike. XT Type 2 is receive only. Type 1 reset on 3 is excluded. AT drives both lines. Amiga A2000/A3000 acknowledges on data. Exclude the A1000 pinout. The A4000 alternative uses mini-DIN-6 like PS/2, with a different transaction and host role. |
| ADB, Sun, M0110 and LK201 | ADB leaves the power key open. Sun TX/RX are relative to the host and the program already inverts the serial levels. The Macintosh and DEC modular leads have different power contacts and voltages. Verify end-to-end roles before connection. |
| NES and SNES | Use the [BlueRetro console views](https://github.com/darthcloud/BlueRetro/wiki/BlueRetro-Cables-Build-Instructions). On NES the 5 V position at the top of the short column is numbered 5 here. [PinoutGuide](https://pinoutguide.com/Game/nes_controller_pinout.shtml) calls the feed 7. On SNES, 1 is power and 7 is ground. |
| N64, GameCube and Wii | Each has a different plug. GameCube uses the console socket numbers, including shield 7, independent of internal J1. Wii uses BlueRetro mating numbers. Adafruit's U1 pads 1/3/4/5 correspond to mating 6/2/1/5 (ground/clock/power/data). |
| DE-9 | Atari switches use no supply. Paddles take 5 V on 7. Genesis drives select on 7 and supplies 5. Mouse leads sense host power on 7. The ST program already swaps the phases on 1 and 4 relative to Amiga. 3DO uses 2 and 5 for power and 9 for data into the console. |
| DA-15 | PC game port and Neo Geo AES disagree even on ground. [GameSX](https://gamesx.com/wiki/doku.php?id=controls:neo_geo_controller) reports active-low D on 4 and 9, whereas the [older account](https://www.infania.net/misc/hardwarebook/connector/userinput/neogeojoystick.html) says active high. Require a passive stick verified to close to 1. Sense 4 only and leave 8 and 9 open. |
| Saturn, PC Engine, TurboGrafx-16 | Saturn digital banks use two selects. Leave 6 disconnected, since the pad reference labels it 5 V in and the cable reference calls it TL. The two NEC variants use the same logical numbering on different sizes and arrangements of DIN-8. Neither mates as a Sun keyboard. |
| Game Boy links | Large DMG and small Color plugs both use handheld socket numbers. TX from here reaches SIN 3. RX hears SOUT 2. A second crossing in the cable would undo this. |

### Fixture contacts and timing circuits

Proposal 1 uses local terminals J3, numbered from the left facing the wire entries. They are additional fixture
contacts, separate from the peripheral plug J2. TI DBus and Commodore IEC have no logic supply on their plugs.
They require access to the peer pull rail at J3.1 with return on J3.2. The TRS numbers count from tip to sleeve.

For Atari paddles and the PC game port, J3.1 carries the 5 µs start pulse from J7.26 and J3.2 is return.
The pulse goes to a bank of discharge gates. **No joystick contact receives this pulse directly.** The fixture
uses the same switched 5 V and common as J2. Each pot charges its own capacitor through a series resistor. A
2N7002L across each capacitor discharges it while J3.1 is high. A 100 kΩ pull-down holds the common gates low
when released. Compare against half supply (two equal 10 kΩ resistors) with LM339B open-collector outputs and
the board's 10 kΩ input pulls. The proposed values and threshold are design choices.

| Fixture | Axis contacts | Series R and C per axis | Comparator sense |
|---|---|---|---|
| Paddle | 5 and 9 | 4.7 kΩ and 3.3 nF | Capacitor on +. Rising edge at threshold, as in the Stella guide §12.1 |
| Game port | 3, 6, 11 and 13 | 2.2 kΩ and 10 nF | Capacitor on −. High during charge, then falling, as required by the program and the Game Port Status Register |

The game port uses the pinout reference for the pot connections only. Its prose describes the opposite output
sense. Both programs sample every 10 µs for 255 ticks. Calibration, comparator timing and usable resistance
range remain open. The component references in the map describe parts, with no simulation of either fixture.

### Unavailable paths

- **LK201** needs all five signals simultaneously. J3.1–4 are independent Wait, Compose, Lock and Hold switches
  on J7.29–32, pulled up separately and cleared to J3.5. J3.6 supplies the fixture's 5 V sense to J7.39.
  UO0 on J7.17 is positive-logic TX for an external inverting RS-423 driver. With the
  [DECstation socket](https://netbsd.org/docs/Hardware/Machines/DEC/lk201.html) facing us and latch down, count
  TX, ground, keyboard power and unused RX from the left. The keyboard needs a separate 11.8 V supply.
  The board's wide negative level is −14 V. Select a driver for the specified ±5 V swing, demonstrate fail-off
  on disarm and establish supply sequencing. UO1 is local completion only.
- **Maple** sends a request, then leaves both outputs high. A reply needs timed release on both lines. There is no
  driver-enable signal for this turnaround in the program. The sense contact cannot provide it.
- **Datasette** has a WRITE envelope only. Edge pairs 1/A through 6/F share numbers in the map. Verify the recorder's
  WRITE input polarity and provide separate motor power and record interlocking. Leave the motor supply off J7.

## What was found

No drawing disagrees with the routes. These points limit or qualify a path:

| Path | Finding | Effect |
|---|---|---|
| `uart_tx.asm` and `uart_rx.asm` on RS-232 | 1 Mbaud. A wide pin drives up to about 160 kbit/s, and its 3.3 nF with a 300 Ω driver takes about 1 µs to settle (both calculated) | **Blocked.** Use 115200 or 9600 baud |
| All RS-232 | The wide header has no reference contact. The outputs turn on only if the peer holds contact 2 negative, **also for a program that only sends** | The peer must be connected and idle first |
| `ibutton` | The adapter list names an iButton probe. No probe part is chosen, and I found no maker's drawing of its plug. Socket J2 has data on 3 and ground on 2 and 4 | **Partial.** A button holder wired to terminals J3 works on paper |
| 1-Wire socket J2 | The numbers are footprint pads. Their order seen from the front was not checked against the maker's drawing | Check before wiring a plug. Terminals J3 are not affected |
| `bacnet` | The program has no driver enable. Holding it on would block a shared bus | **Partial**, and refused at 299 words |
| `modbus_rtu.asm` | The program's notes expect DE and /RE tied together. The adapter ties /RE to ground, so UI1 also hears the board's own reply | None expected: the program does not read UI1 while it sends, and the receiver reads high on an idle pair |
| CAN, DE-9 | The adapter has ground on contact 3. TI's table of the CANopen plug has a supply there and ground on 6. The CiA document itself was not read | Use terminal J4.2 for the return. Do not plug in a cable with a supply on contact 3 |
| RS-485 | Makers do not agree on which line is A. Here A (+) is above B (−) for a high | Match the lines by level, not by letter |
| `teds` | The DS2430A asks for a pull-up of 0.3 to 2.2 kΩ. The adapter has 4.7 kΩ | Switch in the board's 2.2 kΩ too |
| `spi_mode0.asm` to `spi_mode3.asm` | The first burst sends 0xA5 at 1/4 of the core clock and discards its MISO samples. The second sends 0x3C at 1/10 and echoes one received byte on emulator UO0–7 after CS rises | Only the second burst needs a reply within the [board's estimated read limit](next-board.md#the-two-pin-types). At a 10 MHz core clock it runs at 1 MHz |
| Both RJ45 programs | The jack supplies no reference to the guard. With both headers empty the buffers stay off | Provide an external reference on the fast header as described [below](#rj45-one-path-for-two-programs) |
| `swd_probe.asm` | The adapter has no pull-up on SWDIO | Switch in the board's pull-up on UIO4 |
| Breakout terminals J5 | They carry only UIO0, UIO1, UO0 and UI0 of the 24 signals | `uart_rx*`, `quadrature`, `spi_monitor`, `track2` and `ws2812.asm` need a pin bank |

### RS-232: levels and RTS

The adapter is wired as a computer (DTE). Contact 2 receives, 3 sends, 5 is ground, 7 is RTS out and 8 is CTS in.

| Signal | Emulator | Routing logic | Wide pin | Contact |
|---|---|---|---|---|
| Send, idle | UO0 high | inverted, low | SEL low picks the low supply, about −14 V | 3 negative, mark |
| Receive, idle | UI1 high | inverted | comparator low, below about −1.5 V | 2 negative, mark |
| RTS | none | constant 0, inverted to 1 | W2, header contact 9: SEL high picks the high supply | 7 positive, ON |

W2 is high so that a peer with hardware flow control sees a computer that is ready. It carries no data and is not inverted like the data
lines: for data a high is a space, and for a control line it means ON. It never changes during a run, so it is no handshake.
A half-duplex modem stops receiving while RTS is ON, so `uart_rx*` would get nothing from one. No program reads CTS.

The baud rates assume a 50 MHz core clock. The pinned send and receive programs specify 50, 434 or 5208 core cycles per bit.

### RS-485: two sets of numbers

The Modbus program listens on **emulator** UI1. The adapter's first receiver is on **board** UI0, header contact 29. The routing logic joins them.
Board UI1, contact 30, is the receiver of pair 2. Emulator UO1 goes to board UO1, contact 18, and turns on the driver of pair 1 (U1 pin 3).
A 10 kΩ resistor holds it off at rest. Jumper J2 puts 120 Ω across pair 1, and J3 across pair 2.

`ssi` and `biss_c` send their clock on pair 1 and read pair 2. `endat` sends its clock on pair 1 and data on pair 2, and then lets go of pair 2.

### Pmod: mating numbers and pads

Seen from the front, contact 1 is at the upper right and 7 is below it. The footprint counts from the other end, so contact *n* of the upper row is
pad 13 − 2*n*, and contact *n* of the lower row is pad 26 − 2*n*. Contact 1 is pad 11. The routed board agrees: pad 11 is at the right end of the row farther from the opening.

### RJ45: one path for two programs

UO0 goes to TXP, and UIO0 to TXN. Each drives two 5 V buffers in U109. Each output has its own 78.7 Ω resistor.
R363 and R364 meet at jack pad 1, R365 and R366 at pad 2.
The jack's drawing takes TD+ on pad 1 to cable contact 1, and TD− on pad 2 to contact 2, through a 1:1 transformer. Cable contacts 3 and 6 lead to an unused winding.

`eth_10bt_p.asm` and `eth_10bt_n.asm` each fit the loader. They must run together on two engines at 60 MHz.
Board firmware does not yet set that clock. There is no receiver and there are no link pulses.

**The jack alone cannot enable transmission.** J9 has no VREF. With both adapter IDs zero the [guard](../hardware/next-board/gateware/adapters.vh)
allows no target supplies, so neither VCC_IO nor the divided VCC_HV is available. The Ethernet settings leave the router's ALT_REF off.
That leaves the external input of the [reference selector](../hardware/next-board/generate.py#L478-L485).

The proposed setup uses an external 3.3 V reference on fast header J7 contact 39 with its return on 40 (target-side ground).
Leave the ID contacts open and request no target supplies. With VREF_A1 and VREF_A0 low, U49 selects VREF through R131.
U50 checks the voltage window. A cable contact cannot supply this return through the transformer.

At DC, R131 (10 kΩ) feeds three dividers in parallel (269 kΩ, 1.31 MΩ and 200 kΩ total). With nominal resistances,
an ideal source and switch, and negligible input currents, 3.3 V gives 3.01 V at VREF_SEL. U50 then sees 1.12 V at
UV_IN and 0.23 V at OV_IN, on the required sides of its [roughly 0.4 V thresholds](../hardware/next-board/design.py#L87).

Latch TX_EN high before arming. The [guard](../hardware/next-board/gateware/guard.v) requires both GO and WINDOW_OK.
Only then can a fresh arm assert OUT_EN and enable the U36 latch outputs. TX_EN turns on Q12, pulling TX_EN_N low
at U109 pins 1, 4, 10 and 13. Losing the reference disables the latch outputs. R361 pulls TX_EN low and R362 pulls
TX_EN_N high, so all four buffers float.

### FT1.2: two proposals

| | This map | [Two-wire bus card](protocols.md#card-designs), older |
|---|---|---|
| Physical line | RS-232 on the DE-9: UO0 inverted to contact 3, ground on 5 | Isolated RS-485 pair, A to contact 1 and B to 2, no common wire |
| Levels | One line against ground, about −14 V and the high supply | Two lines against each other |
| Peer | One RS-232 port, which also holds contact 2 negative | An isolated receiver with its own supply, 120 Ω at the far end |
| Isolation | The board's barrier only | A separate isolated supply for the line |
| Status | Adapter drawn. Refused at 616 words | Not drawn. Refused at 616 words |

FT1.2 sets the framing, not the line, so either can be right. It depends on the peer. They are not interchangeable: an RS-485 pair must not go to the DE-9.
The adapter list assigns RS-232, and this map follows it.

## Format

`contact-maps.json` uses format 2. Free text is for a person. The checker compares programs, lengths, pins, contacts
and directions and checks parts on the drawn adapters.

| Part | Contents |
|---|---|
| `inventory` | The emulator commit, as in [protocols.txt](protocols.txt) |
| `methods` | How each kind of evidence was made |
| `sources` | Each document once, with `title`, `revision`, `where` (section or page) and `url` |
| `adapters` | What is the same for every program on an adapter |
| `variants` | One physical design per planned path, keyed by the name in the report |
| `bindings` | Named lists of signals that several programs share |
| `programs` | One entry for each program |

**A program** is keyed by its exact name in the inventory. The ending `.asm` may be left out. Each program has
one `primary` path. Drawn alternatives must appear in `routes.ALSO`. Planned alternatives require a separate variant
declared in `contact_maps.VARIANT_ALSO`.

| Field of a path | Meaning |
|---|---|
| `adapter`, `words` | As in the adapter list and the inventory |
| `variant` | Required for a planned path. The named design records its normalized `program` |
| `disposition` | `available`, or `refused` if the program is too long |
| `contacts`, `missing` | Drawn paths use `traced` or `partial`. Planned paths use `proposed` or `unavailable`. Partial and unavailable paths must record the gap |
| `electrical` | `not established` or `blocked` |
| `reason` | Why a path is refused or blocked |
| `signals` | A list of signals, or the name of a binding |
| `extent` | What the program really sends and reads |
| `equipment` | What has to be connected, and how to set the board |
| `sources` | Names from `sources` |
| `with` | RJ45 only. Each program names the other one, with or without `.asm` |

| Field of a signal | Meaning |
|---|---|
| `signal`, `name` | Emulator pin and its role. `1` is a pin held high |
| `direction` | `out`, `in` or `both`, seen from the emulator |
| `drive` | `push-pull`, `open-drain` or `input`, at the board pin |
| `pin`, `inverted` | Board pin, and whether the routing logic inverts. `null`: the signal only enables another one |
| `while` | The signal that must be high for the pin to drive |
| `polarity`, `release` | What a level means, and what makes the pin let go |
| `extra` | The signal is not in the program's row of [protocols.md](protocols.md) |

| Field of an adapter | Meaning |
|---|---|
| `connectors` | Name and mating `view`. `pads` maps contacts to footprint pads where they differ |
| `channels` | For each board pin: header `contact`, `direction`, `conversion`, and `targets`. `+` follows the board pin, `-` is the inverse. `controls` names the part pin that it switches, and `enable` the pin that turns its driver on |
| `rails`, `returns`, `open` | Supplies and reference, ground, and unused contacts. Include all header rails and their contact numbers, even for unused rails. Mark each permitted supply with `supply: true` |
| `pulls`, `termination`, `jumpers`, `parts` | Every resistor, jumper and converter on the adapter |
| `reference`, `pull_ups`, `release` | Notes that hold for the whole adapter |

J2.1 is mating contact 1. J2:1 is footprint pad 1. Signal targets use mating numbers. Where a connector has a `pads`
table, every mating number needs an explicit entry. For example, J9:8 is a grounded pad on the board. J9.8 would mean cable contact 8.

**A planned variant** uses the same channel and rail fields. Its `header` names the header actually used. `ground`
and `grounded` give the return and ID positions respectively. A rail's `supply` flag repeats the group's upper
permission limit. Its `use` and `targets` give the narrower design choice. Each connector names a `source` and lists
`contacts` starting at 1 in that source's numbering. A role matches the signal's `name`, a rail, `GND`, `external`
(separately powered) or `open` (unused here). The list describes the mating contacts, independent of pad numbers.

Planned groups in `contact_maps.PERIPHERALS` keep an empty `set` in `adapters.csv`. Moving a design to the drawn
set requires a schematic, an `adapters` entry and netlist checks in place of its proposal.
In `planned/`, the [field bus](planned-field.md#format) and [parallel bus](planned-parallel.md#format) maps describe builds and the
[USB, audio, timing and sensor maps](planned-maps.md#format) use shared variants.
All use `waiting` for a program that fits the loader. Each adapter group belongs to just one file.

## Check

```sh
python3 hardware/next-board/contact_maps.py --check   # needs KiCad 10: exit 1 on any problem
python3 hardware/next-board/contact_maps.py           # write the CSV files and documentation tables
python3 hardware/test_contact_maps.py                 # the same, with faults put in on purpose
```

Both commands also run the [planned batch checker](planned-maps.md#check). For `contact-maps.json`, the check
exports netlists from the saved schematics each time, so a changed drawing is found. It compares:

- program names, lengths and signal directions with the inventory and [protocols.md](protocols.md), and routing with [routes.py](../hardware/next-board/routes.py)
- each channel with the board netlist from the routing chip to the header, then through the drawn adapters to each connector contact with its sense
- planned fast contacts and ID positions with [design.py](../hardware/next-board/design.py) and the adapter groups, and each target role with the cited mating list
- the drive modes of proposed paths with the settings the router would use, even when the loader refuses the program
- the fast and wide output enables, the TX_EN latch and inverter, all four buffer enables and both 78.7 Ω branches per Ethernet leg
- the supply permissions with the adapter list, the rail contacts with the headers and the RS-485 data and enable pairs with each transceiver
- every contact, resistor, jumper and converter on an adapter with an entry in the map
- the adapter schematics with their generator, where KiCad's Python and `KICAD_SYMBOL_DIR` are set. Otherwise it says that it skipped this
- the two written files with the maps

It does not follow signals between the emulator slot and the routing chip. `check.py` covers safety rules there, not each signal. It cannot judge the text fields.

## Evidence

| Question | Method | Result |
|---|---|---|
| Which contact is a signal on? | KiCad exports, compared by program | All 58 drawn/direct paths. For 33 planned variants, the schematic evidence ends at J7 |
| Which way round is a connector or a converter? | Manuals, device sheets and community diagrams in `sources` with revision and section or page | Planned contacts are design transcriptions. The checker cannot verify a transcription against a web page or a physical cable. Three 1-Wire sheets are cited from [protocols.md](protocols.md#voltage-references) |
| Does the routing logic pass each signal? | Logic simulation, `routes.py --check` | Passes for 50 routed paths. Eight drawn refusals have settings checks only |
| Can the router carry the planned signals? | `test_contact_maps.py` runs the same Verilog bench with temporary settings | 26 proposed primaries that fit and both planned alternatives pass. Remaining proposed and unavailable paths have settings checks only. No protocol, grant or timing simulation here |
| Can the guard enable the Ethernet buffers? | DC calculation above, then [guard and router logic simulation](../hardware/next-board/gateware/test_guard.v) with both IDs zero, no supplies requested and WINDOW_OK supplied by the test | With the route sealed, GO alone leaves OUT_EN low. A valid window and a fresh arm enable the latch. The analog reference circuit is outside this simulation |
| Do levels and edges work on a path? | No simulation of any adapter. The board's pin circuits have simple models in [next_pins.py](../hardware/sim/next_pins.py) | Not established |
| Does it work? | No measurement | Nothing has been built |

The jack's drawing is a scan, read from an archived copy. Its labels were read by text recognition and agree with the pin names of KiCad's symbol.
