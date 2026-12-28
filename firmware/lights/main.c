// The light microcontroller. Shows the lines and the frames from UO3, and is the board's practice target.
// Compiled only: there is no board to run it on. The portable half, panel.c and practice.c, is tested on the computer.
#include <stddef.h>

#include "panel.h"
#include "pins.h"
#include "practice.h"
#include "stm32c031.h"

#define CLOCK_HZ 48000000u
#define BIT(n) (1u << (n))

typedef struct { uint8_t port, pin; } pin_t;
#define PIN(net, port, pin) {PORT_##port, pin},
#define NAME(net, port, pin) static const pin_t net = {PORT_##port, pin};
static const pin_t watched[] = {WATCHED(PIN)}, column[] = {COLUMNS(PIN)}, row_gate[] = {ROWS(PIN)};
NAME(PRAC_SCL, A, 9)
NAME(PRAC_SDA, A, 10)
NAME(PRAC_OFF, C, 6)

enum { MODE_INPUT = 0, MODE_OUTPUT = 1, MODE_ALTERNATE = 2, MODE_ANALOG = 3 };   // reset leaves every pin analog, connected to nothing

static panel_t panel;
static practice_t practice;
static volatile lights_t shown;             // a copy for the I2C interrupt
static volatile uint32_t milliseconds;

static void mode(pin_t p, uint32_t value) {
    GPIO_MODER(p.port) = (GPIO_MODER(p.port) & ~(3u << 2 * p.pin)) | value << 2 * p.pin;
}
static void pull(pin_t p, uint32_t value) {  // 1 = up, 2 = down
    GPIO_PUPDR(p.port) = (GPIO_PUPDR(p.port) & ~(3u << 2 * p.pin)) | value << 2 * p.pin;
}
static void alternate(pin_t p, uint32_t function) {
    GPIO_AFR(p.port, p.pin) = (GPIO_AFR(p.port, p.pin) & ~(15u << 4 * (p.pin % 8))) | function << 4 * (p.pin % 8);
    mode(p, MODE_ALTERNATE);
}
static void put(pin_t p, bool high) { GPIO_BSRR(p.port) = high ? BIT(p.pin) : BIT(p.pin + 16); }
static bool get(pin_t p) { return GPIO_IDR(p.port) >> p.pin & 1; }

// The switch on the board joins the two lines only while PRAC_OFF and OUT_EN are both low. For SWD the I2C pins let go,
// and the debug port, which is always there, answers by itself.
static void set_practice(uint8_t protocol) {
    static uint8_t now;
    if (protocol == now) return;
    now = protocol;
    put(PRAC_OFF, true);
    I2C1_CR1 = 0;
    mode(PRAC_SCL, MODE_ANALOG);
    mode(PRAC_SDA, MODE_ANALOG);
    if (protocol == LIGHT_I2C) {
        GPIO_OTYPER(PRAC_SCL.port) |= BIT(PRAC_SCL.pin) | BIT(PRAC_SDA.pin);     // open drain
        alternate(PRAC_SCL, 6);
        alternate(PRAC_SDA, 6);
        I2C1_CR1 = BIT(0) | BIT(1) | BIT(2) | BIT(3) | BIT(5);                   // on, with TXIS, RXNE, ADDR and STOP interrupts
    }
    if (protocol) put(PRAC_OFF, false);
}

static void i2c_interrupt(void) {
    uint32_t isr = I2C1_ISR;
    if (isr & BIT(2)) practice_write(&practice, (uint8_t)I2C1_RXDR);             // before ADDR, which may be a repeated start
    if (isr & BIT(3)) {
        practice_begin(&practice, isr & BIT(16));
        if (isr & BIT(16)) I2C1_ISR = BIT(0);                                    // drop a byte left from the last read
        I2C1_ICR = BIT(3);
    }
    else if (isr & BIT(1)) I2C1_TXDR = practice_read(&practice, (lights_t){shown.protocol, shown.state});
    if (isr & BIT(5)) I2C1_ICR = BIT(5);
}

static void show_row(void) {
    static int row;
    put(row_gate[row], false);
    row = (row + 1) % PANEL_ROWS;
    uint8_t on = panel_row(&panel, row);
    for (int c = 0; c < 8; c++) put(column[c], on >> c & 1);
    put(row_gate[row], true);
}

static void tick(void) { milliseconds++; }

static void setup(void) {
    FLASH_ACR = (FLASH_ACR & ~7u) | 1;                    // one wait state above 24 MHz
    while ((FLASH_ACR & 7) != 1) {}
    RCC_CR &= ~(7u << 11);                                // HSI48 undivided
    RCC_IOPENR |= BIT(0) | BIT(1) | BIT(2) | BIT(3);
    RCC_APBENR1 |= BIT(17) | BIT(21);
    (void)RCC_APBENR1;

    for (int c = 0; c < 8; c++) put(column[c], false), mode(column[c], MODE_OUTPUT);
    for (int r = 0; r < PANEL_ROWS; r++) put(row_gate[r], false), mode(row_gate[r], MODE_OUTPUT);
    put(PRAC_OFF, true);
    mode(PRAC_OFF, MODE_OUTPUT);

    for (int i = 0; i < PANEL_LINES; i++) {
        pin_t p = watched[i];
        mode(p, MODE_INPUT);
        if (i >= 12) pull(p, 2);                          // UO4-UO7 have no pull-down on the board, so an empty slot would float
        EXTI_EXTICR(p.pin) = (EXTI_EXTICR(p.pin) & ~(0xFFu << 8 * (p.pin % 4))) | (uint32_t)p.port << 8 * (p.pin % 4);
    }
    EXTI_RTSR1 = EXTI_FTSR1 = EXTI_IMR1 = 0xFFFF;         // pending bits need the mask (RM0490 p265). The NVIC leaves the interrupt off

    pull(watched[11], 1);                                 // UO3 is also the serial input: high is idle when the slot is empty
    alternate(watched[11], 1);
    USART2_BRR = (CLOCK_HZ + LIGHT_BAUD / 2) / LIGHT_BAUD;
    USART2_CR1 = BIT(0) | BIT(2);                         // receiver only

    I2C1_TIMINGR = 0x10950000;                            // set-up 417 ns, hold 208 ns, for a target up to 400 kHz
    I2C1_OAR1 = BIT(15) | PRACTICE_ADDRESS << 1;
    SCB_SHPR3 = 3u << 30;                                 // the tick gives way to I2C
    NVIC_ISER = BIT(I2C1_IRQ);
    SYST_RVR = CLOCK_HZ / 1000 - 1;
    SYST_CVR = 0;
    SYST_CSR = 7;
}

_Noreturn static void run(void) {
    setup();
    panel_init(&panel);
    panel.allow_practice = practice_guarded(FLASH_OPTR);  // the options as loaded at the last power-on reset
    uint32_t last = 0;
    for (;;) {
        uint32_t status = USART2_ISR;
        if (status & (BIT(1) | BIT(2) | BIT(3))) {        // framing, noise or overrun
            USART2_ICR = BIT(1) | BIT(2) | BIT(3);
            (void)USART2_RDR;
            panel_break(&panel);
        } else if (status & BIT(5)) {
            panel_byte(&panel, (uint8_t)USART2_RDR);
            shown.protocol = panel.shown.protocol, shown.state = panel.shown.state;
            set_practice(panel.practice);
        }
        if (milliseconds == last) continue;
        last = milliseconds;
        uint32_t edges = EXTI_RPR1 | EXTI_FPR1;
        EXTI_RPR1 = edges, EXTI_FPR1 = edges;             // writing 1 clears
        uint16_t level = 0, changed = 0;
        for (int i = 0; i < PANEL_LINES; i++) {
            level |= (uint16_t)(get(watched[i]) << i);
            changed |= (uint16_t)((edges >> watched[i].pin & 1) << i);
        }
        panel_tick(&panel, level, changed);
        show_row();
    }
}

extern uint32_t data_start, data_end, data_load, bss_start, bss_end, stack_top;

void reset(void);
void reset(void) {
    uint32_t *from = &data_load;
    for (uint32_t *to = &data_start; to < &data_end;) *to++ = *from++;
    for (uint32_t *to = &bss_start; to < &bss_end;) *to++ = 0;
    run();
}

static void stuck(void) {                                 // a fault: go dark and leave the lines
    for (int r = 0; r < PANEL_ROWS; r++) put(row_gate[r], false);
    put(PRAC_OFF, true);
    for (;;) {}
}

void *memset(void *to, int value, size_t n) {
    for (uint8_t *p = to; n--;) *p++ = (uint8_t)value;
    return to;
}
void *memcpy(void *restrict to, const void *restrict from, size_t n) {
    const uint8_t *f = from;
    for (uint8_t *p = to; n--;) *p++ = *f++;
    return to;
}
void *memmove(void *to, const void *from, size_t n) {
    uint8_t *t = to;
    const uint8_t *f = from;
    if (t < f) while (n--) *t++ = *f++;
    else while (n--) t[n] = f[n];
    return to;
}

typedef void (*vector_t)(void);
__attribute__((section(".vectors"), used)) static const vector_t vectors[16 + 32] = {
    [0] = (vector_t)&stack_top, [1] = reset, [2] = stuck, [3] = stuck, [11] = stuck, [14] = stuck, [15] = tick, [16 + I2C1_IRQ] = i2c_interrupt};
