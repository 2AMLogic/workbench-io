#include "panel.h"

void panel_init(panel_t *p) { *p = (panel_t){0}; }

bool panel_byte(panel_t *p, uint8_t byte) {
    lights_t l;
    p->quiet_ms = 0;
    if (!light_parse(&p->parser, byte, &l)) return false;
    p->shown = l;
    // By convention only the controller sets these flags. Nothing here can tell who sent a frame
    if (l.state & LIGHT_CONTROLLER) {
        bool asked = l.state & LIGHT_PRACTICE && (l.protocol == LIGHT_I2C || l.protocol == LIGHT_SWD);
        p->practice = asked && p->allow_practice ? l.protocol : 0;
        p->refused = asked && !p->allow_practice;
    }
    return true;
}

void panel_break(panel_t *p) { light_forget(&p->parser); }

void panel_tick(panel_t *p, uint16_t level, uint16_t changed) {
    if (p->quiet_ms <= LIGHT_GAP_US / 1000 && ++p->quiet_ms > LIGHT_GAP_US / 1000) light_forget(&p->parser);
    for (int i = 0; i < PANEL_LINES; i++) {
        uint16_t bit = (uint16_t)(1u << i);
        if (p->flicker[i]) p->flicker[i]--;
        else if (changed & bit) {
            p->flicker[i] = 2 * FLICKER_MS;
            p->resting = (uint16_t)((p->resting & ~bit) | (p->level & bit));
        }
    }
    p->level = level;
}

uint8_t panel_row(const panel_t *p, int row) {
    if (p->shown.state & LIGHT_TEST) return 0xFF;
    if (row == 2) return (uint8_t)((p->shown.protocol & LIGHT_PROTOCOLS) | (p->shown.state & (LIGHT_BUSY | LIGHT_PASS | LIGHT_FAIL)) << 5 | (p->refused ? LIGHT_FAIL << 5 : 0));
    uint8_t on = 0;
    for (int c = 0; c < 8; c++) {
        int line = row * 8 + c;
        bool lit = p->level >> line & 1;
        if (p->flicker[line] > FLICKER_MS) lit = !(p->resting >> line & 1);      // the opposite of what it showed
        else if (p->flicker[line]) lit = p->resting >> line & 1;
        on |= (uint8_t)(lit << c);
    }
    return on;
}
