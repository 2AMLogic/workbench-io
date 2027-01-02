#include "session.h"

#include <math.h>
#include <stdlib.h>

#include "io.h"
#include "lights.h"
#include "pins.h"

#define SUPPLY_WAIT_US 30000    // U40 releases the two-way switch 12 to 28 ms after 3.3 V is good
#define TWO_WAY_WAIT_US 1000
#define VT_STEADY_MS 50         // VT_SENSE settles with 5 ms (50 kohm, 100 nF), so ten time constants
#define VT_TIMEOUT_MS 200
#define EDGE_US 1
#define PROBE_SETTLE_US 200     // docs/i2c-pullups.md: over 13 time constants even at 100 kohm and 145 pF
#define PROBE_OPEN_US 250
#define RELAY_SETTLE_US 10000
#define QUALIFY_US 100000       // from closing the relays to arming: both passes on both lines (docs/i2c-pullups.md)
#define WATCHDOG_MS 200         // ends a hang that the time limits cannot see
#define MONITOR_US 10000        // how often a running I2C program has its supply and its latch checked

// Analog outputs. The margin covers the measurement error, assumed to be 4%: a channel is accepted up to 95% of the
// measured VT and turns off when it is above 96% of it, so an accepted channel does not trip at once and none stays on above the
// target's real voltage. The buffer's 1.8 V supply (docs/parts.md) is judged with the same margins.
#define ANALOG_MIN_MV 1800
#define ANALOG_SET_PCT 95
#define ANALOG_TRIP_PCT 96
// From the last DAC frame to closing the switch. The DAC's 5 us settling time and 2 V/us slew rate are typical values only
// (SBAS793A p7), and its output reaches the buffer through 100 kohm, so this is a wide margin, not a datasheet limit.
#define ANALOG_SETTLE_US 1000
#define DAC_BIT_US 1            // also gives the DAC its 160 ns CS high time and 1 us between updates (DAC80502 SBAS793A p9)
enum { DAC_GAIN = 0x04, DAC_A = 0x08, DAC_B = 0x09 };   // SBAS793A p27

#define BIT(pin) (1ull << (pin))

typedef struct {
    uint64_t send;       // SEL_ pins to drive high
    uint64_t receive;    // RXOE_ pins to drive low
    bool swd_pull_up;
    uint8_t divider;     // of 150 MHz, before voltage and user limits
} bus_setup_t;

// Signals: "Every signal used by the shipped programs" in docs/parts.md. Clocks: its "Speed" section.
static const bus_setup_t SETUP[BUS_COUNT] = {
    [BUS_SPI] = {BIT(PIN_SEL_UIO0) | BIT(PIN_SEL_UIO1) | BIT(PIN_SEL_UIO3), BIT(PIN_RXOE_UIO2), false, 6},
    [BUS_JTAG] = {BIT(PIN_SEL_UIO0) | BIT(PIN_SEL_UIO1) | BIT(PIN_SEL_UIO3), BIT(PIN_RXOE_UIO2), false, 3},
    [BUS_SWD] = {BIT(PIN_SEL_UIO2) | BIT(PIN_SEL_TW), 0, true, 9},
    [BUS_I2C] = {0, 0, false, 3},      // the expander's I2C_MODE replaces SEL_TW: the relays move both lines to the repeater
    [BUS_UART] = {BIT(PIN_SEL_UO0), BIT(PIN_RXOE_UI), false, 3},
};

static const uint8_t LIGHT_OF[BUS_COUNT] = {
    [BUS_SPI] = LIGHT_SPI, [BUS_JTAG] = LIGHT_JTAG, [BUS_SWD] = LIGHT_SWD, [BUS_I2C] = LIGHT_I2C, [BUS_UART] = LIGHT_UART};

static bool practising;                  // running, with the practice target instead of a real one
static bool capture_started;
static bus_t running_bus;
static int running_divider;              // zero when no emulator program is running
static bool trigger_out;                 // UO2 and the UI4 receiver are on for this program
static bool analog_on;                   // the analog switch is closed
static pull_t pulls[2];                  // the I2C pull-ups committed for SCL and SDA. Both or neither
static double external[2][2];            // the lowest and highest external pull each line may have, from its probes
static uint32_t monitored_at;
static bool requests_clear;              // the expander confirmed at the last stop that it asks for nothing
static uint32_t analog_mv[ANALOG_CHANNELS];   // what each channel is set to, 0 = off. The DAC holds both when the switch closes

static void drive(int pin, bool high) {
    io_put(pin, high);
    io_dir(pin, true);
}

static void put_all(uint64_t pins, bool high) {
    for (int p = 0; p < PIN_COUNT; p++)
        if (pins & BIT(p)) io_put(p, high);
}

static bool conflicts(const bus_setup_t *s) {
    // A receiver and the two-way switch must never drive UIO2 or UIO3 together
    return (s->send & BIT(PIN_SEL_TW)) && (s->receive & (BIT(PIN_RXOE_UIO2) | BIT(PIN_RXOE_UIO3)));
}

// One 24-bit frame: the register, then 16 bits, most significant first. The DAC samples SDI on SCLK's falling edge and
// takes the register when CS rises (DAC80502 SBAS793A p23).
static void dac_write(uint8_t reg, uint16_t data) {
    uint32_t frame = (uint32_t)reg << 16 | data;
    io_put(PIN_DAC_CS_N, false);
    for (int i = 23; i >= 0; i--) {
        io_put(PIN_DAC_SDI, (frame >> i) & 1);
        io_put(PIN_DAC_SCK, true);
        io_wait_us(DAC_BIT_US);
        io_put(PIN_DAC_SCK, false);
        io_wait_us(DAC_BIT_US);
    }
    io_put(PIN_DAC_CS_N, true);
    io_put(PIN_DAC_SDI, false);
    io_wait_us(DAC_BIT_US);
}

static void dac_set(int channel, uint32_t mv) {   // channel from 0. Equation 1 with 2.5 V, no divider and gain 2 (p21)
    uint32_t code = (mv * 65536 + ANALOG_MAX_MV / 2) / ANALOG_MAX_MV;
    dac_write((uint8_t)(DAC_A + channel), code > 0xFFFF ? 0xFFFF : (uint16_t)code);
}

// Both channels stay below VT, and the buffer keeps its 1.8 V supply
static bool analog_suits(uint32_t vt_mv, int pct) {
    if (ANALOG_MIN_MV * 100 > vt_mv * pct) return false;
    for (int c = 0; c < ANALOG_CHANNELS; c++)
        if (analog_mv[c] * 100 > vt_mv * pct) return false;
    return true;
}

// ARM goes low first: that alone clears the hardware latch and turns every output off.
static void pins_off(void) {
    drive(PIN_ARM, false);
    drive(PIN_ARM_CLK, false);
    for (int p = PIN_RXOE_UIO3; p <= PIN_RXOE_UI; p++) drive(p, true);
    for (int p = PIN_SEL_UIO0; p <= PIN_SEL_UO2; p++) drive(p, false);
    drive(PIN_SEL_TW, false);
    drive(PIN_SEL_AN, false);
    pulls[0] = pulls[1] = PULL_OFF;
    analog_on = trigger_out = false;
    analog_mv[0] = analog_mv[1] = 0;
    io_dir(PIN_SWD_PU, false);
    io_clock_stop();
    io_capture_stop();
    drive(PIN_RST_N, false);
    for (int p = PIN_C_UI0; p <= PIN_C_UI7; p++) drive(p, false);
}

static void all_off(void) {
    pins_off();
    requests_clear = sense_stop();
    io_watchdog(0);                      // last, so that a hang in here still ends. ARM is already low
}

void session_init(void) {
    pins_off();
    capture_started = false;
    running_divider = 0;
    practising = false;
    for (int p = PIN_UO0_MON; p <= PIN_UIO7_MON; p++) io_dir(p, false);
    io_dir(PIN_OUT_EN, false);
    io_dir(PIN_OUT_OK, false);
    drive(PIN_DAC_CS_N, true);
    drive(PIN_DAC_SCK, false);
    drive(PIN_DAC_SDI, false);
    drive(PIN_LED_STATUS, false);
    // On a shared chip, SEL_INC pulses would pick our design here. The number is not known yet, so none are sent.
    drive(PIN_SEL_INC, false);
    drive(PIN_SEL_RST_N, true);
    drive(PIN_ENA, true);
    io_wait_us(SUPPLY_WAIT_US);
    // U62 resets with HOST_OK, not with the controller. Clear any retained requests once its supplies are ready,
    // including I2C_MODE which otherwise masks SEL_TW and prevents U9 from arming after a watchdog reset.
    // If that is not confirmed, session_poll() says so, and every later stop tries again.
    requests_clear = sense_stop();
    io_watchdog(0);
    // The DAC has no reset line and keeps its registers while its own 5 V stays up, so zero is written, not assumed.
    // Gain 2 on both channels is also the power-up default (SBAS793A p31); p37 lists setting the gain before the data.
    dac_write(DAC_GAIN, 0x0003);
    dac_write(DAC_A, 0);
    dac_write(DAC_B, 0);
    lights_init();
    lights_send((lights_t){0, 0});   // RST_N is low. A controller reset must not leave old lights on
}

// Everything off, then the lights: the protocol and any verdict stay, BUSY goes out
static void stop_and_show(bool failed) {
    bool was_running = running_divider != 0;
    lights_poll();                   // the emulator's last frame may still be waiting
    all_off();
    running_divider = 0;
    practising = false;
    lights_t l = lights_requested();
    if (failed) l.state = LIGHT_FAIL;
    else if (was_running || l.state & LIGHT_BUSY) l.state &= LIGHT_PASS | LIGHT_FAIL;
    else return;
    lights_send(l);
}

void session_stop(void) { stop_and_show(false); }

session_result_t session_lights(lights_t l) {
    if (running_divider || analog_on || !light_valid(l) || l.state & LIGHT_PRACTICE) return SESSION_BAD_REQUEST;
    all_off();
    return lights_send(l) ? SESSION_OK : SESSION_BAD_REQUEST;
}

uint32_t session_vt_mv(void) {
    uint32_t sum = 0;
    for (int i = 0; i < 16; i++) sum += io_read_vt();
    return (sum * 6600u + 16u * 4095u / 2) / (16u * 4095u);   // the divider halves VT
}

int session_clock_divider(bus_t bus, uint32_t measured_mv) {
    // SWD replies need more time at low VT, sends at high VT. With 4% measurement error
    // and up to 75 mV across F2, 1900–3800 mV stays inside the /9 simulation (docs/parts.md).
    if (bus == BUS_SWD) {
        if (measured_mv < 1900) return 10;
        if (measured_mv > 3800) return 11;
    }
    return SETUP[bus].divider;
}

int session_running_divider(void) { return running_divider; }
pull_t session_pull(bool sda) { return pulls[sda]; }

int session_result_count(void) {
    return capture_started ? CAPTURE_TRANSFERS - io_capture_remaining() : 0;
}

static void clock_edge(void) {
    io_wait_us(EDGE_US);
    io_put(PIN_C_CLK, true);
    io_wait_us(EDGE_US);
    io_put(PIN_C_CLK, false);
}

static uint8_t shown_crc(bool high_byte) {
    io_put(PIN_C_UI1, high_byte);
    io_wait_us(EDGE_US);
    uint8_t byte = 0;
    for (int i = 0; i < 8; i++) byte |= (uint8_t)(io_get(PIN_UO0_MON + i) << i);
    return byte;
}

static uint16_t crc16(uint16_t crc, uint16_t word) {
    for (int i = 15; i >= 0; i--) crc = (uint16_t)(crc << 1) ^ (((crc >> 15) ^ (word >> i)) & 1 ? 0x1021 : 0);
    return crc;
}

// Loads through the emulator's serial load phase. UI7 is high throughout, which also holds the outputs off in hardware.
// UI3 and UI2 select the engine's bank. Each bank has its own checksum, which starts at zero, and the emulator shows the
// one of the bank that last took a word. It is compared after every word. No error within one word can leave a 16-bit CRC
// unchanged, so a wrong word is caught. The rest of a loaded bank is filled with HALT. The reset marks every bank as not
// loaded, so an engine without a program does not run what an earlier load left in its memory.
static bool load(const program_t programs[ENGINES]) {
    io_put(PIN_RST_N, false);
    io_put(PIN_C_UI7, true);
    for (int i = 0; i < 10; i++) clock_edge();
    io_put(PIN_RST_N, true);
    clock_edge();
    for (int engine = 0; engine < ENGINES; engine++) {
        const program_t *p = &programs[engine];
        if (!p->count) continue;
        io_put(PIN_C_UI2, engine & 1);
        io_put(PIN_C_UI3, engine >> 1);
        uint16_t crc = 0;
        for (int n = 0; n < PROGRAM_WORDS; n++) {
            uint16_t word = n < p->count ? p->words[n] : 0xF000;
            for (int i = 15; i >= 0; i--) {
                io_put(PIN_C_UI0, (word >> i) & 1);
                clock_edge();
            }
            crc = crc16(crc, word);
            if (shown_crc(false) != (crc & 0xFF) || shown_crc(true) != crc >> 8) return false;
        }
    }
    for (int p = PIN_C_UI0; p <= PIN_C_UI3; p++) io_put(p, false);
    io_put(PIN_C_UI7, false);
    clock_edge();   // enters the run phase. The programs are now stopped before their first instruction
    return true;
}

// OUT_OK must stay high while VT_SENSE settles, or a target that has just been plugged in would read too low.
static bool target_is_steady(void) {
    int steady = 0;
    for (int ms = 0; ms < VT_TIMEOUT_MS && steady < VT_STEADY_MS; ms++) {
        io_wait_us(1000);
        steady = io_get(PIN_OUT_OK) ? steady + 1 : 0;
    }
    return steady >= VT_STEADY_MS;
}

static session_result_t stop_with(session_result_t why) {
    stop_and_show(true);
    return why;
}

// The latch did not set outside I2C mode. The expander may still ask for that mode, which blocks the latch: name that cause
static session_result_t not_armed(void) { return stop_with(requests_clear ? SESSION_NOT_ARMED : SESSION_I2C_SENSE); }

#define REQUEST(bits) (SENSE_INACTIVE | SENSE_I2C_MODE | (bits))

// Idle, down and up of one line, twice. Each probe is released as soon as it is read
static bool i2c_probe(int line, uint16_t hold, readings_t r[2]) {
    static const uint16_t probe[2][2] = {{SENSE_SCL_DOWN, SENSE_SCL_UP}, {SENSE_SDA_DOWN, SENSE_SDA_UP}};
    uint8_t channel = (uint8_t)(ADC_SCL + line);
    for (int pass = 0; pass < 2; pass++) {
        if (!sense_adc(channel, &r[pass].idle)) return false;
        for (int up = 0; up < 2; up++) {
            if (!sense_request(REQUEST(hold | probe[line][up]))) return false;
            io_wait_us(PROBE_SETTLE_US);
            if (!sense_adc(channel, up ? &r[pass].up : &r[pass].down)) return false;
            if (!sense_request(REQUEST(hold))) return false;
            io_wait_us(PROBE_OPEN_US);
        }
    }
    return true;
}

// Both passes must agree, and give the same setting with the supply as it was before and after them
static session_result_t i2c_decide(int line, uint32_t before, uint32_t after, const readings_t r[2], pull_t *chosen) {
    const session_result_t refused = line ? SESSION_I2C_SDA : SESSION_I2C_SCL;
    const uint32_t a[3] = {r[0].idle, r[0].down, r[0].up}, b[3] = {r[1].idle, r[1].down, r[1].up}, t[2] = {before, after};
    for (int k = 0; k < 3; k++)
        if (llabs((long long)a[k] - b[k]) > 2 * (a[k] / 100 + b[k] / 100 + 6)) return refused;
    external[line][0] = INFINITY, external[line][1] = 0;
    for (int k = 0; k < 4; k++) {
        pull_t pull = PULL_OFF;
        double lo, hi;
        line_t got = sense_line(t[k >> 1], &r[k & 1], &pull);
        if (got != LINE_OK) return got == LINE_SUPPLY ? SESSION_I2C_SUPPLY : got == LINE_UNSUPPORTED ? SESSION_I2C_UNSUPPORTED : refused;
        if (k && pull != *chosen) return SESSION_I2C_UNSUPPORTED;
        *chosen = pull;
        sense_external(t[k >> 1], &r[k & 1], &lo, &hi);
        external[line][0] = fmin(external[line][0], lo);
        external[line][1] = fmax(external[line][1], hi);
    }
    return SESSION_OK;
}

static bool i2c_moved(uint32_t a, uint32_t b) { return llabs((long long)a - b) > 10 + (long long)a / 100; }

static session_result_t i2c_checks(uint32_t vt_mv) {
    readings_t r[2];
    uint32_t t[3], mv, begun;
    bool qualified, idle;
    pull_t chosen[2] = {PULL_OFF, PULL_OFF};
    // 1. The expander with every request off, then I2C mode. The supply, before any probe
    if (!sense_calibrated()) return SESSION_I2C_CALIBRATION;
    if (!sense_start() || !sense_request(REQUEST(0)) || !sense_adc(ADC_T, &t[0])) return SESSION_I2C_SENSE;
    if (!sense_supply(t[0])) return SESSION_I2C_SUPPLY;
    // VT_SENSE is T after F2: with its 4% error it cannot read above T by more than that, nor below T less the 75 mV F2 can drop
    double t_v = t[0] / 1000.0, vt_v = vt_mv / 1000.0;
    if (vt_v > 1.04 * t_v + 0.01 || vt_v < 0.96 * (t_v - 0.075) - 0.01) return SESSION_I2C_SUPPLY;
    // 2. Qualify: a clock edge sets Q, the relays close, and K3's contact and both emulator lines read back
    begun = io_micros();
    if (!sense_request(REQUEST(SENSE_QUAL_CLK))) return SESSION_I2C_SENSE;
    io_wait_us(EDGE_US);
    if (!sense_request(REQUEST(0))) return SESSION_I2C_SENSE;
    io_wait_us(RELAY_SETTLE_US);
    if (!sense_inputs(&qualified, &idle) || !qualified || !idle || io_get(PIN_OUT_EN)) return SESSION_I2C_SENSE;
    // 3. SCL alone, up to its decision. An unsafe SCL ends here, before anything moves SDA
    for (int line = 0; line < 2; line++) {
        uint16_t hold = line ? SENSE_SCL_HOLD : 0;
        if (line) {   // SCL stays held from here until SDA has risen in step 4, so SDA cannot signal START
            if (!sense_request(REQUEST(hold))) return SESSION_I2C_SENSE;
            io_wait_us(PROBE_SETTLE_US);
            if (!sense_adc(ADC_SCL, &mv)) return SESSION_I2C_SENSE;
            if (!sense_held(t[1], mv, external[0][0])) return SESSION_I2C_SCL;
        }
        if (!i2c_probe(line, hold, r) || !sense_adc(ADC_T, &t[line + 1])) return SESSION_I2C_SENSE;
        if (i2c_moved(t[0], t[line + 1])) return SESSION_I2C_SUPPLY;
        session_result_t got = i2c_decide(line, t[line], t[line + 1], r, &chosen[line]);
        if (got != SESSION_OK) return got;
    }
    if (!sense_safe(t[2], chosen[0], external[0][0], external[0][1])) return SESSION_I2C_SUPPLY;
    // 4. Commit: the selections with SCL still held, then ARM_CLK. SDA rises first, then the hold goes, then the link
    uint16_t out = 0;
    for (int line = 0; line < 2; line++)
        out |= (uint16_t)((chosen[line] == PULL_WEAK ? SENSE_SCL_WEAK : chosen[line] == PULL_STRONG ? SENSE_SCL_STRONG : 0) << (2 * line));
    if (!sense_request(REQUEST(out | SENSE_SCL_HOLD))) return SESSION_I2C_SENSE;
    if (io_micros() - begun > QUALIFY_US) return SESSION_I2C_SENSE;
    io_put(PIN_ARM_CLK, true);
    io_wait_us(EDGE_US);
    io_put(PIN_ARM_CLK, false);
    io_wait_us(TWO_WAY_WAIT_US);
    if (!io_get(PIN_OUT_EN) || !io_get(PIN_OUT_OK)) return SESSION_NOT_ARMED;
    if (!sense_adc(ADC_SDA, &mv)) return SESSION_I2C_SENSE;
    if (!sense_high(t[2], mv)) return SESSION_I2C_SDA;
    if (!sense_request(REQUEST(out))) return SESSION_I2C_SENSE;
    io_wait_us(PROBE_SETTLE_US);
    if (!sense_adc(ADC_SCL, &mv)) return SESSION_I2C_SENSE;
    if (!sense_high(t[2], mv)) return SESSION_I2C_SCL;
    if (!sense_inputs(&qualified, &idle) || !qualified || !idle || !sense_request(REQUEST(out | SENSE_LINK))) return SESSION_I2C_SENSE;
    io_wait_us(TWO_WAY_WAIT_US);
    if (!sense_inputs(&qualified, &idle) || !qualified || !idle) return SESSION_I2C_SENSE;
    for (int line = 0; line < 2; line++) {
        if (!sense_adc((uint8_t)(ADC_SCL + line), &mv)) return SESSION_I2C_SENSE;
        if (!sense_high(t[2], mv)) return line ? SESSION_I2C_SDA : SESSION_I2C_SCL;
    }
    pulls[0] = chosen[0];
    pulls[1] = chosen[1];
    return SESSION_OK;
}

// While a program runs: the latch still holds the relays, and both settings are still safe at the present supply
static session_result_t i2c_monitor(void) {
    uint32_t t;
    bool qualified, idle;      // idle follows the data now
    if (!sense_inputs(&qualified, &idle) || !qualified || !sense_adc(ADC_T, &t)) return SESSION_I2C_SENSE;
    for (int line = 0; line < 2; line++)
        if (!sense_safe(t, pulls[line], external[line][0], external[line][1])) return SESSION_I2C_SUPPLY;
    monitored_at = io_micros();
    return SESSION_OK;
}

// The sequence of docs/i2c-pullups.md for the I2C bus. Qualifies the supply, estimates the pull on each line with the probes,
// then commits both settings, or neither. ARM is high and OUT_OK steady on entry; the program is loaded and stopped
static session_result_t i2c_qualify(uint32_t vt_mv) {
    io_watchdog(WATCHDOG_MS);
    session_result_t r = i2c_checks(vt_mv);
    if (r == SESSION_OK) r = i2c_monitor();      // the supply once more, against the settings that are now on
    if (r != SESSION_OK) return stop_with(r);
    io_watchdog(0);
    return SESSION_OK;
}

static bool bad_program(bus_t bus, const program_t programs[ENGINES]) {
    if ((unsigned)bus >= BUS_COUNT || conflicts(&SETUP[bus]) || !programs[0].count) return true;
    for (int e = 0; e < ENGINES; e++) {
        const program_t *p = &programs[e];
        if ((p->words || p->count) && (!p->words || p->count < 1 || p->count > PROGRAM_WORDS)) return true;
    }
    return false;
}

static int divider_for_cap(uint32_t max_khz) {
    if (max_khz < MIN_CLOCK_KHZ || max_khz > CLOCK_SOURCE_KHZ) return 0;
    return (CLOCK_SOURCE_KHZ + max_khz - 1) / max_khz;   // round the divider up so the actual clock meets the cap
}

static session_result_t start_clock(bus_t bus, int bus_divider, int cap_divider) {
    running_bus = bus;
    running_divider = bus_divider > cap_divider ? bus_divider : cap_divider;
    io_capture_start();
    capture_started = true;
    io_clock_start(running_divider);
    return SESSION_OK;
}

session_result_t session_start(bus_t bus, const uint16_t *program, int words, bool trigger) {
    return session_start_capped(bus, program, words, trigger, CLOCK_SOURCE_KHZ);
}

session_result_t session_start_capped(bus_t bus, const uint16_t *program, int words, bool trigger, uint32_t max_khz) {
    const program_t programs[ENGINES] = {{program, words}};
    return session_start_engines(bus, programs, trigger, max_khz);
}

session_result_t session_start_engines(bus_t bus, const program_t programs[ENGINES], bool trigger, uint32_t max_khz) {
    int cap_divider = divider_for_cap(max_khz);
    if (!cap_divider) return SESSION_BAD_CLOCK;
    session_stop();
    if (bad_program(bus, programs)) return SESSION_BAD_REQUEST;
    bus_setup_t s = SETUP[bus];
    if (trigger) {   // the trigger lines: UO2's sending buffer and the UI4 receiver, which it shares with UI1 and UI2
        s.send |= BIT(PIN_SEL_UO2);
        s.receive |= BIT(PIN_RXOE_UI);
    }

    lights_send((lights_t){LIGHT_OF[bus], LIGHT_BUSY});   // also takes the practice target off the lines
    if (!load(programs)) return stop_with(SESSION_LOAD_FAILED);

    io_put(PIN_ARM, true);      // allows OUT_OK to rise. Outputs still wait for the arming pulse
    if (!target_is_steady()) return stop_with(SESSION_NO_TARGET);
    uint32_t mv = session_vt_mv();
    int divider = session_clock_divider(bus, mv);
    if (bus == BUS_I2C) {
        // No select of the old path: the expander's I2C_MODE moves both lines to the repeater, and the pulls follow the checks.
        // Only the trigger lines, if any, are selected directly
        put_all(s.send, true);
        session_result_t r = i2c_qualify(mv);
        if (r != SESSION_OK) return r;
    } else {
        put_all(s.send, true);
        if (s.swd_pull_up) drive(PIN_SWD_PU, true);
        io_put(PIN_ARM_CLK, true);
        io_wait_us(EDGE_US);
        io_put(PIN_ARM_CLK, false);
        io_wait_us(TWO_WAY_WAIT_US);
        if (!io_get(PIN_OUT_EN) || !io_get(PIN_OUT_OK)) return not_armed();
    }

    // Arming was checked before the last conversions, each 3 ms long. Look again before a receiver turns on, and last before the clock
    if (!io_get(PIN_OUT_EN) || !io_get(PIN_OUT_OK)) return stop_with(SESSION_NOT_ARMED);
    if (s.receive & BIT(PIN_RXOE_UI)) {   // the receiver will drive these
        io_dir(PIN_C_UI1, false);
        io_dir(PIN_C_UI2, false);
        io_dir(PIN_C_UI4, false);
    }
    put_all(s.receive, false);
    io_wait_us(EDGE_US);
    trigger_out = trigger;
    if (!io_get(PIN_OUT_EN) || !io_get(PIN_OUT_OK)) return stop_with(SESSION_NOT_ARMED);
    return start_clock(bus, divider, cap_divider);
}

// ARM stays low, so OUT_EN cannot be set. The practice switch needs OUT_EN low, and the light microcontroller closes it when
// it reads the PRACTICE flag. No receiver and no two-way switch is turned on: they would drive the same two lines.
session_result_t session_practice(bus_t bus, const uint16_t *program, int words) {
    return session_practice_capped(bus, program, words, CLOCK_SOURCE_KHZ);
}

session_result_t session_practice_capped(bus_t bus, const uint16_t *program, int words, uint32_t max_khz) {
    int cap_divider = divider_for_cap(max_khz);
    if (!cap_divider) return SESSION_BAD_CLOCK;
    session_stop();
    const program_t programs[ENGINES] = {{program, words}};
    if (bad_program(bus, programs) || (bus != BUS_I2C && bus != BUS_SWD)) return SESSION_BAD_REQUEST;
    lights_send((lights_t){LIGHT_OF[bus], LIGHT_BUSY | LIGHT_PRACTICE});
    if (!load(programs)) return stop_with(SESSION_LOAD_FAILED);
    if (io_get(PIN_OUT_EN)) return stop_with(SESSION_FAULT);
    if (SETUP[bus].swd_pull_up) drive(PIN_SWD_PU, true);
    practising = true;
    return start_clock(bus, SETUP[bus].divider, cap_divider);
}

bool session_practising(void) { return practising; }

session_result_t session_poll(void) {
    lights_poll();
    if (practising) return io_get(PIN_OUT_EN) ? stop_with(SESSION_FAULT) : SESSION_OK;
    if (!running_divider && !analog_on) return requests_clear ? SESSION_STOPPED : SESSION_I2C_SENSE;
    if (!io_get(PIN_OUT_EN) || !io_get(PIN_OUT_OK)) return stop_with(SESSION_FAULT);
    uint32_t mv = session_vt_mv();
    if (running_divider && running_bus == BUS_I2C && io_micros() - monitored_at >= MONITOR_US) {
        session_result_t r = i2c_monitor();
        if (r != SESSION_OK) return stop_with(r);
    }
    if (running_divider && session_clock_divider(running_bus, mv) > running_divider) return stop_with(SESSION_VT_CHANGED);
    if (analog_on && !analog_suits(mv, ANALOG_TRIP_PCT)) return stop_with(SESSION_ANALOG_VT);
    // UO2 is bit 2 of every result byte, so a program that sends results cannot keep the trigger line
    if (trigger_out && session_result_count() > 0) return stop_with(SESSION_TRIGGER_RESULT);
    return SESSION_OK;
}

session_result_t session_analog(int channel, uint32_t mv) {
    if (channel < 1 || channel > ANALOG_CHANNELS) return SESSION_BAD_REQUEST;
    if (mv > ANALOG_MAX_MV) return SESSION_ANALOG_RANGE;
    if (practising) return SESSION_BAD_REQUEST;   // analog needs the outputs armed, and that ends the practice
    int c = channel - 1;
    if (mv == 0 && analog_mv[c] == 0) return SESSION_OK;

    bool armed = running_divider || analog_on;
    if (!armed) {   // nothing is on, as after a stop. Arm as for a program, without loading one
        session_stop();
        drive(PIN_RST_N, true);
        io_put(PIN_ARM, true);
        if (!target_is_steady()) return stop_with(SESSION_NO_TARGET);
    } else if (!io_get(PIN_OUT_EN) || !io_get(PIN_OUT_OK)) {
        return stop_with(SESSION_FAULT);   // the hardware turned the outputs off since the last poll
    }
    uint32_t was = analog_mv[c];
    analog_mv[c] = mv;
    if (mv && !analog_suits(session_vt_mv(), ANALOG_SET_PCT)) {   // turning a channel off is always allowed
        analog_mv[c] = was;
        return armed ? SESSION_ANALOG_VT : stop_with(SESSION_ANALOG_VT);
    }
    if (!armed) {
        io_put(PIN_ARM_CLK, true);
        io_wait_us(EDGE_US);
        io_put(PIN_ARM_CLK, false);
        io_wait_us(TWO_WAY_WAIT_US);
        if (!io_get(PIN_OUT_EN) || !io_get(PIN_OUT_OK)) return not_armed();
    }
    if (!analog_mv[0] && !analog_mv[1]) {   // the last channel went to 0 V
        session_analog_off();
        return SESSION_OK;
    }

    // The DAC first, then the switch: both channels hold their value when it closes, so no output jumps to an old one.
    // docs/schematics.md rule 4: nothing is written to the DAC, and no switch closes, while the hardware says VT is out of range.
    // Each frame takes about 50 us, so that is checked before every one
    for (int i = 0; i < ANALOG_CHANNELS; i++) {
        if (analog_on && i != c) continue;   // the switch is closed and the other channel already holds its value
        if (!io_get(PIN_OUT_EN) || !io_get(PIN_OUT_OK)) return stop_with(SESSION_FAULT);
        dac_set(i, analog_mv[i]);
    }
    if (!analog_on) io_wait_us(ANALOG_SETTLE_US);
    if (!io_get(PIN_OUT_EN) || !io_get(PIN_OUT_OK)) return stop_with(SESSION_FAULT);
    drive(PIN_SEL_AN, true);
    analog_on = true;
    return SESSION_OK;
}

void session_analog_off(void) {
    analog_mv[0] = analog_mv[1] = 0;
    if (!running_divider) {
        session_stop();   // analog was the only thing on
        return;
    }
    if (!analog_on) return;
    for (int i = 0; i < ANALOG_CHANNELS; i++) dac_set(i, 0);
    drive(PIN_SEL_AN, false);
    analog_on = false;
}

bool session_analog_on(void) { return analog_on; }
uint32_t session_analog_mv(int channel) { return channel >= 1 && channel <= ANALOG_CHANNELS ? analog_mv[channel - 1] : 0; }
bool session_trigger_out(void) { return trigger_out; }
