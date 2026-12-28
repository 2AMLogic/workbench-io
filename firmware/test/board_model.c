#include "board_model.h"

#include <math.h>
#include <stdio.h>
#include <string.h>

#include "../core/io.h"
#include "../core/pins.h"

#define TRACE_CYCLES 4096

board_faults_t faults;
int violations, clock_divider, armings;
bool rules_quiet;

static bool level[PIN_COUNT], output[PIN_COUNT];
static bool out_en, core_clock, was_on[PIN_COUNT];
static double now, sense, two_way_since;
static int load_edges;
static uint8_t captured[CAPTURE_TRANSFERS];
static int remaining;
static uint32_t trace[TRACE_CYCLES];   // cycle << 16 | UIO << 8 | UO, at each cycle where the emulator's outputs changed
static int trace_len, cycles_run;
static uint32_t shown;

static void need(bool ok, const char *what) {
    if (ok) return;
    violations++;
    if (!rules_quiet) printf("  RULE: %s at %.0f us\n", what, now);
}

// The level of a net the controller may drive: its own level, or the resistor on the board
static bool net(int pin) {
    if (output[pin]) return level[pin];
    return (pin >= PIN_RXOE_UIO47 && pin <= PIN_RXOE_UI) || pin == PIN_DAC_CS_N;
}

double board_time_us(void) { return now; }
double board_vt(void) { return faults.vt_next_at_us >= 0 && now >= faults.vt_next_at_us ? faults.vt_next : faults.vt; }
bool board_out_en(void) { return out_en; }

void board_buffers(board_buffers_t *b) {
    bool two_way = out_en && net(PIN_SEL_TW);
    *b = (board_buffers_t){0};
    for (int n = 0; n < 4; n++) b->send[n] = out_en && net(PIN_SEL_UIO0 + n);
    for (int n = 4; n < 8; n++) b->send[n] = out_en && net(PIN_SEL_UIO47);
    for (int k = 0; k < 3; k++) b->send[8 + k] = out_en && net(PIN_SEL_UO0 + k);
    for (int n = 0; n < 4; n++) b->receive[n] = !net(PIN_RXOE_UIO0 - n);
    for (int n = 4; n < 8; n++) b->receive[n] = !net(PIN_RXOE_UIO47);
    for (int n = 11; n < BOARD_LINES; n++) b->receive[n] = !net(PIN_RXOE_UI);
    b->two_way = b->pull_up = two_way;
}

static bool out_ok(void) {   // comparator window from docs/parts.md, in its middle
    return board_vt() > 1.66 && board_vt() < 5.36 && net(PIN_ARM) && net(PIN_RST_N) && !net(PIN_C_UI7);
}

static bool capturing, strobe_high;

bool board_all_off(void) {
    if (out_en || net(PIN_SEL_TW) || net(PIN_SEL_AN) || output[PIN_SWD_PU] || clock_divider || capturing) return false;
    for (int p = PIN_SEL_UIO0; p <= PIN_SEL_UO2; p++) if (net(p)) return false;
    for (int p = PIN_RXOE_UIO47; p <= PIN_RXOE_UI; p++) if (!net(p)) return false;
    return true;
}

static void update(void) {
    static bool last_arm_clk;
    bool arm_clk = net(PIN_ARM_CLK);
    if (!out_ok()) out_en = false;
    else if (arm_clk && !last_arm_clk && !faults.latch_broken) {
        need(now >= 30000, "armed before the supplies were ready");
        out_en = true;
        armings++;
    }
    last_arm_clk = arm_clk;

    // docs/schematics.md, "Rules for the controller's firmware"
    if (!net(PIN_RXOE_UI)) need(!output[PIN_C_UI1] && !output[PIN_C_UI2] && !output[PIN_C_UI4], "UI1, UI2 or UI4 driven against its receiver");
    if (net(PIN_SEL_TW)) need(net(PIN_RXOE_UIO2) && net(PIN_RXOE_UIO3), "receiver on with the two-way switch");
    for (int p = PIN_RXOE_UIO47; p <= PIN_RXOE_UI; p++) {
        if (!net(p) && !was_on[p]) need(out_ok(), "receiver turned on without OUT_OK");
        was_on[p] = !net(p);
    }
    for (int p = PIN_UO0_MON; p <= PIN_UIO7_MON; p++) need(!output[p], "driving against an emulator output");
    need(!net(PIN_SEL_AN) && net(PIN_DAC_CS_N), "analog output touched");
    bool tw = out_en && net(PIN_SEL_TW);
    if (!tw) two_way_since = -1;
    else if (two_way_since < 0) two_way_since = now;
}

static void clock_level(bool high) {
    if (high == core_clock) return;
    core_clock = high;
    uint8_t ui = 0;
    for (int i = 0; i < 8; i++) ui |= net(PIN_C_UI0 + i) << i;
    if (high && net(PIN_RST_N) && (ui & 0x80)) {
        int bit = load_edges++ - 1;                                 // edge 0 only latches the mode
        if (bit >= 0 && bit == faults.flip_bit) ui ^= 1;
        if (bit >= 255 * 16 && bit < 256 * 16) ui ^= (faults.flip_last_word >> (256 * 16 - 1 - bit)) & 1;
    }
    emulator_eval(high, net(PIN_RST_N), ui);
}

static void settle(void) {   // pins changed without a clock edge
    uint8_t ui = 0;
    for (int i = 0; i < 8; i++) ui |= net(PIN_C_UI0 + i) << i;
    if (!net(PIN_RST_N)) load_edges = 0;
    emulator_eval(core_clock, net(PIN_RST_N), ui);
    update();
}

void board_reset(void) {
    memset(level, 0, sizeof level);
    memset(output, 0, sizeof output);
    memset(was_on, 0, sizeof was_on);
    faults = (board_faults_t){.vt = 3.3, .vt_next_at_us = -1, .gain = 1, .flip_bit = -1, .stuck_uo = -1};
    now = sense = 0;
    two_way_since = -1;
    clock_divider = violations = armings = load_edges = 0;
    remaining = 0;   // DMA transfer count register reset value
    out_en = core_clock = rules_quiet = capturing = false;
    emulator_reset();
    settle();
}

void io_put(int pin, bool high) {
    level[pin] = high;
    if (pin == PIN_C_CLK && !clock_divider) clock_level(net(pin));
    settle();
}

void io_dir(int pin, bool out) {
    output[pin] = out;
    settle();
}

bool io_get(int pin) {
    update();
    if (pin == PIN_OUT_OK) return out_ok();
    if (pin == PIN_OUT_EN) return out_en;
    if (pin <= PIN_UO7_MON) return pin == faults.stuck_uo ? faults.stuck_high : (emulator_uo() >> pin) & 1;
    return net(pin);
}

uint16_t io_read_vt(void) {
    double code = sense / 2 * faults.gain / 3.3 * 4095;
    return code > 4095 ? 4095 : (uint16_t)(code + 0.5);
}

static void pass(double us) {
    sense = board_vt() + (sense - board_vt()) * exp(-us / 5000);   // 50 kohm into 100 nF
    now += us;
    update();
}

void io_wait_us(uint32_t us) {
    double end = now + us, step = faults.vt_next_at_us;
    if (step > now && step < end) pass(step - now);
    pass(end - now);
}

void io_clock_start(int divider) {
    need(out_en, "program started before the outputs were on");
    need(two_way_since < 0 || now - two_way_since >= 1000, "program started before the two-way switch settled");
    clock_divider = divider;
    trace_len = cycles_run = 0;
}

void board_clock(int cycles) {
    for (int i = 0; i < cycles && clock_divider; i++) {
        clock_level(true);
        clock_level(false);
        bool high = emulator_strobe();
        if (high && !strobe_high) board_strobe(emulator_uo());
        strobe_high = high;
        uint32_t outputs = emulator_uo() | emulator_uio() << 8;
        if (cycles_run < TRACE_CYCLES && (!cycles_run || outputs != shown)) trace[trace_len++] = (uint32_t)cycles_run << 16 | outputs;
        shown = outputs;
        cycles_run++;
    }
}

int board_cycles(void) { return cycles_run; }
int board_trace_len(void) { return trace_len; }
uint32_t board_trace(int index) { return index >= 0 && index < trace_len ? trace[index] : 0; }

void board_strobe(uint8_t byte) {
    if (capturing && remaining) {
        captured[CAPTURE_TRANSFERS - remaining] = byte;
        remaining--;
    }
}

void io_capture_start(void) {
    remaining = CAPTURE_TRANSFERS;
    strobe_high = false;   // a fresh PIO wait for high, with the released strobe pulled low
    capturing = true;
}
void io_capture_stop(void) { capturing = false; }
int io_capture_remaining(void) { return remaining; }
uint8_t io_capture_byte(int index) { return captured[index]; }

void io_clock_stop(void) {
    clock_divider = 0;
    level[PIN_C_CLK] = false;
    output[PIN_C_CLK] = true;
    clock_level(false);
    settle();
}
