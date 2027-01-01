# Control software mockup

Open `index.html` in a browser. It needs no server, network or board.

**This is a mockup, not the control software.** It replays six transactions recorded from the simulated board, with the
emulator's real design inside. The waveforms, answers and times come from that recording. The steps before and after a run,
the command log and the voltage slider are imitated in the page.

| You can | Real or imitated |
|---|---|
| Read and write over I2C and SWD, and see what an error looks like | Recorded. Other requests are refused with a reason |
| Zoom into the waveform, measure between two points in time or clock cycles, and see who drives the data line | Recorded |
| Change the target's voltage: the outputs stay off outside the safe range, and SWD slows below 1.9 V or above 3.8 V | Imitated, with the limits in the firmware |
| Load any program and turn it off again | Imitated. The program is not run |

- No board has been built or tested. See the [program table](../../docs/protocols.md) for the five
  design modes, proposed modules and external equipment.
- The SWD recordings use a target that answers without a proper connection sequence. See the
  [firmware limitations](../../firmware/README.md#known-limits).
- Analog output and the trigger are in the firmware simulation and omitted here.

## Files

| File | |
|---|---|
| `record.py` | Run `python3 record.py <emulator-clone>` here to regenerate `recordings.js`. It builds a fresh simulator with Verilator and uses the same checkout's `host_txn.py`. It stops, leaving `recordings.js` as it was, if a request does not end with its expected status. This repository's path must have no spaces, because Make cannot build there. The page shows the recorded commit |
| `test_record.py` | Run `python3 test_record.py <emulator-clone>` with a clean checkout of the recorded commit. It builds a slower simulator first, then checks that the recorder reproduces all six fixtures byte for byte, and that a decoder error or a missing SWD answer leaves the file alone |
| `test_mockup.mjs` | Runs every request, refusal and voltage case in Chrome. Needs Node and `playwright-core` |
