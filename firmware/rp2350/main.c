// Takes commands over USB and watches the running program.
#include "hardware/clocks.h"
#include "pico/stdlib.h"

#include "pico/stdio_usb.h"
#include "tusb.h"

#include "../core/link.h"
#include "../core/pins.h"
#include "../core/session.h"
#include "io_rp2350.h"

size_t link_write(const char *data, size_t len) {
    size_t written = tud_cdc_write(data, len);
    tud_cdc_write_flush();   // submits available bytes to the endpoint, without waiting for the host
    return written;
}

int main(void) {
    io_setup();
    session_init();
    hard_assert(clock_get_hz(clk_sys) == 150 * MHZ);   // every divider in session.c assumes this
    stdio_init_all();
    bool open = false;
    for (;;) {
        tud_task_ext(0, false);
        bool connected = stdio_usb_connected();
        if (connected != open) {
            open = connected;
            if (!open) {
                tud_cdc_write_clear();
                tud_cdc_read_flush();
            }
            link_reset();   // the computer has gone, or is a new one: nothing may be left running
        }
        link_poll();
        if (open && link_ready()) {
            int c = tud_cdc_read_char();
            if (c >= 0) link_receive((char)c);
        }
        gpio_put(PIN_LED_STATUS, session_running_divider() || (time_us_32() >> 19) & 1);   // blinks when idle
    }
}
