// Runs the session code with the emulator's real design in the simulated board: load a program, then watch SWD come out.
#include <cstdio>
#include <cstdlib>
#include <vector>

#include "Vemu.h"
#include "board_model.h"
#include "verilated.h"
extern "C" {
#include "../core/session.h"
}

double sc_time_stamp() { return 0; }

static Vemu *emu;
static int failed;

static void check(bool ok, const char *what) {
    printf("%s  %s\n", ok ? "ok  " : "FAIL", what);
    failed += !ok;
}

extern "C" void emulator_reset(void) {
    delete emu;
    emu = new Vemu;
    emu->ena = 1;
    emu->uio_in = 0x08;   // SWDIO pulled up, no target answering
    emu->clk = 0;
    emu->rst_n = 0;
    emu->eval();
}

extern "C" void emulator_eval(bool clk, bool rst_n, uint8_t ui) {
    emu->rst_n = rst_n;
    emu->ui_in = ui;
    emu->eval();          // inputs settle before the edge
    emu->clk = clk;
    emu->eval();
}

extern "C" uint8_t emulator_uo(void) { return emu->uo_out; }

int main(int argc, char **argv) {
    std::vector<uint16_t> image;
    FILE *f = argc > 1 ? fopen(argv[1], "r") : nullptr;
    if (!f) return fprintf(stderr, "usage: test_rtl swd_probe.hex\n"), 2;
    for (unsigned w; fscanf(f, "%x", &w) == 1;) image.push_back(w);
    fclose(f);

    for (int bit : {0, 1000, 247 * 16 + 15}) {
        board_reset();
        session_init();
        faults.flip_bit = bit;
        check(session_start(BUS_SWD, image.data(), image.size()) == SESSION_LOAD_FAILED && !armings, "a corrupted program is refused");
    }

    board_reset();
    session_init();
    check(session_start(BUS_SWD, image.data(), image.size()) == SESSION_OK, "swd_probe loads and starts");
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
    return failed != 0;
}
