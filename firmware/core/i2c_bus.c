// io_i2c_write() and io_i2c_read() of io.h, bit by bit over its pin functions. test/test_bus.c runs this file against slaves that
// follow every edge. The simulated board answers whole transactions instead and does not link it
#include "io.h"
#include "pins.h"

// The sensing bus (docs/i2c-pullups.md): GPIO31 is SCL and GPIO35 SDA, open-drain with 4.7 kohm to 3.3 V on the board.
// 100 kHz. A pin is low when it drives 0 and released when it is an input. A line that does not rise fails the transaction
#define I2C_HALF_US 5
#define I2C_RISE_US 50
#define I2C_TRANSFER_US 1500    // five bytes take 550 us. Stretching every bit by less than I2C_RISE_US must not add up past this

static uint32_t i2c_begun;

static void i2c_release(int pin) { io_dir(pin, false); }
static void i2c_low(int pin) { io_put(pin, false); io_dir(pin, true); }

static bool i2c_clock_up(void) {   // SCL released: wait for a slave that holds it low (clock stretching)
    i2c_release(PIN_I2C_SCL);
    for (int us = 0; !io_get(PIN_I2C_SCL); us++)
        if (us >= I2C_RISE_US || io_micros() - i2c_begun >= I2C_TRANSFER_US) return false;
        else io_wait_us(1);
    return true;
}

static bool i2c_start(void) {
    i2c_release(PIN_I2C_SDA);
    if (!i2c_clock_up()) return false;
    io_wait_us(I2C_HALF_US);
    if (!io_get(PIN_I2C_SDA)) return false;   // someone holds SDA low
    i2c_low(PIN_I2C_SDA);
    io_wait_us(I2C_HALF_US);
    i2c_low(PIN_I2C_SCL);
    return true;
}

static void i2c_stop(void) {
    i2c_low(PIN_I2C_SDA);
    io_wait_us(I2C_HALF_US);
    i2c_release(PIN_I2C_SCL);
    io_wait_us(I2C_HALF_US);
    i2c_release(PIN_I2C_SDA);
    io_wait_us(I2C_HALF_US);
}

// A reset of the controller in the middle of a read leaves the slave driving its bit, and a 0 holds SDA low until SCL falls again.
// Neither chip is reset with the controller. Clock with SDA released until the slave lets go: at the latest at its acknowledge
// bit, the ninth clock. Then START and STOP at once, because an I2C slave drops what it was doing at any START, and a further
// clock could shift out another 0. Neither datasheet describes a START inside a byte, so check both chips on the bench. A bus that
// is free gets no clock. False when a line stays low
static bool i2c_free(void) {
    i2c_release(PIN_I2C_SDA);
    for (int clocks = 0;; clocks++) {
        if (!i2c_clock_up()) return false;
        io_wait_us(I2C_HALF_US);
        if (io_get(PIN_I2C_SDA)) {
            if (clocks && i2c_start()) i2c_stop();
            return true;
        }
        if (clocks == 9) return false;
        i2c_low(PIN_I2C_SCL);
        io_wait_us(I2C_HALF_US);
    }
}

// Eight bits, most significant first, then the ninth clock reads the acknowledge
static bool i2c_send(uint8_t value, bool *ack) {
    for (int i = 7; i >= 0; i--) {
        if (value >> i & 1) i2c_release(PIN_I2C_SDA); else i2c_low(PIN_I2C_SDA);
        io_wait_us(I2C_HALF_US);
        if (!i2c_clock_up()) return false;
        io_wait_us(I2C_HALF_US);
        if (value >> i & 1 && !io_get(PIN_I2C_SDA)) return false;   // a slave pulls against a 1
        i2c_low(PIN_I2C_SCL);
    }
    i2c_release(PIN_I2C_SDA);
    io_wait_us(I2C_HALF_US);
    if (!i2c_clock_up()) return false;
    io_wait_us(I2C_HALF_US);
    *ack = !io_get(PIN_I2C_SDA);
    i2c_low(PIN_I2C_SCL);
    io_wait_us(I2C_HALF_US);
    return true;
}

static bool i2c_take(uint8_t *value, bool ack) {
    uint8_t v = 0;
    i2c_release(PIN_I2C_SDA);
    for (int i = 7; i >= 0; i--) {
        io_wait_us(I2C_HALF_US);
        if (!i2c_clock_up()) return false;
        io_wait_us(I2C_HALF_US);
        v = (uint8_t)(v | io_get(PIN_I2C_SDA) << i);
        i2c_low(PIN_I2C_SCL);
    }
    if (ack) i2c_low(PIN_I2C_SDA);
    io_wait_us(I2C_HALF_US);
    if (!i2c_clock_up()) return false;
    io_wait_us(I2C_HALF_US);
    i2c_low(PIN_I2C_SCL);
    io_wait_us(I2C_HALF_US);
    i2c_release(PIN_I2C_SDA);
    *value = v;
    return true;
}

bool io_i2c_write(uint8_t address, const uint8_t *data, int count) {
    bool ack;
    i2c_begun = io_micros();
    if (!i2c_free() || !i2c_start()) return i2c_stop(), false;
    if (!i2c_send(address << 1, &ack) || !ack) return i2c_stop(), false;
    for (int i = 0; i < count; i++)
        if (!i2c_send(data[i], &ack) || !ack) return i2c_stop(), false;
    i2c_stop();
    return true;
}

bool io_i2c_read(uint8_t address, uint8_t reg, uint8_t *data, int count) {
    bool ack;
    i2c_begun = io_micros();
    if (!i2c_free() || !i2c_start()) return i2c_stop(), false;
    if (!i2c_send(address << 1, &ack) || !ack || !i2c_send(reg, &ack) || !ack) return i2c_stop(), false;
    i2c_release(PIN_I2C_SCL);   // a repeated start
    io_wait_us(I2C_HALF_US);
    if (!i2c_start() || !i2c_send((uint8_t)(address << 1 | 1), &ack) || !ack) return i2c_stop(), false;
    for (int i = 0; i < count; i++)
        if (!i2c_take(&data[i], i < count - 1)) return i2c_stop(), false;
    i2c_stop();
    return true;
}
