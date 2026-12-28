// Runs the session code with the emulator's real design in the simulated board: load a program, watch SWD come out, then
// turn on an analog channel with no program.
#include <cstdio>
#include <cstdlib>
#include <vector>

#include "Vemu.h"
#include "board_model.h"
#include "verilated.h"
extern "C" {
#include "../core/io.h"
#include "../core/session.h"
}

extern Vemu *emu;   // in emulator_rtl.cpp
static int failed;

static void check(bool ok, const char *what) {
    printf("%s  %s\n", ok ? "ok  " : "FAIL", what);
    failed += !ok;
}

int main(int argc, char **argv) {
    std::vector<uint16_t> image;
    FILE *f = argc > 1 ? fopen(argv[1], "r") : nullptr;
    if (!f) return fprintf(stderr, "usage: test_rtl swd_probe.hex\n"), 2;
    for (unsigned w; fscanf(f, "%x", &w) == 1;) image.push_back(w);
    fclose(f);

    for (int bit : {0, 1000, 255 * 16 + 15}) {
        board_reset();
        session_init();
        faults.flip_bit = bit;
        check(session_start(BUS_SWD, image.data(), image.size(), false) == SESSION_LOAD_FAILED && !armings, "a corrupted program is refused");
    }

    board_reset();
    session_init();
    check(session_start(BUS_SWD, image.data(), image.size(), false) == SESSION_OK, "swd_probe loads and starts");
    check(emu->uio_oe == 0 && emu->uo_out == 0, "the program has not run before the clock starts");

    // Now clock it as the controller's clock output would
    std::vector<int> rises;
    std::vector<int> data;
    bool last = false;
    for (int cycle = 0; cycle < 4000; cycle++) {
        emu->clk = 1;
        emu->eval();
        emu->clk = 0;
        emu->eval();
        bool swclk = (emu->uio_oe & 4) && (emu->uio_out & 4);
        if (swclk && !last) rises.push_back(cycle), data.push_back((emu->uio_oe & 8) ? (emu->uio_out >> 3) & 1 : -1);
        last = swclk;
    }
    int ones = 0;
    while (ones < (int)data.size() && data[ones] == 1) ones++;
    check(ones >= 50, "line reset: at least 50 clocks with SWDIO high");
    int shortest = 1 << 30;
    for (size_t i = 1; i < rises.size(); i++) shortest = std::min(shortest, rises[i] - rises[i - 1]);
    check(shortest == 4, "the shortest SWCLK period is 4 emulator cycles, as docs/parts.md says");
    // The switch sequence 0xE79E, sent LSB first
    bool found = false;
    for (size_t i = 0; i + 16 <= data.size() && !found; i++) {
        int v = 0;
        for (int b = 0; b < 16; b++) v |= (data[i + b] == 1) << b;
        found = v == 0xE79E;
    }
    check(found, "the JTAG-to-SWD switch sequence is sent");
    check(session_poll() == SESSION_OK && violations == 0, "no safety rule was broken");
    session_stop();
    check(board_all_off() && emu->uio_oe == 0, "everything is off after stopping");

    // LDI R0,0x80; WCTL UIO_DIR,R0; LDI R2,0; then for 0xA5 and 0x5A: LDI R1,byte; OUT UO_OUT,R1; strobe high; strobe low
    const uint16_t sender[] = {0x1080, 0xA000, 0x1800, 0x14A5, 0xA600, 0xA300, 0xAB00, 0x145A, 0xA600, 0xA300, 0xAB00, 0xF000};
    check(session_start(BUS_SPI, sender, sizeof sender / sizeof *sender, false) == SESSION_OK, "a program that sends results starts");
    board_clock(100);
    session_stop();
    check(session_result_count() == 2 && io_capture_byte(0) == 0xA5 && io_capture_byte(1) == 0x5A, "both of its bytes are captured");
    check(violations == 0, "no safety rule was broken");

    // Trigger out is UO2, which also carries the result: the pin follows the byte until a poll sees its strobe
    check(session_start(BUS_SPI, sender, sizeof sender / sizeof *sender, true) == SESSION_OK, "it starts with trigger out");
    bool edge_first = false;
    session_result_t stopped = SESSION_OK;
    for (int cycle = 0; cycle < 100 && stopped == SESSION_OK; cycle++) {
        board_clock(1);
        edge_first |= board_trigger_out() == 1 && !session_result_count();
        stopped = session_poll();
    }
    check(edge_first, "bit 2 of the first result reaches the trigger output before its strobe");
    check(stopped == SESSION_TRIGGER_RESULT && session_result_count() == 1 && board_trigger_out() < 0 && board_all_off(),
          "the poll after that strobe disconnects it");

    const uint16_t halt[] = {0xF000};
    check(session_start(BUS_SPI, halt, 1, true) == SESSION_OK, "a halted program starts with the trigger lines");
    for (int level : {1, 0, 1}) {
        faults.trigger_in = level;
        board_clock(2);
        check((emu->ui_in >> 4 & 1) == level && board_trigger_in() == level, "the trigger input reaches the emulator's UI4");
    }
    session_stop();
    faults.trigger_in = -1;
    check(violations == 0, "no safety rule was broken");

    // Analog alone: the outputs are armed with no program, so the emulator leaves reset but gets no clock
    check(session_analog(1, 3000) == SESSION_OK && board_analog_mv(1) == 3000 && emu->uio_oe == 0 && emu->uo_out == 0,
          "an analog channel turns on with no program, and the emulator drives nothing");
    faults.vt = 1.7;   // inside the hardware window, so only the firmware can turn it off
    session_result_t r = SESSION_OK;
    for (int ms = 0; ms < 60 && r == SESSION_OK; ms++) io_wait_us(1000), r = session_poll();
    check(r == SESSION_ANALOG_VT && board_all_off() && violations == 0, "it turns off below 1.8 V without breaking a rule");
    return failed != 0;
}
