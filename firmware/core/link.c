#include "link.h"

#include <stdio.h>
#include <string.h>

#include "io.h"
#include "session.h"

#define LINE_MAX_CHARS 1100   // "run uart " and 256 words of 4 digits fit

static const char *const BUS_NAME[BUS_COUNT] = {
    [BUS_SPI] = "spi", [BUS_JTAG] = "jtag", [BUS_SWD] = "swd", [BUS_I2C] = "i2c", [BUS_UART] = "uart"};
static const char *const RESULT_NAME[] = {
    [SESSION_OK] = "ok", [SESSION_BAD_REQUEST] = "bad_request", [SESSION_LOAD_FAILED] = "load_failed",
    [SESSION_NO_TARGET] = "no_target", [SESSION_NOT_ARMED] = "not_armed", [SESSION_FAULT] = "fault",
    [SESSION_VT_CHANGED] = "voltage_changed", [SESSION_STOPPED] = "stopped"};

static char line[LINE_MAX_CHARS + 1];
static int used;
static bool too_long;
static bus_t bus;
static session_result_t why = SESSION_STOPPED;   // why nothing is running

static void send_status(void) {
    char out[120];
    unsigned long mv = session_vt_mv();
    int divider = session_running_divider();
    if (divider) snprintf(out, sizeof out, "ok state=running bus=%s clock_khz=%d vt_mv=%lu\n", BUS_NAME[bus], 150000 / divider, mv);
    else snprintf(out, sizeof out, "ok state=stopped reason=%s vt_mv=%lu\n", RESULT_NAME[why], mv);
    link_send(out);
}

static void send_error(const char *name) {
    char out[60];
    snprintf(out, sizeof out, "error %s\n", name);
    link_send(out);
}

static int hex_digit(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

// "<bus> <program>", four hex digits for each word. A command that cannot be read leaves a running program alone.
static void run(const char *args) {
    static uint16_t program[PROGRAM_WORDS];
    int b = 0;
    size_t name = strcspn(args, " ");
    while (b < BUS_COUNT && (strlen(BUS_NAME[b]) != name || strncmp(args, BUS_NAME[b], name) != 0)) b++;
    if (b == BUS_COUNT) return send_error("unknown_bus");
    const char *hex = args + name + (args[name] == ' ');
    size_t digits = strlen(hex);
    if (digits == 0 || digits % 4 || digits > PROGRAM_WORDS * 4) return send_error("bad_program");
    for (size_t i = 0; i < digits; i++) {
        int d = hex_digit(hex[i]);
        if (d < 0) return send_error("bad_program");
        program[i / 4] = (uint16_t)(program[i / 4] << 4) | (uint16_t)d;
    }
    bus = (bus_t)b;
    session_result_t r = session_start(bus, program, (int)(digits / 4));
    if (r == SESSION_OK) return send_status();
    why = r;
    send_error(RESULT_NAME[r]);
}

static void send_result(void) {
    char out[80];
    int count = io_capture_count();
    snprintf(out, sizeof out, "ok count=%d full=%d bytes=", count, count == CAPTURE_MAX);
    link_send(out);
    for (int i = 0; i < count;) {
        int n = 0;
        for (; i < count && n < 64; i++) n += snprintf(out + n, sizeof out - (size_t)n, "%02x", io_capture_byte(i));
        link_send(out);
    }
    link_send("\n");
}

static void command(void) {
    if (strcmp(line, "info") == 0) link_send("ok device=workbench-io protocol=1 buses=spi,jtag,swd,i2c,uart max_words=256\n");
    else if (strcmp(line, "status") == 0) send_status();
    else if (strcmp(line, "result") == 0) send_result();
    else if (strcmp(line, "stop") == 0) {
        session_stop();
        why = SESSION_STOPPED;
        send_status();
    } else if (strncmp(line, "run ", 4) == 0) run(line + 4);
    else send_error("unknown_command");
}

void link_receive(char c) {
    if (c == '\r') return;
    if (c != '\n') {
        if (used < LINE_MAX_CHARS) line[used++] = c;
        else too_long = true;
        return;
    }
    line[used] = 0;
    if (too_long || strlen(line) != (size_t)used) send_error("bad_line");
    else if (used) command();
    used = 0;
    too_long = false;
}

void link_poll(void) {
    session_result_t r = session_poll();
    if (r != SESSION_OK && r != SESSION_STOPPED) why = r;
}

void link_reset(void) {
    session_stop();
    why = SESSION_STOPPED;
    used = 0;
    too_long = false;
}
