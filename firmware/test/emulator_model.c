// Only the emulator's serial load phase, written from its docs/info.md. It cannot run programs: instead, a word 0xEEnn
// sends the result byte nn, and any other word does nothing. test_rtl.cpp runs the real design.
#include "board_model.h"

static bool last_clk, started, loading;
static uint16_t shift, crc;
static int bits, words;
static uint8_t pins;
static uint16_t memory[256];
static int step;

void emulator_reset(void) { last_clk = started = loading = false; }

void emulator_eval(bool clk, bool rst_n, uint8_t ui) {
    bool edge = clk && !last_clk;
    last_clk = clk;
    pins = ui;
    if (!rst_n) {
        started = loading = false;
        shift = crc = 0;
        bits = words = 0;
    } else if (edge && !started) {
        started = true;
        loading = ui & 0x80;
    } else if (edge && loading) {
        if (!(ui & 0x80)) {
            loading = false;
            step = 0;
            return;
        }
        shift = (uint16_t)(shift << 1) | (ui & 1);
        if (++bits == 16) {
            bits = 0;
            if (words < 256) memory[words] = shift;
            if (words++ < 256)
                for (int i = 15; i >= 0; i--) crc = (uint16_t)(crc << 1) ^ (((crc >> 15) ^ (shift >> i)) & 1 ? 0x1021 : 0);
        }
    } else if (edge && step < 512) step++;
}

bool emulator_strobe(void) { return started && !loading && step % 2 && memory[step / 2] >> 8 == 0xEE; }
uint8_t emulator_uo(void) { return !started ? 0 : !loading ? memory[step / 2 % 256] & 0xFF : pins & 2 ? crc >> 8 : crc & 0xFF; }
uint8_t emulator_uio(void) { return 0; }
bool emulator_target(const char *name) { (void)name; return false; }
bool emulator_send(uint8_t byte) { (void)byte; return false; }
int emulator_contention(void) { return 0; }
uint32_t emulator_peek(uint32_t address) { return address & 0; }
bool emulator_trace(const char *path) { (void)path; return false; }
