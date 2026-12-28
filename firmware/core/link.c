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
// Keep one complete reply until the transport accepts it. A live result is a single snapshot.
static char reply[2 * CAPTURE_MAX + 80];
static size_t sent, reply_size;
static int used;
static bool too_long;
static bus_t bus;
static session_result_t why = SESSION_STOPPED;   // why nothing is running

static void format_status(void) {
    unsigned long mv = session_vt_mv();
    int divider = session_running_divider();
    if (divider) snprintf(reply, sizeof reply, "ok state=running bus=%s clock_khz=%d vt_mv=%lu\n", BUS_NAME[bus], 150000 / divider, mv);
    else snprintf(reply, sizeof reply, "ok state=stopped reason=%s vt_mv=%lu\n", RESULT_NAME[why], mv);
}

static void format_error(const char *name) {
    snprintf(reply, sizeof reply, "error %s\n", name);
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
    if (b == BUS_COUNT) return format_error("unknown_bus");
    const char *hex = args + name + (args[name] == ' ');
    size_t digits = strlen(hex);
    if (digits == 0 || digits % 4 || digits > PROGRAM_WORDS * 4) return format_error("bad_program");
    for (size_t i = 0; i < digits; i++) {
        int d = hex_digit(hex[i]);
        if (d < 0) return format_error("bad_program");
        program[i / 4] = (uint16_t)(program[i / 4] << 4) | (uint16_t)d;
    }
    bus = (bus_t)b;
    session_result_t r = session_start(bus, program, (int)(digits / 4));
    if (r == SESSION_OK) return format_status();
    why = r;
    format_error(RESULT_NAME[r]);
}

static void format_result(void) {
    static const char hex[] = "0123456789abcdef";
    int strobes = session_result_count();
    int count = strobes > CAPTURE_MAX ? CAPTURE_MAX : strobes;
    int pos = snprintf(reply, sizeof reply, "ok count=%d full=%d overflow=%d bytes=",
                       count, count == CAPTURE_MAX, strobes > CAPTURE_MAX);
    for (int i = 0; i < count; i++) {
        uint8_t byte = io_capture_byte(i);
        reply[pos++] = hex[byte >> 4];
        reply[pos++] = hex[byte & 15];
    }
    reply[pos++] = '\n';
    reply[pos] = 0;
}

static void command(void) {
    if (strcmp(line, "info") == 0) strcpy(reply, "ok device=workbench-io protocol=1 buses=spi,jtag,swd,i2c,uart max_words=256\n");
    else if (strcmp(line, "status") == 0) format_status();
    else if (strcmp(line, "result") == 0) format_result();
    else if (strcmp(line, "stop") == 0) {
        session_stop();
        why = SESSION_STOPPED;
        format_status();
    } else if (strncmp(line, "run ", 4) == 0) run(line + 4);
    else format_error("unknown_command");
}

void link_receive(char c) {
    if (c == '\r') return;
    if (c != '\n') {
        if (used < LINE_MAX_CHARS) line[used++] = c;
        else too_long = true;
        return;
    }
    line[used] = 0;
    if (too_long || strlen(line) != (size_t)used) format_error("bad_line");
    else if (used) command();
    else return;
    sent = 0;
    reply_size = strlen(reply);
    used = 0;
    too_long = false;
}

bool link_ready(void) { return sent == reply_size; }

void link_poll(void) {
    session_result_t r = session_poll();
    if (r != SESSION_OK && r != SESSION_STOPPED) why = r;
    if (!link_ready()) sent += link_write(reply + sent, reply_size - sent);
}

void link_reset(void) {
    sent = reply_size = 0;
    session_stop();
    why = SESSION_STOPPED;
    used = 0;
    too_long = false;
}
