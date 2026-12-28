// The firmware and the simulated board behind a virtual serial port, for test_host.py. Prints the port's name, then
// takes test controls on standard input: "vt <volts>" changes the target, "unplug" is the computer going
// away, "off?" asks whether every output is off. "target <name>" and "peek <address>" are for test_targets.py.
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

void link_send(const char *text) {
    if (write(port, text, strlen(text)) < 0) perror("write");
}

int main(void) {
    port = posix_openpt(O_RDWR | O_NOCTTY);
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
        struct pollfd fds[2] = {{port, POLLIN, 0}, {0, POLLIN, 0}};
        poll(fds, 2, 1);
        char buf[512], name[16];
        unsigned address;
        if (fds[0].revents & POLLIN) {
            ssize_t n = read(port, buf, sizeof buf);
            for (ssize_t i = 0; i < n; i++) link_receive(buf[i]);
        }
        if (fds[1].revents) {
            if (!fgets(buf, sizeof buf, stdin)) return violations != 0;
            if (sscanf(buf, "vt %lf", &faults.vt) == 1) printf("set\n");
            else if (strcmp(buf, "unplug\n") == 0) link_reset(), printf("reset\n");   // what rp2350/main.c does
            else if (sscanf(buf, "target %15s", name) == 1) printf("%d\n", emulator_target(name));
            else if (sscanf(buf, "peek %x", &address) == 1) printf("%x\n", emulator_peek(address));
            else printf("%d\n", board_all_off());
            fflush(stdout);
        }
        io_wait_us(1000);
        board_clock(2000);
        link_poll();
    }
}
