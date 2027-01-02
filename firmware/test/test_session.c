// Session tests against the simulated board. Run with `make test`.
#include <stdio.h>
#include <string.h>

#include "../core/pins.h"
#include "../core/io.h"
#include "../core/lights.h"
#include "../core/session.h"
#include "../core/sense.h"
#include "board_model.h"
#include "../lights/practice.h"

static int failed, passed;
static uint16_t program[PROGRAM_WORDS];

static void check(bool ok, const char *test, const char *what) {
    ok ? passed++ : failed++;
    if (!ok) printf("FAIL %s: %s\n", test, what);
}

static void begin(void) {
    board_reset();
    session_init();
}

static void end(const char *test) { check(violations == 0, test, "a safety rule was broken"); }

// A START and an address on the emulator's side of U43. Returns whether it was acknowledged. push_pull drives SDA high
// through the acknowledge bit, as an I2C master must not
static bool i2c_address(uint8_t byte, bool push_pull) {
    board_practice_wires(true, -1);
    board_practice_wires(true, 0);
    for (int i = 7; i >= 0; i--) {
        int bit = byte >> i & 1 ? -1 : 0;
        board_practice_wires(false, bit);
        board_practice_wires(true, bit);
    }
    board_practice_wires(false, push_pull ? 1 : -1);
    return board_practice_wires(true, push_pull ? 1 : -1);
}

// Whether every loaded bank took exactly its program, padded with HALT, and every other bank took nothing
static bool banks_hold(const program_t programs[ENGINES]) {
    for (int e = 0; e < ENGINES; e++)
        for (int n = 0; n < PROGRAM_WORDS; n++) {
            int want = !programs[e].count ? -1 : n < programs[e].count ? programs[e].words[n] : 0xF000;
            if (emulator_loaded(e, n) != want) return false;
        }
    return true;
}

static session_result_t start_engines(const program_t programs[ENGINES]) {
    return session_start_engines(BUS_SPI, programs, false, CLOCK_SOURCE_KHZ);
}

// Every write the firmware makes to set up the expander, byte by byte, from the datasheets and not from sense.c:
// TCA9539 SCPS202C Table 3 (p21) and pp23-25, ADS1115 SBAS444E pp25-26
static void sensing_bus(void) {
    static const uint8_t start[] = {
        0x74, 3, 0x02, 0x00, 0x02,    // output latches, port 0 then port 1: all low but P11, RXOE_UIO47
        0x74, 3, 0x04, 0x00, 0x00,    // no input inverted
        0x74, 3, 0x06, 0x00, 0xC0,    // directions: P00 to P15 drive, P16 and P17 are inputs
        0x74, 3, 0x02, 0x00, 0x02,
    }, hold[] = {0x74, 3, 0x02, 0x09, 0x12};   // P00 I2C mode, P03 the hold, P11, P14 SDA down
    static const uint8_t reading[3][5] = {{0x48, 3, 0x01, 0xC3, 0xE3}, {0x48, 3, 0x01, 0xD3, 0xE3}, {0x48, 3, 0x01, 0xE3, 0xE3}};   // 860 samples/s
    const uint8_t *log;
    uint32_t mv;
    begin();
    rules_quiet = true;      // the request below is only for its bytes: the latch is not set
    faults.cal = CAL_NONE;
    int at = board_bus_log(&log);      // an earlier run may have left a stop here
    check(sense_start() && board_bus_log(&log) == at + (int)sizeof start && !memcmp(log + at, start, sizeof start), "sensing bus", "wrong bytes to start the expander");
    check(sense_request(SENSE_INACTIVE | SENSE_I2C_MODE | SENSE_SCL_HOLD | SENSE_SDA_DOWN) && !memcmp(log + at + sizeof start, hold, sizeof hold), "sensing bus", "wrong bytes for a request");
    check(board_requests() == 0x1009, "sensing bus", "the port bits landed on other pins");
    check(!sense_calibrated() && !sense_adc(ADC_T, &mv), "sensing bus", "a reading without calibration");
    faults.cal = CAL_GOOD;
    check(sense_calibrated(), "sensing bus", "a good record was refused");
    for (uint8_t k = 0; k < 3; k++) {
        at = board_bus_log(&log);
        double from = board_time_us();
        check(sense_adc(k, &mv) && board_bus_log(&log) == at + 5 && !memcmp(log + at, reading[k], 5), "sensing bus", "wrong bytes to start a conversion");
        check(board_time_us() - from <= 3000, "sensing bus", "a reading took more than 3 ms");
    }
    faults.adc_slow = true;
    check(!sense_adc(ADC_T, &mv), "sensing bus", "accepted a reading at another rate");
}

// The limits of sense_line() and sense_held() themselves. The first two are the study's (hardware/test_i2c_pullups.py)
static void line_limits(void) {
    pull_t pull;
    check(sense_line(3300, &(readings_t){0, 0, 966}, &pull) == LINE_HELD_LOW, "line limits", "966 mV is a held line");
    check(sense_line(3300, &(readings_t){0, 0, 967}, &pull) == LINE_INCONSISTENT, "line limits", "967 mV may be a held line or not");
    // 330 ohm against 700 ohm and 120 ohm: 0.29 T at A passes the input threshold, and 0.39 T at J3 does not
    check(!sense_held(5300, 1521, 700) && sense_held(3300, 559, 1500), "line limits", "judged the hold at A and not at J3");
}

static void i2c_safety(void) {
    // An SCL pull that the hold cannot overcome: refused from SCL's own readings, with SDA never touched
    for (int k = 0; k < 4; k++) {
        begin();
        faults.vt = k & 1 ? 5.3 : 3.3;
        faults.ext_scl = k < 2 ? 700 : 1500, faults.ext_sda = 10000;
        check(session_start(BUS_I2C, program, 4, false) == SESSION_I2C_UNSUPPORTED && board_sda_probes() == 0 && armings == 0, "unsafe SCL", "SDA moved, or not refused");
        end("unsafe SCL");
    }
    // The gates do not switch a load onto SDA without the hold, with another probe, or with the link asked for, whatever the controller asks
    const uint16_t bad[] = {SENSE_SDA_DOWN, SENSE_SDA_UP, SENSE_SDA_DOWN | SENSE_SCL_DOWN | SENSE_SCL_HOLD, SENSE_SDA_DOWN | SENSE_SDA_UP | SENSE_SCL_HOLD,
                            SENSE_SDA_UP | SENSE_SCL_HOLD | SENSE_LINK};
    for (unsigned k = 0; k < sizeof bad / sizeof *bad; k++) {
        begin();
        rules_quiet = true;
        io_put(PIN_RST_N, true), io_dir(PIN_RST_N, true), io_put(PIN_ARM, true);
        sense_start(), sense_request(SENSE_INACTIVE | SENSE_I2C_MODE | SENSE_QUAL_CLK), sense_request(SENSE_INACTIVE | SENSE_I2C_MODE);
        sense_request(SENSE_INACTIVE | SENSE_I2C_MODE | bad[k]);
        check(board_qualified() && board_sda_probes() == 0, "SDA interlock", "a load reached SDA");
        sense_request(SENSE_INACTIVE | SENSE_I2C_MODE | SENSE_SCL_HOLD | SENSE_SDA_DOWN);
        check(board_sda_probes() == 1, "SDA interlock", "a proper probe did not reach SDA");
    }
    // Calibration: none or a damaged record refuses before anything moves. A good one corrects the reading
    for (int k = CAL_NONE; k <= CAL_CORRUPT; k++) {
        begin();
        faults.ext_scl = faults.ext_sda = 10000, faults.cal = k;
        check(session_start(BUS_I2C, program, 4, false) == SESSION_I2C_CALIBRATION && !board_qualified() && board_all_off(), "calibration", "started without it");
        check(session_start(BUS_SWD, program, 4, false) == SESSION_OK, "calibration", "another bus needed it");
        end("calibration");
    }
    for (int ppm = -60000; ppm <= 0; ppm += 20000) {   // an ADC that reads 4% high: uncorrected, corrected by 2% and 4%, and by more than is believable
        begin();
        faults.ext_scl = faults.ext_sda = 2200, faults.adc_gain = 1.04, faults.cal_ppm = ppm;
        session_result_t r = session_start(BUS_I2C, program, 4, false);
        check(ppm == -40000 ? r == SESSION_OK && session_pull(false) == PULL_OFF : ppm == -60000 ? r == SESSION_I2C_CALIBRATION : true, "calibration", "the record was not applied");
        end("calibration");
    }
    // Time: a slow bus, one long stall and a hang. The watchdog ends the last with ARM low. The stall must fall in a conversion:
    // the code under test runs on after the watchdog, and would make requests that a controller in reset cannot
    const double probing = 110990;
    for (int k = 0; k < 4; k++) {
        begin();
        faults.ext_scl = faults.ext_sda = 10000;
        if (k == 0) faults.bus_extra_us = 150;
        if (k == 1) faults.bus_hang_at_us = probing, faults.bus_hang_us = 50000;
        if (k == 2) faults.bus_hang_at_us = probing, faults.bus_hang_us = 1e6;
        if (k == 3) faults.adc_slow = true;
        check(session_start(BUS_I2C, program, 4, false) == SESSION_I2C_SENSE && armings == 0 && !clock_divider, "time limits", "did not refuse");
        check(board_watchdog_fired() == (k == 2), "time limits", "the watchdog fired, or did not");
        end("time limits");
    }
    begin();
    faults.ext_scl = faults.ext_sda = 10000;
    check(session_start(BUS_I2C, program, 4, false) == SESSION_OK, "time limits", "did not start");
    io_wait_us(1000000);
    check(board_watchdog_fired() == 0 && board_out_en(), "time limits", "the watchdog was left on");
    // A supply that stays inside the window but leaves the range the setting is safe in: 3.293 mA per line at 5.3 V (sim/i2c_pullups.py)
    for (int k = 0; k < 4; k++) {
        begin();
        faults.ext_scl = faults.ext_sda = 3900;
        check(session_start(BUS_I2C, program, 4, false) == SESSION_OK && session_pull(false) == PULL_WEAK, "supply during a run", "did not start");
        io_wait_us(20000);
        check(session_poll() == SESSION_OK, "supply during a run", "stopped without a reason");
        session_result_t want = SESSION_I2C_SENSE;
        if (k == 0) faults.vt = 5.3, want = SESSION_I2C_SUPPLY;
        if (k == 1) faults.vt = 3.5, want = SESSION_OK;
        if (k == 2) faults.sense_broken = true;
        if (k == 3) faults.adc_slow = true;
        io_wait_us(20000);
        check(session_poll() == want && !board_out_en() == (want != SESSION_OK) && (want == SESSION_OK) == (clock_divider != 0), "supply during a run", "wrong answer");
        end("supply during a run");
    }
    // The supply steps to a voltage that is fine for a 3.9 kohm pull only before the step, at every point of the start
    begin();
    faults.ext_scl = faults.ext_sda = 3900;
    double from = board_time_us();
    session_start(BUS_I2C, program, 4, true);
    double took = board_time_us() - from;
    for (int drop = 0; drop < 2; drop++)
        for (double at = from + (drop ? took - 12000 : 50000); at < from + took; at += drop ? 20 : 500) {   // the last conversions closely
            begin();
            faults.ext_scl = faults.ext_sda = 3900;
            faults.vt_next = drop ? 0 : 5.3, faults.vt_next_at_us = at;
            session_result_t r = session_start(BUS_I2C, program, 4, true);
            if (drop) check(r != SESSION_OK && !clock_divider && !board_out_en(), "late fault", "the program started after the outputs went off");
            else if (r == SESSION_OK) io_wait_us(20000), check(session_poll() == SESSION_I2C_SUPPLY, "late fault", "ran on at the wrong supply");
            end("late fault");
        }
}

static bool slow_enough(double vt) { return clock_divider >= (vt < 1.82 ? 10 : vt > 4.0 ? 11 : 9); }

// Drives the DAC's pins as the firmware does, to show that the board model catches a bad write
static void dac_frame(uint8_t reg, uint16_t data) {
    uint32_t frame = (uint32_t)reg << 16 | data;
    io_put(PIN_DAC_CS_N, false);
    for (int i = 23; i >= 0; i--) {
        io_put(PIN_DAC_SDI, frame >> i & 1);
        io_put(PIN_DAC_SCK, true);
        io_put(PIN_DAC_SCK, false);
    }
    io_put(PIN_DAC_CS_N, true);
}

// U62 stays powered across a controller watchdog reset. Seed the retained registers directly, before
// any call to sense_start(), so the driver has no state from the previous controller instance.
static void retained_expander(void) {
    static const uint8_t mode[] = {0x02, 0x05, 0x02}, direction[] = {0x06, 0x00, 0xC0};
    for (int bus = 0; bus <= BUS_COUNT; bus++) {
        if (bus == BUS_I2C) continue;
        board_reset();
        check(io_i2c_write(0x74, mode, sizeof mode) && io_i2c_write(0x74, direction, sizeof direction) &&
              board_requests() == (SENSE_I2C_MODE | SENSE_LINK), "controller reset", "missing retained requests");
        session_init();
        check(!board_requests() && board_all_off(), "controller reset", "expander still in I2C mode");
        session_result_t result = bus == BUS_COUNT ? session_analog(1, 1000) : session_start(bus, program, 4, false);
        check(result == SESSION_OK && board_out_en(), "controller reset", "could not arm without a prior I2C run");
        session_stop();
        end("controller reset");

        // The sensing bus does not answer after the reset. Say so at once and when the latch does not set, and recover with the bus
        board_reset();
        io_i2c_write(0x74, mode, sizeof mode), io_i2c_write(0x74, direction, sizeof direction);
        faults.sense_broken = true;
        session_init();
        check(session_poll() == SESSION_I2C_SENSE, "requests not cleared", "not reported after the reset");
        result = bus == BUS_COUNT ? session_analog(1, 1000) : session_start(bus, program, 4, false);
        check(result == SESSION_I2C_SENSE && !board_out_en() && !clock_divider, "requests not cleared", "the cause was not named");
        faults.sense_broken = false;
        result = bus == BUS_COUNT ? session_analog(1, 1000) : session_start(bus, program, 4, false);
        check(result == SESSION_OK && board_out_en(), "requests not cleared", "did not recover");
        session_stop();
        check(session_poll() == SESSION_STOPPED, "requests not cleared", "still reported");
        end("requests not cleared");
    }
}

int main(void) {
    for (int i = 0; i < PROGRAM_WORDS; i++) program[i] = (uint16_t)(i * 40503u + 12345u);

    retained_expander();
    begin();
    check(board_time_us() >= 30000, "start-up", "did not wait for the supplies");

    const int want[BUS_COUNT] = {[BUS_SPI] = 6, [BUS_JTAG] = 3, [BUS_SWD] = 9, [BUS_I2C] = 3, [BUS_UART] = 3};
    for (int bus = 0; bus < BUS_COUNT; bus++) {
        begin();
        check(board_all_off(), "every bus", "something is on after start-up");
        check(session_start(bus, program, 256, false) == SESSION_OK, "every bus", "did not start");
        check(clock_divider == want[bus] && armings == 1, "every bus", "wrong clock, or armed more than once");
        check(session_poll() == SESSION_OK, "every bus", "did not keep running");
        session_stop();
        check(board_all_off() && session_poll() == SESSION_STOPPED, "every bus", "something is on after stopping");
        check(session_start(BUS_SPI, program, 10, false) == SESSION_OK, "every bus", "did not start a second program");
        end("every bus");
    }

    // SWD's clock must suit the target's real voltage, with the measurement up to 4% wrong either way
    check(session_clock_divider(BUS_SWD, 1899) == 10 && session_clock_divider(BUS_SWD, 1900) == 9 &&
          session_clock_divider(BUS_SWD, 3800) == 9 && session_clock_divider(BUS_SWD, 3801) == 11,
          "SWD clock", "wrong divider at a voltage boundary");
    for (int mv = 1720; mv <= 5290; mv += 10)
        for (int e = -4; e <= 4; e += 2) {
            begin();
            faults.vt = mv / 1000.0;
            faults.gain = 1 + e / 100.0;
            check(session_start(BUS_SWD, program, 4, false) == SESSION_OK, "SWD clock", "did not start");
            check(slow_enough(board_vt()), "SWD clock", "too fast for the voltage");
            if (mv >= 2000 && mv <= 3630) check(clock_divider == 9, "SWD clock", "slowed down in the middle range");
            end("SWD clock");
        }

    const double outside[] = {0, 0.5, 1.6, 5.45, 6};
    for (int i = 0; i < 5; i++) {
        begin();
        faults.vt = outside[i];
        check(session_start(BUS_SWD, program, 4, false) == SESSION_NO_TARGET, "voltage out of range", "was accepted");
        check(board_all_off() && armings == 0, "voltage out of range", "outputs came on");
        end("voltage out of range");
    }

    // Plug in, pull out or change the target at every point of a start
    begin();
    double t0 = board_time_us();
    session_start(BUS_SWD, program, 4, false);
    double length = board_time_us() - t0;
    const double steps[][3] = {{0, 5, 1}, {0, 4.05, 0.96}, {0, 1.8, 1}, {3.3, 5, 1}, {3.3, 0, 1}, {5, 0, 1}};   // from, to, measurement error
    for (int s = 0; s < 6; s++)
        for (int k = 0; k <= 400; k++) {
            begin();
            faults.vt = steps[s][0];
            faults.vt_next = steps[s][1];
            faults.gain = steps[s][2];
            faults.vt_next_at_us = board_time_us() + length * 1.1 * k / 400;
            session_result_t r = session_start(BUS_SWD, program, 4, false);
            // A target that was just plugged in must get the right clock from the start, not at the next poll
            if (r == SESSION_OK && steps[s][0] == 0) check(slow_enough(board_vt()), "changing target", "first clock is too fast");
            for (int ms = 0; ms < 60 && r == SESSION_OK; ms++) {
                io_wait_us(1000);
                r = session_poll();
            }
            if (r == SESSION_OK) check(slow_enough(board_vt()), "changing target", "clock is too fast after the change");
            else check(board_all_off(), "changing target", "stopped with something on");
            end("changing target");
        }

    begin();
    session_start(BUS_SWD, program, 4, false);
    faults.vt = 5;
    session_result_t r = SESSION_OK;
    for (int ms = 0; ms < 30 && r == SESSION_OK; ms++) io_wait_us(1000), r = session_poll();
    check(r == SESSION_VT_CHANGED && board_all_off(), "voltage rises while running", "kept running");
    end("voltage rises while running");

    // If the requested divider already meets the new voltage limit, the same run continues.
    const struct { int khz, divider; } caps[] = {{16667, 9}, {15000, 10}, {13637, 11}, {8000, 19}};
    for (size_t i = 0; i < sizeof caps / sizeof caps[0]; i++)
        for (int required = 10; required <= 11; required++) {
            begin();
            check(session_start_capped(BUS_SWD, program, 4, false, caps[i].khz) == SESSION_OK && clock_divider == caps[i].divider,
                  "capped SWD", "wrong starting clock");
            faults.vt = required == 10 ? 1.8 : 5.0;
            io_wait_us(50000);
            check(required == 10 ? session_vt_mv() < 1900 : session_vt_mv() > 3800, "capped SWD", "voltage did not cross threshold");
            if (caps[i].divider < required)
                check(session_poll() == SESSION_VT_CHANGED && board_all_off(), "capped SWD", "unsafe clock kept running");
            else
                check(session_poll() == SESSION_OK && clock_divider == caps[i].divider && board_out_en(),
                      "capped SWD", "voltage change interrupted a safe clock");
            end("capped SWD");
        }

    // A bad cap must be rejected before either entry point stops the clock or changes the outputs.
    begin();
    check(session_start_capped(BUS_SPI, program, 4, true, 3) == SESSION_OK && clock_divider == 50000,
          "minimum clock", "wrong divider");
    int frames = board_light_frames();
    const uint32_t invalid_caps[] = {0, 2, 150001, UINT32_MAX};
    for (size_t i = 0; i < sizeof invalid_caps / sizeof invalid_caps[0]; i++) {
        check(session_start_capped(BUS_SWD, program, 4, false, invalid_caps[i]) == SESSION_BAD_CLOCK &&
              session_practice_capped(BUS_I2C, program, 4, invalid_caps[i]) == SESSION_BAD_CLOCK,
              "invalid clock", "cap accepted");
        check(clock_divider == 50000 && armings == 1 && board_out_en() && session_trigger_out() && board_light_frames() == frames,
              "invalid clock", "previous run interrupted");
    }
    end("invalid clock");

    // One dip shorter than the time between polls: the hardware latch remembers it
    begin();
    session_start(BUS_UART, program, 4, false);
    faults.vt = 0;
    io_wait_us(50);
    faults.vt = 3.3;
    io_wait_us(50);
    check(!board_out_en() && session_poll() == SESSION_FAULT && board_all_off(), "short dip", "was missed");
    end("short dip");

    for (int bit = 0; bit < 256 * 16; bit++) {
        begin();
        faults.flip_bit = bit;
        r = session_start(BUS_SPI, program, 256, false);
        check(r == SESSION_LOAD_FAILED && armings == 0 && board_all_off(), "corrupted load", "was run");
        end("corrupted load");
    }
    for (int bit = 0; bit < 4 * 16; bit++) {   // a short program is padded, so all of it can be checked
        begin();
        faults.flip_bit = bit;
        check(session_start(BUS_SPI, program, 4, false) == SESSION_LOAD_FAILED && armings == 0, "corrupted short load", "was run");
        end("corrupted short load");
    }
    for (int e = 1; e < 0x10000; e++) {        // errors that show in only one byte of the checksum
        uint16_t crc = 0;
        for (int i = 15; i >= 0; i--) crc = (uint16_t)(crc << 1) ^ (((crc >> 15) ^ (e >> i)) & 1 ? 0x1021 : 0);
        if ((crc & 0xFF) && crc >> 8) continue;
        begin();
        faults.flip_last_word = e;
        check(session_start(BUS_SPI, program, 256, false) == SESSION_LOAD_FAILED && armings == 0, "corrupted last word", "was run");
        end("corrupted last word");
    }
    for (int pin = 0; pin < 8; pin++)
        for (int level = 0; level < 2; level++) {
            begin();
            faults.stuck_uo = pin;
            faults.stuck_high = level;
            check(session_start(BUS_SPI, program, 4, false) == SESSION_LOAD_FAILED && armings == 0, "UO pin stuck", "was accepted");
            end("UO pin stuck");
        }

    // ---- engines 1 to 3: each has its own bank and checksum
    static uint16_t images[ENGINES][PROGRAM_WORDS];
    for (int e = 0; e < ENGINES; e++)
        for (int i = 0; i < PROGRAM_WORDS; i++) images[e][i] = (uint16_t)(i * 40503u + e * 9973u + 1u);
    const program_t full[ENGINES] = {{images[0], 256}, {images[1], 256}, {images[2], 256}, {images[3], 256}};
    const program_t shorter[ENGINES] = {{images[0], 4}, {images[1], 3}, {images[2], 2}, {images[3], 1}};
    const program_t sparse[ENGINES] = {{images[0], 4}, {0}, {0}, {images[3], 5}};
    const program_t alone[ENGINES] = {{images[0], 4}};
    const program_t *loads[] = {full, shorter, sparse, alone};
    for (int i = 0; i < 4; i++) {
        begin();
        check(start_engines(loads[i]) == SESSION_OK && armings == 1 && board_out_en(), "engines", "did not start");
        check(banks_hold(loads[i]), "engines", "a bank holds the wrong words");
        check(!io_get(PIN_C_UI2) && !io_get(PIN_C_UI3), "engines", "the bank selector was left on a secondary bank");
        session_stop();
        end("engines");
    }

    // One wrong bit in any bank stops the start, in a program or in its padding, and a later request works
    const int wrong_bits[] = {0, 15, 16, 1000, 2047, 4000, 4080, 4095};
    for (int i = 0; i < 2; i++)
        for (int bank = 0; bank < ENGINES; bank++)
            for (size_t k = 0; k < sizeof wrong_bits / sizeof wrong_bits[0]; k++) {
                begin();
                faults.flip_bit = bank * PROGRAM_WORDS * 16 + wrong_bits[k];
                check(start_engines(i ? shorter : full) == SESSION_LOAD_FAILED && armings == 0 && board_all_off(),
                      "corrupted bank", "was run");
                faults.flip_bit = -1;
                check(start_engines(full) == SESSION_OK && armings == 1 && banks_hold(full), "corrupted bank", "the next start failed");
                end("corrupted bank");
            }
    for (int bit = 0; bit < 2 * PROGRAM_WORDS * 16; bit += 97) {   // with banks 1 and 2 left out, bank 3 is loaded second
        begin();
        faults.flip_bit = bit;
        check(start_engines(sparse) == SESSION_LOAD_FAILED && armings == 0 && board_all_off(), "corrupted sparse load", "was run");
        end("corrupted sparse load");
    }

    begin();   // the reset before a load leaves no bank loaded from the run before
    start_engines(full);
    check(start_engines(alone) == SESSION_OK && banks_hold(alone), "omitted engine", "a bank is still loaded");
    start_engines(full);
    check(session_start(BUS_SPI, images[0], 4, false) == SESSION_OK && banks_hold(alone), "omitted engine", "one-program start left a bank loaded");
    start_engines(full);
    session_stop();
    check(session_practice(BUS_I2C, images[0], 4) == SESSION_OK && banks_hold(alone), "omitted engine", "practice left a bank loaded");
    end("omitted engine");

    begin();
    const program_t invalid[][ENGINES] = {
        {{0}, {images[1], 4}},                        // no program for engine 0
        {{images[0], 4}, {images[1], 257}},
        {{images[0], 4}, {0}, {images[2], 0}},
        {{images[0], 4}, {0}, {0}, {0, 4}},
        {{images[0], 4}, {images[1], -1}},
    };
    for (size_t i = 0; i < sizeof invalid / sizeof invalid[0]; i++) {
        check(start_engines(invalid[i]) == SESSION_BAD_REQUEST && armings == 0 && board_all_off(), "bad engines", "accepted");
    }
    end("bad engines");

    begin();
    const uint16_t sender[] = {0xEE01, 0xEEB4, 0xEE02, 0xEE00, 0xF000};
    check(session_start(BUS_I2C, sender, 5, false) == SESSION_OK && session_result_count() == 0, "results", "did not start empty");
    board_clock(1000);
    session_stop();
    const uint8_t sent[] = {0x01, 0xB4, 0x02, 0x00};
    check(session_result_count() == 4, "results", "wrong number of bytes, or lost after stopping");
    for (int i = 0; i < 4; i++) check(io_capture_byte(i) == sent[i], "results", "wrong byte");
    session_start(BUS_I2C, program, 4, false);
    check(session_result_count() == 0, "results", "old bytes kept for a new program");
    // Stop on a high strobe. The next capture starts with the strobe released.
    session_start(BUS_I2C, sender, 5, false);
    board_clock(1);
    check(session_result_count() == 1, "strobe restart", "first strobe was missed");
    session_stop();
    session_start(BUS_I2C, sender, 5, false);
    check(session_result_count() == 0, "strobe restart", "phantom byte before the first strobe");
    board_clock(1);
    check(session_result_count() == 1 && io_capture_byte(0) == sent[0], "strobe restart", "first byte after restarting was missed");
    end("results");

    begin();
    faults.latch_broken = true;
    check(session_start(BUS_SPI, program, 4, false) == SESSION_NOT_ARMED && board_all_off(), "latch broken", "ran anyway");
    end("latch broken");

    begin();
    check(session_start(BUS_SPI, program, 0, false) == SESSION_BAD_REQUEST, "bad request", "empty program");
    check(session_start(BUS_SPI, program, 257, false) == SESSION_BAD_REQUEST, "bad request", "program too long");
    check(session_start(BUS_COUNT, program, 4, false) == SESSION_BAD_REQUEST, "bad request", "unknown bus");
    end("bad request");

    // ---- analog outputs
    const uint16_t halt[] = {0xF000};
    begin();
    check(board_analog_mv(1) < 0 && board_analog_mv(2) < 0 && !board_dac_code(1) && !board_dac_code(2), "analog start-up", "on, or the DAC not written to zero");

    // Without a program: the outputs are armed first, and the DAC holds both channels before the switch closes
    const double rails[] = {1.9, 2.5, 3.3, 5.0};
    for (int i = 0; i < 4; i++) {
        begin();
        faults.vt = rails[i];
        int half = (int)(rails[i] * 500);
        check(session_analog(1, half) == SESSION_OK && armings == 1, "analog alone", "did not turn on");
        check(board_analog_mv(1) >= half - 1 && board_analog_mv(1) <= half + 1, "analog alone", "wrong voltage on channel 1");
        check(board_analog_mv(2) == 0, "analog alone", "channel 2 is not driven to 0 V while the switch is closed");
        check(session_poll() == SESSION_OK && session_analog_on(), "analog alone", "did not stay on");
        check(session_analog(2, 300) == SESSION_OK && session_poll() == SESSION_OK && armings == 1, "analog alone", "second channel");
        check(board_analog_mv(1) >= half - 1 && board_analog_mv(1) <= half + 1 && board_analog_mv(2) == 300, "analog alone", "setting channel 2 moved channel 1");
        check(session_analog(1, 0) == SESSION_OK && board_analog_mv(1) == 0 && board_analog_mv(2) == 300, "analog alone", "a channel at 0 V is not driven low while the other is on");
        check(session_analog(2, 0) == SESSION_OK && board_analog_mv(1) < 0 && board_analog_mv(2) < 0 && board_all_off(), "analog alone", "did not disconnect when both channels are 0");
        end("analog alone");
    }

    // With a program running: nothing is armed again, the program keeps running, and stop turns analog off too
    begin();
    session_start(BUS_I2C, halt, 1, false);
    check(session_analog(1, 1500) == SESSION_OK && armings == 1 && clock_divider == 3 && session_poll() == SESSION_OK, "analog with a program", "did not turn on, or armed again");
    check(board_analog_mv(1) == 1500 && board_dac_code(1) == 19661, "analog with a program", "wrong voltage or DAC code");   // 1500 mV is (1500 x 65536 + 2500) / 5000
    session_analog_off();
    check(board_analog_mv(1) < 0 && clock_divider == 3 && session_poll() == SESSION_OK && !session_analog_on(), "analog with a program", "analog off stopped the program, or left analog on");
    check(session_analog(1, 1500) == SESSION_OK, "analog with a program", "did not turn on again");
    session_stop();
    check(board_analog_mv(1) < 0 && board_all_off() && session_poll() == SESSION_STOPPED, "analog with a program", "something is on after stopping");
    end("analog with a program");

    // Refusals change nothing
    begin();
    check(session_analog(1, ANALOG_MAX_MV + 1) == SESSION_ANALOG_RANGE, "analog refused", "a setting beyond the DAC's range was accepted");
    check(session_analog(0, 100) == SESSION_BAD_REQUEST && session_analog(3, 100) == SESSION_BAD_REQUEST, "analog refused", "an unknown channel was accepted");
    check(board_all_off() && board_analog_mv(1) < 0, "analog refused", "something came on");
    session_analog(1, 1);   // lets VT_SENSE settle and arms the outputs
    uint32_t vt = session_vt_mv(), top = vt * 95 / 100;
    check(session_analog(2, top) == SESSION_OK, "analog refused", "a channel at 95% of the measured VT was refused");
    check(session_analog(1, top + 1) == SESSION_ANALOG_VT && session_analog(1, vt) == SESSION_ANALOG_VT, "analog refused", "a channel above 95% of the measured VT was accepted");
    check(session_analog_mv(1) == 1 && session_analog_mv(2) == top && session_poll() == SESSION_OK, "analog refused", "a refusal changed an output");
    end("analog refused");
    begin();
    faults.vt = 5.3;
    check(session_analog(1, ANALOG_MAX_MV) == SESSION_OK && board_dac_code(1) == 65535 && board_analog_mv(1) == 5000, "analog full scale", "did not reach the DAC's full scale");
    end("analog full scale");

    // With the measurement up to 4% wrong, an accepted channel is still below the target's real voltage and does not trip at once
    for (int e = -4; e <= 4; e += 4) {
        begin();
        faults.gain = 1 + e / 100.0;
        session_analog(1, 1);
        vt = session_vt_mv(), top = vt * 95 / 100;
        check(session_analog(2, top) == SESSION_OK && session_analog(1, top + 1) == SESSION_ANALOG_VT, "analog margin", "the limit is not 95% of the measured VT");
        check(top <= (uint32_t)(board_vt() * 1000), "analog margin", "an accepted channel is above the target's real voltage");
        check(session_poll() == SESSION_OK, "analog margin", "an accepted channel tripped at once");
        end("analog margin");
    }

    // The target's voltage sets the limits: below 1.8 V the buffer has no supply, so nothing is armed
    const double low[] = {0, 1.6, 1.7, 1.8, 1.89};
    for (int i = 0; i < 5; i++) {
        begin();
        faults.vt = low[i];
        session_result_t r = session_analog(1, 500);
        check(r == (low[i] > 1.66 ? SESSION_ANALOG_VT : SESSION_NO_TARGET), "analog below 1.8 V", "was accepted");
        check(board_all_off() && armings == 0 && board_analog_mv(1) < 0, "analog below 1.8 V", "something came on");
        end("analog below 1.8 V");
    }

    // While analog is on: a target that disappears, or a VT below the buffer's needs or below a channel, turns everything off
    begin();
    session_analog(1, 1000);
    faults.vt = 0;
    check(session_poll() == SESSION_FAULT && board_all_off(), "analog loses the target", "stayed on");
    end("analog loses the target");
    begin();
    session_start(BUS_I2C, halt, 1, false);
    session_analog(1, 1000);
    faults.vt = 0;
    io_wait_us(50);
    faults.vt = 3.3;
    io_wait_us(50);
    check(session_poll() == SESSION_FAULT && board_all_off(), "analog loses the target", "a short dip was missed");
    end("analog loses the target");
    for (int i = 0; i < 2; i++) {
        begin();
        session_start(BUS_I2C, halt, 1, false);
        session_analog(1, 3000);
        faults.vt = i ? 2.9 : 1.7;   // below the channel, then below 1.8 V but still inside the hardware window
        session_result_t r = SESSION_OK;
        for (int ms = 0; ms < 60 && r == SESSION_OK; ms++) io_wait_us(1000), r = session_poll();
        check(r == SESSION_ANALOG_VT && board_all_off(), "analog above VT", "stayed on");
        end("analog above VT");
    }
    begin();
    session_start(BUS_I2C, halt, 1, false);
    session_analog(1, 3000);
    faults.vt = 3.2;
    io_wait_us(10000);
    check(session_poll() == SESSION_OK && session_analog_on(), "analog above VT", "tripped while VT is still above the channel");
    end("analog above VT");

    // The target disappears inside channel 1's frame, with channel 2 the first to be turned on: its frame is not sent
    begin();
    session_start(BUS_I2C, halt, 1, false);
    faults.vt_next = 0;
    faults.vt_next_at_us = board_time_us() + 20;
    check(session_analog(2, 1000) == SESSION_FAULT && board_all_off() && !board_dac_code(2), "analog loses the target in a frame", "channel 2 was still written");
    end("analog loses the target in a frame");

    // Channel 2 still holds 3000 mV in the DAC: the switch waits for it to settle at 0 V
    begin();
    session_analog(2, 3000);
    session_stop();
    check(session_analog(1, 1000) == SESSION_OK && board_analog_mv(2) == 0, "analog settles", "channel 2 is not at 0 V");
    end("analog settles");

    // After a stop or a reset the next enable starts from zero, although the DAC still holds the old value
    begin();
    session_analog(1, 2500);
    session_stop();
    check(board_dac_code(1) == 32768 && board_analog_mv(1) < 0, "analog restarts at zero", "the DAC did not hold its value, or the output stayed on");
    check(session_analog(2, 1000) == SESSION_OK && board_analog_mv(1) == 0 && board_analog_mv(2) == 1000, "analog restarts at zero", "an old value came back");
    session_stop();
    session_init();   // the controller resets while the DAC keeps both values
    check(board_dac_code(1) == 0 && board_dac_code(2) == 0 && board_all_off() && !session_analog_on(), "analog restarts at zero", "the DAC kept its value through a reset");
    session_analog(1, 500);
    check(board_analog_mv(1) == 500 && board_analog_mv(2) == 0, "analog restarts at zero", "an old value came back after a reset");
    end("analog restarts at zero");

    // Plug in, pull out or change the target at every point of an analog start. The board model checks that the switch never
    // closed on an unwritten channel, that VT was in range when the DAC was set, and that nothing stayed on above VT
    begin();
    t0 = board_time_us();
    session_analog(1, 1500);
    length = board_time_us() - t0;
    const double changes[][3] = {{0, 3.3, 1}, {3.3, 5, 1}, {3.3, 1.7, 1}, {3.3, 0, 1}, {5, 1.9, 1}, {0, 1.9, 1}};
    for (int s = 0; s < 6; s++)
        for (int k = 0; k <= 400; k++) {
            begin();
            faults.vt = changes[s][0];
            faults.vt_next = changes[s][1];
            faults.gain = changes[s][2];
            faults.vt_next_at_us = board_time_us() + length * 1.1 * k / 400;
            session_result_t r = session_analog(1, 1500);
            for (int ms = 0; ms < 60 && r == SESSION_OK; ms++) io_wait_us(1000), r = session_poll();
            if (r == SESSION_OK) check(board_analog_mv(1) == 1500, "changing target with analog", "wrong voltage while on");
            else check(board_all_off(), "changing target with analog", "stopped with something on");
            end("changing target with analog");
        }

    // ---- trigger lines: off unless asked for, on only for that program, and never together with results
    for (int b = 0; b < BUS_COUNT; b++) {
        begin();
        check(session_start(b, halt, 1, false) == SESSION_OK && !io_get(PIN_SEL_UO2) && board_trigger_out() < 0, "trigger off", "the trigger output came on unasked");
        check(board_trigger_in() == (b == BUS_UART ? 0 : -1), "trigger off", "UI4 is not as it was without a request");
        session_stop();
        check(board_trigger_out() < 0 && board_trigger_in() < 0 && board_all_off(), "trigger off", "stayed on after stopping");
        end("trigger off");
        begin();
        check(session_start(b, halt, 1, true) == SESSION_OK && armings == 1, "trigger on", "did not start");
        check(board_trigger_out() == 0 && board_trigger_in() == 0, "trigger on", "the trigger lines are not on");
        board_clock(1000);
        check(session_poll() == SESSION_OK, "trigger on", "did not keep running");
        session_stop();
        check(board_trigger_out() < 0 && board_trigger_in() < 0 && board_all_off(), "trigger on", "stayed on after stopping");
        end("trigger on");
    }
    begin();
    session_start(BUS_SPI, halt, 1, true);
    session_stop();
    session_start(BUS_SPI, halt, 1, false);
    check(!session_trigger_out() && board_trigger_out() < 0, "trigger once", "the request carried over to the next program");
    session_stop();
    end("trigger once");
    // UO2 is bit 2 of every result byte, so the first result turns everything off
    begin();
    check(session_start(BUS_SPI, sender, 5, true) == SESSION_OK && session_poll() == SESSION_OK, "trigger with results", "did not start");
    board_clock(1);
    check(session_poll() == SESSION_TRIGGER_RESULT && session_result_count() == 1 && board_all_off(), "trigger with results", "kept running");
    end("trigger with results");
    begin();
    session_start(BUS_I2C, sender, 5, false);
    board_clock(1000);
    check(session_poll() == SESSION_OK && session_result_count() == 4, "trigger with results", "results without trigger out were disturbed");
    session_stop();
    end("trigger with results");

    // The simulated board must notice broken rules, or the tests above prove nothing
    const int pins[][2] = {{PIN_RXOE_UI, 0}, {PIN_RXOE_UIO0, 0}};
    for (int i = 0; i < 2; i++) {
        begin();
        rules_quiet = true;
        io_put(pins[i][0], pins[i][1]);
        check(violations > 0, "board model", "missed a broken rule");
    }
    begin();
    session_start(BUS_SWD, program, 4, false);
    rules_quiet = true;
    io_put(PIN_RXOE_UIO3, false);
    check(violations > 0, "board model", "missed a receiver on with the two-way switch");

    begin();   // the switch closed again without rewriting the DAC, which still holds the old value
    session_analog(1, 1000);
    session_stop();
    rules_quiet = true;
    io_put(PIN_SEL_AN, true);
    check(violations > 0, "board model", "missed an analog switch closed before the DAC was written");
    begin();   // the switch closed straight after a frame that moved an output
    session_analog(1, 1000);
    session_stop();
    session_start(BUS_I2C, halt, 1, false);
    rules_quiet = true;
    dac_frame(0x08, 0);
    dac_frame(0x09, 0);
    io_put(PIN_SEL_AN, true);
    check(violations > 0, "board model", "missed an analog switch closed while the DAC was settling");
    begin();   // armed while the analog switch is closed
    session_analog(1, 1000);
    rules_quiet = true;
    io_put(PIN_ARM_CLK, true);
    check(violations > 0, "board model", "missed arming with the analog switch closed");
    begin();   // the DAC set while nothing is armed, so OUT_OK is low
    rules_quiet = true;
    dac_frame(0x08, 0x1234);
    check(violations > 0, "board model", "missed a DAC set before VT was in range");
    begin();   // analog left on above VT: with nothing polling, the firmware never reacts
    session_analog(1, 3000);
    rules_quiet = true;
    faults.vt = 2.5;
    for (int ms = 0; ms < 70; ms++) io_wait_us(1000);
    check(violations > 0, "board model", "missed an analog output left on above VT");

    // Lights. The controller may drive UO3 only while it holds the emulator in reset
    begin();
    check(board_light_frames() == 2 && board_lights().protocol == 0 && board_lights().state == LIGHT_CONTROLLER, "lights", "start-up does not clear them");
    const uint8_t light_of[BUS_COUNT] = {[BUS_SPI] = LIGHT_SPI, [BUS_JTAG] = LIGHT_JTAG, [BUS_SWD] = LIGHT_SWD, [BUS_I2C] = LIGHT_I2C, [BUS_UART] = LIGHT_UART};
    for (int bus = 0; bus < BUS_COUNT; bus++) {
        begin();
        int before = board_light_frames();
        session_start(bus, program, 4, false);
        check(board_light_frames() == before + 2, "lights", "not sent twice at a start");
        check(board_lights().protocol == light_of[bus] && board_lights().state == (LIGHT_BUSY | LIGHT_CONTROLLER), "lights", "wrong at a start");
        check(!board_practice(), "lights", "practice target joined in a normal run");
        session_stop();
        check(board_lights().protocol == light_of[bus] && board_lights().state == LIGHT_CONTROLLER, "lights", "BUSY left on after a stop");
        end("lights");
    }
    begin();
    session_start(BUS_SWD, program, 4, false);
    faults.vt = 0;
    session_poll();
    check(board_lights().protocol == LIGHT_SWD && board_lights().state == (LIGHT_FAIL | LIGHT_CONTROLLER), "lights", "a fault does not show FAIL");
    end("lights");
    // A frame from the emulator, after result bytes on the same line, and its verdict stays after a stop
    begin();
    session_start(BUS_I2C, program, 4, false);
    uint8_t frame[LIGHT_FRAME_BYTES];
    light_build((lights_t){LIGHT_I2C, LIGHT_PASS}, frame);
    for (int i = 0; i < 40; i++) board_light_byte(i * 37 & 0xFF), session_poll();
    board_light_byte(LIGHT_BAD_BYTE);
    for (int i = 0; i < LIGHT_FRAME_BYTES; i++) board_light_byte(frame[i]);
    session_stop();
    check(lights_frames() == 1 && lights_requested().state == (LIGHT_PASS | LIGHT_CONTROLLER) && board_lights().state == (LIGHT_PASS | LIGHT_CONTROLLER),
          "lights", "the emulator's verdict was lost at the stop");
    end("lights");
    // A gap ends a frame that has begun. Bytes that only waited for a late poll are not a gap
    for (int gap = 0; gap < 3; gap++) {
        begin();
        session_start(BUS_I2C, program, 4, false);
        light_build((lights_t){LIGHT_I2C, LIGHT_PASS}, frame);
        for (int i = 0; i < LIGHT_FRAME_BYTES; i++) {
            if (i == 2 && gap == 1) for (int ms = 0; ms < 3; ms++) io_wait_us(1000), session_poll();   // an idle line
            board_light_byte(frame[i]);
            if (i == 2 && gap == 2) io_wait_us(5000);                                                   // the controller is busy
            session_poll();
        }
        check(lights_frames() == (gap == 1 ? 0 : 1), "lights", "wrong about a gap inside a frame");
        end("lights");
    }
    // The controller ignores its own flags when they come from the emulator. The light microcontroller cannot tell who sent them
    begin();
    session_start(BUS_I2C, program, 4, false);
    light_build((lights_t){LIGHT_I2C, LIGHT_PRACTICE | LIGHT_CONTROLLER}, frame);
    for (int i = 0; i < LIGHT_FRAME_BYTES; i++) board_light_byte(frame[i]);
    session_poll();
    check(lights_frames() == 0 && !board_practice(), "lights", "a controller frame was taken from the emulator, or joined the practice target");
    end("lights");
    // So a program that forges them asks for the practice target. OUT_EN keeps it off while outputs are on. When OUT_EN falls by
    // itself it may join, with every output already off, until the controller sees the fault and sends its own frame
    begin();
    session_start(BUS_I2C, program, 4, false);
    for (int i = 0; i < LIGHT_FRAME_BYTES; i++) board_light_byte(frame[i]);
    check(board_out_en() && !board_practice(), "forged practice", "joined with the outputs on");
    faults.vt = 0;
    for (int ms = 0; ms < 20 && board_out_en(); ms++) io_wait_us(1000);
    board_buffers_t left;
    board_buffers(&left);
    check(!board_out_en() && board_practice() && !left.two_way, "forged practice", "the board model no longer shows the case");
    for (int i = 0; i < BOARD_LINES; i++) check(!left.send[i], "forged practice", "joined with a sending buffer on");
    check(session_poll() == SESSION_FAULT && !board_practice() && board_all_off(), "forged practice", "still joined after the fault was handled");
    end("forged practice");
    // A silence longer than 2 ms ends a frame that has begun. test_lights.c gives the panel the same split
    for (int gap_us = 1000; gap_us <= 50000; gap_us += 49000) {
        begin();
        session_start(BUS_I2C, program, 4, false);
        light_build((lights_t){LIGHT_SWD, LIGHT_PASS}, frame);
        for (int i = 0; i < LIGHT_FRAME_BYTES; i++) {
            if (i == 2)
                for (int us = 0; us < gap_us; us += 100) io_wait_us(100), session_poll();
            board_light_byte(frame[i]);
            session_poll();
        }
        check(lights_frames() == (gap_us < LIGHT_GAP_US), "lights", "the controller misjudged a gap inside a frame");
        end("lights");
    }
    begin();
    io_put(PIN_RST_N, true);
    int before = board_light_frames();
    check(!lights_send((lights_t){0, LIGHT_TEST}) && board_light_frames() == before, "lights", "sent with the emulator out of reset");
    end("lights");
    begin();
    check(session_lights((lights_t){0, LIGHT_TEST}) == SESSION_OK && board_lights().state == (LIGHT_TEST | LIGHT_CONTROLLER), "lights", "test not shown");
    check(session_lights((lights_t){0, LIGHT_PASS | LIGHT_FAIL}) == SESSION_BAD_REQUEST, "lights", "PASS with FAIL was accepted");
    check(session_lights((lights_t){LIGHT_I2C, LIGHT_PRACTICE}) == SESSION_BAD_REQUEST, "lights", "joined the practice target without a run");
    session_start(BUS_SPI, program, 4, false);
    check(session_lights((lights_t){0, 0}) == SESSION_BAD_REQUEST && session_running_divider(), "lights", "accepted while running");
    end("lights");

    // Practice: no target voltage needed, never armed, no receiver, and over as soon as anything else begins
    for (int bus = 0; bus < BUS_COUNT; bus++) {
        begin();
        faults.vt = bus % 2 ? 0 : 3.3;
        bool allowed = bus == BUS_I2C || bus == BUS_SWD;
        check(session_practice(bus, program, 4) == (allowed ? SESSION_OK : SESSION_BAD_REQUEST), "practice", "wrong answer for the bus");
        check(board_practice() == allowed && armings == 0 && !board_out_en(), "practice", "not joined, or armed");
        board_buffers_t b;
        board_buffers(&b);
        for (int i = 0; i < BOARD_LINES; i++) check(!b.send[i] && !b.receive[i], "practice", "a buffer is on");
        check(!b.two_way, "practice", "the two-way switch is on");
        if (allowed) {
            for (int ms = 0; ms < 20; ms++) io_wait_us(1000), check(session_poll() == SESSION_OK, "practice", "stopped");
            check(session_analog(1, 1000) == SESSION_BAD_REQUEST && armings == 0, "practice", "analog armed the outputs");
            session_stop();
        }
        check(!board_practice() && board_all_off(), "practice", "still joined after a stop");
        end("practice");
    }
    begin();
    session_practice(BUS_I2C, program, 4);
    check(session_start(BUS_I2C, program, 4, false) == SESSION_OK && !board_practice() && !session_practising(), "practice", "a normal run did not end it");
    session_stop();
    faults.flip_bit = 5;
    check(session_practice(BUS_SWD, program, 4) == SESSION_LOAD_FAILED && !board_practice(), "practice", "still joined after a failed load");
    end("practice");
    begin();                                                     // brown-out reset unset: the run starts, nothing joins, FAIL lights
    faults.bor_unset = true, faults.vt = 0;
    check(session_practice(BUS_I2C, program, 4) == SESSION_OK && !board_practice() && board_light_row() == (LIGHT_I2C | 0xA0),
          "practice without BOR", "joined, or no BUSY and FAIL");
    end("practice without BOR");
    session_stop();
    check(board_light_row() == LIGHT_I2C, "practice without BOR", "FAIL stays after the next controller frame");
    begin();                                                     // a normal frame ends the refusal, and its exception for the clock
    faults.bor_unset = true;
    session_practice(BUS_I2C, program, 4);
    session_stop();
    rules_quiet = true;
    io_clock_start(3);
    check(violations > 0, "board model", "missed a clock started before the outputs were on");
    for (int refused = 0; refused < 2; refused++) {              // a practice run's outputs must not be armed, even with a target there
        begin();
        faults.bor_unset = refused;
        session_practice(BUS_I2C, program, 4);
        rules_quiet = true;
        io_put(PIN_ARM, true);
        io_put(PIN_ARM_CLK, true);
        check(violations > 0 && board_out_en() && !board_practice(), "board model", "missed arming during a practice run");
    }
    // I2C pull-ups (docs/i2c-pullups.md): the startup checks. Both settings or none, and the relays let go after a stop
    const struct { double ext; bool stuck; double leak; double gain; session_result_t result; pull_t scl, sda; const char *what; } i2c[] = {
        {-1, 0, 0, 1, SESSION_OK, PULL_STRONG, PULL_STRONG, "open line: strong"},
        {10000, 0, 0, 1, SESSION_OK, PULL_WEAK, PULL_WEAK, "10k: weak"},
        {2200, 0, 0, 1, SESSION_OK, PULL_OFF, PULL_OFF, "2.2k: off"},
        {4700, 0, 0, 1, SESSION_OK, PULL_WEAK, PULL_WEAK, "4.7k: weak"},
        {22000, 0, 0, 1, SESSION_OK, PULL_STRONG, PULL_STRONG, "22k: strong"},
        {10000, 0, 25e-6, 1, SESSION_OK, PULL_WEAK, PULL_WEAK, "leakage into the node"},
        {10000, 0, -25e-6, 1, SESSION_OK, PULL_WEAK, PULL_WEAK, "leakage out of the node"},
        {1500, 0, 0, 1, SESSION_I2C_UNSUPPORTED, PULL_OFF, PULL_OFF, "1.5k: no safe setting"},
        {-1, 1, 0, 1, SESSION_I2C_SCL, PULL_OFF, PULL_OFF, "SCL held low"},
        {10000, 0, 0, 1, SESSION_I2C_SDA, PULL_OFF, PULL_OFF, "SDA held low"},
        {10000, 0, 0, 1.08, SESSION_I2C_SUPPLY, PULL_OFF, PULL_OFF, "ADC 8% high: VT does not agree with T"},
    };
    for (unsigned k = 0; k < sizeof i2c / sizeof *i2c; k++) {
        begin();
        faults.ext_scl = k == 9 ? 10000 : i2c[k].ext;
        faults.ext_sda = i2c[k].ext;
        faults.stuck_scl = i2c[k].stuck;
        faults.stuck_sda = k == 9;
        faults.leak_scl = faults.leak_sda = i2c[k].leak;
        faults.adc_gain = i2c[k].gain;
        session_result_t r = session_start(BUS_I2C, program, 4, false);
        check(r == i2c[k].result, "I2C pulls", i2c[k].what);
        if (i2c[k].result == SESSION_OK) {
            check(session_pull(false) == i2c[k].scl && session_pull(true) == i2c[k].sda, "I2C pulls", i2c[k].what);
            check(board_qualified() && board_out_en() && armings == 1 && clock_divider == 3, "I2C pulls", "not qualified, armed more than once, or wrong clock");
            check(board_requests() == (SENSE_I2C_MODE | SENSE_LINK | (i2c[k].scl == PULL_WEAK ? SENSE_SCL_WEAK : i2c[k].scl == PULL_STRONG ? SENSE_SCL_STRONG : 0)
                                      | (i2c[k].sda == PULL_WEAK ? SENSE_SDA_WEAK : i2c[k].sda == PULL_STRONG ? SENSE_SDA_STRONG : 0)), "I2C pulls", "wrong requests committed");
            check(session_poll() == SESSION_OK, "I2C pulls", "did not keep running");
            session_stop();
            check(session_pull(false) == PULL_OFF && session_pull(true) == PULL_OFF, "I2C pulls", "a setting outlived the run");
        } else {
            check(armings == 0 && clock_divider == 0, "I2C pulls", i2c[k].what);
        }
        check(!board_qualified() && board_all_off(), "I2C pulls", "relays or requests left on");
        end("I2C pulls");
    }
    // Unequal pulls: each line keeps its own setting, both ways round
    for (int swapped = 0; swapped < 2; swapped++) {
        begin();
        faults.ext_scl = swapped ? 10000 : 2200;
        faults.ext_sda = swapped ? 2200 : 10000;
        check(session_start(BUS_I2C, program, 4, false) == SESSION_OK && session_pull(false) == (swapped ? PULL_WEAK : PULL_OFF) && session_pull(true) == (swapped ? PULL_OFF : PULL_WEAK),
              "I2C unequal", "the settings did not follow the lines");
        session_stop();
        end("I2C unequal");
    }
    // A stuck line on one side refuses both; a broken sensing bus or a latch that never sets is reported as such
    for (int k = 0; k < 4; k++) {
        begin();
        faults.ext_scl = faults.ext_sda = 10000;
        session_result_t want = SESSION_I2C_SENSE;
        if (k == 0) faults.stuck_scl = true, want = SESSION_I2C_SCL;
        if (k == 1) faults.stuck_sda = true, want = SESSION_I2C_SDA;
        if (k == 2) faults.sense_broken = true;
        if (k == 3) faults.q_broken = true;
        check(session_start(BUS_I2C, program, 4, false) == want && armings == 0 && board_all_off(), "I2C refusal", "wrong answer, or something came on");
        // Another bus still starts: the old path does not look at the lines
        faults.stuck_scl = faults.stuck_sda = false;
        check(session_start(BUS_SWD, program, 4, false) == SESSION_OK && !board_qualified(), "I2C refusal", "another bus did not start");
        end("I2C refusal");
    }
    // The supply that moves during the checks, a probe asked for with the outputs on, and SDA moved without SCL held
    begin();
    faults.vt = 3.3; faults.vt_next = 3.0; faults.vt_next_at_us = 90000; faults.ext_scl = faults.ext_sda = 10000;
    check(session_start(BUS_I2C, program, 4, false) == SESSION_I2C_SUPPLY && armings == 0, "I2C supply moves", "not refused");
    end("I2C supply moves");
    begin();
    rules_quiet = true;
    sense_start(); sense_request(SENSE_INACTIVE | SENSE_I2C_MODE | SENSE_QUAL_CLK); sense_request(SENSE_INACTIVE | SENSE_I2C_MODE);
    sense_request(SENSE_INACTIVE | SENSE_I2C_MODE | SENSE_SDA_UP);
    check(violations > 0, "board model", "missed an SDA probe without the hold");
    begin();
    rules_quiet = true;
    session_start(BUS_I2C, program, 4, false);
    sense_request(SENSE_INACTIVE | board_requests() | SENSE_SCL_DOWN);
    check(violations > 0, "board model", "missed a probe with the outputs on");
    // An 11 on a pair never arms: U9's D stays low
    begin();
    faults.ext_scl = faults.ext_sda = 10000;
    rules_quiet = true;
    sense_start(); sense_request(SENSE_INACTIVE | SENSE_I2C_MODE | SENSE_QUAL_CLK); sense_request(SENSE_INACTIVE | SENSE_I2C_MODE | SENSE_SCL_WEAK | SENSE_SCL_STRONG);
    io_wait_us(10000);
    io_put(PIN_ARM_CLK, true); io_wait_us(1); io_put(PIN_ARM_CLK, false);
    check(!board_out_en(), "board model", "an 11 on a pull pair armed the outputs");
    sensing_bus();
    line_limits();
    i2c_safety();
    // The light line, timed bit by bit. The controller's frames arrive in reset, the emulator's while its program runs
    begin();
    check(session_practice(BUS_I2C, program, 4) == SESSION_OK && board_light_frames() == 4 && board_practice(), "light line", "controller's frame not heard");
    session_stop();
    lights_t verdict = {LIGHT_I2C, LIGHT_PASS};
    light_build(verdict, frame);
    uint16_t talker[LIGHT_FRAME_BYTES];
    for (int i = 0; i < LIGHT_FRAME_BYTES; i++) talker[i] = (uint16_t)(0xDD00 | frame[i]);
    session_start(BUS_I2C, talker, LIGHT_FRAME_BYTES, false);
    int heard = board_light_frames();
    board_clock(70 * 434);                                       // 20 bits of idle, then 40
    session_poll();
    check(board_light_frames() == heard + 1 && board_lights().state == LIGHT_PASS && lights_frames() == 1, "light line", "emulator's frame not heard");
    end("light line");
    // The practice target's side of U43, driven by hand: it answers only while the switch is closed
    for (int closed = 0; closed < 2; closed++) {
        begin();
        if (closed) session_practice(BUS_I2C, program, 4);
        else session_start(BUS_I2C, program, 4, false);
        check(i2c_address(PRACTICE_ADDRESS << 1, false) == closed, "U43", "wrong answer to its address");
        end("U43");
    }
    begin();
    session_practice(BUS_I2C, program, 4);
    rules_quiet = true;
    i2c_address(PRACTICE_ADDRESS << 1, true);
    check(violations > 0, "U43", "the model missed SDA driven high against the practice target");
    begin();                                                     // the board model catches a receiver turned on during practice
    session_practice(BUS_I2C, program, 4);
    rules_quiet = true;
    io_put(PIN_RXOE_UIO2, false);
    check(violations > 0, "practice", "the model missed a receiver");
    begin();                                                     // and the light line driven while the emulator runs
    session_start(BUS_SPI, program, 4, false);
    rules_quiet = true;
    io_dir(PIN_UO3_MON, true);
    check(violations > 0, "lights", "the model missed UO3 driven against a running emulator");

    printf("%d checks passed, %d failed\n", passed, failed);
    return failed != 0;
}
