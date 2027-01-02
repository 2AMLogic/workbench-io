// Only the emulator's serial load phase, with its four banks, written from its top-level RTL at the pinned commit. It runs
// no programs: instead, in engine 0's memory, a word 0xEEnn sends the result byte nn, a word 0xDDnn sends nn on UO3 as a
// light frame's byte, at 115,200 baud of the clock the firmware set, and any other word does nothing. The other engines
// never run. test_rtl.cpp runs the real design.
#include "board_model.h"

static bool last_clk, started, loading;
static struct {
    uint16_t shift, crc, memory[256];
    int bits, words;
} bank[4];
static int last_bank;           // the last to take a word; its checksum is the one shown
static uint8_t pins;
static uint16_t *const memory = bank[0].memory;
static int step;
static uint8_t serial[16];       // the bytes for UO3
static int queued;
static long serial_cycle;        // cycles since the line was taken over, idle high

#define LEAD_BITS 20             // idle before the first start bit, so that a receiver finds it

static int serial_level(void) {
    long cycles_per_bit = (long)(150e6 / clock_divider / LIGHT_BAUD + 0.5);
    // One cycle is the shortest bit the emulator can send, even when a slow clock misses the light receiver's baud.
    long bit = serial_cycle / (cycles_per_bit > 0 ? cycles_per_bit : 1) - LEAD_BITS;
    if (bit < 0 || bit / 10 >= queued) return 1;
    int n = (int)(bit % 10);
    return n == 0 ? 0 : n == 9 ? 1 : serial[bit / 10] >> (n - 1) & 1;
}

void emulator_reset(void) {
    last_clk = started = loading = false;
    queued = 0;
}

void emulator_eval(bool clk, bool rst_n, uint8_t ui) {
    bool edge = clk && !last_clk;
    last_clk = clk;
    pins = ui;
    if (!rst_n) {
        started = loading = false;
        for (int b = 0; b < 4; b++) bank[b].shift = bank[b].crc = 0, bank[b].bits = bank[b].words = 0;
        last_bank = 0;
        queued = 0;
    } else if (edge && !started) {
        started = true;
        loading = ui & 0x80;
    } else if (edge && loading) {
        if (!(ui & 0x80)) {
            loading = false;
            step = 0;
            return;
        }
        int b = ui >> 2 & 3;
        bank[b].shift = (uint16_t)(bank[b].shift << 1) | (ui & 1);
        if (++bank[b].bits == 16) {
            uint16_t word = bank[b].shift;
            bank[b].bits = 0;
            if (bank[b].words == 256) return;   // a full bank takes no more
            bank[b].memory[bank[b].words++] = word;
            for (int i = 15; i >= 0; i--) bank[b].crc = (uint16_t)(bank[b].crc << 1) ^ (((bank[b].crc >> 15) ^ (word >> i)) & 1 ? 0x1021 : 0);
            last_bank = b;
        }
    } else if (edge) {
        if (queued) serial_cycle++;
        if (step < 512 && step % 2 == 0 && memory[step / 2] >> 8 == 0xDD && queued < (int)sizeof serial) {
            if (!queued) serial_cycle = 0;
            serial[queued++] = (uint8_t)memory[step / 2];
        }
        if (step < 512) step++;
    }
}

bool emulator_strobe(void) { return started && !loading && step % 2 && memory[step / 2] >> 8 == 0xEE; }
uint8_t emulator_uo(void) {
    if (!started) return 0;
    if (loading) return pins & 2 ? bank[last_bank].crc >> 8 : bank[last_bank].crc & 0xFF;
    uint8_t uo = memory[step / 2 % 256] & 0xFF;
    return queued && clock_divider ? (uint8_t)((uo & ~8) | serial_level() << 3) : uo;
}
uint8_t emulator_uio(void) { return 0; }
bool emulator_target(const char *name) { (void)name; return false; }
bool emulator_send(uint8_t byte) { (void)byte; return false; }
int emulator_contention(void) { return 0; }
uint32_t emulator_peek(uint32_t address) { return address & 0; }
bool emulator_trace(const char *path) { (void)path; return false; }
int emulator_loaded(int b, int address) {   // the word a bank took in the last load, or -1
    return address < bank[b].words ? bank[b].memory[address] : -1;
}
int emulator_line(int line) { return (void)line, -1; }
