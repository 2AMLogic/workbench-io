// Session tests against the simulated board. Run with `make test`.
#include <stdio.h>

#include "../core/pins.h"
#include "../core/io.h"
#include "../core/session.h"
#include "board_model.h"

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

static bool slow_enough(double vt) { return clock_divider >= (vt > 4.0 ? 9 : 7); }   // docs/parts.md, "Speed"

int main(void) {
    for (int i = 0; i < PROGRAM_WORDS; i++) program[i] = (uint16_t)(i * 40503u + 12345u);

    begin();
    check(board_time_us() >= 30000, "start-up", "did not wait for the supplies");

    const int want[BUS_COUNT] = {[BUS_SPI] = 6, [BUS_JTAG] = 3, [BUS_SWD] = 7, [BUS_I2C] = 3, [BUS_UART] = 3};
    for (int bus = 0; bus < BUS_COUNT; bus++) {
        begin();
        check(board_all_off(), "every bus", "something is on after start-up");
        check(session_start(bus, program, 256) == SESSION_OK, "every bus", "did not start");
        check(clock_divider == want[bus] && armings == 1, "every bus", "wrong clock, or armed more than once");
        check(session_poll() == SESSION_OK, "every bus", "did not keep running");
        session_stop();
        check(board_all_off() && session_poll() == SESSION_STOPPED, "every bus", "something is on after stopping");
        check(session_start(BUS_SPI, program, 10) == SESSION_OK, "every bus", "did not start a second program");
        end("every bus");
    }

    // SWD's clock must suit the target's real voltage, with the measurement up to 4% wrong either way
    for (int mv = 1720; mv <= 5290; mv += 10)
        for (int e = -4; e <= 4; e += 2) {
            begin();
            faults.vt = mv / 1000.0;
            faults.gain = 1 + e / 100.0;
            check(session_start(BUS_SWD, program, 4) == SESSION_OK, "SWD clock", "did not start");
            check(slow_enough(board_vt()), "SWD clock", "too fast for the voltage");
            if (mv <= 3630) check(clock_divider == 7, "SWD clock", "slowed down on a 3.3 V supply");
            end("SWD clock");
        }

    const double outside[] = {0, 0.5, 1.6, 5.45, 6};
    for (int i = 0; i < 5; i++) {
        begin();
        faults.vt = outside[i];
        check(session_start(BUS_SWD, program, 4) == SESSION_NO_TARGET, "voltage out of range", "was accepted");
        check(board_all_off() && armings == 0, "voltage out of range", "outputs came on");
        end("voltage out of range");
    }

    // Plug in, pull out or change the target at every point of a start
    begin();
    double t0 = board_time_us();
    session_start(BUS_SWD, program, 4);
    double length = board_time_us() - t0;
    const double steps[][3] = {{0, 5, 1}, {0, 4.05, 0.96}, {0, 1.8, 1}, {3.3, 5, 1}, {3.3, 0, 1}, {5, 0, 1}};   // from, to, measurement error
    for (int s = 0; s < 6; s++)
        for (int k = 0; k <= 400; k++) {
            begin();
            faults.vt = steps[s][0];
            faults.vt_next = steps[s][1];
            faults.gain = steps[s][2];
            faults.vt_next_at_us = board_time_us() + length * 1.1 * k / 400;
            session_result_t r = session_start(BUS_SWD, program, 4);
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
    session_start(BUS_SWD, program, 4);
    faults.vt = 5;
    session_result_t r = SESSION_OK;
    for (int ms = 0; ms < 30 && r == SESSION_OK; ms++) io_wait_us(1000), r = session_poll();
    check(r == SESSION_VT_CHANGED && board_all_off(), "voltage rises while running", "kept running");
    end("voltage rises while running");

    // One dip shorter than the time between polls: the hardware latch remembers it
    begin();
    session_start(BUS_UART, program, 4);
    faults.vt = 0;
    io_wait_us(50);
    faults.vt = 3.3;
    io_wait_us(50);
    check(!board_out_en() && session_poll() == SESSION_FAULT && board_all_off(), "short dip", "was missed");
    end("short dip");

    for (int bit = 0; bit < 256 * 16; bit++) {
        begin();
        faults.flip_bit = bit;
        r = session_start(BUS_SPI, program, 256);
        check(r == SESSION_LOAD_FAILED && armings == 0 && board_all_off(), "corrupted load", "was run");
        end("corrupted load");
    }
    for (int bit = 0; bit < 4 * 16; bit++) {   // a short program is padded, so all of it can be checked
        begin();
        faults.flip_bit = bit;
        check(session_start(BUS_SPI, program, 4) == SESSION_LOAD_FAILED && armings == 0, "corrupted short load", "was run");
        end("corrupted short load");
    }
    for (int e = 1; e < 0x10000; e++) {        // errors that show in only one byte of the checksum
        uint16_t crc = 0;
        for (int i = 15; i >= 0; i--) crc = (uint16_t)(crc << 1) ^ (((crc >> 15) ^ (e >> i)) & 1 ? 0x1021 : 0);
        if ((crc & 0xFF) && crc >> 8) continue;
        begin();
        faults.flip_last_word = e;
        check(session_start(BUS_SPI, program, 256) == SESSION_LOAD_FAILED && armings == 0, "corrupted last word", "was run");
        end("corrupted last word");
    }
    for (int pin = 0; pin < 8; pin++)
        for (int level = 0; level < 2; level++) {
            begin();
            faults.stuck_uo = pin;
            faults.stuck_high = level;
            check(session_start(BUS_SPI, program, 4) == SESSION_LOAD_FAILED && armings == 0, "UO pin stuck", "was accepted");
            end("UO pin stuck");
        }

    begin();
    const uint16_t sender[] = {0xEE01, 0xEEB4, 0xEE02, 0xEE00, 0xF000};
    check(session_start(BUS_I2C, sender, 5) == SESSION_OK && session_result_count() == 0, "results", "did not start empty");
    board_clock(1000);
    session_stop();
    const uint8_t sent[] = {0x01, 0xB4, 0x02, 0x00};
    check(session_result_count() == 4, "results", "wrong number of bytes, or lost after stopping");
    for (int i = 0; i < 4; i++) check(io_capture_byte(i) == sent[i], "results", "wrong byte");
    session_start(BUS_I2C, program, 4);
    check(session_result_count() == 0, "results", "old bytes kept for a new program");
    // Stop on a high strobe. The next capture starts with the strobe released.
    session_start(BUS_I2C, sender, 5);
    board_clock(1);
    check(session_result_count() == 1, "strobe restart", "first strobe was missed");
    session_stop();
    session_start(BUS_I2C, sender, 5);
    check(session_result_count() == 0, "strobe restart", "phantom byte before the first strobe");
    board_clock(1);
    check(session_result_count() == 1 && io_capture_byte(0) == sent[0], "strobe restart", "first byte after restarting was missed");
    end("results");

    begin();
    faults.latch_broken = true;
    check(session_start(BUS_SPI, program, 4) == SESSION_NOT_ARMED && board_all_off(), "latch broken", "ran anyway");
    end("latch broken");

    begin();
    check(session_start(BUS_SPI, program, 0) == SESSION_BAD_REQUEST, "bad request", "empty program");
    check(session_start(BUS_SPI, program, 257) == SESSION_BAD_REQUEST, "bad request", "program too long");
    check(session_start(BUS_COUNT, program, 4) == SESSION_BAD_REQUEST, "bad request", "unknown bus");
    end("bad request");

    // The simulated board must notice broken rules, or the tests above prove nothing
    const int pins[][2] = {{PIN_RXOE_UI, 0}, {PIN_RXOE_UIO0, 0}, {PIN_SEL_AN, 1}, {PIN_DAC_CS_N, 0}};
    for (int i = 0; i < 4; i++) {
        begin();
        rules_quiet = true;
        io_put(pins[i][0], pins[i][1]);
        check(violations > 0, "board model", "missed a broken rule");
    }
    begin();
    session_start(BUS_SWD, program, 4);
    rules_quiet = true;
    io_put(PIN_RXOE_UIO3, false);
    check(violations > 0, "board model", "missed a receiver on with the two-way switch");

    printf("%d checks passed, %d failed\n", passed, failed);
    return failed != 0;
}
