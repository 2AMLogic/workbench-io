#include "session.h"

#include "io.h"
#include "pins.h"

// Above this measured voltage SWD needs the slower clock. The simulated limit is 4.0 V. 3.8 V leaves room for a
// measurement that reads up to 5% low, and a 3.3 V supply that is 10% high still reads below it if the error is 4% high.
#define SWD_SLOW_ABOVE_MV 3800

#define SUPPLY_WAIT_US 30000    // U40 releases the two-way switch 12 to 28 ms after 3.3 V is good
#define TWO_WAY_WAIT_US 1000
#define VT_STEADY_MS 50         // VT_SENSE settles with 5 ms (50 kohm, 100 nF), so ten time constants
#define VT_TIMEOUT_MS 200
#define EDGE_US 1

#define BIT(pin) (1ull << (pin))

typedef struct {
    uint64_t send;       // SEL_ pins to drive high
    uint64_t receive;    // RXOE_ pins to drive low
    bool swd_pull_up;
    uint8_t divider;     // of 150 MHz, up to SWD_SLOW_ABOVE_MV
    uint8_t slow_divider;
} bus_setup_t;

// Signals: "Every signal used by the shipped programs" in docs/parts.md. Clocks: its "Speed" section.
static const bus_setup_t SETUP[BUS_COUNT] = {
    [BUS_SPI] = {BIT(PIN_SEL_UIO0) | BIT(PIN_SEL_UIO1) | BIT(PIN_SEL_UIO3), BIT(PIN_RXOE_UIO2), false, 6, 6},
    [BUS_JTAG] = {BIT(PIN_SEL_UIO0) | BIT(PIN_SEL_UIO1) | BIT(PIN_SEL_UIO3), BIT(PIN_RXOE_UIO2), false, 3, 3},
    [BUS_SWD] = {BIT(PIN_SEL_UIO2) | BIT(PIN_SEL_TW), 0, true, 7, 9},
    [BUS_I2C] = {BIT(PIN_SEL_TW), 0, false, 3, 3},
    [BUS_UART] = {BIT(PIN_SEL_UO0), BIT(PIN_RXOE_UI), false, 3, 3},
};

static bool running;
static bool capture_started;
static bus_t running_bus;
static int running_divider;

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

// ARM goes low first: that alone clears the hardware latch and turns every output off.
static void all_off(void) {
    drive(PIN_ARM, false);
    drive(PIN_ARM_CLK, false);
    for (int p = PIN_RXOE_UIO47; p <= PIN_RXOE_UI; p++) drive(p, true);
    for (int p = PIN_SEL_UIO0; p <= PIN_SEL_UO2; p++) drive(p, false);
    drive(PIN_SEL_TW, false);
    drive(PIN_SEL_AN, false);
    io_dir(PIN_SWD_PU, false);
    io_clock_stop();
    io_capture_stop();
    drive(PIN_RST_N, false);
    for (int p = PIN_C_UI0; p <= PIN_C_UI7; p++) drive(p, false);
}

void session_init(void) {
    all_off();
    capture_started = false;
    running = false;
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
}

void session_stop(void) {
    all_off();
    running = false;
}

uint32_t session_vt_mv(void) {
    uint32_t sum = 0;
    for (int i = 0; i < 16; i++) sum += io_read_vt();
    return (sum * 6600u + 16u * 4095u / 2) / (16u * 4095u);   // the divider halves VT
}

int session_clock_divider(bus_t bus, uint32_t measured_mv) {
    return measured_mv > SWD_SLOW_ABOVE_MV ? SETUP[bus].slow_divider : SETUP[bus].divider;
}

int session_running_divider(void) { return running ? running_divider : 0; }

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
// The emulator's checksum is compared after every word. No error within one word can leave a 16-bit CRC unchanged, so any
// wrong word is caught. The rest of the memory is filled with HALT.
static bool load(const uint16_t *program, int words) {
    io_put(PIN_RST_N, false);
    io_put(PIN_C_UI7, true);
    for (int i = 0; i < 10; i++) clock_edge();
    io_put(PIN_RST_N, true);
    clock_edge();
    uint16_t crc = 0;
    for (int n = 0; n < PROGRAM_WORDS; n++) {
        uint16_t word = n < words ? program[n] : 0xF000;
        for (int i = 15; i >= 0; i--) {
            io_put(PIN_C_UI0, (word >> i) & 1);
            clock_edge();
        }
        crc = crc16(crc, word);
        if (shown_crc(false) != (crc & 0xFF) || shown_crc(true) != crc >> 8) return false;
    }
    io_put(PIN_C_UI0, false);
    io_put(PIN_C_UI1, false);
    io_put(PIN_C_UI7, false);
    clock_edge();   // enters the run phase. The program is now stopped before its first instruction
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
    session_stop();
    return why;
}

session_result_t session_start(bus_t bus, const uint16_t *program, int words) {
    session_stop();
    if ((unsigned)bus >= BUS_COUNT || !program || words < 1 || words > PROGRAM_WORDS || conflicts(&SETUP[bus])) return SESSION_BAD_REQUEST;
    const bus_setup_t *s = &SETUP[bus];

    if (!load(program, words)) return stop_with(SESSION_LOAD_FAILED);

    io_put(PIN_ARM, true);      // allows OUT_OK to rise. Outputs still wait for the arming pulse
    if (!target_is_steady()) return stop_with(SESSION_NO_TARGET);
    int divider = session_clock_divider(bus, session_vt_mv());

    put_all(s->send, true);
    if (s->swd_pull_up) drive(PIN_SWD_PU, true);
    io_put(PIN_ARM_CLK, true);
    io_wait_us(EDGE_US);
    io_put(PIN_ARM_CLK, false);
    io_wait_us(TWO_WAY_WAIT_US);
    if (!io_get(PIN_OUT_EN) || !io_get(PIN_OUT_OK)) return stop_with(SESSION_NOT_ARMED);

    if (s->receive & BIT(PIN_RXOE_UI)) {   // the receiver will drive these
        io_dir(PIN_C_UI1, false);
        io_dir(PIN_C_UI2, false);
        io_dir(PIN_C_UI4, false);
    }
    put_all(s->receive, false);
    io_wait_us(EDGE_US);

    running = true;
    running_bus = bus;
    running_divider = divider;
    io_capture_start();
    capture_started = true;
    io_clock_start(divider);
    return SESSION_OK;
}

session_result_t session_poll(void) {
    if (!running) return SESSION_STOPPED;
    if (!io_get(PIN_OUT_EN) || !io_get(PIN_OUT_OK)) return stop_with(SESSION_FAULT);
    if (session_clock_divider(running_bus, session_vt_mv()) > running_divider) return stop_with(SESSION_VT_CHANGED);
    return SESSION_OK;
}
