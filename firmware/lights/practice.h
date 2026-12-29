// The practice target's I2C registers. Plain C, tested on the computer by test/test_lights.c.
//   0x00-0x02  57 42 01, fixed            0x03  protocol lights        0x04  state lights
//   0x10-0x1F  scratch, read and write    others read FF, and writes to them are ignored
#ifndef WB_PRACTICE_H
#define WB_PRACTICE_H

#include "../core/light_frame.h"

#define PRACTICE_ADDRESS 0x2A       // 7 bits

// Option bits that must be set in FLASH_OPTR (RM0490 p85): BORF_LEV (bits 12:11, falling) and BORR_LEV (bits 10:9, rising) at level 4,
// and BOR_EN (bit 8). The part then resets when its supply falls to 2.70-2.90 V (DS13867 p43), and PRAC_OFF goes high while the
// practice switch still works, which it does down to 2.3 V. The factory leaves BOR_EN at 0. hardware/check_safety.py reads this line
#define BOR_OPTION_BITS 0x1E00u
static inline bool practice_guarded(uint32_t flash_optr) { return (flash_optr & BOR_OPTION_BITS) == BOR_OPTION_BITS; }

typedef struct {
    uint8_t reg;                    // counts up after each byte
    bool reg_known;                 // the first byte of a write is the register
    uint8_t scratch[16];
} practice_t;

void practice_begin(practice_t *p, bool read);          // the address matched
void practice_write(practice_t *p, uint8_t byte);
uint8_t practice_read(practice_t *p, lights_t shown);

#endif
