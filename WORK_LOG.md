# Work Log

Chronological record of completed work in this repository, maintained by the Guide role.

Entries are grouped by date, newest first. Each entry references the merged PR or closed issue.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

## Archives

## Entries

### 2027-01-02

- **PR for #71**: Fit the selectable I2C pull-ups to the schematic (relays, repeater, probes, ADC and expander with their
  interlocks), check them in `check_safety.py` with new fault tests, and run the study's startup sequence in the controller with
  the setting of each line reported by `status`. After review: the expander, relay, diode and gate pinouts follow their datasheets, an
  SDA probe needs the SCL hold in hardware, and the supply is watched during a run. Placement, routing and DRC of the new parts remain open.

### 2026-12-31

- **PR #58**: Use the clock divider to track an active emulator program
- **Issue #54** (closed): Use the clock divider to track whether an emulator program is running

### 2026-12-30

- **PR #56**: Build each firmware RTL test executable as its own Make target
- **PR #55**: Remove unused state from the KiCad board generator
- **PR #53**: Use TargetTest directly for mockup recordings
- **PR #52**: Count simulated light frames from the panel decoder return value
- **PR #51**: Remove the unused top, bottom and width parameters from box_symbol
- **Issue #30** (closed): Replace the shared firmware RTL test stamp with executable targets
- **Issue #26** (closed): Remove unused state from the KiCad board generator
- **Issue #36** (closed): Remove the empty Recorder subclass from mockup recording
- **Issue #48** (closed): Count simulated light frames from the panel decoder return value
- **Issue #41** (closed): Remove the unused top, bottom and width parameters from box_symbol

### 2026-12-29

- **PR #47**: ci(firmware): build the RP2350B controller image with -Werror
- **PR #45**: Load programs into Engines 1-3 from the firmware and host tool
- **PR #42**: Run the firmware, host tool and board checks in CI
- **PR #43**: feat: cap the emulator clock for a single run
- **PR #37**: Test practice-target I2C transactions and light frames against the Verilated emulator
- **Issue #46** (closed): ci(firmware): build the RP2350B controller firmware image against a SHA-pinned Pico SDK 2.3.1 with -Werror
- **Issue #44** (closed): Load programs into more than one emulator engine from the firmware and host tool
- **Issue #39** (closed): Run the firmware, host tool and board checks in CI
- **Issue #40** (closed): Let the user choose a slower bus clock, so SWD targets with a low clock limit can be used
- **Issue #35** (closed): Test whole practice-target I2C transactions and UO3 light frames against the Verilated emulator in sim_board_rtl
- **PR #33**: Add bring-up lights, test headers and a practice target to the main board
- **Issue #32** (closed): Add bring-up lights and test headers to the main board
- **Issue #24** (closed): Control the analog outputs and trigger lines from the firmware

### 2026-12-28

- **PR #31**: Render the fabrication check's views at 200 × 140
- **PR #20**: Add a clickable mockup of the control software
- **PR #28**: Control the analog outputs and trigger lines from the firmware
- **PR #27**: Test SPI, JTAG and UART against simulated targets
- **PR #29**: Check every hand-drawn symbol and footprint against the datasheet
- **PR #19**: Add a housing for the main board
- **PR #17**: Test whole I2C and SWD transactions against simulated targets
- **PR #16**: Wire the emulator's results to the controller and return them over USB
- **Issue #25** (closed): Remove full-resolution renders from the fabrication check
- **Issue #23** (closed): Test SPI, JTAG and UART against simulated targets
- **Issue #22** (closed): Check every hand-drawn symbol and its footprint against the datasheet
- **Issue #14** (closed): Let the controller read results: wire UO1-UO7 and UIO7 to it
- **PR #11**: Route both boards completely
- **PR #15**: USB command link and a Python tool for the computer
- **PR #13**: Controller firmware: start sequence, voltage check and clock choice
- **PR #12**: Support SWD at 5 V with a slower emulator clock
- **Issue #5** (closed): Lay out the main board and Icepi Zero adapter

### 2026-12-27

- **PR #10**: Place both boards by script, with the router, design rules and layout notes (part of #5)
- **PR #9**: Add main board and Icepi Zero adapter schematics
- **PR #8**: Fix the DAC choice and simulate the two-way path
- **PR #7**: Choose the main board parts from datasheets
- **PR #6**: Fix the daughterboard contacts, outline and footprints
- **PR #1**: chore(loom): Install Loom 0.20.186
- **Issue #4** (closed): Draw the main board and Icepi Zero adapter schematics
- **Issue #3** (closed): Choose the main board parts from datasheets
- **Issue #2** (closed): Fix the daughterboard contacts and outline
