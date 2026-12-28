// Simulated targets: what a device does on its pins. They know nothing about the board or the emulator's program.
// Pins are the connector's lines: 0-7 = UIO0-7, 8-10 = UO0-2, 11 = UI1, 12 = UI2, 13 = UI4. A level of -1 means
// nobody drives the line.
#include "targets.h"

#include <string.h>

enum { UIO0, UIO1, UIO2, UIO3, UO0 = 8, UI1 = 11 };   // the target's pins, as in targets.h

static enum { NONE, I2C, SWD, SPI, JTAG, UART } kind;
static bool lenient, fresh, was_live;
static int cycle;                    // emulator cycles since the clock started
static bool pull_up[TARGET_PINS];    // the target's own pull-ups
static int8_t answer[TARGET_PINS];   // what the target drives now
static int8_t last[TARGET_PINS], now[TARGET_PINS];

// ---- I2C memory with a one-byte address, like a small EEPROM
static uint8_t memory[256], shift, pointer;
static enum { IDLE, ADDRESS, POINTER, WRITE, READ } phase;
static int count;
static bool acked;
static int out;                     // what the two-wire targets pull low: -1 = released

static void i2c_step(bool scl, bool sda) {
    if (scl && last[UIO2] && sda != last[UIO3]) {      // START or STOP
        phase = sda ? IDLE : ADDRESS;
        count = 0;
        out = -1;
    } else if (scl && !last[UIO2] && phase != IDLE) {
        if (count < 8) shift = (uint8_t)(shift << 1 | sda);
        else acked = !sda;
        count++;
    } else if (!scl && last[UIO2] && phase != IDLE && count) {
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
            if (k < 35) out = (int)(data >> (k - 3) & 1);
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

static void two_wire_reset(void) {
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
}

// ---- SPI slave in mode 0 to 3 (CPOL, CPHA), MSB first. Each selected burst is answered from a byte of the target's
// own, the first one with the complement of it, so that a controller that echoes the wrong burst is caught.
static const uint8_t SPI_REPLY[4] = {0xA5, 0x5A, 0x3C, 0xC3};
enum { SPI_UNALIGNED = 1, SPI_ACTIVE_AT_SELECT = 2, SPI_MOSI_AT_SAMPLE = 4, SPI_LONG = 8 };
static uint8_t spi_mode, spi_shift, spi_bits, spi_byte, spi_bursts, spi_flags;
static uint8_t spi_rx[4], spi_rx_bits[4], spi_tx[4];
static bool spi_selected, spi_launched, spi_recorded;
static int spi_min_high, spi_min_low, spi_rise, spi_fall, spi_mosi_before;

static void spi_clear(void) {
    spi_selected = spi_launched = spi_recorded = false;
    spi_bits = spi_bursts = spi_flags = 0;
    spi_min_high = spi_min_low = 255;
    spi_rise = spi_fall = -1;
    answer[UIO2] = -1;
}

static void spi_shift_out(void) {
    if (spi_launched) spi_shift <<= 1;
    spi_launched = true;
    answer[UIO2] = spi_shift >> 7;
}

static void spi_sample(bool mosi) {
    if (mosi != spi_mosi_before) spi_flags |= SPI_MOSI_AT_SAMPLE;
    spi_byte = spi_byte << 1 | mosi;
    if (++spi_bits > 8) spi_flags |= SPI_LONG;
}

static void spi_step(bool cs, bool sclk, bool mosi) {
    bool cpol = spi_mode >> 1 & 1, cpha = spi_mode & 1;
    if (cs) {
        if (spi_selected && spi_bits % 8) spi_flags |= SPI_UNALIGNED;
        spi_selected = false;
        answer[UIO2] = -1;
    } else {
        if (!spi_selected) {                          // CS falls: a burst begins
            if (sclk != cpol) spi_flags |= SPI_ACTIVE_AT_SELECT;
            spi_selected = spi_recorded = true;
            spi_bits = 0;
            spi_byte = 0;
            spi_launched = false;
            spi_shift = spi_bursts == 0 ? (uint8_t)~SPI_REPLY[spi_mode] : SPI_REPLY[spi_mode];
            if (spi_bursts < 4) { spi_tx[spi_bursts] = spi_shift; spi_rx_bits[spi_bursts] = 0; }
            spi_bursts++;
            if (!cpha) spi_shift_out();               // the first bit is ready before the first clock
        }
        if (sclk != last[UIO3]) {                     // an edge to the active level begins a bit, the other one ends it
            if (sclk != cpol ? cpha : !cpha) spi_shift_out();
            else spi_sample(mosi);
            if (sclk) {
                spi_rise = cycle;
                if (spi_fall >= 0 && cycle - spi_fall < spi_min_low) spi_min_low = cycle - spi_fall;
            } else {
                if (spi_rise >= 0 && cycle - spi_rise < spi_min_high) spi_min_high = cycle - spi_rise;
                spi_fall = cycle;
            }
        }
        if (spi_recorded && spi_bursts <= 4) spi_rx[spi_bursts - 1] = spi_byte, spi_rx_bits[spi_bursts - 1] = spi_bits;
    }
}

static uint32_t spi_peek(uint32_t a) {
    if (a == 0) return spi_bursts;
    if (a == 1) return spi_flags;
    if (a < 6) return (uint32_t)spi_rx_bits[a - 2] << 16 | spi_rx[a - 2];
    if (a < 10) return spi_tx[a - 6];
    if (a == 10) return (uint32_t)spi_min_high | (uint32_t)spi_min_low << 8;
    return 0;
}

// ---- One IEEE 1149.1 tap with a 6-bit instruction register. Test-Logic-Reset selects IDCODE; all ones is BYPASS.
// TDO shows the bit a rising edge shifts out, and only in the Shift states. Everything else is as in the standard's
// figure 6-1.
enum { TLR, RTI, SELECT_DR, CAPTURE_DR, SHIFT_DR, EXIT1_DR, PAUSE_DR, EXIT2_DR, UPDATE_DR,
       SELECT_IR, CAPTURE_IR, SHIFT_IR, EXIT1_IR, PAUSE_IR, EXIT2_IR, UPDATE_IR };
static const uint8_t TAP_NEXT[16][2] = {
    {RTI, TLR}, {RTI, SELECT_DR}, {CAPTURE_DR, SELECT_IR}, {SHIFT_DR, EXIT1_DR}, {SHIFT_DR, EXIT1_DR}, {EXIT1_DR, UPDATE_DR},
    {PAUSE_DR, EXIT2_DR}, {SHIFT_DR, UPDATE_DR}, {RTI, SELECT_DR}, {CAPTURE_IR, TLR}, {SHIFT_IR, EXIT1_IR}, {SHIFT_IR, EXIT1_IR},
    {EXIT1_IR, UPDATE_IR}, {PAUSE_IR, EXIT2_IR}, {SHIFT_IR, UPDATE_IR}, {RTI, SELECT_DR}};
#define TAP_START PAUSE_DR   // the tap comes up anywhere but Test-Logic-Reset, so the probe's reset has work to do
#define TAP_IDCODE 0x1F0F01Fu
#define TAP_IR_LEN 6
#define TAP_IDCODE_INSTR 0x02
#define TAP_IR_CAPTURE 0x01
enum { TAP_TMS_AT_EDGE = 1, TAP_TDI_AT_EDGE = 2 };   // changed in the cycle of a rising edge, so with no setup time
#define TAP_EDGES 128
#define TAP_SCANS 4
static uint8_t tap_state, tap_ir, tap_ir_shift;
static uint32_t tap_dr, tap_scan_in[TAP_SCANS], tap_scan_out[TAP_SCANS];
static uint8_t tap_scan_ir[TAP_SCANS], tap_scan_count[TAP_SCANS];
static int tap_edges, tap_scans, tap_updates;
static uint8_t tap_flags;
static int tap_min_high, tap_min_low, tap_rise, tap_fall, tap_tms_change, tap_tdi_change, tap_dr_len, tap_scan;
static uint32_t tap_edge_cycle[TAP_EDGES], tap_edge_info[TAP_EDGES];

static void tap_clear(void) {
    tap_edges = tap_scans = tap_updates = tap_flags = 0;
    tap_min_high = tap_min_low = 255;
    tap_rise = tap_fall = tap_tms_change = tap_tdi_change = -1;
    tap_scan = -1;
    answer[UIO2] = -1;
}

static void tap_edge(bool tms, bool tdi) {
    int tdo = tap_state == SHIFT_DR ? (int)(tap_dr & 1) : tap_state == SHIFT_IR ? tap_ir_shift & 1 : -1;
    if (tap_state == SHIFT_DR) {                      // the shift happens on every Shift-DR edge, the last one too
        tap_dr = tap_dr_len == 1 ? (uint32_t)tdi : tap_dr >> 1 | (uint32_t)tdi << 31;
        if (tap_scan >= 0 && tap_scan_count[tap_scan] < 32) {
            tap_scan_in[tap_scan] |= (uint32_t)tdi << tap_scan_count[tap_scan];
            if (tdo >= 0) tap_scan_out[tap_scan] |= (uint32_t)tdo << tap_scan_count[tap_scan];
            tap_scan_count[tap_scan]++;
        }
    } else if (tap_state == SHIFT_IR) {
        tap_ir_shift = tap_ir_shift >> 1 | (uint8_t)(tdi << (TAP_IR_LEN - 1));
    }
    tap_state = TAP_NEXT[tap_state][tms];
    if (tap_edges < TAP_EDGES) {
        tap_edge_cycle[tap_edges] = (uint32_t)cycle;
        tap_edge_info[tap_edges] = tap_state | tms << 4 | tdi << 5 | (tdo > 0) << 6;
    }
    tap_edges++;
    if (tap_state == TLR) tap_ir = TAP_IDCODE_INSTR;
    if (tap_state == CAPTURE_DR) {
        bool idcode = tap_ir == TAP_IDCODE_INSTR;
        tap_dr_len = idcode ? 32 : 1;
        tap_dr = idcode ? TAP_IDCODE : 0;
        tap_scan = tap_scans < TAP_SCANS ? tap_scans : -1;
        if (tap_scan >= 0) {
            tap_scan_ir[tap_scan] = tap_ir;
            tap_scan_count[tap_scan] = 0;
            tap_scan_in[tap_scan] = tap_scan_out[tap_scan] = 0;
        }
        tap_scans++;
    }
    if (tap_state == CAPTURE_IR) tap_ir_shift = TAP_IR_CAPTURE;
    if (tap_state == UPDATE_IR) tap_ir = tap_ir_shift, tap_updates++;
}

static void tap_step(bool tck, bool tms, bool tdi) {
    if (tms != last[UIO0]) tap_tms_change = cycle;
    if (tdi != last[UIO1]) tap_tdi_change = cycle;
    if (tck && !last[UIO3]) {                         // a rising edge: the tap takes TMS and TDI as they are now
        if (cycle == tap_tms_change) tap_flags |= TAP_TMS_AT_EDGE;
        if (cycle == tap_tdi_change) tap_flags |= TAP_TDI_AT_EDGE;
        if (tap_fall >= 0 && cycle - tap_fall < tap_min_low) tap_min_low = cycle - tap_fall;
        tap_rise = cycle;
        tap_edge(tms, tdi);
    } else if (!tck && last[UIO3]) {
        if (tap_rise >= 0 && cycle - tap_rise < tap_min_high) tap_min_high = cycle - tap_rise;
        tap_fall = cycle;
    }
    answer[UIO2] = tap_state == SHIFT_DR ? (int)(tap_dr & 1) : tap_state == SHIFT_IR ? tap_ir_shift & 1 : -1;
}

static uint32_t tap_peek(uint32_t a) {
    if (a < 9) {
        const uint32_t r[] = {(uint32_t)tap_edges, tap_flags, (uint32_t)tap_min_high | (uint32_t)tap_min_low << 8, tap_state,
                              tap_ir, tap_updates | (uint32_t)tap_scans << 8, (uint32_t)tap_scans, TAP_IDCODE,
                              TAP_IR_LEN | TAP_IR_CAPTURE << 8 | TAP_START << 16};
        return r[a];
    }
    if (a < 0x10 + 4 * TAP_SCANS) {
        int n = (int)(a - 0x10) >> 2;
        if (n >= tap_scans) return 0;
        const uint32_t r[] = {tap_scan_ir[n], tap_scan_count[n], tap_scan_in[n], tap_scan_out[n]};
        return r[a & 3];
    }
    a -= 0x100;
    return a < 2u * TAP_EDGES ? (a & 1 ? tap_edge_info[a >> 1] : tap_edge_cycle[a >> 1]) : 0;
}

// ---- UART, 8N1 at 1 Mbaud: a receiver on UO0 and a transmitter on UI1. Its time is the emulator's, in nanoseconds,
// so a program's cycle counts only decode when the firmware gives the emulator the clock they were written for.
#define UART_BIT_NS 1000L
#define UART_FRAMES 8
enum { UART_BAD_STOP = 1, UART_OVERFLOW = 2 };
static long uart_time, uart_period, uart_sample_at, uart_next;
static bool uart_in_frame;
static int uart_rx_count, uart_rx_bits;
static uint8_t uart_frames, uart_flags, uart_rx_data[UART_FRAMES], uart_rx_error[UART_FRAMES];
static bool uart_sending;
static uint8_t uart_tx_bit, uart_tx_byte, uart_tx_status;

static void uart_clear(void) {
    uart_time = uart_period = uart_sample_at = uart_next = 0;
    uart_in_frame = uart_sending = false;
    uart_rx_count = uart_rx_bits = uart_frames = uart_flags = uart_tx_bit = uart_tx_status = 0;
    answer[UI1] = 1;                                  // TX idles high
}

static void uart_step(int rx) {
    if (rx < 0) rx = 1;                               // a line nobody drives idles
    if (!uart_in_frame && rx == 0 && last[UO0] != 0) {   // a start bit
        uart_in_frame = true;
        uart_rx_count = uart_rx_bits = 0;
        uart_sample_at = uart_time + UART_BIT_NS * 3 / 2;
    }
}

static void uart_frame_done(bool stop) {
    if (uart_frames < UART_FRAMES) {
        uart_rx_data[uart_frames] = (uint8_t)uart_rx_bits;
        uart_rx_error[uart_frames] = stop ? 0 : UART_BAD_STOP;
    } else uart_flags |= UART_OVERFLOW;
    if (!stop) uart_flags |= UART_BAD_STOP;
    uart_frames++;
}

static void uart_tick(long ns) {
    uart_period = ns;
    uart_time += ns;
    while (uart_sending && uart_time >= uart_next) {
        answer[UI1] = ++uart_tx_bit > 8 ? 1 : uart_tx_byte >> (uart_tx_bit - 1) & 1;
        uart_next += UART_BIT_NS;
        if (uart_tx_bit == 10) uart_sending = false, uart_tx_status = 2;
    }
    if (uart_in_frame && uart_time - uart_period >= uart_sample_at) {   // the middle of a bit, in emulator cycles
        int bit = now[UO0] < 0 ? 1 : now[UO0];
        if (uart_rx_count < 8) uart_rx_bits |= bit << uart_rx_count++;
        else uart_frame_done(bit != 0), uart_in_frame = false;
        uart_sample_at += UART_BIT_NS;
    }
}

static uint32_t uart_peek(uint32_t a) {
    if (a == 0) return uart_frames;
    if (a == 1) return uart_flags;
    if (a < 2 + UART_FRAMES) return uart_rx_error[a - 2] << 8 | uart_rx_data[a - 2];
    if (a == 10) return uart_tx_status | uart_tx_byte << 8;
    return 0;
}

bool target_select(const char *name) {
    lenient = !strcmp(name, "swd-lenient");
    kind = !strcmp(name, "i2c") ? I2C : lenient || !strcmp(name, "swd") ? SWD : NONE;
    if (kind == NONE && !strncmp(name, "spi", 3) && name[3] >= '0' && name[3] <= '3' && !name[4]) kind = SPI, spi_mode = (uint8_t)(name[3] - '0');
    else if (kind == NONE && !strcmp(name, "jtag")) kind = JTAG;
    else if (kind == NONE && !strcmp(name, "uart")) kind = UART;
    if (kind == NONE && strcmp(name, "none")) return false;
    memset(answer, -1, sizeof answer);
    for (int p = 0; p < TARGET_PINS; p++) pull_up[p] = (kind == I2C || kind == SWD) && (p == UIO2 || p == UIO3);
    two_wire_reset();
    spi_clear();
    tap_clear();
    tap_state = TAP_START;
    tap_ir = tap_ir_shift = 0;
    uart_clear();
    fresh = true;
    was_live = false;
    cycle = 0;
    return true;
}

bool target_pull_up(int pin) { return pin >= 0 && pin < TARGET_PINS && pull_up[pin]; }

void target_step(const target_pins_t pins, target_pins_t drives, bool live) {
    memcpy(now, pins, sizeof now);
    if (live && !was_live) {                          // a program starts: nothing before this counts
        cycle = 0;
        if (kind == SPI) spi_clear(), spi_selected = pins[UIO0] == 0;   // a burst already under way is not the program's
        if (kind == JTAG) tap_clear();
        if (kind == UART) uart_clear();
    }
    bool run = live && !fresh;
    was_live = live;
    fresh = false;
    if (run && kind == I2C) {
        i2c_step(pins[UIO2] == 1, pins[UIO3] == 1);
        answer[UIO3] = (int8_t)out;
    } else if (run && kind == SWD) {
        if (pins[UIO2] == 1 && last[UIO2] != 1) swd_rise(pins[UIO3] == 1);
        answer[UIO3] = (int8_t)out;
    } else if (run && kind == SPI) {
        spi_step(pins[UIO0] == 1, pins[UIO3] == 1, pins[UIO1] == 1);
    } else if (run && kind == JTAG) {
        tap_step(pins[UIO3] == 1, pins[UIO0] == 1, pins[UIO1] == 1);   // TCK on UIO3, TMS on UIO0, TDI on UIO1
    } else if (run && kind == UART) {
        uart_step(pins[UO0]);
    }
    memcpy(last, now, sizeof last);
    memcpy(drives, answer, sizeof answer);
}

void target_cycle(double us) {
    if (kind == SPI) spi_mosi_before = now[UIO1];
    if (kind == UART) uart_tick((long)(us * 1000 + 0.5));
    cycle++;
}

bool target_send(uint8_t byte) {
    if (kind != UART || uart_sending) return false;
    uart_tx_byte = byte;
    uart_tx_bit = 0;
    uart_next = uart_time + UART_BIT_NS;
    answer[UI1] = 0;                                  // the start bit
    uart_sending = true;
    uart_tx_status = 1;
    return true;
}

uint32_t target_peek(uint32_t a) {
    uint32_t *w;
    switch (kind) {
    case I2C: return memory[a & 0xFF];
    case SWD: return (w = word_at(a)) ? *w : 0;
    case SPI: return spi_peek(a);
    case JTAG: return tap_peek(a);
    case UART: return uart_peek(a);
    default: return 0;
    }
}
