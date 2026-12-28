// The emulator's real design for the simulated board, with a simulated target on UIO2 (clock) and UIO3 (data).
#include <cstdio>

#include "Vemu.h"
#include "board_model.h"
#include "targets.h"
#include "verilated.h"

double sc_time_stamp() { return 0; }

Vemu *emu;

// Work out the two wires until nothing changes: emulator, pull-ups, target. The target is only there while the board
// connects it, and can only answer through the two-way switch.
static void settle_wires() {
    for (int i = 0; i < 8; i++) {
        emu->eval();
        auto wire = [](int n) { return !(emu->uio_oe >> n & 1) || (emu->uio_out >> n & 1); };
        bool clock = wire(2), data = wire(3);
        bool two_way = board_two_way();
        static bool contention;
        int answer = target_step(clock || !board_clock_to_target(), data || !two_way);
        if (answer >= 0 && two_way) {
            bool both = (emu->uio_oe & 8) && data != answer;   // I2C only ever pulls low, so this is SWD
            if (both && !contention) violations++, printf("  RULE: the emulator and the target drive UIO3 together\n");
            contention = both;
            data = data && answer;
        }
        uint8_t in = clock << 2 | data << 3;
        if (in == emu->uio_in) return;
        emu->uio_in = in;
    }
}

extern "C" void emulator_reset(void) {
    delete emu;
    emu = new Vemu;
    target_select("none");
    emu->ena = 1;
    emu->uio_in = 0x0C;
    emu->clk = 0;
    emu->rst_n = 0;
    settle_wires();
}

extern "C" void emulator_eval(bool clk, bool rst_n, uint8_t ui) {
    emu->rst_n = rst_n;
    emu->ui_in = ui;
    settle_wires();       // inputs settle before the edge
    emu->clk = clk;
    settle_wires();
}

extern "C" uint8_t emulator_uo(void) { return emu->uo_out; }
extern "C" bool emulator_strobe(void) { return emu->uio_oe & emu->uio_out & 0x80; }
extern "C" bool emulator_target(const char *name) { return target_select(name); }
extern "C" uint32_t emulator_peek(uint32_t address) { return target_peek(address); }
