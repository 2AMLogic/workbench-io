// Line sensing and pull-up control for I2C: docs/i2c-pullups.md. Nothing here decides; session.c runs the sequence
#ifndef WB_SENSE_H
#define WB_SENSE_H

#include <stdbool.h>
#include <stdint.h>

#include "io.h"

typedef enum { PULL_OFF, PULL_WEAK, PULL_STRONG } pull_t;

// The expander's port bits, as requests. Every one has a pull-down, so a reset expander asks for nothing
enum {
    SENSE_I2C_MODE = 1 << 0, SENSE_QUAL_CLK = 1 << 1, SENSE_LINK = 1 << 2, SENSE_SCL_HOLD = 1 << 3,
    SENSE_SCL_WEAK = 1 << 4, SENSE_SCL_STRONG = 1 << 5, SENSE_SDA_WEAK = 1 << 6, SENSE_SDA_STRONG = 1 << 7,
    SENSE_SEL_UIO47 = 1 << 8, SENSE_RXOE_UIO47 = 1 << 9, SENSE_SCL_DOWN = 1 << 10, SENSE_SCL_UP = 1 << 11,
    SENSE_SDA_DOWN = 1 << 12, SENSE_SDA_UP = 1 << 13, SENSE_QUALIFIED = 1 << 14, SENSE_IDLE = 1 << 15,
    SENSE_OUTPUTS = 0x3FFF,   // P00 to P13 are outputs; P14 and P15 read Q and the idle indication
    SENSE_INACTIVE = SENSE_RXOE_UIO47,   // the only request that is active low: it must be high before the port drives
};

// The three ADC channels: the target supply before F2, halved, and each line at the sense node, divided by 74.8/24.9
enum { ADC_T, ADC_SCL, ADC_SDA };

typedef struct { uint32_t idle, down, up; } readings_t;   // millivolts at the sense node, before the divider

typedef enum { LINE_OK, LINE_HELD_LOW, LINE_INCONSISTENT, LINE_UNSUPPORTED, LINE_SUPPLY } line_t;

// The ADC budget of 1% plus 3 mV holds only after calibration (docs/i2c-pullups.md). False without a valid record: nothing may be measured
bool sense_calibrated(void);
uint32_t sense_cal_crc(const sense_cal_t *c);
bool sense_start(void);                      // every request off, then the ports' directions, both read back. False on a bus error
bool sense_request(uint16_t outputs);        // writes the port bits and reads the pins back. False if a pin differs
bool sense_inputs(bool *qualified, bool *idle);   // P16 and P17. False on a bus error
bool sense_adc(uint8_t channel, uint32_t *mv);     // one conversion, in volts before the divider. False on a bus error, a wrong rate, or after 3 ms
bool sense_stop(void);                       // every request off, also those kept through a controller reset, and read back. False if not confirmed. ARM must already be low

// Decides a line's setting from its readings. LINE_OK sets *pull. Fail closed: any other result commits nothing
line_t sense_line(uint32_t t_mv, const readings_t *r, pull_t *pull);
void sense_external(uint32_t t_mv, const readings_t *r, double *lo, double *hi);   // ohms: the whole interval the external pull may lie in
bool sense_supply(uint32_t t_mv);                                   // the whole interval of T is inside 1.71 to 5.42 V
bool sense_safe(uint32_t t_mv, pull_t pull, double lo, double hi);  // a setting is still right for that external pull at this supply
bool sense_high(uint32_t t_mv, uint32_t a_mv);                      // the line is a valid high
bool sense_held(uint32_t t_mv, uint32_t a_mv, double external_lo);  // the line is a valid low at J3 too, for at least this external pull
const char *pull_name(pull_t pull);
pull_t sense_pull_of(uint16_t outputs, bool sda);   // the setting a port word requests for a line. Any 11 reads as strong

#endif
