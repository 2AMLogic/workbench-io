// Runs one emulator program on the target, following the safety rules in docs/concept.md and docs/schematics.md.
#ifndef WB_SESSION_H
#define WB_SESSION_H

#include <stdbool.h>
#include <stdint.h>

#include "light_frame.h"
#include "sense.h"

#define PROGRAM_WORDS 256
#define ENGINES 4                    // the emulator's engines, each with its own program memory
#define CLOCK_SOURCE_KHZ 150000
#define MIN_CLOCK_KHZ 3              // RP2350 GPOUT's integer divider reaches 65536. 2 kHz would need 75000.
#define ANALOG_CHANNELS 2
#define ANALOG_MAX_MV 5000           // the DAC's range on its 2.5 V reference at gain 2 (DAC80502 SBAS793A p21, p31)

typedef enum { BUS_SPI, BUS_JTAG, BUS_SWD, BUS_I2C, BUS_UART, BUS_COUNT } bus_t;

typedef enum {
    SESSION_OK,
    SESSION_BAD_REQUEST,   // unknown bus, a missing engine 0 program, a program that is empty or too long, or an unknown analog channel
    SESSION_LOAD_FAILED,   // the emulator's checksum did not match
    SESSION_NO_TARGET,     // no steady target voltage in range
    SESSION_NOT_ARMED,     // the output latch did not set
    SESSION_FAULT,         // the hardware turned the outputs off while running
    SESSION_VT_CHANGED,    // the target's voltage now needs a slower clock
    SESSION_ANALOG_RANGE,  // an analog setting above the DAC's range
    SESSION_ANALOG_VT,     // the target's voltage is too low for an analog setting: below 1.8 V, or below the channel
    SESSION_TRIGGER_RESULT,// the program sent a result byte while trigger out was on
    SESSION_STOPPED,       // nothing is running
    SESSION_BAD_CLOCK,     // the requested cap is outside MIN_CLOCK_KHZ..CLOCK_SOURCE_KHZ
    // I2C only, before any pull-up is committed (docs/i2c-pullups.md). The target supply is out of range or moved during the
    // checks; SCL or SDA is held low, or its readings do not fit one passive pull (i2c_scl, i2c_sda); the external pull
    // allows no safe setting; or the sensing bus, the expander, the qualification latch, the SCL hold or the readback failed
    SESSION_I2C_SUPPLY, SESSION_I2C_SCL, SESSION_I2C_SDA, SESSION_I2C_UNSUPPORTED, SESSION_I2C_SENSE, SESSION_I2C_CALIBRATION,
} session_result_t;

// One engine's program. No words and a count of 0: nothing is loaded into that engine.
typedef struct {
    const uint16_t *words;
    int count;                       // 1 to PROGRAM_WORDS
} program_t;

void session_init(void);              // call once, first. Everything off, then waits for the supplies
session_result_t session_start(bus_t bus, const uint16_t *program, int words, bool trigger);
session_result_t session_start_capped(bus_t bus, const uint16_t *program, int words, bool trigger, uint32_t max_khz);
// Engine 0's program, which is required, and optional ones for engines 1 to 3. Every loaded bank is checked. An engine
// without a program is left unloaded by the reset, and the emulator does not run an unloaded engine. Engine 0's program
// enables the others and gives them their pins. The two calls above load engine 0 only.
session_result_t session_start_engines(bus_t bus, const program_t programs[ENGINES], bool trigger, uint32_t max_khz);
session_result_t session_poll(void);  // call often. SESSION_OK while a program or an analog output is on; stops everything on any other result
void session_stop(void);

// Runs an I2C or SWD program against the light microcontroller, the board's own practice target. The outputs to the target
// connector are never armed, so the hardware keeps them off, and no target voltage is needed.
session_result_t session_practice(bus_t bus, const uint16_t *program, int words);
session_result_t session_practice_capped(bus_t bus, const uint16_t *program, int words, uint32_t max_khz);
bool session_practising(void);

// Shows lights on request. SESSION_BAD_REQUEST while a program or an analog output is on: the line belongs to the emulator then
session_result_t session_lights(lights_t l);

// Sets analog channel 1 or 2 to so many millivolts, 0 to turn that channel off, and closes the switch once the DAC holds
// both channels. With no program running, the outputs are armed first. With one running, a refusal leaves it alone.
session_result_t session_analog(int channel, uint32_t mv);
void session_analog_off(void);        // both channels. A running program is not stopped
bool session_analog_on(void);
uint32_t session_analog_mv(int channel);   // 0 when the channel is off
bool session_trigger_out(void);       // the trigger lines are on for the running program

uint32_t session_vt_mv(void);                    // the target's voltage, measured now
int session_clock_divider(bus_t bus, uint32_t measured_mv);
int session_running_divider(void);                // 0 when nothing is running
pull_t session_pull(bool sda);                    // the I2C pull-up setting committed for SCL or SDA. Off for every other bus

int session_result_count(void);                   // strobes seen, saturates at CAPTURE_MAX + 1

#endif
