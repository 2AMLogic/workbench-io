// Only the emulator's serial load phase, written from its docs/info.md. emulator_rtl.cpp runs the real design instead.
#include "board_model.h"

static bool last_clk, started, loading;
static uint16_t shift, crc;
static int bits, words;
static uint8_t pins;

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
            return;
        }
        shift = (uint16_t)(shift << 1) | (ui & 1);
        if (++bits == 16) {
            bits = 0;
            if (words++ < 256)
                for (int i = 15; i >= 0; i--) crc = (uint16_t)(crc << 1) ^ (((crc >> 15) ^ (shift >> i)) & 1 ? 0x1021 : 0);
        }
    }
}

uint8_t emulator_uo(void) { return !loading ? 0 : pins & 2 ? crc >> 8 : crc & 0xFF; }
