// A simulated main board. It implements core/io.h and checks the safety rules on every pin change.
#ifndef BOARD_MODEL_H
#define BOARD_MODEL_H

#include <stdbool.h>
#include <stdint.h>

#include "../core/light_frame.h"

#ifdef __cplusplus
extern "C" {
#endif

#define ANALOG_CHANNELS 2

// A fault in the board's wiring that the tests can inject
enum { WIRING_OK, WIRING_REVERSED, WIRING_SWAPPED };
// The ADC calibration record: a good one, none, or one whose checksum is wrong
enum { CAL_GOOD, CAL_NONE, CAL_CORRUPT };

typedef struct {
    double vt, vt_next;          // target voltage, and the voltage it steps to
    double vt_next_at_us;        // when, or negative for never
    double gain;                 // error of the voltage measurement, 1 = none
    int flip_bit;                // program bit to corrupt while loading, or -1
    int flip_last_word;          // bits to corrupt in word 255
    int stuck_uo;                // -1 = none, or a UO pin that is stuck
    bool stuck_high;             // at this level
    bool latch_broken;           // the output latch never sets
    int trigger_in;              // what the target drives on the trigger input: 0, 1, or -1 for nothing
    int wiring;                  // WIRING_*, see emulator_rtl.cpp
    int slow_clock;              // 1 = none, else the emulator's clock is this many times slower than the firmware set it
    bool bor_unset;              // the light microcontroller's brown-out reset option was never set
    // The I2C branch (docs/i2c-pullups.md): what the target puts on each line, and faults in the sensing path
    double ext_scl, ext_sda;    // external pull to the target supply, ohms. Negative for none
    bool stuck_scl, stuck_sda;  // the line is shorted at the connector
    double leak_scl, leak_sda;  // current into the sense node, A
    double adc_gain;            // error of the ADC and its dividers, 1 = none
    bool sense_broken;          // nothing acknowledges on the sensing bus
    bool q_broken;              // the qualification latch never sets: the relays stay at NC
    bool adc_slow;              // the ADC keeps its reset rate of 128 samples/s whatever it is told
    int cal, cal_ppm;           // CAL_*, and the gain correction in the record
    double bus_extra_us;        // added to every transfer on the sensing bus
    double bus_hang_at_us, bus_hang_us;   // the first transfer from then on takes this much longer
} board_faults_t;

// The connector's lines to the target, as the buffers see them: 0-7 = T_UIO0-7, 8-10 = T_UO0-2, 11 = T_UI1, 12 = T_UI2,
// 13 = T_UI4
#define BOARD_LINES 14

// Which buffers are on. A sending buffer takes the emulator's pin to the target, a receiver brings the target's line
// back. Neither is on unless the outputs are armed.
typedef struct {
    bool send[BOARD_LINES];
    bool receive[BOARD_LINES];   // a receiver exists for UIO0-7 and for UI1, UI2 and UI4 together; the rest is 0
    bool two_way;                // the PCA9306 or the repeater joins UIO2 and UIO3 to the target
    bool repeater;               // it is the repeater: only a low passes, and neither side pulls the other up
    bool branch;                 // the relays are on: the target's pull-ups are faults.ext_scl and ext_sda
    bool pull_up[2];             // the board's own pull-up on SCL (or SWCLK) and on SDA (or SWDIO)
} board_buffers_t;

extern board_faults_t faults;
extern int violations;           // rule violations so far, each one printed
extern int clock_divider;        // 0 = stopped
extern int armings;              // times the outputs turned on
extern bool rules_quiet;         // count violations without printing, for tests that expect one

void board_reset(void);
double board_time_us(void);
double board_vt(void);
bool board_out_en(void);
void board_buffers(board_buffers_t *b);
void board_strobe(uint8_t byte);    // a rising UIO7 with this byte on UO0-UO7
void board_clock(int cycles);    // runs the emulator's clock, if the firmware has started it
int board_cycles(void);          // emulator cycles since the firmware started the clock
// The emulator's outputs, UO and the UIO it drives, at every cycle since the clock started where either changed
int board_trace_len(void);
uint32_t board_trace(int index); // cycle << 16 | UIO << 8 | UO
bool board_all_off(void);        // no output to the target, no receiver and no capture is on
int board_analog_mv(int channel);    // 1 or 2: the voltage on the analog output, -1 when it is disconnected
uint16_t board_dac_code(int channel);   // what the DAC's register holds for that channel. It keeps it through a controller reset
int board_trigger_out(void);     // the trigger output's level, -1 when its buffer is off
int board_trigger_in(void);      // the level the trigger input passes, -1 when its receiver is off

// The light microcontroller: lights/panel.c and lights/practice.c behind a receiver on UO3
lights_t board_lights(void);     // the last valid frame it received
int board_light_frames(void);    // frames it received since board_reset
uint8_t board_light_row(void);   // the lights I2C to UART, BUSY, PASS and FAIL, bit 0 first
bool board_practice(void);       // U43 is closed: the practice target is joined to UIO2 and UIO3
// The I2C branch: Q, the relay state, and the expander's output register
bool board_qualified(void);
uint16_t board_requests(void);
#define BUS_LOG 4096
int board_bus_log(const uint8_t **bytes);   // the writes on the sensing bus since board_reset: address, count, then the bytes
int board_sda_probes(void);      // times a test load was switched onto SDA
int board_watchdog_fired(void);
// The emulator's side of U43: SCL, and what the emulator puts on SDA (0, 1, or -1 when released, which its pull-up makes
// high). Call at every change. True while the practice target holds SDA low. Never while U43 is open
bool board_practice_wires(bool scl, int sda);
void board_light_byte(int byte); // a byte arrives on UO3 without its bits being timed. LIGHT_BAD_BYTE of core/io.h for a break

// The emulator, either emulator_model.c or the real design in emulator_rtl.cpp
void emulator_reset(void);
void emulator_eval(bool clk, bool rst_n, uint8_t ui);
uint8_t emulator_uo(void);
uint8_t emulator_uio(void);     // the UIO pins the emulator drives
bool emulator_strobe(void);      // UIO7 driven high
bool emulator_target(const char *name);     // attach a target from targets.h. The simple model has none
bool emulator_send(uint8_t byte);           // the target starts a transmission, where it can
int emulator_contention(void);    // the lines the board and the target drove at once since the clock started, as a bitmask
uint32_t emulator_peek(uint32_t address);   // look into the target
int emulator_line(int line);      // the level of a connector line, or -1 when nothing drives it. The simple model has none
bool emulator_trace(const char *path);      // write the target's two wires to a file while programs run
int emulator_loaded(int bank, int address); // the word an engine's bank took since the last reset, or -1. The simple model only

#ifdef __cplusplus
}
#endif
#endif
