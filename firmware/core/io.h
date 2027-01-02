// What the session code needs from the hardware. rp2350/io_rp2350.c is the real one, test/board_model.c the simulated one.
#ifndef WB_IO_H
#define WB_IO_H

#include <stdbool.h>
#include <stdint.h>

void io_put(int pin, bool high);      // sets the level a pin drives, now or once it is an output
void io_dir(int pin, bool output);
bool io_get(int pin);
uint16_t io_read_vt(void);            // VT_SENSE, 12 bits, 4095 = 3.3 V
void io_wait_us(uint32_t us);
uint32_t io_micros(void);             // free-running, wraps
void io_clock_start(int divider);     // C_CLK = 150 MHz / divider, starting from low without a short pulse
void io_clock_stop(void);             // C_CLK back to an ordinary output, low

// The private sensing bus on GPIO31 and GPIO35: ADS1115 at 0x48 and TCA9539 at 0x74, open-drain with 4.7 kohm to 3.3 V.
// A write sends the bytes; a read sets the register pointer first. Both first
// free a slave that still holds SDA from a transfer cut short. False when no device acknowledged or a line stays low. core/i2c_bus.c
bool io_i2c_write(uint8_t address, const uint8_t *data, int count);
bool io_i2c_read(uint8_t address, uint8_t reg, uint8_t *data, int count);

// The correction of T, SCL and SDA, measured once for each board: actual = reading * (1 + gain) + offset. NULL when there is none
#define SENSE_CAL_MAGIC 0x31434157u   // "WAC1"
typedef struct {
    uint32_t magic;
    int32_t gain_ppm[3], offset_uv[3];
    uint32_t crc;                     // sense_cal_crc()
} sense_cal_t;
const sense_cal_t *io_sense_calibration(void);

// Resets the controller unless it is called again in time. Every pin then floats and the pull-down on ARM turns the outputs off. 0 ends it
void io_watchdog(uint32_t ms);

// Stores UO0-UO7 at each rising edge of the strobe on UIO7. What was stored stays readable after stopping.
#define CAPTURE_MAX 4096
#define CAPTURE_TRANSFERS (CAPTURE_MAX + 1)   // one extra strobe proves the result was truncated
void io_capture_start(void);          // forgets the old bytes
void io_capture_stop(void);
int io_capture_remaining(void);       // outstanding DMA transfers, zero at power-up
uint8_t io_capture_byte(int index);

// The light line, UO3. While listening, the pin is a serial input. Otherwise it is an ordinary pin
enum { LIGHT_NO_BYTE = -1, LIGHT_BAD_BYTE = -2 };   // nothing waiting; a break, or a byte with a bad stop bit
void io_light_listen(bool on);        // turning it on forgets what was waiting
int io_light_byte(void);
uint16_t io_monitor_changed(void);    // UO0-UO7 and UIO7, bits 0-8: which have changed since the last call

#endif
