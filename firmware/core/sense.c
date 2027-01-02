#include "sense.h"

#include <math.h>
#include <stddef.h>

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
#define EXPANDER_ADDRESS 0x74   // A0 and A1 grounded (SCPS202C p21)
#define ADC_CONVERSION 0x00     // ADS1115 registers (SBAS444E p25)
#define ADC_CONFIG 0x01
#define ADC_CONVERSION_US 1320  // 860 samples/s less 10%, plus 25 us to wake (SBAS444E pp5,18)
#define ADC_READING_US 3000     // one reading with its bus traffic, by the clock (docs/i2c-pullups.md)
// TCA9539 command bytes, each the first of a pair: port 0 follows, then port 1 (SCPS202C pp21-25)
#define EXPANDER_INPUT 0x00
#define EXPANDER_OUTPUT 0x02
#define EXPANDER_POLARITY 0x04
#define EXPANDER_CONFIG 0x06
#define EXPANDER_DIRECTION ((uint16_t)~SENSE_OUTPUTS)   // 1 is an input

#define CAL_GAIN_PPM 50000      // a correction beyond 5% or 50 mV is a fault, not a calibration
#define CAL_OFFSET_UV 50000

static const sense_cal_t *cal;

uint32_t sense_cal_crc(const sense_cal_t *c) {   // CRC-32 of everything before the crc field
    const uint8_t *p = (const uint8_t *)c;
    uint32_t crc = 0xFFFFFFFF;
    for (size_t i = 0; i < offsetof(sense_cal_t, crc); i++) {
        crc ^= p[i];
        for (int k = 0; k < 8; k++) crc = crc >> 1 ^ (crc & 1 ? 0xEDB88320 : 0);
    }
    return ~crc;
}

bool sense_calibrated(void) {
    const sense_cal_t *c = io_sense_calibration();
    cal = NULL;
    if (!c || c->magic != SENSE_CAL_MAGIC || c->crc != sense_cal_crc(c)) return false;
    for (int k = 0; k < 3; k++)
        if (c->gain_ppm[k] > CAL_GAIN_PPM || c->gain_ppm[k] < -CAL_GAIN_PPM || c->offset_uv[k] > CAL_OFFSET_UV || c->offset_uv[k] < -CAL_OFFSET_UV) return false;
    cal = c;
    return true;
}

// Single shot, AIN(channel) to ground, +-4.096 V, 860 samples/s, comparator off: 0xC3E3, 0xD3E3, 0xE3E3 (SBAS444E pp25-26)
static uint16_t adc_config(uint8_t channel) { return (uint16_t)(0x8000 | (4 + channel) << 12 | 1 << 9 | 1 << 8 | 7 << 5 | 3); }

static bool expander_write(uint8_t command, uint16_t value) {
    uint8_t data[3] = {command, (uint8_t)value, (uint8_t)(value >> 8)};
    return io_i2c_write(EXPANDER_ADDRESS, data, 3);
}

static bool expander_read(uint8_t command, uint16_t *value) {
    uint8_t data[2];
    if (!io_i2c_read(EXPANDER_ADDRESS, command, data, 2)) return false;
    *value = (uint16_t)(data[0] | data[1] << 8);
    return true;
}

bool sense_start(void) {
    uint16_t out, direction;
    // After a reset every port is an input and every output latch is high, so the latches go inactive before any port drives
    if (!expander_write(EXPANDER_OUTPUT, SENSE_INACTIVE) || !expander_read(EXPANDER_OUTPUT, &out) || out != SENSE_INACTIVE) return false;
    if (!expander_write(EXPANDER_POLARITY, 0) || !expander_write(EXPANDER_CONFIG, EXPANDER_DIRECTION)) return false;
    if (!expander_read(EXPANDER_CONFIG, &direction) || direction != EXPANDER_DIRECTION) return false;
    return sense_request(SENSE_INACTIVE);
}

// Reads the pins and not the latches: a port that does not drive, or a net held by something else, shows
bool sense_request(uint16_t outputs) {
    uint16_t pins;
    if (!expander_write(EXPANDER_OUTPUT, outputs) || !expander_read(EXPANDER_INPUT, &pins)) return false;
    return (pins & SENSE_OUTPUTS) == (outputs & SENSE_OUTPUTS);
}

bool sense_inputs(bool *qualified, bool *idle) {
    uint16_t in;
    if (!expander_read(EXPANDER_INPUT, &in)) return false;
    *qualified = in & SENSE_QUALIFIED;
    *idle = in & SENSE_IDLE;
    return true;
}

// The interlocks drop everything with ARM anyway, but a request for I2C mode that stays set keeps every other bus from arming
bool sense_stop(void) {
    uint16_t out;
    return expander_write(EXPANDER_OUTPUT, SENSE_INACTIVE) && expander_read(EXPANDER_OUTPUT, &out) && out == SENSE_INACTIVE;
}

bool sense_adc(uint8_t channel, uint32_t *mv) {
    static const double scale[] = {2.0, 74.8 / 24.9, 74.8 / 24.9};   // the divider, before the tap
    uint8_t data[2];
    uint16_t config = adc_config(channel);
    uint8_t start[3] = {ADC_CONFIG, (uint8_t)(config >> 8), (uint8_t)config};   // the ADC sends and takes the high byte first
    uint32_t begun = io_micros();
    if (!cal || !io_i2c_write(ADC_ADDRESS, start, 3)) return false;
    io_wait_us(ADC_CONVERSION_US);
    for (;;) {   // poll for a fresh conversion: the OS bit reads 1 when it is done. The rest must be the channel, range and rate asked for
        if (!io_i2c_read(ADC_ADDRESS, ADC_CONFIG, data, 2)) return false;
        if (((data[0] << 8 | data[1]) ^ config) & 0x7FFF) return false;
        if (data[0] & 0x80) break;
        if (io_micros() - begun > ADC_READING_US) return false;
        io_wait_us(100);
    }
    if (!io_i2c_read(ADC_ADDRESS, ADC_CONVERSION, data, 2)) return false;
    if (io_micros() - begun > ADC_READING_US) return false;   // elapsed time, so a slow or stretched bus counts
    int16_t code = (int16_t)(data[0] << 8 | data[1]);
    double volts = code * 4.096 / 32768.0 * scale[channel] * (1 + cal->gain_ppm[channel] / 1e6) + cal->offset_uv[channel] / 1e6;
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
    if (uh <= 0.3 * tl) return LINE_HELD_LOW;          // even the highest possible up result is low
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

void sense_external(uint32_t t_mv, const readings_t *r, double *lo, double *hi) { resistance(t_mv / 1000.0, r->down / 1000.0, lo, hi); }

bool sense_supply(uint32_t t_mv) {
    double tl, th;
    bounds(t_mv / 1000.0, &tl, &th);
    return tl >= LOW && th <= HIGH;
}

bool sense_safe(uint32_t t_mv, pull_t pull, double lo, double hi) {
    double tl, th;
    bounds(t_mv / 1000.0, &tl, &th);
    return sense_supply(t_mv) && fits(tl, pull, lo, hi) && fits(th, pull, lo, hi);
}

bool sense_high(uint32_t t_mv, uint32_t a_mv) {
    double tl, th, al, ah;
    bounds(t_mv / 1000.0, &tl, &th);
    bounds(a_mv / 1000.0, &al, &ah);
    return al >= 0.7 * th;
}

// The ADC sees A. J3 is higher by the target's pull-up current through the 120 ohm, so a low at A alone does not prove one at J3
bool sense_held(uint32_t t_mv, uint32_t a_mv, double external_lo) {
    double tl, th, al, ah;
    bounds(t_mv / 1000.0, &tl, &th);
    bounds(a_mv / 1000.0, &al, &ah);
    return ah + fmax(0, th - ah) * RMAX / (external_lo + RMAX) + LEAK * RMAX <= 0.3 * tl;
}

const char *pull_name(pull_t pull) { return (const char *[]){"off", "weak", "strong"}[pull]; }

pull_t sense_pull_of(uint16_t outputs, bool sda) {
    uint16_t bits = sda ? outputs >> 6 : outputs >> 4;   // 10 weak, 01 strong
    return bits & 1 ? PULL_STRONG : bits & 2 ? PULL_WEAK : PULL_OFF;
}
