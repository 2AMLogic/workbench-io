# Control software mockup

Open `index.html` in a browser. It needs no server, network or board.

**This is a mockup, not the control software.** It replays six transactions recorded from the simulated board, with the
emulator's real design inside. The waveforms, answers and times come from that recording. The steps before and after a run,
the command log and the voltage slider are imitated in the page.

| You can | Real or imitated |
|---|---|
| Read and write over I2C and SWD, and see what an error looks like | Recorded. Other requests are refused with a reason |
| Zoom into the waveform, measure between two points in time or clock cycles, and see who drives the data line | Recorded |
| Change the target's voltage: the outputs stay off outside the safe range, and SWD slows above 3.8 V | Imitated, with the limits in the firmware |
| Load any program and turn it off again | Imitated. The program is not run |

- The SWD recordings use a target that answers without a proper connection sequence. See the first known limit in
  [firmware/README.md](../../firmware/README.md).
- Analog output and the trigger are not in the mockup. The firmware does not control them yet.

## Files

| File | |
|---|---|
| `record.py` | Makes `recordings.js` again. Needs a git clone of the emulator with its `host_txn.py`, and Verilator. It writes the clone's commit into the recordings, and the page shows it |
| `test_mockup.mjs` | Runs every request, refusal and voltage case in Chrome. Needs Node and `playwright-core` |
