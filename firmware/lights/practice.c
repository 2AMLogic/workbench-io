#include "practice.h"

void practice_begin(practice_t *p, bool read) {
    if (!read) p->reg_known = false;
}

void practice_write(practice_t *p, uint8_t byte) {
    if (!p->reg_known) {
        p->reg = byte;
        p->reg_known = true;
        return;
    }
    if (p->reg >= 0x10 && p->reg < 0x20) p->scratch[p->reg - 0x10] = byte;
    p->reg++;
}

uint8_t practice_read(practice_t *p, lights_t shown) {
    uint8_t reg = p->reg++;
    if (reg >= 0x10 && reg < 0x20) return p->scratch[reg - 0x10];
    switch (reg) {
    case 0x00: return 0x57;
    case 0x01: return 0x42;
    case 0x02: return 0x01;
    case 0x03: return shown.protocol;
    case 0x04: return shown.state;
    default: return 0xFF;
    }
}
