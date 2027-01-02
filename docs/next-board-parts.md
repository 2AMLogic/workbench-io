# Parts of the next board

**Design only. Nothing has been ordered or built.** The full parts list, with values and part numbers, is in the schematic:
[PDF](schematics/next-board.pdf), [generator](../hardware/next-board/generate.py). This page records which datasheet each
circuit was designed from, and the PDF page with its absolute maximum ratings.

| Part | Datasheet | Page |
|---|---|---|
| SN74HC165PW | SCLS116H, December 2015 | 4 |
| SN74HC595PW | SCLS041J, October 2021 | 4 |
| SN74LVC125APW | SCAS290T, September 2024 | 4 |
| SN74LVC244APW | SCAS414AG, June 2026 | 5 |
| SN74LVC07APW | SCAS595W, October 2016 | 5 |
| SN74LVC1G38DBV | SCES538H, August 2026 | 4 |
| SN74LV4T125PW | SCLS749C, June 2022 | 4 |
| SN74LXC1T45DCK | SCES934A, December 2021 | 4 |
| SN74LXC8T245PW | SCES916A, March 2023 | 4 |
| ISO7762FDBQ, ISO7763DBQ | SLLSER1H, January 2024 | 6 |
| TLV3502DCN | SBOS321E, April 2016 | 4 |
| TLV3202DGK | SBOS561C, May 2024 | 4 |
| TLV431BDBZ | SLVS139Z, June 2024 | 4 |
| TLV6700DDC | SNVSAV2B, November 2019 | 4 |
| TMUX1108PW | SCDS388B, February 2024 | 4 |
| TMUX1511PW | SCDS390B, March 2025 | 4 |
| TMUX7219DGK | SCDS407F, July 2024 | 4 |
| TMUX7462FRRP | SCDS394B, June 2023 | 4 |
| ESD2CAN24DBZ | SLVSFW5D, March 2026 | 4 |
| LMR33630ADDA | SNVSAN3F, November 2020 | 6 |
| TPS22950CDDC | SLVSFJ2B, February 2023 | 5 |
| TPS2553-1DBV | SLVS841G, October 2026 | 5 |
| TPS26600PWP | SLVSDG2G, December 2019 | 6 |
| TPS3823-33DBV | SLVS165O, March 2025 | 5 |
| TPS61170DRV | SLVS789D, December 2014 | 3 |
| TPS631000DRL | SLVSFH3C, August 2026 | 4 |
| TPS63700DRC | SLVS530D, October 2015 | 4 |
| TPS7A4901DGN | SBVS121E, May 2015 | 5 |
| THVD1450D, RS-485 adapter | SLLSEY3E, May 2019 | 8 |
| TCAN1044VD, CAN adapter | SLLSFG2, December 2019 | 4 |
| AO4407A | Rev. 11.1, March 2024 | 1 |
| AP2112K | DS39724 Rev. 2, June 2017 | 3 |
| AP7361C | DS37274 Rev. 5, October 2020 | 4 |
| BAT54S | DS11005 Rev. 35-2 | 2 |
| NSR0530P2 | Rev. 3, July 2024 | 1 |
| MJD45H11 | MJD44H11/D Rev. 22, December 2025 | 2 |
| NXE2S0505MC | KDC_NXE2.E01 | 2 |
| CYPD3177 | 002-25383 Rev. *B | 11 |
| ICE40HX4K-TQ144 | FPGA-DS-02029-4.3, February 2025 | 21 |
| ICE40UP5K-SG48 | FPGA-DS-02008-2.0, August 2021 | 29 |
| STM32G0B1RET6 | DS13560 Rev. 6, February 2026 | 91 |
| STM32C031C6T6 | DS13867 Rev. 4 | 41 |
| DMG2302UK | DS38439 Rev. 2-2, January 2016 | 1 |
| RP2350B | as downloaded 2027-01-02 | 1336 |

Simulated limits and their pages are in [`hardware/sim/next_pins.py`](../hardware/sim/next_pins.py). Current figures marked `~` in
[`hardware/next-board/check.py`](../hardware/next-board/check.py) are estimates. The W25Q32JV flash, USBLC6-2SC6 and the small passive parts
have no revision recorded here.
