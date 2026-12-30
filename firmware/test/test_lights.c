// The light microcontroller's portable half, and the frame both ends share. Run with `make test`.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../lights/panel.h"
#include "../lights/practice.h"

static int failed, passed;
static void check(bool ok, const char *what) {
    ok ? passed++ : failed++;
    if (!ok) printf("FAIL lights: %s\n", what);
}

// Returns how many of the frame's bytes the panel said had completed a frame
static int send(panel_t *p, uint8_t protocol, uint8_t state) {
    uint8_t frame[LIGHT_FRAME_BYTES];
    light_build((lights_t){protocol, state}, frame);
    int accepted = 0;
    for (int i = 0; i < LIGHT_FRAME_BYTES; i++) accepted += panel_byte(p, frame[i]);
    return accepted;
}
static bool shows(const panel_t *p, uint8_t protocol, uint8_t state) { return p->shown.protocol == protocol && p->shown.state == state; }

// The 3.3 V supply sags during practice. The part runs until its reset threshold, taken at the lowest value it may have (DS13867 p42-43),
// and holds PRAC_OFF low until then. Returns whether the switch is still asked to join below its own 2.3 V minimum.
static bool joined_below_2v3(uint32_t optr, bool firmware_checks) {
    static const int falling_mv[] = {1950, 2100, 2400, 2700};
    int reset_mv = optr >> 8 & 1 ? falling_mv[optr >> 11 & 3] : 1880;
    panel_t p;
    panel_init(&p);
    p.allow_practice = !firmware_checks || practice_guarded(optr);
    send(&p, LIGHT_SWD, LIGHT_PRACTICE | LIGHT_CONTROLLER);
    for (int mv = 3300; mv > 0; mv -= 10) {
        if (mv < reset_mv) panel_init(&p);
        if (p.practice && mv < 2300) return true;
    }
    return false;
}

int main(void) {
    panel_t p;
    uint8_t frame[LIGHT_FRAME_BYTES];

    check(light_crc((const uint8_t *)"123456789", 9) == 0xF4, "the CRC is CRC-8 with polynomial 0x07");
    light_build((lights_t){LIGHT_I2C, LIGHT_BUSY}, frame);
    check(frame[0] == 0xC5 && frame[1] == 0x01 && frame[2] == 0x01 && frame[3] == light_crc(frame, 3), "frame layout");

    // Every pair of payload bytes: taken exactly when it is a legal frame
    for (int a = 0; a < 256; a++)
        for (int b = 0; b < 256; b++) {
            panel_init(&p);
            int accepted = send(&p, (uint8_t)a, (uint8_t)b);
            bool legal = a < 32 && b < 64 && (b & 6) != 6 && !((b & 16) && !(b & 32));
            if (shows(&p, (uint8_t)a, (uint8_t)b) != (legal || (a == 0 && b == 0))) check(false, "a payload was judged wrongly");
            if (accepted != legal) check(false, "a payload's acceptance was reported wrongly");
        }
    check(true, "every payload");

    // A repeated frame is accepted again, though nothing shown changes. The all-zero payload is legal
    panel_init(&p);
    for (int n = 0; n < 2; n++) check(send(&p, LIGHT_I2C, LIGHT_BUSY) == 1, "a repeated frame");
    for (int n = 0; n < 2; n++) check(send(&p, 0, 0) == 1, "a repeated all-zero frame");

    // Every one-bit and two-bit error is refused
    int taken = 0;
    light_build((lights_t){LIGHT_SWD, LIGHT_PASS}, frame);
    for (int i = 0; i < 32; i++)
        for (int k = i; k < 32; k++) {
            uint8_t bad[LIGHT_FRAME_BYTES];
            memcpy(bad, frame, sizeof bad);
            bad[i / 8] ^= (uint8_t)(1 << i % 8);
            if (k != i) bad[k / 8] ^= (uint8_t)(1 << k % 8);
            panel_init(&p);
            bool accepted = false;
            for (int n = 0; n < LIGHT_FRAME_BYTES; n++) accepted |= panel_byte(&p, bad[n]);
            taken += accepted || !shows(&p, 0, 0);
        }
    check(taken == 0, "a frame with a bit error was taken");

    // Rubbish, half frames and result bytes before a frame do not stop it, wherever they end
    srand(1);
    int missed = 0;
    for (int n = 0; n < 20000; n++) {
        panel_init(&p);
        for (int i = rand() % 12; i; i--) panel_byte(&p, rand() % 3 ? (uint8_t)rand() : LIGHT_START);
        send(&p, LIGHT_JTAG, LIGHT_FAIL);
        missed += !shows(&p, LIGHT_JTAG, LIGHT_FAIL);
    }
    check(missed == 0, "a frame after rubbish was missed");

    // Result bytes on the line. UO3 is bit 3 of each result, so what the receiver makes of them is arbitrary
    panel_init(&p);
    int false_frames = 0;
    for (long n = 0; n < 4000000; n++) {
        p.shown = (lights_t){0xFF, 0xFF};
        panel_byte(&p, (uint8_t)(rand() >> 7));
        false_frames += p.shown.protocol != 0xFF;
    }
    check(false_frames <= 8, "random bytes look like frames too often");     // expected about 1 in 2^22 bytes
    printf("4,000,000 random bytes gave %d false frames\n", false_frames);

    // A gap or a break ends a frame that has begun
    for (int how = 0; how < 3; how++) {
        panel_init(&p);
        light_build((lights_t){LIGHT_SPI, LIGHT_BUSY}, frame);
        panel_byte(&p, frame[0]), panel_byte(&p, frame[1]);
        if (how == 0) panel_break(&p);
        else for (int ms = 0; ms < (how == 1 ? 3 : 1); ms++) panel_tick(&p, 0, 0);
        check(!panel_byte(&p, frame[2]), "a frame was reported before its last byte");
        check(panel_byte(&p, frame[3]) == (how == 2), "gap or break acceptance");
        check(shows(&p, LIGHT_SPI, LIGHT_BUSY) == (how == 2), "gap or break");
    }

    // The same split as test_session.c gives the controller: 1 ms inside a frame is kept, 50 ms is not
    for (int gap_ms = 1; gap_ms <= 50; gap_ms += 49) {
        panel_init(&p);
        light_build((lights_t){LIGHT_SWD, LIGHT_PASS}, frame);
        int accepted = 0;
        for (int i = 0; i < LIGHT_FRAME_BYTES; i++) {
            if (i == 2)
                for (int ms = 0; ms < gap_ms; ms++) panel_tick(&p, 0, 0);
            accepted += panel_byte(&p, frame[i]);
        }
        check(accepted == (gap_ms == 1), "the panel misreported a gap inside a frame");
        check(shows(&p, LIGHT_SWD, LIGHT_PASS) == (gap_ms == 1), "the panel misjudged a gap inside a frame");
    }

    // Row 2 is protocol and result, in the order of the silkscreen
    panel_init(&p);
    check(!panel_row(&p, 0) && !panel_row(&p, 1) && !panel_row(&p, 2), "dark at power-up");
    const struct { uint8_t protocol, state, row; } map[] = {{LIGHT_I2C, 0, 1}, {LIGHT_SPI, 0, 2}, {LIGHT_SWD, 0, 4}, {LIGHT_JTAG, 0, 8},
        {LIGHT_UART, 0, 16}, {0, LIGHT_BUSY, 32}, {0, LIGHT_PASS, 64}, {0, LIGHT_FAIL, 128}, {LIGHT_SWD, LIGHT_PASS, 68}};
    for (unsigned i = 0; i < sizeof map / sizeof map[0]; i++) {
        send(&p, map[i].protocol, map[i].state);
        check(panel_row(&p, 2) == map[i].row, "protocol and result lights");
    }
    send(&p, 0, LIGHT_TEST);
    check(panel_row(&p, 0) == 0xFF && panel_row(&p, 1) == 0xFF && panel_row(&p, 2) == 0xFF, "the test lights everything");

    // Lines: steady levels show as they are. One short pulse shows for 50 ms, and steady traffic keeps flickering
    for (int rest = 0; rest < 2; rest++)
        for (int line = 0; line < PANEL_LINES; line++) {
            panel_init(&p);
            uint16_t level = rest ? 0xFFFF : 0, bit = (uint16_t)(1 << line);
            panel_tick(&p, level, 0);
            check((panel_row(&p, line / 8) >> line % 8 & 1) == rest, "a steady line shows its level");
            panel_tick(&p, level, bit);
            int inverted = 0, last = rest, switches = 0;
            for (int ms = 0; ms < 200; ms++) {
                int lit = panel_row(&p, line / 8) >> line % 8 & 1;
                inverted += lit != rest;
                panel_tick(&p, level, 0);
            }
            check(inverted == FLICKER_MS, "one pulse shows for 50 ms");
            for (int ms = 0; ms < 1000; ms++) {
                panel_tick(&p, level, bit);
                int lit = panel_row(&p, line / 8) >> line % 8 & 1;
                switches += lit != last, last = lit;
            }
            check(switches >= 18 && switches <= 20, "traffic flickers");
        }

    // Only the controller joins or parts the practice target, and only for I2C or SWD
    panel_init(&p);
    send(&p, LIGHT_I2C, LIGHT_PRACTICE);
    check(!p.practice && shows(&p, 0, 0), "the emulator cannot ask for practice");
    check(send(&p, LIGHT_I2C, LIGHT_PRACTICE | LIGHT_CONTROLLER) == 1, "a refused practice request is still an accepted frame");
    check(!p.practice && panel_row(&p, 2) == (1 | 128), "practice without the brown-out reset is refused, and FAIL shows it");
    send(&p, LIGHT_I2C, LIGHT_BUSY | LIGHT_CONTROLLER);
    check(panel_row(&p, 2) == (1 | 32), "the next frame clears the refusal");
    p.allow_practice = true;
    send(&p, LIGHT_I2C, LIGHT_PRACTICE | LIGHT_CONTROLLER);
    check(p.practice == LIGHT_I2C, "practice I2C");
    send(&p, LIGHT_I2C, LIGHT_PASS);
    check(p.practice == LIGHT_I2C && p.shown.state == LIGHT_PASS, "a frame from the emulator leaves practice on");
    send(&p, LIGHT_SPI, LIGHT_PRACTICE | LIGHT_CONTROLLER);
    check(!p.practice, "no practice for SPI");
    send(&p, LIGHT_SWD, LIGHT_PRACTICE | LIGHT_CONTROLLER);
    check(p.practice == LIGHT_SWD, "practice SWD");
    send(&p, LIGHT_SWD, LIGHT_BUSY | LIGHT_CONTROLLER);
    check(!p.practice, "a normal run ends practice");

    // Brown-out: only level 4 with BOR_EN set lets practice start, so the switch never works below 2.3 V. 0xFEAA is the factory value
    check(!practice_guarded(0x3FFFFEAA) && practice_guarded(0x3FFFFFAA), "factory option bytes, and the same with BOR_EN");
    for (uint32_t bits = 0; bits < 32; bits++) {
        uint32_t optr = 0x3FFFE0AA | bits << 8;
        check(practice_guarded(optr) == (bits == 31), "option bits");
        check(!joined_below_2v3(optr, true), "the practice target stayed joined below 2.3 V");
    }
    // The same without the firmware's check must fail, or this test proves nothing
    check(joined_below_2v3(0x3FFFFEAA, false) && joined_below_2v3(0x3FFFEFAA, false) && !joined_below_2v3(0x3FFFFFAA, false), "the sag model catches a missing reset");

    // The practice target's registers
    practice_t t = {0};
    lights_t shown = {LIGHT_I2C, LIGHT_BUSY};
    practice_begin(&t, false), practice_write(&t, 0);
    practice_begin(&t, true);
    const uint8_t want[] = {0x57, 0x42, 0x01, LIGHT_I2C, LIGHT_BUSY, 0xFF};
    for (unsigned i = 0; i < sizeof want; i++) check(practice_read(&t, shown) == want[i], "fixed registers");
    practice_begin(&t, false), practice_write(&t, 0x1E), practice_write(&t, 0xA5), practice_write(&t, 0x5A), practice_write(&t, 0x33);
    practice_begin(&t, false), practice_write(&t, 0x1E);
    practice_begin(&t, true);
    check(practice_read(&t, shown) == 0xA5 && practice_read(&t, shown) == 0x5A && practice_read(&t, shown) == 0xFF, "scratch registers end at 0x1F");
    practice_begin(&t, false), practice_write(&t, 0x00), practice_write(&t, 0x99);
    practice_begin(&t, false), practice_write(&t, 0x00);
    check(practice_read(&t, shown) == 0x57, "the identity cannot be written");
    practice_begin(&t, false), practice_write(&t, 0xFF), practice_write(&t, 1), practice_write(&t, 2);
    check(practice_read(&t, shown) == 0x42, "the register number wraps");

    printf("light microcontroller: %d checks passed, %d failed\n", passed, failed);
    return failed != 0;
}
