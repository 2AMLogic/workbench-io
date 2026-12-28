// Runs one emulator program on the target, following the safety rules in docs/concept.md and docs/schematics.md.
#ifndef WB_SESSION_H
#define WB_SESSION_H

#include <stdbool.h>
#include <stdint.h>

#define PROGRAM_WORDS 256

typedef enum { BUS_SPI, BUS_JTAG, BUS_SWD, BUS_I2C, BUS_UART, BUS_COUNT } bus_t;

typedef enum {
    SESSION_OK,
    SESSION_BAD_REQUEST,   // unknown bus, or a program that is empty or too long
    SESSION_LOAD_FAILED,   // the emulator's checksum did not match
    SESSION_NO_TARGET,     // no steady target voltage in range
    SESSION_NOT_ARMED,     // the output latch did not set
    SESSION_FAULT,         // the hardware turned the outputs off while running
    SESSION_VT_CHANGED,    // the target's voltage now needs a slower clock
    SESSION_STOPPED,       // nothing is running
} session_result_t;

void session_init(void);              // call once, first. Everything off, then waits for the supplies
session_result_t session_start(bus_t bus, const uint16_t *program, int words);
session_result_t session_poll(void);  // call often. SESSION_OK while running; stops everything on any other result
void session_stop(void);

uint32_t session_vt_mv(void);                    // the target's voltage, measured now
int session_clock_divider(bus_t bus, uint32_t measured_mv);
int session_running_divider(void);                // 0 when nothing is running

int session_result_count(void);                   // strobes seen, saturates at CAPTURE_MAX + 1

#endif
