// core/io.h on the RP2350B. Compiled only: there is no board to run it on yet.
#include "io_rp2350.h"

#include "hardware/adc.h"
#include "hardware/clocks.h"
#include "hardware/dma.h"
#include "hardware/flash.h"
#include "hardware/gpio.h"
#include "hardware/pio.h"
#include "hardware/uart.h"
#include "hardware/watchdog.h"
#include "pico/stdlib.h"

#include "../core/io.h"
#include "../core/light_frame.h"
#include "../core/pins.h"

#define STROBE (PIN_UIO7_MON - PIN_UO0_MON)   // counted from the first input pin, UO0_MON

static volatile uint8_t captured[CAPTURE_TRANSFERS];   // DMA writes this buffer while the CPU reads the completed prefix
static int capture_dma;
static uint capture_program;

// A PIO state machine reads the byte one system clock after it sees the strobe, and DMA stores it. The strobe lasts one
// emulator clock, at least 3 system clocks, and the byte must stay until it ends.
static const uint16_t CAPTURE_CODE[] = {0x20A0 | STROBE, 0x4008, 0x2020 | STROBE};   // wait 1 pin; in pins, 8; wait 0 pin
static const pio_program_t CAPTURE = {.instructions = CAPTURE_CODE, .length = 3, .origin = -1};

static void capture_setup(void) {
    pio_sm_claim(pio0, 0);
    capture_program = (uint)pio_add_program(pio0, &CAPTURE);
    capture_dma = dma_claim_unused_channel(true);
}

void io_capture_stop(void) {
    pio_sm_set_enabled(pio0, 0, false);
    while (!pio_sm_is_rx_fifo_empty(pio0, 0) && dma_channel_is_busy((uint)capture_dma)) tight_loop_contents();
}

void io_capture_start(void) {
    pio_sm_set_enabled(pio0, 0, false);
    dma_channel_abort((uint)capture_dma);
    pio_sm_config c = pio_get_default_sm_config();
    sm_config_set_wrap(&c, capture_program, capture_program + CAPTURE.length - 1);
    sm_config_set_in_pins(&c, PIN_UO0_MON);
    sm_config_set_in_shift(&c, false, true, 8);
    pio_sm_init(pio0, 0, capture_program, &c);   // also empties the FIFO
    dma_channel_config d = dma_channel_get_default_config((uint)capture_dma);
    channel_config_set_transfer_data_size(&d, DMA_SIZE_8);
    channel_config_set_read_increment(&d, false);
    channel_config_set_write_increment(&d, true);
    channel_config_set_dreq(&d, pio_get_dreq(pio0, 0, false));
    dma_channel_configure((uint)capture_dma, &d, captured, &pio0->rxf[0], CAPTURE_TRANSFERS, true);
    pio_sm_set_enabled(pio0, 0, true);
}

int io_capture_remaining(void) {
    return (int)(dma_channel_hw_addr((uint)capture_dma)->transfer_count & DMA_CH0_TRANS_COUNT_COUNT_BITS);
}

uint8_t io_capture_byte(int index) { return captured[index]; }

// GPIO3 can be UART0's receiver. The capture state machine reads the pin all the same, whatever its function
void io_light_listen(bool on) {
    if (on) {
        gpio_set_function(PIN_UO3_MON, GPIO_FUNC_UART_AUX);
        while (uart_is_readable(uart0)) (void)uart_get_hw(uart0)->dr;
    } else gpio_set_function(PIN_UO3_MON, GPIO_FUNC_SIO);
}

int io_light_byte(void) {
    if (!uart_is_readable(uart0)) return LIGHT_NO_BYTE;
    uint32_t dr = uart_get_hw(uart0)->dr;
    return dr & (UART_UARTDR_FE_BITS | UART_UARTDR_BE_BITS | UART_UARTDR_OE_BITS) ? LIGHT_BAD_BYTE : (int)(dr & 0xFF);
}

// The edge bits stay set until they are cleared, so a pulse between two calls is not missed. No interrupt is enabled
uint16_t io_monitor_changed(void) {
    uint16_t changed = 0;
    for (int p = PIN_UO0_MON; p <= PIN_UIO7_MON; p++) {
        uint32_t edges = (GPIO_IRQ_EDGE_FALL | GPIO_IRQ_EDGE_RISE) << (4 * (p % 8));
        uint32_t seen = io_bank0_hw->intr[p / 8] & edges;
        if (seen) changed |= (uint16_t)(1u << p);
        io_bank0_hw->intr[p / 8] = seen;          // clear only what was read: a later edge waits for the next call
    }
    return changed;
}

void io_setup(void) {
    for (int p = 0; p < PIN_COUNT; p++) {
        if (p == PIN_VT_SENSE) continue;
        gpio_init(p);            // an input, set low if it becomes an output
        gpio_disable_pulls(p);   // the board has its own resistors. The internal pull-downs are faulty (RP2350-E9)
    }
    capture_setup();
    uart_init(uart0, LIGHT_BAUD);
    uart_set_format(uart0, 8, 1, UART_PARITY_NONE);
    gpio_set_drive_strength(PIN_UO3_MON, GPIO_DRIVE_STRENGTH_8MA);   // it may drive 470 ohm against the emulator's 0
    adc_init();
    adc_gpio_init(PIN_VT_SENSE);
    adc_select_input(PIN_VT_SENSE - ADC_BASE_PIN);
}

void io_put(int pin, bool high) { gpio_put(pin, high); }
void io_dir(int pin, bool output) { gpio_set_dir(pin, output); }
bool io_get(int pin) { return gpio_get(pin); }
uint16_t io_read_vt(void) { return adc_read(); }
void io_wait_us(uint32_t us) { busy_wait_us(us); }
uint32_t io_micros(void) { return time_us_32(); }

// The sensing bus (docs/i2c-pullups.md): GPIO31 is SCL and GPIO35 SDA, open-drain with 4.7 kohm to 3.3 V on the board. Compiled
// only. 100 kHz. A pin is low when it drives 0 and released when it is an input. A line that does not rise fails the transaction
#define I2C_HALF_US 5
#define I2C_RISE_US 50
#define I2C_TRANSFER_US 1500    // five bytes take 550 us. Stretching every bit by less than I2C_RISE_US must not add up past this

static uint32_t i2c_begun;

static void i2c_release(int pin) { gpio_set_dir(pin, false); }
static void i2c_low(int pin) { gpio_put(pin, false); gpio_set_dir(pin, true); }

static bool i2c_clock_up(void) {   // SCL released: wait for a slave that holds it low (clock stretching)
    i2c_release(PIN_I2C_SCL);
    for (int us = 0; !gpio_get(PIN_I2C_SCL); us++)
        if (us >= I2C_RISE_US || time_us_32() - i2c_begun >= I2C_TRANSFER_US) return false;
        else busy_wait_us(1);
    return true;
}

static bool i2c_start(void) {
    i2c_release(PIN_I2C_SDA);
    if (!i2c_clock_up()) return false;
    busy_wait_us(I2C_HALF_US);
    if (!gpio_get(PIN_I2C_SDA)) return false;   // someone holds SDA low
    i2c_low(PIN_I2C_SDA);
    busy_wait_us(I2C_HALF_US);
    i2c_low(PIN_I2C_SCL);
    return true;
}

static void i2c_stop(void) {
    i2c_low(PIN_I2C_SDA);
    busy_wait_us(I2C_HALF_US);
    i2c_release(PIN_I2C_SCL);
    busy_wait_us(I2C_HALF_US);
    i2c_release(PIN_I2C_SDA);
    busy_wait_us(I2C_HALF_US);
}

// Eight bits, most significant first, then the ninth clock reads the acknowledge
static bool i2c_send(uint8_t value, bool *ack) {
    for (int i = 7; i >= 0; i--) {
        if (value >> i & 1) i2c_release(PIN_I2C_SDA); else i2c_low(PIN_I2C_SDA);
        busy_wait_us(I2C_HALF_US);
        if (!i2c_clock_up()) return false;
        busy_wait_us(I2C_HALF_US);
        if (value >> i & 1 && !gpio_get(PIN_I2C_SDA)) return false;   // a slave pulls against a 1
        i2c_low(PIN_I2C_SCL);
    }
    i2c_release(PIN_I2C_SDA);
    busy_wait_us(I2C_HALF_US);
    if (!i2c_clock_up()) return false;
    busy_wait_us(I2C_HALF_US);
    *ack = !gpio_get(PIN_I2C_SDA);
    i2c_low(PIN_I2C_SCL);
    busy_wait_us(I2C_HALF_US);
    return true;
}

static bool i2c_take(uint8_t *value, bool ack) {
    uint8_t v = 0;
    i2c_release(PIN_I2C_SDA);
    for (int i = 7; i >= 0; i--) {
        busy_wait_us(I2C_HALF_US);
        if (!i2c_clock_up()) return false;
        busy_wait_us(I2C_HALF_US);
        v = (uint8_t)(v | gpio_get(PIN_I2C_SDA) << i);
        i2c_low(PIN_I2C_SCL);
    }
    if (ack) i2c_low(PIN_I2C_SDA);
    busy_wait_us(I2C_HALF_US);
    if (!i2c_clock_up()) return false;
    busy_wait_us(I2C_HALF_US);
    i2c_low(PIN_I2C_SCL);
    busy_wait_us(I2C_HALF_US);
    i2c_release(PIN_I2C_SDA);
    *value = v;
    return true;
}

bool io_i2c_write(uint8_t address, const uint8_t *data, int count) {
    bool ack;
    i2c_begun = time_us_32();
    if (!i2c_start()) return i2c_stop(), false;
    if (!i2c_send(address << 1, &ack) || !ack) return i2c_stop(), false;
    for (int i = 0; i < count; i++)
        if (!i2c_send(data[i], &ack) || !ack) return i2c_stop(), false;
    i2c_stop();
    return true;
}

bool io_i2c_read(uint8_t address, uint8_t reg, uint8_t *data, int count) {
    bool ack;
    i2c_begun = time_us_32();
    if (!i2c_start()) return i2c_stop(), false;
    if (!i2c_send(address << 1, &ack) || !ack || !i2c_send(reg, &ack) || !ack) return i2c_stop(), false;
    i2c_release(PIN_I2C_SCL);   // a repeated start
    busy_wait_us(I2C_HALF_US);
    if (!i2c_start() || !i2c_send((uint8_t)(address << 1 | 1), &ack) || !ack) return i2c_stop(), false;
    for (int i = 0; i < count; i++)
        if (!i2c_take(&data[i], i < count - 1)) return i2c_stop(), false;
    i2c_stop();
    return true;
}

// The last sector of the flash. Nothing writes it yet, so a board without the bench calibration refuses I2C. sense.c checks the record
const sense_cal_t *io_sense_calibration(void) { return (const sense_cal_t *)(XIP_BASE + PICO_FLASH_SIZE_BYTES - FLASH_SECTOR_SIZE); }

void io_watchdog(uint32_t ms) {
    if (ms) watchdog_enable(ms, true);
    else watchdog_disable();
}

// C_CLK is GPIO21, which is clock output 0. Its enable bit starts and stops it without a short pulse, so the pin is
// handed over while the output is stopped. DC50 gives a 50% duty cycle for the odd dividers.
void io_clock_start(int divider) {
    clock_hw_t *out = &clocks_hw->clk[clk_gpout0];
    out->ctrl = CLOCKS_CLK_GPOUT0_CTRL_AUXSRC_VALUE_CLK_SYS << CLOCKS_CLK_GPOUT0_CTRL_AUXSRC_LSB | CLOCKS_CLK_GPOUT0_CTRL_DC50_BITS;
    out->div = (uint32_t)divider << CLOCKS_CLK_GPOUT0_DIV_INT_LSB;
    gpio_set_function(PIN_C_CLK, GPIO_FUNC_GPCK);
    hw_set_bits(&out->ctrl, CLOCKS_CLK_GPOUT0_CTRL_ENABLE_BITS);
}

void io_clock_stop(void) {
    clock_hw_t *out = &clocks_hw->clk[clk_gpout0];
    hw_clear_bits(&out->ctrl, CLOCKS_CLK_GPOUT0_CTRL_ENABLE_BITS);
    while (out->ctrl & CLOCKS_CLK_GPOUT0_CTRL_ENABLED_BITS) tight_loop_contents();
    gpio_put(PIN_C_CLK, false);
    gpio_set_dir(PIN_C_CLK, true);
    gpio_set_function(PIN_C_CLK, GPIO_FUNC_SIO);
}
