// The emulator's real design for the simulated board, with a simulated target on the connector. Each line follows
// docs/parts.md, "How a line works": a sending buffer takes the emulator's pin to the target, a receiver brings the
// target's line back, and UIO2 and UIO3 also have the two-way switch. Everything settles within the cycle, so a
// target answers at once.
#include <cstdio>

#include "Vemu.h"
#include "board_model.h"
#include "targets.h"
#include "verilated.h"

double sc_time_stamp() { return 0; }

Vemu *emu;
static FILE *trace;
static int traced_wires = -1;      // the last wire state written; -1 writes the next one
static bool traced_strobe;
static long cycle;       // emulator clocks since the program started
static int driver;       // who holds UIO3: 0 = pull-up, 1 = emulator, 2 = target

static board_buffers_t bufs;
static int8_t line[BOARD_LINES];    // the connector's lines: what is on them, or -1 when nobody drives them
static uint8_t ui_now;
static bool practice_low;          // the practice target, behind U43 on the emulator's side, holds UIO3 low
static int contention;             // the lines the board and the target drove at once, as a bitmask

// faults.wiring, for the negative tests: every buffer backwards, or the two data wires of each bus swapped at the
// connector (MOSI with MISO, TDI with TDO, TX with RX). Gives the line a target's pin is on.
static int wire(int pin) {
    if (faults.wiring != WIRING_SWAPPED) return pin;
    return pin == 1 || pin == 2 ? 3 - pin : pin == 8 ? 11 : pin == 11 ? 8 : pin;
}

static bool pulled_up(int pin) { return pin == 2 || pin == 3; }   // the emulator's own 3.3 kohm resistors

// The level of a line: a low from either side wins, then a high, then the pull-ups. Without them, the 100 kohm on
// every receiver input holds a UIO or UI line low, and a UO line floats.
static int resolve(int board, int target, bool pull_up, bool floating) {
    if (board == 0 || target == 0) return 0;
    if (board == 1 || target == 1) return 1;
    return pull_up ? 1 : floating;
}

// Work out the lines until nothing changes: emulator, buffers, pull-ups, target
static void settle_wires() {
    static bool contended, was_live;
    bool live = clock_divider != 0;
    if (live && !was_live) contention = 0;     // a program starts
    was_live = live;
    for (int i = 0; i < 8; i++) {
        emu->eval();
        board_buffers(&bufs);
        if (faults.wiring == WIRING_REVERSED)
            for (int n = 0; n < BOARD_LINES; n++) { bool t = bufs.send[n]; bufs.send[n] = bufs.receive[n]; bufs.receive[n] = t; }

        // What the emulator's UIO pins carry: their own output, or else the line through a receiver or the switch, or else the pull
        bool own[8], back[8];
        int pin[8];
        for (int n = 0; n < 8; n++) {
            own[n] = emu->uio_oe >> n & 1;
            back[n] = bufs.receive[n] || (bufs.two_way && pulled_up(n));
            pin[n] = own[n] ? emu->uio_out >> n & 1 : back[n] ? line[n] == 1 : pulled_up(n);
        }
        // U43 and the practice target sit between the emulator and the buffers, which are all off while it is closed
        practice_low = board_practice_wires(pin[2], own[3] ? pin[3] : -1);
        if (practice_low) pin[3] = 0;
        // The target sees the lines through the wiring fault, and answers
        target_pins_t pins, drives;
        for (int n = 0; n < BOARD_LINES; n++) pins[n] = line[wire(n)];
        target_step(pins, drives, live);

        // The board's side of each line: what it drives, and the pull-ups on it
        int board[BOARD_LINES];
        int8_t target[BOARD_LINES];
        bool pull[BOARD_LINES] = {};
        for (int n = 0; n < BOARD_LINES; n++) board[n] = target[n] = -1;
        for (int n = 0; n < 8; n++) {
            if (bufs.repeater && pulled_up(n)) {       // the TCA9517A passes a low and nothing else
                if (own[n] && !pin[n]) board[n] = 0;
            } else if (bufs.send[n] || (bufs.two_way && pulled_up(n) && own[n])) board[n] = pin[n];
            if (pulled_up(n)) pull[n] = bufs.pull_up[n - 2] || (bufs.two_way && !bufs.repeater && !own[n]) || (bufs.branch && (n == 2 ? faults.ext_scl : faults.ext_sda) >= 0);
        }
        for (int k = 0; k < 3; k++) if (bufs.send[8 + k]) board[8 + k] = emu->uo_out >> k & 1;
        const int ui_pin[3] = {1, 2, 4};
        for (int j = 0; j < 3; j++) if (bufs.send[11 + j]) board[11 + j] = ui_now >> ui_pin[j] & 1;
        for (int n = 0; n < BOARD_LINES; n++) {
            if (drives[n] >= 0) target[wire(n)] = drives[n];
            if (target_pull_up(n) && !(bufs.branch && pulled_up(n))) pull[wire(n)] = true;   // on the branch the ADC measured the real one
        }
        if (faults.trigger_in >= 0) target[13] = (int8_t)faults.trigger_in;
        for (int n = 0; n < BOARD_LINES; n++) {
            line[n] = (int8_t)resolve(board[n], target[n], pull[n], n >= 8 && n < 11 ? -1 : 0);
            if (board[n] >= 0 && target[n] >= 0 && board[n] != target[n]) contention |= 1 << n;
        }
        driver = target[3] >= 0 ? 2 : board[3] >= 0 ? 1 : 0;
        // UIO3 through the two-way switch is for buses that take turns. A program that drives it against the target is wrong
        bool both = bufs.two_way && own[3] && target[3] >= 0 && target[3] != (emu->uio_out >> 3 & 1);
        if (both && !contended) violations++, printf("  RULE: the emulator and the target drive UIO3 together\n");
        contended = both;

        // Back to the emulator
        uint8_t uio = 0, ui = ui_now;
        for (int n = 0; n < 8; n++) uio |= (uint8_t)(own[n] ? emu->uio_out >> n & 1 : back[n] ? line[n] == 1 : pulled_up(n)) << n;
        if (practice_low) uio &= (uint8_t)~8;
        for (int j = 0; j < 3; j++)   // UI1, UI2 and UI4 from the connector
            if (bufs.receive[11 + j]) ui = (uint8_t)((ui & ~(1 << ui_pin[j])) | (line[11 + j] == 1) << ui_pin[j]);
        if (uio == emu->uio_in && ui == emu->ui_in) return;
        emu->uio_in = uio;
        emu->ui_in = ui;
    }
}

extern "C" void emulator_reset(void) {
    delete emu;
    emu = new Vemu;
    target_select("none");
    emu->ena = 1;
    emu->ui_in = emu->uio_in = 0;
    emu->clk = 0;
    emu->rst_n = 0;
    ui_now = 0;
    practice_low = false;
    for (int n = 0; n < BOARD_LINES; n++) line[n] = -1;
    settle_wires();
}

extern "C" void emulator_eval(bool clk, bool rst_n, uint8_t ui) {
    bool fall = emu->clk && !clk;
    bool rising = !emu->clk && clk;
    emu->rst_n = rst_n;
    ui_now = ui;
    settle_wires();       // inputs settle before the edge
    emu->clk = clk;
    settle_wires();
    if (!rst_n || (ui & 0x80)) cycle = 0, traced_wires = -1, traced_strobe = false;
    else if (rising && trace) {
        int now = line[2] | line[3] << 1 | driver << 2;
        if (now != traced_wires) fprintf(trace, "%ld w %d %d %d\n", cycle, now & 1, now >> 1 & 1, driver);
        traced_wires = now;
        bool strobe = emulator_strobe();
        if (strobe && !traced_strobe) fprintf(trace, "%ld r %d\n", cycle, emu->uo_out);
        traced_strobe = strobe;
        fflush(trace);
        cycle++;
    }
    if (fall && clock_divider) {   // an emulator cycle is over, and the target's time moves on with it
        target_cycle(clock_divider / 150.0 * (faults.slow_clock > 1 ? faults.slow_clock : 1));
        settle_wires();
    }
}

extern "C" uint8_t emulator_uo(void) { return emu->uo_out; }
extern "C" uint8_t emulator_uio(void) { return emu->uio_out & emu->uio_oe; }
extern "C" bool emulator_strobe(void) { return emu->uio_oe & emu->uio_out & 0x80; }
extern "C" int emulator_contention(void) { return contention; }
extern "C" bool emulator_target(const char *name) { return target_select(name); }
extern "C" bool emulator_trace(const char *path) {
    if (trace) fclose(trace);
    traced_wires = -1, traced_strobe = false;
    return (trace = fopen(path, "w"));
}
extern "C" bool emulator_send(uint8_t byte) {
    bool ok = target_send(byte);
    settle_wires();
    return ok;
}
extern "C" uint32_t emulator_peek(uint32_t address) { return target_peek(address); }
extern "C" int emulator_line(int n) { return settle_wires(), line[n]; }
extern "C" int emulator_loaded(int, int) { return -1; }
