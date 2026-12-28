// The practice target's I2C registers. Plain C, tested on the computer by test/test_lights.c.
//   0x00-0x02  57 42 01, fixed            0x03  protocol lights        0x04  state lights
//   0x10-0x1F  scratch, read and write    others read FF, and writes to them are ignored
#ifndef WB_PRACTICE_H
#define WB_PRACTICE_H

#include "../core/light_frame.h"

#define PRACTICE_ADDRESS 0x2A       // 7 bits

typedef struct {
    uint8_t reg;                    // counts up after each byte
    bool reg_known;                 // the first byte of a write is the register
    uint8_t scratch[16];
} practice_t;

void practice_begin(practice_t *p, bool read);          // the address matched
void practice_write(practice_t *p, uint8_t byte);
uint8_t practice_read(practice_t *p, lights_t shown);

#endif
