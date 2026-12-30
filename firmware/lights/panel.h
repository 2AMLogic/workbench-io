// What the 24 lights show. Plain C, tested on the computer by test/test_lights.c.
#ifndef WB_PANEL_H
#define WB_PANEL_H

#include "../core/light_frame.h"

#define PANEL_ROWS 3
#define PANEL_LINES 16              // UIO0-UIO7, then UO0-UO7
#define FLICKER_MS 50               // a change shows as this long inverted, then this long normal

typedef struct {
    light_parser_t parser;
    lights_t shown;                 // the last valid frame
    uint8_t practice;               // LIGHT_I2C, LIGHT_SWD, or 0 while the practice target must stay off the lines
    bool allow_practice;            // off after panel_init. main.c sets it only if the brown-out reset is on
    bool refused;                   // practice was asked for and not allowed: FAIL lights until the controller's next frame
    uint8_t quiet_ms;
    uint16_t level;                 // the lines, one bit each
    uint16_t resting;               // the level each line had when its flicker began
    uint8_t flicker[PANEL_LINES];   // milliseconds left
} panel_t;

void panel_init(panel_t *p);
bool panel_byte(panel_t *p, uint8_t byte);              // a byte from the light line. True when it completes a frame
void panel_break(panel_t *p);                           // a break, or a bad stop bit
void panel_tick(panel_t *p, uint16_t level, uint16_t changed);   // every millisecond
uint8_t panel_row(const panel_t *p, int row);           // the lights to turn on in a row, bit 0 = column 0

#endif
