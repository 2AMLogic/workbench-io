// The firmware and the simulated board behind a virtual serial port, for test_host.py. Prints the port's name, then
// takes test controls on standard input: "vt <volts>" changes the target, "unplug" is the computer going away,
// "off?" asks whether every output is off, "flip <bit>" corrupts that bit of each load (-1 for none), "trigin <0|1>" drives the trigger input. For test_targets.py: "target <name>" and "peek <address> [<count>]" look
// at the simulated target, "bank <engine> <address>" reads what an engine's
// bank took in the last load (simple model only), "wiring <ok|reversed|swapped>" breaks the board's wiring, "slow <n>" makes the emulator's
// clock n times slower than the firmware set it, "divider?" reads the programmed divider, and "cycles <n>" runs the clock.
// "pins?" shows its outputs and the lines fought over, "trace" shows its outputs over time, and "send <byte>" makes the target transmit.
// "light <byte>" puts a byte on the light line and "lights?" shows what the light microcontroller received, "row?" its
// protocol and result lights, "bor <0|1>" whether its brown-out reset option is set, and "buffers?" how many of the
// connector's buffers, switches and pull-ups are on.
// "trace <file>" records the I2C or SWD connector wires and result strobes for software/mockup/record.py.
// The I2C branch (docs/i2c-pullups.md): "pulls <scl ohms> <sda ohms>" is what the target pulls each line to its supply with (-1 for none),
// "stuck <scl 0|1> <sda 0|1>" shorts lines at the connector, "leak <scl A> <sda A>" adds current into the sense nodes, "sense 1" breaks
// the sensing bus, "q 1" keeps the qualification latch from setting, "adcgain <x>" scales the ADC, and "pulls?" answers
// "<scl setting> <sda setting> <qualified> <requests hex>" with the settings as 0 off, 1 weak, 2 strong.
#define _XOPEN_SOURCE 600
#define _DARWIN_C_SOURCE
#define _DEFAULT_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <termios.h>
#include <unistd.h>

#include "../core/io.h"
#include "../core/link.h"
#include "../core/session.h"
#include "board_model.h"

static int port;
static int tx_budget = -1;   // -1 for normal USB, otherwise how many more bytes the host will accept

size_t link_write(const char *data, size_t len) {
    if (tx_budget >= 0 && len > (size_t)tx_budget) len = (size_t)tx_budget;
    if (!len) return 0;
    ssize_t n = write(port, data, len);
    if (n < 0) {
        if (errno != EAGAIN && errno != EWOULDBLOCK) perror("write");
        return 0;
    }
    if (tx_budget >= 0) tx_budget -= (int)n;
    return (size_t)n;
}

int main(void) {
    port = posix_openpt(O_RDWR | O_NOCTTY | O_NONBLOCK);
    if (port < 0 || grantpt(port) || unlockpt(port)) return perror("pty"), 1;
    int keep = open(ptsname(port), O_RDWR | O_NOCTTY);   // keeps the port alive between clients
    struct termios raw;
    tcgetattr(keep, &raw);
    cfmakeraw(&raw);
    tcsetattr(keep, TCSANOW, &raw);
    board_reset();
    session_init();
    printf("%s\n", ptsname(port));
    fflush(stdout);
    for (;;) {
        struct pollfd fds[2] = {{port, link_ready() ? POLLIN : 0, 0}, {0, POLLIN, 0}};
        poll(fds, 2, 1);
        char buf[1200], name[16];
        unsigned address;
        if (fds[0].revents & POLLIN) {
            char c;
            for (int i = 0; i < 64 && link_ready() && read(port, &c, 1) == 1; i++) link_receive(c);
        }
        if (fds[1].revents) {
            if (!fgets(buf, sizeof buf, stdin)) return violations != 0;
            int n, count = 1;
            unsigned byte;
            if (sscanf(buf, "vt %lf", &faults.vt) == 1) printf("set\n");
            else if (sscanf(buf, "flip %d", &n) == 1) faults.flip_bit = n, printf("set\n");
            else if (sscanf(buf, "trigin %d", &n) == 1) faults.trigger_in = n != 0, printf("set\n");
            else if (sscanf(buf, "bank %d %x", &n, &address) == 2)
                printf("%d\n", n >= 0 && n < 4 && address < 256 ? emulator_loaded(n, (int)address) : -1);
            else if (sscanf(buf, "target %15s", name) == 1) printf("%d\n", emulator_target(name));
            else if (sscanf(buf, "peek %x %d", &address, &count) >= 1) {
                if (count < 1 || count > 256) count = 1;
                for (int i = 0; i < count; i++) printf(i ? " %x" : "%x", emulator_peek(address + (unsigned)i));
                printf("\n");
            } else if (sscanf(buf, "wiring %15s", name) == 1) {
                int w = !strcmp(name, "ok") ? WIRING_OK : !strcmp(name, "reversed") ? WIRING_REVERSED : !strcmp(name, "swapped") ? WIRING_SWAPPED : -1;
                if (w >= 0) faults.wiring = w;
                printf("%d\n", w >= 0);
            } else if (sscanf(buf, "slow %d", &n) == 1) faults.slow_clock = n < 1 ? 1 : n, printf("set\n");
            else if (sscanf(buf, "cycles %d", &n) == 1) board_clock(n < 0 ? 0 : n), printf("%d\n", board_cycles());
            else if (strcmp(buf, "divider?\n") == 0) printf("%d\n", clock_divider);
            else if (sscanf(buf, "send %x", &byte) == 1) printf("%d\n", emulator_send((uint8_t)byte));
            else if (sscanf(buf, "light %x", &byte) == 1) board_light_byte((uint8_t)byte), printf("sent\n");   // from the emulator, on UO3
            else if (strcmp(buf, "lights?\n") == 0) printf("%x %x %d\n", board_lights().protocol, board_lights().state, board_practice());
            else if (strcmp(buf, "row?\n") == 0) printf("%x\n", board_light_row());
            else if (sscanf(buf, "bor %d", &n) == 1) faults.bor_unset = !n, printf("set\n");
            else if (strcmp(buf, "buffers?\n") == 0) {
                board_buffers_t b;
                board_buffers(&b);
                int on = b.two_way + b.pull_up[0] + b.pull_up[1];
                for (int i = 0; i < BOARD_LINES; i++) on += b.send[i] + b.receive[i];
                printf("%d\n", on);
            }
            else if (strcmp(buf, "pins?\n") == 0) printf("%x %x %x\n", emulator_uo(), emulator_uio(), emulator_contention());
            else if (strcmp(buf, "trace\n") == 0 || strcmp(buf, "trace") == 0) {
                printf("%d", board_cycles());
                for (int i = 0; i < board_trace_len(); i++) {
                    uint32_t e = board_trace(i);
                    printf(" %x:%x:%x", e >> 16, e >> 8 & 0xFF, e & 0xFF);
                }
                printf("\n");
            } else if (!strncmp(buf, "trace ", 6)) {        // the rest of the line is the path, spaces included
                char *end = strchr(buf, '\n');
                if (end) *end = 0;
                else for (int c; (c = getchar()) != '\n' && c != EOF;) {}
                printf("%d\n", end && buf[6] ? emulator_trace(buf + 6) : 0);
            } else if (sscanf(buf, "tx %d", &tx_budget) == 1) printf("set\n");
            else if (strcmp(buf, "tx?\n") == 0) printf("%d\n", tx_budget);
            else if (sscanf(buf, "strobes %d", &n) == 1) {
                for (int i = 0; i < n; i++) board_strobe((uint8_t)i);
                printf("sent\n");
            } else if (strcmp(buf, "an?\n") == 0) printf("%d %d\n", board_analog_mv(1), board_analog_mv(2));   // -1 is disconnected
            else if (strcmp(buf, "trig?\n") == 0) printf("%d %d\n", board_trigger_out(), board_trigger_in());
            else if (sscanf(buf, "pulls %lf %lf", &faults.ext_scl, &faults.ext_sda) == 2) printf("set\n");
            else if (sscanf(buf, "stuck %d %d", &n, &count) == 2) faults.stuck_scl = n != 0, faults.stuck_sda = count != 0, printf("set\n");
            else if (sscanf(buf, "leak %lf %lf", &faults.leak_scl, &faults.leak_sda) == 2) printf("set\n");
            else if (sscanf(buf, "sense %d", &n) == 1) faults.sense_broken = n != 0, printf("set\n");
            else if (sscanf(buf, "q %d", &n) == 1) faults.q_broken = n != 0, printf("set\n");
            else if (strcmp(buf, "line?\n") == 0) printf("%d %d\n", emulator_line(2), emulator_line(3));   // SCL and SDA at the connector
            else if (sscanf(buf, "cal %d %d", &faults.cal, &faults.cal_ppm) == 2) printf("set\n");
            else if (sscanf(buf, "adcgain %lf", &faults.adc_gain) == 1) printf("set\n");
            else if (strcmp(buf, "pulls?\n") == 0) printf("%d %d %d %x\n", session_pull(false), session_pull(true), board_qualified(), board_requests());
            else if (strcmp(buf, "unplug\n") == 0) link_reset(), printf("reset\n");   // what rp2350/main.c does
            else printf("%d\n", board_all_off());
            fflush(stdout);
        }
        io_wait_us(1000);
        board_clock(2000);
        link_poll();
    }
}
