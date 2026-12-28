// A simulated main board. It implements core/io.h and checks the safety rules on every pin change.
#ifndef BOARD_MODEL_H
#define BOARD_MODEL_H

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define ANALOG_CHANNELS 2

typedef struct {
    double vt, vt_next;          // target voltage, and the voltage it steps to
    double vt_next_at_us;        // when, or negative for never
    double gain;                 // error of the voltage measurement, 1 = none
    int flip_bit;                // program bit to corrupt while loading, or -1
    int flip_last_word;          // bits to corrupt in word 255
    int stuck_uo;                // -1 = none, or a UO pin that is stuck
    bool stuck_high;             // at this level
    bool latch_broken;           // the output latch never sets
} board_faults_t;

extern board_faults_t faults;
extern int violations;           // rule violations so far, each one printed
extern int clock_divider;        // 0 = stopped
extern int armings;              // times the outputs turned on
extern bool rules_quiet;         // count violations without printing, for tests that expect one

void board_reset(void);
double board_time_us(void);
double board_vt(void);
bool board_out_en(void);
bool board_two_way(void);            // UIO2 and UIO3 reach the target through the two-way switch
bool board_clock_to_target(void);    // UIO2 does, through the switch or its buffer
void board_strobe(uint8_t byte);    // a rising UIO7 with this byte on UO0-UO7
void board_clock(int cycles);    // runs the emulator's clock, if the firmware has started it
bool board_all_off(void);        // no output to the target, no receiver and no capture is on
int board_analog_mv(int channel);    // 1 or 2: the voltage on the analog output, -1 when it is disconnected
uint16_t board_dac_code(int channel);   // what the DAC's register holds for that channel. It keeps it through a controller reset
int board_trigger_out(void);     // the trigger output's level, -1 when its buffer is off
int board_trigger_in(void);      // the level the trigger input passes, -1 when its receiver is off

// The emulator, either emulator_model.c or the real design in emulator_rtl.cpp
void emulator_reset(void);
void emulator_eval(bool clk, bool rst_n, uint8_t ui);
uint8_t emulator_uo(void);
bool emulator_strobe(void);      // UIO7 driven high
bool emulator_target(const char *name);     // attach a target from targets.h. The simple model has none
uint32_t emulator_peek(uint32_t address);   // look into its memory

#ifdef __cplusplus
}
#endif
#endif
