#include "sense.h"

#include <math.h>

#include "io.h"

// docs/i2c-pullups.md, "Probe and decision" and "Checking the three readings together". In volts and ohms
#define SERIES 120.0
#define RMIN 118.8
#define RMAX 121.7
#define DIV 74800.0
#define DOWN 2210.0
#define UP 8200.0
#define RON 4.5
#define RON_NOM 2.0
#define LEAK 25e-6
#define TOL 0.001
#define F2_R1_MAX 7.5
#define LOW 1.71
#define HIGH 5.42
#define MID 3.6

#define ADC_ADDRESS 0x48        // ADDR grounded (SBAS444E p22)
#define EXPANDER_ADDRESS 0x74   // A0 and A1 grounded (SCPS202C)
#define ADC_CONFIG 0x01         // the config register
#define ADC_SETTLE_US 200
#define ADC_TIMEOUT_US 3000
#define RELAY_SETTLE_US 10000
#define EXPANDER_INPUT 0x06     // TCA9539 registers (SCPS202C)
#define EXPANDER_OUTPUT 0x07
#define EXPANDER_CONFIG 0x09

static bool started;

static uint16_t adc_config(uint8_t channel) {
    return (uint16_t)(0x8000 | (uint16_t)(4 + channel) << 12 | 0x0200 | 0x0180);   // 0xC380, 0xD380, 0xE380
}

static bool expander_write(uint8_t reg, uint16_t value) {
    uint8_t data[3] = {reg, (uint8_t)(value >> 8), (uint8_t)value};
    return io_i2c_write(EXPANDER_ADDRESS, data, 3);
}

static bool expander_read(uint8_t reg, uint16_t *value) {
    uint8_t data[2];
    if (!io_i2c_read(EXPANDER_ADDRESS, reg, data, 2)) return false;
    *value = (uint16_t)(data[0] << 8 | data[1]);
    return true;
}

bool sense_start(void) {
    started = false;
    // Ports start as inputs. Write inactive values before changing direction (docs/i2c-pullups.md)
    if (!expander_write(EXPANDER_OUTPUT, SENSE_INACTIVE) || !expander_write(EXPANDER_CONFIG, (uint16_t)~SENSE_OUTPUTS)) return false;
    started = true;
    return sense_request(SENSE_INACTIVE);
}

bool sense_request(uint16_t outputs) {
    uint16_t back = 0xFFFF;
    if (!expander_write(EXPANDER_OUTPUT, outputs) || !expander_read(EXPANDER_OUTPUT, &back)) return false;
    return back == outputs;
}

bool sense_inputs(bool *qualified, bool *idle) {
    uint16_t in;
    if (!expander_read(EXPANDER_INPUT, &in)) return false;
    *qualified = in & SENSE_QUALIFIED;
    *idle = in & SENSE_IDLE;
    return true;
}

void sense_stop(void) {
    if (started) expander_write(EXPANDER_OUTPUT, SENSE_INACTIVE);   // best effort: the interlocks drop everything with ARM anyway
}

bool sense_adc(uint8_t channel, uint32_t *mv) {
    static const double scale[] = {2.0, 74.8 / 24.9, 74.8 / 24.9};   // the divider, before the tap
    uint8_t data[2];
    uint16_t config = adc_config(channel);
    uint8_t start[3] = {ADC_CONFIG, (uint8_t)(config >> 8), (uint8_t)config};
    uint32_t waited = 0;
    if (!io_i2c_write(ADC_ADDRESS, start, 3)) return false;
    io_wait_us(ADC_SETTLE_US);
    for (;;) {   // poll for a fresh conversion: the OS bit reads 1 when it is done
        if (!io_i2c_read(ADC_ADDRESS, ADC_CONFIG, data, 2)) return false;
        if (data[0] & 0x80) break;
        if (waited >= ADC_TIMEOUT_US) return false;
        io_wait_us(200);
        waited += 200;
    }
    if (!io_i2c_read(ADC_ADDRESS, 0x00, data, 2)) return false;    // the conversion register
    int16_t code = (int16_t)(data[0] << 8 | data[1]);
    double volts = code * 4.096 / 32768.0 * scale[channel];
    if (volts < 0) volts = 0;
    *mv = (uint32_t)(volts * 1000.0 + 0.5);
    return true;
}

// The ADC acceptance budget |indicated - actual| <= 1% of actual + 3 mV, as the interval the actual value lies in
static void bounds(double v, double *lo, double *hi) {
    *lo = fmax(0, (v - 0.003) / 1.01);
    *hi = (v + 0.003) / 0.99;
}

static double loaded(double t) { return t - F2_R1_MAX * (t <= 1.82 ? 0.010 : 0.017); }

// Inverts (T - A) / (Rext + Rs) = A / Rdiv + A / Rtest - Ileak with opposite extremes of every error
static void resistance(double t, double down, double *lo, double *hi) {
    double tl, th, al, ah;
    bounds(t, &tl, &th);
    bounds(down, &al, &ah);
    double imin = al * (1 / (DIV * (1 + TOL)) + 1 / (DOWN * (1 + TOL) + RON)) - LEAK;
    double imax = ah * (1 / (DIV * (1 - TOL)) + 1 / (DOWN * (1 - TOL))) + LEAK;
    *lo = fmax(0, (tl - ah) / imax - RMAX);
    *hi = imin <= 0 ? INFINITY : (th - al) / imin - RMIN;
}

// One path g = 1/(Rext + Rs), including 0 for open, must explain idle, down and up: six linear inequalities
static bool consistent(double t, double idle, double down, double up) {
    double lo = 0, hi = 1 / SERIES;
    const double probe[] = {0, 1 / (DOWN + RON_NOM), 1 / (UP + RON_NOM)}, vmin[] = {0, 0, loaded(t)}, vmax[] = {0, 0, t};
    const double reading[] = {idle, down, up};
    for (int k = 0; k < 3; k++) {
        double al, ah;
        bounds(reading[k], &al, &ah);
        double load = 1 / DIV + probe[k];
        // A = (T*g + Vprobe*probe + Ileak) / (g + load). Amax >= al and Amin <= ah, each k*g <= rhs
        const double k1[2] = {al - t, t - ah}, rhs[2] = {vmax[k] * probe[k] + LEAK - al * load, ah * load + LEAK - vmin[k] * probe[k]};
        for (int i = 0; i < 2; i++) {
            if (k1[i] > 0) hi = fmin(hi, rhs[i] / k1[i]);
            else if (k1[i] < 0) lo = fmax(lo, rhs[i] / k1[i]);
            else if (rhs[i] < 0) return false;
        }
    }
    return lo <= hi;
}

// Electrical ranges of the parallel external pull per setting (docs/i2c-pullups.md, "Operating limits per wire")
static void bands(double t, pull_t pull, double *lo, double *hi) {
    if (pull == PULL_OFF) {
        if (t <= 2) *lo = 1500; else if (t <= 3) *lo = 1800; else if (t <= MID) *lo = 2000; else { *lo = 1; *hi = 0; return; }
        *hi = 2300 + (t > 3 ? 150 : 0);
    } else if (pull == PULL_WEAK) {
        *lo = t <= MID ? 3300 : 6000;
        *hi = 13000;
    } else {
        *lo = 15000;
        *hi = INFINITY;
    }
}

static bool fits(double t, pull_t pull, double lo, double hi) {
    double a, b;
    bands(t, pull, &a, &b);
    return a <= lo && hi <= b;
}

line_t sense_line(uint32_t t_mv, const readings_t *r, pull_t *pull) {
    double t = t_mv / 1000.0, v[] = {r->idle / 1000.0, r->down / 1000.0, r->up / 1000.0};
    double tl, th, il, ih, dl, dh, ul, uh;
    for (int k = 0; k < 3; k++) if (!(v[k] >= 0 && v[k] <= HIGH + 0.1)) return LINE_INCONSISTENT;
    bounds(t, &tl, &th);
    if (tl < LOW || th > HIGH) return LINE_SUPPLY;
    bounds(v[0], &il, &ih);
    bounds(v[1], &dl, &dh);
    bounds(v[2], &ul, &uh);
    if (ul <= 0.3 * tl) return LINE_HELD_LOW;          // even the highest possible up result is low
    if (ul < 0.7 * th || dl > ih || fmax(il, ul) > th + 0.1) return LINE_INCONSISTENT;
    double lo, hi;
    resistance(t, v[1], &lo, &hi);
    if (il < 0.7 * th && !(ih <= 0.3 * tl && hi == INFINITY)) return LINE_INCONSISTENT;   // an idle low must behave as open
    if (!consistent(t, v[0], v[1], v[2])) return LINE_INCONSISTENT;
    // The whole T interval and the whole resistance interval must fit one setting
    int choice = -1, count = 0;
    for (int p = PULL_OFF; p <= PULL_STRONG; p++) {
        if (fits(tl, (pull_t)p, lo, hi) && fits(th, (pull_t)p, lo, hi)) choice = p, count++;
    }
    if (count != 1) return LINE_UNSUPPORTED;
    *pull = (pull_t)choice;
    return LINE_OK;
}

const char *pull_name(pull_t pull) { return (const char *[]){"off", "weak", "strong"}[pull]; }

pull_t sense_pull_of(uint16_t outputs, bool sda) {
    uint16_t bits = sda ? outputs >> 6 : outputs >> 4;   // 10 weak, 01 strong
    return bits & 1 ? PULL_STRONG : bits & 2 ? PULL_WEAK : PULL_OFF;
}
