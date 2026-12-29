// The light frame: four bytes on the UO3 line, 115,200 baud, 8 data bits, no parity, 1 stop bit, least significant bit first.
// The controller, the light microcontroller and the tests all use this file. README.md, "Light frame", describes it.
#ifndef WB_LIGHT_FRAME_H
#define WB_LIGHT_FRAME_H

#include <stdbool.h>
#include <stdint.h>

#define LIGHT_BAUD 115200
#define LIGHT_START 0xC5
#define LIGHT_GAP_US 2000           // a longer silence ends a frame that has begun, at both receivers
#define LIGHT_FRAME_BYTES 4
enum { LIGHT_I2C = 1, LIGHT_SPI = 2, LIGHT_SWD = 4, LIGHT_JTAG = 8, LIGHT_UART = 16, LIGHT_PROTOCOLS = 31 };
// PRACTICE and CONTROLLER belong to the controller, by convention only: both senders share one wire, so a program that sets them is
// believed by the light microcontroller. OUT_EN is what keeps the practice target off the lines in a normal run
enum { LIGHT_BUSY = 1, LIGHT_PASS = 2, LIGHT_FAIL = 4, LIGHT_TEST = 8, LIGHT_PRACTICE = 16, LIGHT_CONTROLLER = 32 };

typedef struct { uint8_t protocol, state; } lights_t;
typedef struct { uint8_t last[LIGHT_FRAME_BYTES]; } light_parser_t;   // the last four bytes, zero = none

static inline uint8_t light_crc(const uint8_t *bytes, int count) {   // CRC-8, polynomial 0x07, initial value 0
    uint8_t crc = 0;
    for (int i = 0; i < count; i++) {
        crc ^= bytes[i];
        for (int k = 0; k < 8; k++) crc = (uint8_t)(crc << 1) ^ (crc & 0x80 ? 0x07 : 0);
    }
    return crc;
}

static inline bool light_valid(lights_t l) {
    if (l.protocol & ~LIGHT_PROTOCOLS || l.state & 0xC0) return false;                 // reserved bits
    if ((l.state & LIGHT_PASS) && (l.state & LIGHT_FAIL)) return false;
    return !(l.state & LIGHT_PRACTICE) || (l.state & LIGHT_CONTROLLER);
}

static inline void light_build(lights_t l, uint8_t frame[LIGHT_FRAME_BYTES]) {
    frame[0] = LIGHT_START, frame[1] = l.protocol, frame[2] = l.state;
    frame[3] = light_crc(frame, 3);
}

// A gap of LIGHT_GAP_US, a break or a byte with a bad stop bit ends any frame that has begun
static inline void light_forget(light_parser_t *p) { *p = (light_parser_t){{0}}; }

// Takes one byte. True when the last four bytes are a frame, so rubbish before a frame does no harm
static inline bool light_parse(light_parser_t *p, uint8_t byte, lights_t *out) {
    for (int i = 0; i < LIGHT_FRAME_BYTES - 1; i++) p->last[i] = p->last[i + 1];
    p->last[LIGHT_FRAME_BYTES - 1] = byte;
    lights_t l = {p->last[1], p->last[2]};
    if (p->last[0] != LIGHT_START || light_crc(p->last, 3) != byte || !light_valid(l)) return false;
    light_forget(p);
    *out = l;
    return true;
}

#endif
