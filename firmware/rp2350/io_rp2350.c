// core/io.h on the RP2350B. Compiled only: there is no board to run it on yet.
#include "io_rp2350.h"

#include "hardware/adc.h"
#include "hardware/clocks.h"
#include "hardware/gpio.h"
#include "pico/stdlib.h"

#include "../core/io.h"
#include "../core/pins.h"

void io_setup(void) {
    for (int p = 0; p < PIN_COUNT; p++) {
        if (p == PIN_VT_SENSE) continue;
        gpio_init(p);            // an input, set low if it becomes an output
        gpio_disable_pulls(p);   // the board has its own resistors. The internal pull-downs are faulty (RP2350-E9)
    }
    adc_init();
    adc_gpio_init(PIN_VT_SENSE);
    adc_select_input(PIN_VT_SENSE - ADC_BASE_PIN);
}

void io_put(int pin, bool high) { gpio_put(pin, high); }
void io_dir(int pin, bool output) { gpio_set_dir(pin, output); }
bool io_get(int pin) { return gpio_get(pin); }
uint16_t io_read_vt(void) { return adc_read(); }
void io_wait_us(uint32_t us) { busy_wait_us(us); }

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
