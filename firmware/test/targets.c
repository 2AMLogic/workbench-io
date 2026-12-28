#include "targets.h"

#include <string.h>

static enum { NONE, I2C, SWD } kind;
static bool lenient, last_clock, last_data;
static int out;

// ---- I2C memory with a one-byte address, like a small EEPROM
static uint8_t memory[256], shift, pointer;
static enum { IDLE, ADDRESS, POINTER, WRITE, READ } phase;
static int count;
static bool acked;

static void i2c_step(bool scl, bool sda) {
    if (scl && last_clock && sda != last_data) {      // START or STOP
        phase = sda ? IDLE : ADDRESS;
        count = 0;
        out = -1;
    } else if (scl && !last_clock && phase != IDLE) {
        if (count < 8) shift = (uint8_t)(shift << 1 | sda);
        else acked = !sda;
        count++;
    } else if (!scl && last_clock && phase != IDLE && count) {
        out = -1;
        if (phase == READ) {
            if (count == 9) {
                if (!acked) { phase = IDLE; return; }
                pointer++;
                count = 0;
            }
            if (count < 8 && !(memory[pointer] >> (7 - count) & 1)) out = 0;
        } else if (count == 8) {
            if (phase == ADDRESS && shift >> 1 != 0x50) { phase = IDLE; return; }
            if (phase == POINTER) pointer = shift;
            if (phase == WRITE) memory[pointer++] = shift;
            out = 0;                                  // acknowledge
        } else if (count == 9) {
            count = 0;
            if (phase == ADDRESS) phase = shift & 1 ? READ : POINTER;
            else phase = WRITE;
            if (phase == READ && !(memory[pointer] >> 7)) out = 0;
        }
    }
}

// ---- SWD debug port with one memory access port. Rules from ARM IHI 0031G:
// B4.3.3: after a line reset only a read of DPIDR is valid, anything else is UNPREDICTABLE. Here: no answer.
// B2.3.2: an access port may fault until debug power is requested. Here: it does.
// CSW.Size: unknown after reset if it can be changed. Here: one byte.
enum { SIZE_WORD = 2, POWER = 0x50000000 };
static uint32_t words[64], ctrl, select_, csw, tar, buffer, data;
static bool swd_on, in_reset, silent, sticky;
static int ones, zeros, collected, slot, bits, ack;
static uint32_t collect;
static uint8_t request;

static bool even_ones(uint32_t v) { return !(__builtin_popcount(v) & 1); }

static uint32_t *word_at(uint32_t address) {
    return address >> 8 == 0x200000 && !(address & 3) ? &words[address >> 2 & 63] : 0;
}

static void swd_request(void) {   // sets ack, and data for a read
    bool ap = request & 2, read = request & 4;
    int address = request >> 1 & 0xC;
    bool valid = (request & 1) && !(request & 0x40) && (request & 0x80) && even_ones(request >> 1 & 0x1F);
    if (!valid || (in_reset && !lenient && (ap || !read || address))) { silent = true; return; }
    in_reset = false;
    ack = 1;
    if (ap && (sticky || (!lenient && (ctrl & POWER) != POWER))) { sticky = true; ack = 4; return; }
    if (!ap && sticky && address == 0xC) { ack = 4; return; }
    if (!read) return;
    if (!ap) data = address == 0 ? 0x2BA01477 : address == 4 ? ctrl | (ctrl & POWER) << 1 | (uint32_t)sticky << 5 : address == 0xC ? buffer : 0;
    else {                                            // the answer comes with the next read
        data = buffer;
        uint32_t *w = word_at(tar);
        if (address == 0) buffer = csw;
        else if (address == 4) buffer = tar;
        else if (address == 0xC && w) buffer = (csw & 7) == SIZE_WORD ? *w : *w & 0xFF;
        else sticky = true;
    }
}

static void swd_write(void) {
    int address = request >> 1 & 0xC;
    if (!(request & 2)) {
        if (address == 0) sticky = false;             // ABORT
        if (address == 4) ctrl = data & POWER;
        if (address == 8) select_ = data;
    } else if (select_ >> 4) sticky = true;           // only access port 0, bank 0 exists
    else if (address == 0) csw = data;
    else if (address == 4) tar = data;
    else if (address == 0xC) {
        uint32_t *w = word_at(tar);
        if (!w) sticky = true;
        else if ((csw & 7) == SIZE_WORD) *w = data;
        else *w = (*w & ~0xFFu) | (data & 0xFF);
    }
}

static void swd_rise(bool level) {
    if (slot) {                                       // a transfer: slot counts the clocks after the request
        bool read = request & 4;
        slot++;
        int k = slot - 2;                             // clock 0 is the turnaround, after which the target drives
        out = -1;
        if (k < 3) out = ack >> k & 1;
        else if (ack != 1) { if (k == 4) slot = 0; }
        else if (read) {
            if (k < 35) out = data >> (k - 3) & 1;
            else if (k == 35) out = !even_ones(data);
            else if (k == 37) slot = 0;
        } else if (k >= 5) {                          // 32 bits and parity from the probe
            if (k < 37) data = data >> 1 | (uint32_t)level << 31;
            else {
                if (level == !even_ones(data)) swd_write();
                slot = 0;
            }
        }
        ones = 0;
        return;
    }
    if (level) {
        ones++;
        if (ones == 50) bits = 0, silent = true;      // a line reset ends whatever was going on
    } else {
        if (ones >= 50) {
            zeros = 0;
            if (swd_on) in_reset = true, silent = false;
            collected = 0, collect = 0;
        }
        ones = 0;
        zeros++;
    }
    if (!swd_on) {
        if (collected >= 0 && (collected || !level)) {
            collect |= (uint32_t)level << collected;
            if (++collected == 16) {
                swd_on = collect == 0xE79E;
                collected = -1;
            }
        }
        return;
    }
    if (silent || (!bits && !level)) return;          // idle
    if (!bits && in_reset && zeros < 2) { silent = true; return; }
    request = (uint8_t)(request >> 1 | level << 7);
    if (++bits < 8) return;
    bits = 0;
    swd_request();
    if (!silent) slot = 1;
}

bool target_select(const char *name) {
    lenient = !strcmp(name, "swd-lenient");
    kind = !strcmp(name, "i2c") ? I2C : lenient || !strcmp(name, "swd") ? SWD : NONE;
    if (kind == NONE && strcmp(name, "none")) return false;
    last_clock = last_data = true;
    out = -1;
    phase = IDLE;
    for (int i = 0; i < 256; i++) memory[i] = (uint8_t)(i * 7 + 1);
    for (int i = 0; i < 64; i++) words[i] = 0xCAFE0000u + (uint32_t)i * 0x1235u;
    ctrl = select_ = tar = data = 0;
    csw = lenient ? SIZE_WORD : 0;
    buffer = 0xA5A5C3C3;                              // whatever was read last
    swd_on = in_reset = sticky = false;
    silent = true;
    ones = zeros = slot = bits = 0;
    collected = -1;
    return true;
}

int target_step(bool clock, bool level) {
    if (kind == I2C) i2c_step(clock, level);
    else if (kind == SWD && clock && !last_clock) swd_rise(level);
    last_clock = clock;
    last_data = level;
    return out;
}

bool target_driving(void) { return out >= 0; }
uint32_t target_peek(uint32_t address) { return kind == I2C ? memory[address & 0xFF] : word_at(address) ? *word_at(address) : 0; }
