#include "board_model.h"

#include <math.h>
#include <stdio.h>
#include <string.h>

#include "../core/io.h"
#include "../core/pins.h"
#include "../core/sense.h"
#include "../lights/panel.h"
#include "../lights/practice.h"

#define TRACE_CYCLES 4096

board_faults_t faults;
int violations, clock_divider, armings;
bool rules_quiet;

static bool level[PIN_COUNT], output[PIN_COUNT];
static bool out_en, core_clock, was_on[PIN_COUNT];
static double now, sense, two_way_since, analog_bad_since;
static int load_edges;
static uint8_t captured[CAPTURE_TRANSFERS];
static int remaining;
static uint32_t trace[TRACE_CYCLES];   // cycle << 16 | UIO << 8 | UO, at each cycle where the emulator's outputs changed
static int trace_len, cycles_run;
static uint32_t shown;

// The light microcontroller: its real portable half, lights/panel.c and lights/practice.c, behind a serial receiver on UO3.
// The line is the controller's pin while RST_N is low and the emulator's output while it is high
static panel_t panel;
static practice_t practice;
static int light_frames, light_bit;      // light_bit: 0 = idle, else the next bit to sample, counted from 1
static double light_begun, emu_time, ticked;   // emu_time: how long the emulator's clock has run, not part of now
static uint8_t light_shift;
static bool light_listening, uo3_was_high;
static int light_fifo[64], light_waiting;
// The practice target's I2C side, in place of the chip's I2C1 peripheral
static enum { I2C_IDLE, I2C_ADDRESS, I2C_WRITE, I2C_READ } i2c_phase;
static int i2c_count;
static uint8_t i2c_shift, i2c_sending;
static bool i2c_scl, i2c_sda, i2c_low, i2c_acked, i2c_fought;
static uint16_t uo_seen, uo_changed;

static void need(bool ok, const char *what);
static bool out_ok(void);
static void update(void);

// The I2C branch (docs/i2c-pullups.md): the expander and the ADC behind the sensing bus, the qualification latch and the relays
static struct { uint16_t out, cfg; uint8_t pointer; } expander;   // out and cfg as the TCA9539 holds them
static struct { uint16_t config; uint8_t pointer; int16_t conversion; double ready_at; bool converting; } adc;
static bool q, was_qual_clk, was_rxoe47;   // q: U47 is set, so K1 to K3 are closed

// What the port pins drive: a bit configured as an input follows its pull resistor instead
static uint16_t port(void) { return expander.out & ~expander.cfg & SENSE_OUTPUTS; }
static bool rxoe47_on(void) { return !(expander.cfg & SENSE_RXOE_UIO47) && !(expander.out & SENSE_RXOE_UIO47); }

// The enables the gates give for the requests on the port (sheet pullups). OUT_EN is U9's. Per line a nibble at bit 0 (SCL) or 8
// (SDA): weak, strong, down, up. Bit 4 is the SCL hold, bit 12 the repeater
static uint16_t enables(void) {
    uint16_t o = port(), en = 0;
    bool valid = !(o & SENSE_SCL_WEAK && o & SENSE_SCL_STRONG) && !(o & SENSE_SDA_WEAK && o & SENSE_SDA_STRONG);
    bool tests = o & (SENSE_SCL_DOWN | SENSE_SCL_UP | SENSE_SDA_DOWN | SENSE_SDA_UP);
    for (int sda = 0; sda < 2; sda++) {
        uint16_t pull = (o >> (4 + 2 * sda)) & 3, probe = (o >> (10 + 2 * sda)) & 3;
        if (q && out_en && valid) en |= pull << (8 * sda);
        if (q && !out_en) en |= probe << (2 + 8 * sda);
    }
    if (q && (o & SENSE_SCL_HOLD) && !(o & SENSE_LINK) && !(o & (SENSE_SCL_DOWN | SENSE_SCL_UP))) en |= 0x10;
    if (q && out_en && (o & SENSE_LINK) && valid && !tests && !(o & SENSE_SCL_HOLD)) en |= 0x1000;
    return en;
}

// U9's D in I2C mode: high in every other mode
static bool arm_allowed(void) {
    uint16_t o = port();
    bool valid = !(o & SENSE_SCL_WEAK && o & SENSE_SCL_STRONG) && !(o & SENSE_SDA_WEAK && o & SENSE_SDA_STRONG);
    bool tests = o & (SENSE_SCL_DOWN | SENSE_SCL_UP | SENSE_SDA_DOWN | SENSE_SDA_UP);
    return !(o & SENSE_I2C_MODE) || (q && valid && !tests);
}

// The sense node of one line, in volts, from the target and the closed switches
static double sense_node(bool sda) {
    if (!q) return 0;                                              // K1 is open: only the divider is there
    double ext = sda ? faults.ext_sda : faults.ext_scl, leak = sda ? faults.leak_sda : faults.leak_scl;
    bool stuck = sda ? faults.stuck_sda : faults.stuck_scl;
    uint16_t en = enables() >> (sda ? 8 : 0);
    double t = board_vt(), vt_p = t - 7.5 * (t <= 1.82 ? 0.010 : 0.017);
    double g = stuck || ext >= 0 ? 1 / (stuck ? 120 : 120 + ext) : 0, source = leak + (stuck ? 0 : g * t), load = g + 1 / 74800.0;   // a short is a 0 V source
    if (en & 1) load += 1 / 2322.0, source += vt_p / 2322.0;      // weak pull
    if (en & 2) load += 1 / 1822.0, source += vt_p / 1822.0;      // strong pull
    if (en & 4) load += 1 / 2212.0;                                // test down
    if (en & 8) load += 1 / 8202.0, source += vt_p / 8202.0;      // test up
    if (!sda && en & 0x10) load += 1 / 332.0;                      // the SCL hold
    return fmax(0, source / load);
}

static int16_t adc_code(uint8_t channel) {
    double v = channel == 0 ? board_vt() / 2 : sense_node(channel == 2) * 24.9 / 74.8;
    double code = v * 32768 / 4.096 * faults.adc_gain;
    return code > 32767 ? 32767 : code < -32768 ? -32768 : (int16_t)lround(code);
}

static void i2c_update(void) {
    bool mode = port() & SENSE_I2C_MODE, clk = port() & SENSE_QUAL_CLK;
    bool clear = out_ok() && mode;                                  // ~CLR of U47 is OUT_OK_B AND I2C_MODE
    if (clk && !was_qual_clk && clear && !faults.q_broken) q = true;
    if (!clear) q = false;
    was_qual_clk = clk;
    uint16_t o = port();
    if (o & (SENSE_SDA_DOWN | SENSE_SDA_UP)) need(o & SENSE_SCL_HOLD && enables() & 0x10, "SDA probed without SCL held low");
    if (o & (SENSE_SCL_DOWN | SENSE_SCL_UP | SENSE_SDA_DOWN | SENSE_SDA_UP)) need(q && !out_en, "a probe requested before qualification, or with the outputs on");
}

static void expander_take(const uint8_t *data, int count) {
    if (count < 1) return;
    expander.pointer = data[0];
    if (count == 3) {
        uint16_t value = (uint16_t)(data[1] << 8 | data[2]);
        if (expander.pointer == 0x07) expander.out = value & 0x3FFF;   // P14 and P15 are inputs
        else if (expander.pointer == 0x09) expander.cfg = value;
    }
}

static uint16_t expander_give(void) {
    if (expander.pointer == 0x07) return expander.out;
    if (expander.pointer == 0x09) return expander.cfg;
    if (expander.pointer == 0x06)   // P16 follows Q; P17 is K3's contact and both emulator lines released
        return (uint16_t)(port() | (expander.out & SENSE_RXOE_UIO47) | (q ? SENSE_QUALIFIED : 0) | (q && !(emulator_uio() & 0x0C) ? SENSE_IDLE : 0));
    return 0;
}

static void adc_take(const uint8_t *data, int count) {
    if (count < 1) return;
    adc.pointer = data[0];
    if (count == 3 && adc.pointer == 1 && (data[1] & 0x80)) {   // a write with OS high starts a conversion: 1.30 ms at most (SBAS444E p18)
        adc.config = (uint16_t)(data[1] << 8 | data[2]);
        adc.ready_at = now + 1300;
        adc.converting = true;
    }
}

static bool adc_give(uint8_t reg, uint8_t *data, int count) {
    if (count != 2) return false;
    uint16_t value;
    if (reg == 1) value = (uint16_t)((adc.config & ~0x8000) | ((adc.converting && now >= adc.ready_at) || !adc.converting ? 0x8000 : 0));
    else if (reg == 0) {
        if (adc.converting && now >= adc.ready_at) adc.conversion = adc_code((uint8_t)(((adc.config >> 12) & 7) - 4)), adc.converting = false;
        value = (uint16_t)adc.conversion;
    } else return false;
    data[0] = (uint8_t)(value >> 8), data[1] = (uint8_t)value;
    return true;
}

bool io_i2c_write(uint8_t address, const uint8_t *data, int count) {
    if (faults.sense_broken) return false;
    if (address == 0x48) adc_take(data, count);
    else if (address == 0x74) expander_take(data, count);
    else return false;
    update();
    return true;
}

bool io_i2c_read(uint8_t address, uint8_t reg, uint8_t *data, int count) {
    if (faults.sense_broken) return false;
    if (address == 0x48) {
        if (!adc_give(reg, data, count)) return false;
        update();
        return true;
    }
    if (address == 0x74 && count == 2) {
        expander.pointer = reg;
        uint16_t value = expander_give();
        data[0] = (uint8_t)(value >> 8), data[1] = (uint8_t)value;
        update();
        return true;
    }
    return false;
}

bool board_qualified(void) { return q; }
uint16_t board_requests(void) { return port() & ~(uint16_t)SENSE_RXOE_UIO47; }

// DAC80502 (SBAS793A): registers that survive a controller reset, because it runs from 5 V and has no reset line
static uint16_t dac_data[ANALOG_CHANNELS];
static bool dac_gain2[ANALOG_CHANNELS], dac_pwdn[ANALOG_CHANNELS], dac_ref_div, dac_written[ANALOG_CHANNELS];
static double dac_changed_at[ANALOG_CHANNELS];   // when each output last started to move
static uint32_t dac_shift;
static int dac_bits;
static bool dac_sck, dac_cs = true, dac_frame_ok;   // dac_frame_ok: OUT_OK when the frame began, the last moment the firmware could look

static void need(bool ok, const char *what) {
    if (ok) return;
    violations++;
    if (!rules_quiet) printf("  RULE: %s at %.0f us\n", what, now);
}

// The level of a net the controller may drive: its own level, or the resistor on the board
static bool net(int pin) {
    if (output[pin]) return level[pin];
    return (pin >= PIN_RXOE_UIO3 && pin <= PIN_RXOE_UI) || pin == PIN_DAC_CS_N;   // RXOE_UIO47 is on the expander
}

double board_time_us(void) { return now; }
double board_vt(void) { return faults.vt_next_at_us >= 0 && now >= faults.vt_next_at_us ? faults.vt_next : faults.vt; }
bool board_out_en(void) { return out_en; }

void board_buffers(board_buffers_t *b) {
    bool two_way = out_en && net(PIN_SEL_TW);
    *b = (board_buffers_t){0};
    for (int n = 0; n < 4; n++) b->send[n] = out_en && net(PIN_SEL_UIO0 + n);
    for (int n = 4; n < 8; n++) b->send[n] = out_en && (port() & SENSE_SEL_UIO47);
    for (int k = 0; k < 3; k++) b->send[8 + k] = out_en && net(PIN_SEL_UO0 + k);
    for (int n = 0; n < 4; n++) b->receive[n] = !net(PIN_RXOE_UIO0 - n);
    for (int n = 4; n < 8; n++) b->receive[n] = rxoe47_on();
    for (int n = 11; n < BOARD_LINES; n++) b->receive[n] = !net(PIN_RXOE_UI);
    b->two_way = b->pull_up = two_way;
}

static bool out_ok(void);
static bool receiver_on(int first, int last) {
    for (int p = first; p <= last; p++) if (!net(p)) return true;
    return false;
}

lights_t board_lights(void) { return panel.shown; }
int board_light_frames(void) { return light_frames; }
uint8_t board_light_row(void) { return panel_row(&panel, 2); }
bool board_practice(void) { return panel.practice && !out_en; }   // the switch U43: PRAC_OFF low and OUT_EN low

static void panel_take(int byte) {
    // main.c reads the option bytes once, at start. Read here, so that a test may set the fault after board_reset
    panel.allow_practice = practice_guarded(faults.bor_unset ? 0x3FFFFEAAu : 0x3FFFFFAAu);
    if (byte < 0) {
        panel_break(&panel);
        return;
    }
    if (panel_byte(&panel, (uint8_t)byte)) light_frames++;
}

void board_light_byte(int byte) {
    if (light_listening && light_waiting < 64) light_fifo[light_waiting++] = byte;
    panel_take(byte);
}

// Both microcontrollers hear the line. Sample it in the middle of each bit up to a time, then take its level from then on
static void light_line(double until) {
    while (light_bit) {
        double at = light_begun + (light_bit - 0.5) * 1e6 / LIGHT_BAUD;
        if (at > until) break;
        bool high = uo3_was_high;
        if (light_bit == 1 && high) light_bit = 0;                          // not a start bit
        else if (light_bit == 10) {
            board_light_byte(high ? light_shift : LIGHT_BAD_BYTE);
            light_bit = 0;
        } else {
            if (light_bit > 1) light_shift = (uint8_t)(light_shift >> 1 | (high ? 0x80 : 0));
            light_bit++;
        }
    }
    bool high = net(PIN_RST_N) ? emulator_uo() >> 3 & 1 : output[PIN_UO3_MON] && level[PIN_UO3_MON];
    if (!high && uo3_was_high && !light_bit) light_bit = 1, light_begun = until;
    uo3_was_high = high;
}

// I2C as the practice target does it: acknowledges, and holds SDA low for a 0. It does not stretch SCL
static void i2c_step(bool scl, bool sda) {
    if (scl && i2c_scl && sda != i2c_sda) {                  // START or STOP
        i2c_phase = sda ? I2C_IDLE : I2C_ADDRESS;
        i2c_count = 0;
        i2c_low = false;
    } else if (scl && !i2c_scl && i2c_phase != I2C_IDLE) {
        if (i2c_count < 8) i2c_shift = (uint8_t)(i2c_shift << 1 | sda);
        else i2c_acked = !sda;
        i2c_count++;
    } else if (!scl && i2c_scl && i2c_phase != I2C_IDLE && i2c_count) {
        i2c_low = false;
        if (i2c_count == 9) {                                // after an acknowledge bit
            if (i2c_phase == I2C_ADDRESS) i2c_phase = i2c_shift & 1 ? I2C_READ : I2C_WRITE;
            else if (i2c_phase == I2C_READ && !i2c_acked) i2c_phase = I2C_IDLE;
            if (i2c_phase == I2C_READ) i2c_sending = practice_read(&practice, panel.shown);
            i2c_count = 0;
        }
        if (i2c_phase == I2C_READ) i2c_low = i2c_count < 8 && !(i2c_sending >> (7 - i2c_count) & 1);
        else if (i2c_count == 8) {
            if (i2c_phase == I2C_ADDRESS && i2c_shift >> 1 != PRACTICE_ADDRESS) i2c_phase = I2C_IDLE;
            else {
                if (i2c_phase == I2C_ADDRESS) practice_begin(&practice, i2c_shift & 1);
                else practice_write(&practice, i2c_shift);
                i2c_low = true;                              // acknowledge
            }
        }
    }
}

bool board_practice_wires(bool scl, int sda) {
    bool line = sda != 0 && !i2c_low;
    if (!board_practice() || panel.practice != LIGHT_I2C) {  // the switch is open, or the I2C pins have let go
        i2c_phase = I2C_IDLE;
        i2c_low = i2c_fought = false;
        i2c_scl = scl, i2c_sda = sda != 0;
        return false;
    }
    i2c_step(scl, line);
    i2c_scl = scl, i2c_sda = line;
    bool fought = sda == 1 && i2c_low;
    if (fought && !i2c_fought) need(false, "the emulator and the practice target drive UIO3 together");
    i2c_fought = fought;
    return i2c_low;
}

static bool out_ok(void) {   // comparator window from docs/parts.md, in its middle
    return board_vt() > 1.66 && board_vt() < 5.36 && net(PIN_ARM) && net(PIN_RST_N) && !net(PIN_C_UI7);
}

static bool capturing, strobe_high;

bool board_all_off(void) {
    if (out_en || q || port() & ~(uint16_t)SENSE_RXOE_UIO47 || rxoe47_on() || net(PIN_SEL_TW) || net(PIN_SEL_AN) || output[PIN_SWD_PU] || clock_divider || capturing) return false;
    for (int p = PIN_SEL_UIO0; p <= PIN_SEL_UO2; p++) if (net(p)) return false;
    for (int p = PIN_RXOE_UIO3; p <= PIN_RXOE_UI; p++) if (!net(p)) return false;
    return !rxoe47_on();
}

// Equation 1 (SBAS793A p21): DAC_DATA / 2^16 x VREFIO / DIV x GAIN, with the 2.5 V internal reference
static double dac_volts(int channel) {
    if (dac_pwdn[channel]) return 0;
    return dac_data[channel] / 65536.0 * 2.5 * (dac_ref_div ? 0.5 : 1) * (dac_gain2[channel] ? 2 : 1);
}

static void dac_defaults(void) {   // the power-on values, SBAS793A p30 to p33, with RSTSEL low
    for (int c = 0; c < ANALOG_CHANNELS; c++) dac_data[c] = 0, dac_gain2[c] = true, dac_pwdn[c] = false;
    dac_ref_div = false;
}

static void dac_take(uint32_t frame) {
    int reg = frame >> 16;
    uint16_t data = (uint16_t)frame;
    // docs/schematics.md, "Rules for the controller's firmware", rule 4. VT may step during the 50 us frame, so the rule
    // is judged as the frame begins
    if ((reg == 0x08 || reg == 0x09) && data) need(dac_frame_ok, "DAC set before VT was in range");
    if ((reg == 0x08 || reg == 0x09) && dac_data[reg - 0x08] != data) dac_changed_at[reg - 0x08] = now;
    if (reg == 0x08 || reg == 0x09) dac_data[reg - 0x08] = data, dac_written[reg - 0x08] = true;
    else if (reg == 0x03) dac_pwdn[0] = data & 1, dac_pwdn[1] = data >> 1 & 1;   // REF-PWDWN is not modelled
    else if (reg == 0x04) dac_gain2[0] = data & 1, dac_gain2[1] = data >> 1 & 1, dac_ref_div = data >> 8 & 1;
    else if (reg == 0x05 && (data & 15) == 10) dac_defaults();                  // software reset, p31
}

static void dac_eval(void) {   // SDI is sampled on SCLK's falling edge and the register is taken when CS rises (p23)
    bool sck = net(PIN_DAC_SCK), cs = net(PIN_DAC_CS_N);
    if (!dac_cs) {
        if (dac_sck && !sck) dac_shift = (dac_shift << 1 | net(PIN_DAC_SDI)) & 0xFFFFFF, dac_bits++;
        if (cs) {
            if (dac_bits == 24) dac_take(dac_shift);   // a shorter frame is discarded
            dac_bits = 0;
        }
    } else if (!cs) dac_frame_ok = out_ok();
    dac_sck = sck, dac_cs = cs;
}

static void update(void) {
    static bool last_arm_clk, last_sel_an;
    dac_eval();
    bool arm_clk = net(PIN_ARM_CLK);
    if (!out_ok()) out_en = false;
    else if (arm_clk && !last_arm_clk && arm_allowed() && !faults.latch_broken) {
        need(now >= 30000, "armed before the supplies were ready");
        need(!net(PIN_SEL_AN), "armed with the analog switch closed");   // a later arming must not reconnect an old setting
        need(!panel.practice && !panel.refused, "armed during a practice run");   // its outputs stay off, at any VT
        out_en = true;
        armings++;
    }
    last_arm_clk = arm_clk;

    // docs/schematics.md, "Rules for the controller's firmware"
    if (!net(PIN_RXOE_UI)) need(!output[PIN_C_UI1] && !output[PIN_C_UI2] && !output[PIN_C_UI4], "UI1, UI2 or UI4 driven against its receiver");
    if (net(PIN_SEL_TW)) need(net(PIN_RXOE_UIO2) && net(PIN_RXOE_UIO3), "receiver on with the two-way switch");
    for (int p = PIN_RXOE_UIO3; p <= PIN_RXOE_UI; p++) {
        if (!net(p) && !was_on[p]) need(out_ok(), "receiver turned on without OUT_OK");
        was_on[p] = !net(p);
    }
    if (rxoe47_on() && !was_rxoe47) need(out_ok(), "receiver turned on without OUT_OK");   // UIO4 to UIO7, from the expander
    was_rxoe47 = rxoe47_on();
    for (int p = PIN_UO0_MON; p <= PIN_UIO7_MON; p++)
        need(!output[p] || (p == PIN_UO3_MON && !net(PIN_RST_N)), "driving against an emulator output");   // the light line, in reset only
    if (board_practice()) need(!receiver_on(PIN_RXOE_UIO3, PIN_RXOE_UIO2), "practice target joined with a receiver on");   // the two-way switch follows OUT_EN
    light_line(now + emu_time);

    bool sel_an = net(PIN_SEL_AN);
    if (!sel_an && last_sel_an) dac_written[0] = dac_written[1] = false;   // a new closure needs fresh values, whatever the DAC still holds
    if (sel_an && !last_sel_an) need(dac_written[0] && dac_written[1], "analog switch closed before both DAC channels were written");
    if (sel_an && !last_sel_an)   // 5 us is the typical settling time, SBAS793A p7
        need(now - dac_changed_at[0] >= 5 && now - dac_changed_at[1] >= 5, "analog switch closed while a DAC output was settling");
    last_sel_an = sel_an;
    if (out_en && sel_an) {   // VT_SENSE settles with 5 ms, so the firmware has ten time constants to react
        double lowest = 1.8;   // the analog buffer's lowest supply, docs/parts.md
        for (int c = 0; c < ANALOG_CHANNELS; c++) if (dac_volts(c) > lowest) lowest = dac_volts(c);
        if (board_vt() >= lowest) analog_bad_since = -1;
        else {
            if (analog_bad_since < 0) analog_bad_since = now;
            if (now - analog_bad_since > 50000) {
                need(false, "analog output left on above VT, or below 1.8 V");
                analog_bad_since = -1;   // once per settling time, for as long as it stays on
            }
        }
    } else analog_bad_since = -1;
    bool tw = out_en && net(PIN_SEL_TW);
    if (!tw) two_way_since = -1;
    else if (two_way_since < 0) two_way_since = now;
    i2c_update();
}

static void clock_level(bool high) {
    if (high == core_clock) return;
    core_clock = high;
    uint8_t ui = 0;
    for (int i = 0; i < 8; i++) ui |= net(PIN_C_UI0 + i) << i;
    if (high && net(PIN_RST_N) && (ui & 0x80)) {
        need(!out_en && !net(PIN_ARM), "loading a program with the outputs allowed");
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
    faults = (board_faults_t){.vt = 3.3, .vt_next_at_us = -1, .gain = 1, .flip_bit = -1, .stuck_uo = -1, .trigger_in = -1,
                              .ext_scl = -1, .ext_sda = -1, .adc_gain = 1};
    now = sense = 0;
    two_way_since = analog_bad_since = -1;
    clock_divider = violations = armings = load_edges = 0;
    remaining = 0;   // DMA transfer count register reset value
    out_en = core_clock = rules_quiet = capturing = false;
    dac_defaults();   // the DAC's own power-on reset. A controller reset is session_init() alone and does not reach here
    memset(dac_written, 0, sizeof dac_written);
    dac_changed_at[0] = dac_changed_at[1] = -1000;
    panel_init(&panel);
    practice = (practice_t){0};
    light_frames = light_bit = light_waiting = 0;
    light_listening = uo3_was_high = false;
    emu_time = ticked = 0;
    i2c_phase = I2C_IDLE;
    i2c_low = i2c_fought = false;
    expander.out = 0xFFFF; expander.cfg = 0xFFFF; expander.pointer = 0;   // power-on defaults: every port an input, so the pull-downs and the pull-up decide
    memset(&adc, 0, sizeof adc), adc.ready_at = -1;
    q = was_qual_clk = was_rxoe47 = false;
    uo_seen = uo_changed = 0;
    dac_shift = 0, dac_bits = 0, dac_sck = false, dac_cs = true;
    emulator_reset();
    settle();
}

int board_analog_mv(int channel) {
    return out_en && net(PIN_SEL_AN) ? (int)(dac_volts(channel - 1) * 1000 + 0.5) : -1;
}
uint16_t board_dac_code(int channel) { return dac_data[channel - 1]; }
int board_trigger_out(void) { return out_en && net(PIN_SEL_UO2) ? emulator_uo() >> 2 & 1 : -1; }
int board_trigger_in(void) { return net(PIN_RXOE_UI) ? -1 : faults.trigger_in == 1; }   // an undriven line is pulled low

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
    while (us > 0) {   // the panel counts milliseconds, to end a frame that stops half way
        double step = ticked + 1000 - now < us ? ticked + 1000 - now : us;
        light_line(now + step + emu_time);
        now += step, us -= step;
        if (now >= ticked + 1000) panel_tick(&panel, 0, 0), ticked += 1000;   // the line lights are not modelled here
    }
    update();
}

uint32_t io_micros(void) { return (uint32_t)(uint64_t)now; }

void io_wait_us(uint32_t us) {
    double end = now + us, step = faults.vt_next_at_us;
    if (step > now && step < end) pass(step - now);
    pass(end - now);
}

void io_clock_start(int divider) {
    // With the brown-out reset unset the switch stays open and the controller cannot tell, so a refused practice run starts too
    need(out_en || board_practice() || panel.refused, "program started before the outputs were on");
    need(two_way_since < 0 || now - two_way_since >= 1000, "program started before the two-way switch settled");
    clock_divider = divider;
    trace_len = cycles_run = 0;
}

void board_clock(int cycles) {
    for (int i = 0; i < cycles && clock_divider; i++) {
        clock_level(true);
        clock_level(false);
        emu_time += clock_divider / 150.0 * (faults.slow_clock > 1 ? faults.slow_clock : 1);
        light_line(now + emu_time);
        bool high = emulator_strobe();
        if (high && !strobe_high) board_strobe(emulator_uo());
        strobe_high = high;
        uint16_t watched = emulator_uo() | (high ? 0x100 : 0);
        uo_changed |= watched ^ uo_seen;
        uo_seen = watched;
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

void io_light_listen(bool on) {
    light_listening = on;
    light_waiting = 0;
}
int io_light_byte(void) {
    if (!light_waiting) return LIGHT_NO_BYTE;
    int byte = light_fifo[0];
    memmove(light_fifo, light_fifo + 1, sizeof light_fifo[0] * (size_t)--light_waiting);
    return byte;
}
uint16_t io_monitor_changed(void) {
    uint16_t changed = uo_changed;
    uo_changed = 0;
    return changed;
}

void io_clock_stop(void) {
    clock_divider = 0;
    level[PIN_C_CLK] = false;
    output[PIN_C_CLK] = true;
    clock_level(false);
    settle();
}
