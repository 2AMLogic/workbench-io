// The firmware and the simulated board behind a virtual serial port, for test_host.py. Prints the port's name, then
// takes test controls on standard input: "vt <volts>" changes the target, "unplug" is the computer going
// away, "off?" asks whether every output is off. "target <name>" and "peek <address>" are for test_targets.py, and "trace <file>" is
// for software/mockup/record.py.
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
            int n;
            if (sscanf(buf, "vt %lf", &faults.vt) == 1) printf("set\n");
            else if (sscanf(buf, "target %15s", name) == 1) printf("%d\n", emulator_target(name));
            else if (sscanf(buf, "peek %x", &address) == 1) printf("%x\n", emulator_peek(address));
            else if (!strcmp(buf, "trace\n") || !strcmp(buf, "trace")) printf("0\n");
            else if (!strncmp(buf, "trace ", 6)) {        // the rest of the line is the path, spaces included
                char *end = strchr(buf, '\n');
                if (end) *end = 0;
                else for (int c; (c = getchar()) != '\n' && c != EOF;) {}
                printf("%d\n", end && buf[6] ? emulator_trace(buf + 6) : 0);
            }
            else if (sscanf(buf, "tx %d", &tx_budget) == 1) printf("set\n");
            else if (strcmp(buf, "tx?\n") == 0) printf("%d\n", tx_budget);
            else if (sscanf(buf, "strobes %d", &n) == 1) {
                for (int i = 0; i < n; i++) board_strobe((uint8_t)i);
                printf("sent\n");
            } else if (strcmp(buf, "unplug\n") == 0) link_reset(), printf("reset\n");   // what rp2350/main.c does
            else printf("%d\n", board_all_off());
            fflush(stdout);
        }
        io_wait_us(1000);
        board_clock(2000);
        link_poll();
    }
}
