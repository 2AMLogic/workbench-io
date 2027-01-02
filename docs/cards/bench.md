# Qualification plans for the first two cards

**Unbuilt. These are proposed acceptance tests, not results.** Do not order or energize
hardware based on ERC. First resolve the [common interlock](README.md#hardware-sequence)
and all unqualified blocks on the design sheets. Use privately terminated low-energy
fixtures, never an installed network. Change wiring only with all sources isolated.

## Shared setup

* Use a floating current-limited DC source, isolated host link, independent bus equipment,
  ≥200 MHz scope at ≥1 GS/s with differential probes and current probe, a logic analyzer
  sampling at ≥500 MS/s, DMM and switched fault fixture. Do not bridge the isolation
  barrier with test grounds. Include probe capacitance. Record connector, load, supply
  extrema, temperature, grant and image hash. Use an independently verified 50 MHz
  ±100 ppm emulator clock, the [inventory revision](../protocols.md#inventory-sources)
  and external captures. No host or emulator edits required by this plan.
* Before power, verify pin continuity against the netlist. Isolate TVS for contact resistance
  measurements if necessary on a coupon. Require each NO pole >10 MΩ open, ≤0.10 Ω
  initially closed at 10 mA. Check 120 Ω ±1% separately. Require both banks open after
  release even if the control feedback looks correct. Record the slowest closure, bounce
  and release. Fail if any exceeds 10 ms from its command or changes after qualification.
* Probe EN, DRIVE, SOCK_A/B, FB_A/B, actual gate/shunt voltages and emulator pads on
  separate captures with the same trip trigger. Repeat at 20 and 30 °C with 5V_M
  at 4.75 and 5.25 V and both legal termination options. Require the [power ceilings](power.md)
  including startup. Require off feedback 0.4–0.8 V, on 2.3–2.7 V. Disconnect each
  return separately and substitute 1.5 V. Both faults must veto or trip.
* Exercise reset, loading, missing or changed ID, wrong type, bad CRC, stale sense, cover
  open (simulate removal electrically), each missing rail, host loss and watchdog. Try
  a second selection while live. Simulate one stuck A then one stuck B separately,
  both by forcing a gate and by bridging an unpowered-fixture contact before the run.
  Check the other break on **each** wire. Never inject faults on public wiring.
* From **hardware trip**, require EN and DRIVE low by 150 ns, local output enables
  inactive by 250 ns, active drive released within 1 µs, coil drives removed within 1 µs and
  contacts open by 10 ms after coil command. Measure sensor-to-trip separately with
  voltage ramps and steps. Fail if drive persists outside a valid peer window, including
  during collapse. Standby indication alone cannot demonstrate bus release.
* With one healthy open bank require no data reaching the emulator, no termination
  (incremental DC leakage ≤10 µA per bus pin over the bench range), inactive rails
  <0.1 V with 10 kΩ test bleeds and no bus-correlated transitions on UI. Require no
  new port or load with bad off feedback. Restore inputs, hold ARM high for 1 s and
  require no restart. Repair fault, verify off, reset, ARM low, fresh ID and grant,
  then repeat a good frame. Reject even one violation in 100 cycles per case.

## CAN

Use a programmable, isolated CAN analyzer able to ACK and to withhold ACK, a second
independently clocked CAN node, and a timed dominant injector or arbitration-capable
fixture. Connect C1 1/2 to the target's limited 5 V and common, 3/4 to H/L on a
≤2 m 120 Ω twisted pair. Check two ends (59–61 Ω in parallel including contacts
without extra loads). At a tap disable K3 and supply both ends externally. Monitor
C1 voltage, VC, TXD, RXD, STB, SEEN_H, UO0, UI0, all UIO selects and H−L.

1. With live target and **Qwiic** selected, then all power except target off, require
   both CAN banks and K3 open, TXD and STB ≥2 V, no UI0 path. Repeat card selection
   with C1 absent, 4.7 V and 5.3 V. All three must refuse setup. With valid 5 V,
   hold reset-low UO0 through load and clock stop. Require H−L ≤0.5 V throughout
   startup and until the actual SOF, including after GO. No UIO switch may close.
2. At 125 kbit/s require 8.00 ±0.08 µs bits, driver dominant 1.5–3 V, recessive
   |H−L| ≤0.12 V after settling. Time both directions from the **emulator UO0** edge
   to valid **emulator UI0** with a quiet peer, including barrier, cable and return.
   Require **<1 µs** at both edges ([872.2 ns routed estimate](../front-end.md#speed-of-each-protocol)). Verify correct
   level at 6 µs. A transceiver-only loop is insufficient.
3. Decode standard ID 0x5A5, DLC 3, payload 11 1F 22 hex, CRC and stuffing.
   Expect local status 41 with ACK, 61 without (hex, TXD remains high). Send a good
   DLC-3 frame back, expect ACK and C1 status byte. Test corrupt CRC and stuffing
   separately for C3/C5. Sweep relative sample phase. The source's synchronous
   test assumption leaves asynchronous capture unqualified.
4. Start a lower ID (e.g. 0x125) at the same SOF. At the first losing recessive bit
   require UO0 high, UI0 low at sample, no further dominant drive from this card
   during the winner, and retry only after the program's 20 consecutive idle
   samples. Provide an independent ACK for the winner.
5. Trip while dominant and verify TXD high and actual bus release electronically,
   STB high within 1 µs. Allow 45 µs for internal mode change. Exercise feed
   overload on a dummy load and loss of VC through the window. Verify the common
   shutdown and recovery limits. Measure worst-case voltage slew against actual
   comparator delay before accepting a supply.

## RS-485

Use an isolated, independent Modbus master, a separate DMX generator and universe
decoder, and a differential clock/data pattern generator for the two-pair fixture.
Wire common to 1, B/− to 2, A/+ to 3, pair II B/− to 4 and A/+ to 5 on terminals.
Use a 1 m 120 Ω pair per link. Confirm termination at both ends for the shared
pair, only the receiving end for simplex tests. Observe A−B, DE, /RE, R, D,
UI1, UO0, UO1, UO2 and isolated peer-good. Require valid polarity, ≥1.4 V loaded
differential, <58 mA normal drive and no second driver during turnaround.

1. **Modbus** at 115200, 8N2. Hold idle ≥1 ms, send hex
   `11 03 00 00 00 02 C6 9B`. Verify received bits on UI1. Require exactly
   `11 03 04 DE AD BE EF 70 17` on the line from UO0. Require ≥334 µs silent
   interval before first start and reply within 2 ms. Check 8.68 ±0.09 µs bits,
   UO1 high 8–10 µs before first start, low 3.5–5.0 µs after the second stop
   ends. DE must follow within 100 ns, actual high impedance within 150 ns of
   UO1 falling. Check with a weak test bias, not idle voltage alone. /RE stays
   low, UI1 held at mark while sending. Pair II remains open.
2. Send `11 06 00 01 12 34 D7 ED` and require exact echo, then read again for
   register 1 = 1234. Flip one CRC bit and separately send a valid request to
   another address. Require no DE or reply for 5 ms after each. Inject overcurrent
   on each shunt with limited sources, trip by 60 mA and verify rearm as above.
3. **DMX RX**, type 4 only. Male XLR pins 1–3 as above, 4/5 open. Verify DE strap
   <1 Ω to ground unpowered. Drive 100 µs break, 12 µs mark, start code 00,
   channels 00, 02, FD then padding, 250 kbaud 8N2. Alternate bit 1 on subsequent
   frames. Require matching UO bytes at respective UIO5,6,7 strobes (40 ±5 ns),
   DE ≤0.4 V continuously, no transmitted edge even during reset or every UO
   bit toggling. A Modbus or TX grant must fail. Repeat with generator disconnected
   after power-down, check idle fail-safe.
4. **DMX TX**, type 3 only. Verify marks before break, 4609 cycles low = 92.18 µs
   (use the instructions, not the inconsistent source comment), 605 cycles high =
   12.10 µs, each within 0.1 µs. Decode zero start and 512 slots, 4.00 ±0.04 µs
   bits, channel n = 5(n−1) mod 256. No receiver or second pair.
5. **Two pairs**, independent fixture before any grant. Verify pair I clock and II
   return using a known SSI word, measure the entire sample budget. Reject if
   ≥240 ns at nominal clock. Check EnDat II release with I still clocking against
   the [sheet limits](rs485.md). Leave oversized images blocked. Repeat common
   trips with each driver active and with either termination selected.

## Design checks

From the repository root, KiCad **10.0.9** with standard symbol libraries, Python 3.9+.
Keep the two project files and local symbol table beside the editable sheets. No ERC
project severity overrides or exclusions. KiCad defaults apply. The generator is the maintained source. Regenerate
without `--check` after changing it.

```sh
export KICAD_SYMBOL_DIR=/usr/share/kicad/symbols
python3 hardware/cards/generate.py --check
kicad-cli sch erc --severity-all --exit-code-violations -o /tmp/can.rpt hardware/cards/can.kicad_sch
kicad-cli sch erc --severity-all --exit-code-violations -o /tmp/rs485.rpt hardware/cards/rs485.kicad_sch
python3 hardware/test_cards.py
python3 docs/check_protocols.py
python3 docs/test_protocols.py
```

| Sheet | Fitted design | All-severity ERC | kicad-tools 0.39.0 `kct erc parse --strict` |
|---|---|---:|---|
| [can](../../hardware/cards/can.kicad_sch) | C1, TCAN1042H, selectable end | 0 violations | 0 errors, 0 warnings |
| [rs485](../../hardware/cards/rs485.kicad_sch) | Two-pair terminals, two THVD1450, independent ends | 0 violations | 0 errors, 0 warnings |

X symbols are functional blocks with numbered ports, not selected ICs. ERC checks connectivity
and pin rules. It cannot validate their internals, thresholds, timing, firmware, contacts,
physical construction or any of the bench tests above.

The optional [print packet](cards.pdf) was exported with Pandoc 3.1.3 and WeasyPrint
70.0 using `python3 docs/cards/packet.py`. Edit the Markdown sheets and regenerate.
The exporter checks for ten pages. Repository links in the PDF point to main.
