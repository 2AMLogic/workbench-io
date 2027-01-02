# Limits of the 24 V pin proposal · unbuilt

Compare the [high-side cell](../front-end.md#the-pin-cell) before adding another card.
It has only 470 Ω drive, 4.7 kΩ pull-up, a 22–35 mA sink and nominal half-supply receive.
High-side break-before-make remains open. [Terminals](../ports.md#terminals) currently
admit only 1.2–5 V logic with separate external transceivers. Never apply field levels.
No additional card proposed.

| Program | Check at the field interface | Bench requirement |
|---|---|---|
| `lin_sync` UIO0 RX, UO count/ID. `lin` UO0 TX, 333 words × | At 12 V the proposed 4.7 kΩ sources only 2.55 mA into a low vs about 12 mA from 1 kΩ before diode drop. Half-rail is between 0.4/0.6 VSUP, but hysteresis, wave shaping and faults are unproved | [TLIN1029-Q1 SLLSEY5F pp6–7,22,27](https://www.ti.com/lit/ds/symlink/tlin1029-q1.pdf) external receiver at the chosen rail, RXD pulled to logic, commander needs diode + 1 kΩ. No commander grant |
| `kline` UO0 TX after initialization, 10.4 kbaud, 275 words × | 12 V/510 Ω = 23.5 mA before other pulls, already above 22 mA minimum limit. 24 V would take 47.1 mA. Neither 4.7 kΩ nor active 470 Ω gives the specified biased, releasable path | [ST L9637 Doc ID 1765 rev 8 pp4–6](https://www.st.com/resource/en/datasheet/l9637.pdf) 4.5–36 V supply, 30–100 mA short limit, 510 Ω and 1.3 nF test load. External K driver and initialization needed |
| `io_link` UO0 COM3 request, 230.4 kbaud | Even ideal 24 V/470 Ω is 51 mA. [IO-Link Interface 1.1.4 June 2024 pp47,51–52 Tables 6,9,10](https://io-link.com/fileadmin/user_upload/Downloads/Package_2024/IOL-Interface-Spec_10002_V114_Jun24.pdf) requires master 100 mA DC drivers and 500 mA wake-up peak capability for a 75–85 µs pulse. No 24 V device power path | External protected master PHY, L+/L− and C/Q, wake-up and turnaround controller. A 4.34 µs bit period alone says nothing about wake-up or a reply |

The images are [pinned here](../protocols.md#industrial). Provide the correct logic polarity,
independent target power check and protection in any external fixture. Coax, fast differential
links and optical protocol outputs remain external.
