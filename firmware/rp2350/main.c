// Puts the board in its safe state and watches it. There is no link to the computer yet, so nothing starts a session.
#include "hardware/clocks.h"
#include "pico/stdlib.h"

#include "../core/pins.h"
#include "../core/session.h"
#include "io_rp2350.h"

int main(void) {
    io_setup();
    session_init();
    hard_assert(clock_get_hz(clk_sys) == 150 * MHZ);   // every divider in session.c assumes this
    for (uint32_t n = 0;; n++) {
        session_poll();
        gpio_put(PIN_LED_STATUS, (n / 500) % 2);
        sleep_ms(1);
    }
}
