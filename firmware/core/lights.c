#include "lights.h"

#include "io.h"
#include "pins.h"

static light_parser_t parser;
static lights_t requested;
static lights_source_t source;
static unsigned frames;
static uint32_t heard_us;       // when a poll last found a byte

void lights_init(void) {
    light_forget(&parser);
    requested = (lights_t){0, 0};
    source = LIGHTS_FROM_NONE;
    frames = 0;
    io_monitor_changed();
    io_light_listen(true);
}

// One bit is 8.68 us. Waits of 9, 9 and 8 us average 8.67 us, and no edge is more than 0.4 us from its place
static void send_byte(uint8_t byte) {
    uint32_t bits = (uint32_t)byte << 1 | 0x200;             // start bit, data, stop bit
    uint32_t done = 0;
    for (int i = 0; i < 10; i++) {
        io_put(PIN_UO3_MON, bits >> i & 1);
        uint32_t until = ((uint32_t)(i + 1) * 1000000u + LIGHT_BAUD / 2) / LIGHT_BAUD;
        io_wait_us(until - done);
        done = until;
    }
}

// The emulator's UO3 is a push-pull output that sits at 0 in reset. The 470 ohm resistor R136 is between it and this pin,
// so at most 7.4 mA flows, and the light microcontroller listens on this side of the resistor.
bool lights_send(lights_t l) {
    if (io_get(PIN_RST_N)) return false;
    l.state |= LIGHT_CONTROLLER;
    if (!light_valid(l)) return false;
    uint8_t frame[LIGHT_FRAME_BYTES];
    light_build(l, frame);
    io_light_listen(false);
    io_put(PIN_UO3_MON, true);
    io_dir(PIN_UO3_MON, true);
    io_wait_us(100);                                         // more than one byte of idle ends the break on the line
    for (int twice = 0; twice < 2; twice++)                  // an interrupt can stretch a bit and spoil one frame
        for (int i = 0; i < LIGHT_FRAME_BYTES; i++) send_byte(frame[i]);
    io_dir(PIN_UO3_MON, false);
    io_put(PIN_UO3_MON, false);
    io_light_listen(true);
    light_forget(&parser);
    requested = l;
    source = LIGHTS_FROM_CONTROLLER;
    return true;
}

void lights_poll(void) {
    lights_t l;
    int n = 0;
    for (int byte; n < 64 && (byte = io_light_byte()) != LIGHT_NO_BYTE; n++) {
        if (byte == LIGHT_BAD_BYTE) light_forget(&parser);
        // The controller's own flag cannot come from the emulator
        else if (light_parse(&parser, (uint8_t)byte, &l) && !(l.state & LIGHT_CONTROLLER)) {
            requested = l;
            source = LIGHTS_FROM_EMULATOR;
            frames++;
        }
    }
    // Bytes carry no time of arrival, so only a poll that finds nothing can tell that the line has been quiet
    if (n) heard_us = io_micros();
    else if (io_micros() - heard_us > LIGHT_GAP_US) light_forget(&parser);
}

lights_t lights_requested(void) { return requested; }
lights_source_t lights_source(void) { return source; }
unsigned lights_frames(void) { return frames; }
uint16_t lights_line_changes(void) { return io_monitor_changed(); }
