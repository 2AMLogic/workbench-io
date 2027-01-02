// The sensing bus of core/i2c_bus.c and core/sense.c, edge by edge. board_model.c answers whole transactions, so it cannot show a
// controller reset in the middle of one. Both chips stay powered through that reset and may be holding SDA low. Run with `make test`.
#include <setjmp.h>
#include <stdio.h>
#include <string.h>

#include "../core/io.h"
#include "../core/pins.h"
#include "../core/sense.h"

static int failed, passed;

static void check(bool ok, const char *test, const char *what) {
    ok ? passed++ : failed++;
    if (!ok) printf("FAIL %s: %s\n", test, what);
}

// A register device: the TCA9539, whose pointer moves within a pair (SCPS202C pp23-25), or the ADS1115 with two bytes per register
typedef struct {
    uint8_t address, reg[8], pointer, shift, sending;
    enum { IDLE, ADDRESS, POINTER, WRITE, READ } phase;
    int bit;              // clocks seen in this byte. The ninth is the acknowledge
    bool low, acked;      // it holds SDA low
} slave_t;

static slave_t slave[2];
static bool level[PIN_COUNT], output[PIN_COUNT], scl, sda, sda_short, scl_short;
static uint32_t now;
static int falls, steps, reset_at;   // reset_at: the pin change at which the controller resets, or -1
static jmp_buf reset;

static bool driven_low(int pin) { return output[pin] && !level[pin]; }

static void rise(slave_t *s) {
    if (s->phase == IDLE) return;
    if (s->bit < 8) s->shift = (uint8_t)(s->shift << 1 | sda);
    else {
        s->acked = !sda;
        if (s->phase == WRITE) s->reg[s->pointer] = s->shift, s->pointer ^= 1;   // a byte counts only once acknowledged
    }
    s->bit++;
}

static void fall(slave_t *s) {
    if (s->phase == IDLE || !s->bit) return;
    s->low = false;
    if (s->bit == 9) {
        s->bit = 0;
        if (s->phase == ADDRESS) s->phase = s->shift & 1 ? READ : POINTER;
        else if (s->phase == POINTER) s->pointer = s->shift & 7, s->phase = WRITE;
        else if (s->phase == READ && !s->acked) s->phase = IDLE;
        if (s->phase == READ) s->sending = s->reg[s->pointer], s->pointer ^= 1;
    }
    if (s->phase == READ) s->low = s->bit < 8 && !(s->sending >> (7 - s->bit) & 1);
    else if (s->bit == 8) {
        if (s->phase == ADDRESS && s->shift >> 1 != s->address) s->phase = IDLE;
        else s->low = true;
    }
}

static void settle(void) {
    bool c = !driven_low(PIN_I2C_SCL) && !scl_short;
    if (c != scl) {
        scl = c;
        if (!c) falls++;
        for (int k = 0; k < 2; k++) c ? rise(&slave[k]) : fall(&slave[k]);
    }
    bool d = !driven_low(PIN_I2C_SDA) && !slave[0].low && !slave[1].low && !sda_short;
    if (d != sda && scl)
        for (int k = 0; k < 2; k++) slave[k].phase = d ? IDLE : ADDRESS, slave[k].bit = 0, slave[k].low = false;
    sda = d;
}

static void changed(void) {
    settle();
    if (reset_at >= 0 && steps++ == reset_at) {   // every pin floats, and the code starts again
        memset(output, 0, sizeof output);
        reset_at = -1;
        settle();
        longjmp(reset, 1);
    }
}

void io_put(int pin, bool high) {
    check(!high || (pin != PIN_I2C_SCL && pin != PIN_I2C_SDA), "open drain", "a bus pin was set high");
    level[pin] = high;
    changed();
}
void io_dir(int pin, bool on) { output[pin] = on, changed(); }
bool io_get(int pin) { return pin == PIN_I2C_SCL ? scl : sda; }
void io_wait_us(uint32_t us) { now += us; }
uint32_t io_micros(void) { return now; }
const sense_cal_t *io_sense_calibration(void) { return NULL; }

static void begin(void) {
    memset(output, 0, sizeof output);
    memset(level, 0, sizeof level);
    memset(slave, 0, sizeof slave);
    slave[0].address = 0x74, slave[1].address = 0x48;
    sda_short = scl_short = false;
    scl = sda = true;
    reset_at = -1;
    falls = steps = 0;
}

static const uint8_t RETAINED[8] = {0x00, 0x00, 0x05, 0x02, 0x00, 0x00, 0x00, 0xC0};   // I2C mode and the link, as in a run

static void transfer(int kind) {
    uint8_t data[2];
    const uint8_t write[3] = {0x02, 0x05, 0x02};
    if (kind == 0) io_i2c_read(0x74, 0x00, data, 2);         // the monitor's read of Q and the idle indication
    else if (kind == 1) io_i2c_read(0x48, 0x01, data, 2);
    else io_i2c_write(0x74, write, 3);
}

// False when the transfer ended before the reset
static bool interrupted(int kind, int at) {
    reset_at = at;
    if (setjmp(reset)) return true;
    transfer(kind);
    return false;
}

// A controller reset at every pin change of each transfer. The next sense_stop() must clear the requests and change nothing else
static void resets(void) {
    int held = 0;
    for (int kind = 0; kind < 3; kind++)
        for (int fill = 0; fill < 3; fill++) {
            static const uint8_t inputs[] = {0x00, 0xFF, 0x55};
            for (int at = 0;; at++) {
                begin();
                memcpy(slave[0].reg, RETAINED, 8);
                slave[0].reg[0] = slave[0].reg[1] = slave[1].reg[0] = slave[1].reg[1] = inputs[fill];
                if (!interrupted(kind, at)) break;   // every point has been tried
                if (!sda) held++;
                uint8_t adc[8];
                memcpy(adc, slave[1].reg, 8);
                uint32_t from = now;
                check(sense_stop(), "reset", "the requests were not confirmed clear");
                check(slave[0].reg[2] == 0x00 && slave[0].reg[3] == 0x02, "reset", "a request stayed set");
                check(!memcmp(slave[0].reg + 4, RETAINED + 4, 4) && !memcmp(adc, slave[1].reg, 8), "reset", "another register changed");
                check(scl && sda && slave[0].phase == IDLE && slave[1].phase == IDLE, "reset", "the bus was left busy");
                check(now - from < 2000, "reset", "took too long");
            }
        }
    check(held > 100, "reset", "no slave was holding SDA, so nothing was tested");
}

int main(void) {
    uint8_t data[2];
    begin();
    memcpy(slave[0].reg, RETAINED, 8);
    check(io_i2c_read(0x74, 0x02, data, 2) && data[0] == 0x05 && data[1] == 0x02, "transfer", "read the wrong bytes");
    check(io_i2c_write(0x48, (const uint8_t[]){0x01, 0xC3}, 2) && slave[1].reg[1] == 0xC3, "transfer", "wrote the wrong byte");
    check(!io_i2c_write(0x20, data, 1) && scl && sda, "transfer", "an absent device acknowledged, or the bus stayed busy");
    falls = 0;
    io_i2c_write(0x74, (const uint8_t[]){0x04}, 1);
    check(falls == 19, "transfer", "a free bus got extra clocks");   // START, then nine clocks for each of two bytes

    resets();

    // A line that never comes back: refused, after nine clocks at most and within the time of one transfer for each try
    begin();
    sda_short = true, settle(), falls = 0;
    uint32_t from = now;
    check(!sense_stop() && falls == 9 && now - from < 2000, "stuck line", "SDA held low for good was accepted, or clocked for too long");
    begin();
    scl_short = true, settle();
    from = now;
    check(!sense_stop() && now - from < 2000, "stuck line", "SCL held low for good was accepted, or took too long");
    // Nothing answers at the expander's address
    begin();
    slave[0].address = 0x75;
    check(!sense_stop(), "stuck line", "no expander, but confirmed");

    printf("%d sensing-bus checks passed, %d failed\n", passed, failed);
    return failed != 0;
}
