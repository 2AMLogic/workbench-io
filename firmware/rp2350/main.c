// Takes commands over USB and watches the running program.
#include <stdio.h>

#include "hardware/clocks.h"
#include "pico/stdlib.h"

#include "pico/stdio_usb.h"

#include "../core/link.h"
#include "../core/pins.h"
#include "../core/session.h"
#include "io_rp2350.h"

void link_send(const char *text) {
    fputs(text, stdout);
    fflush(stdout);
}

int main(void) {
    io_setup();
    session_init();
    hard_assert(clock_get_hz(clk_sys) == 150 * MHZ);   // every divider in session.c assumes this
    stdio_init_all();
    bool open = false;
    for (;;) {
        link_poll();
        if (stdio_usb_connected() != open) {
            open = !open;
            link_reset();   // the computer has gone, or is a new one: nothing may be left running
        }
        for (int c; open && (c = getchar_timeout_us(0)) >= 0;) link_receive((char)c);
        gpio_put(PIN_LED_STATUS, session_running_divider() || (time_us_32() >> 19) & 1);   // blinks when idle
    }
}
