#include "link.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "io.h"
#include "lights.h"
#include "pins.h"
#include "session.h"

#define LINE_MAX_CHARS 4200   // "run uart ", four programs of 256 words of 4 digits and every option fit

static const char *const BUS_NAME[BUS_COUNT] = {
    [BUS_SPI] = "spi", [BUS_JTAG] = "jtag", [BUS_SWD] = "swd", [BUS_I2C] = "i2c", [BUS_UART] = "uart"};
static const char *const RESULT_NAME[] = {
    [SESSION_OK] = "ok", [SESSION_BAD_REQUEST] = "bad_request", [SESSION_LOAD_FAILED] = "load_failed",
    [SESSION_NO_TARGET] = "no_target", [SESSION_NOT_ARMED] = "not_armed", [SESSION_FAULT] = "fault",
    [SESSION_VT_CHANGED] = "voltage_changed", [SESSION_ANALOG_RANGE] = "analog_range", [SESSION_ANALOG_VT] = "analog_vt",
    [SESSION_TRIGGER_RESULT] = "trigger_result", [SESSION_STOPPED] = "stopped", [SESSION_BAD_CLOCK] = "bad_clock",
    [SESSION_I2C_SUPPLY] = "i2c_supply", [SESSION_I2C_SCL] = "i2c_scl", [SESSION_I2C_SDA] = "i2c_sda",
    [SESSION_I2C_UNSUPPORTED] = "i2c_unsupported", [SESSION_I2C_SENSE] = "i2c_sense",
    [SESSION_I2C_CALIBRATION] = "i2c_calibration"};

// Light names, as the lights command takes and gives them
static const struct { const char *name; uint8_t protocol, state; } LIGHT[] = {
    {"i2c", LIGHT_I2C, 0}, {"spi", LIGHT_SPI, 0}, {"swd", LIGHT_SWD, 0}, {"jtag", LIGHT_JTAG, 0}, {"uart", LIGHT_UART, 0},
    {"busy", 0, LIGHT_BUSY}, {"pass", 0, LIGHT_PASS}, {"fail", 0, LIGHT_FAIL}, {"test", 0, LIGHT_TEST}};
#define LIGHT_NAMES (sizeof LIGHT / sizeof LIGHT[0])

static char line[LINE_MAX_CHARS + 1];
// Keep one complete reply until the transport accepts it. A live result is a single snapshot.
static char reply[2 * CAPTURE_MAX + 80];
static size_t sent, reply_size;
static int used;
static bool too_long;
static bus_t bus;
static session_result_t why = SESSION_STOPPED;   // why nothing is running

static const char *channel(int n) {   // an analog channel's setting, as status reports it
    static char text[ANALOG_CHANNELS][12];
    uint32_t mv = session_analog_mv(n);
    if (mv) snprintf(text[n - 1], sizeof text[n - 1], "%lu", (unsigned long)mv);
    else strcpy(text[n - 1], "off");
    return text[n - 1];
}

static void format_status(void) {
    unsigned long mv = session_vt_mv();
    int divider = session_running_divider();
    if (divider) {
        char baud[24] = "";
        if (bus == BUS_UART)   // the shipped UART programs take 50 emulator clocks per bit
            snprintf(baud, sizeof baud, " baud=%d", CLOCK_SOURCE_KHZ * 1000 / (divider * 50));
        char pulls[48] = "";
        if (bus == BUS_I2C && !session_practising())   // the setting committed for each line, including off
            snprintf(pulls, sizeof pulls, " pulls=scl:%s,sda:%s", pull_name(session_pull(false)), pull_name(session_pull(true)));
        snprintf(reply, sizeof reply, "ok state=running bus=%s clock_khz=%d vt_mv=%lu an1=%s an2=%s trigger=%s%s%s%s\n",
                 BUS_NAME[bus], CLOCK_SOURCE_KHZ / divider, mv, channel(1), channel(2), session_trigger_out() ? "on" : "off",
                 session_practising() ? " target=practice" : "", pulls, baud);
    } else if (session_analog_on()) snprintf(reply, sizeof reply, "ok state=analog vt_mv=%lu an1=%s an2=%s trigger=off\n", mv, channel(1), channel(2));
    else snprintf(reply, sizeof reply, "ok state=stopped reason=%s vt_mv=%lu an1=off an2=off trigger=off\n", RESULT_NAME[why], mv);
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

// Reads one program, four hex digits for each word. False if it is empty, too long or not hex
static bool parse_program(const char *hex, size_t digits, uint16_t *words) {
    if (digits == 0 || digits % 4 || digits > PROGRAM_WORDS * 4) return false;
    for (size_t i = 0; i < digits; i++) {
        int d = hex_digit(hex[i]);
        if (d < 0) return false;
        words[i / 4] = (uint16_t)(words[i / 4] << 4) | (uint16_t)d;
    }
    return true;
}

// "<bus> <program> [engine<n>=<program> ...] [trigger|practice] [max_khz=N]". The first program is engine 0's. n is 1 to 3,
// each at most once and in any order
static void run(const char *args) {
    static uint16_t words[ENGINES][PROGRAM_WORDS];
    int b = 0;
    size_t name = strcspn(args, " ");
    while (b < BUS_COUNT && (strlen(BUS_NAME[b]) != name || strncmp(args, BUS_NAME[b], name) != 0)) b++;
    if (b == BUS_COUNT) return format_error("unknown_bus");
    const char *hex[ENGINES] = {args + name + (args[name] == ' ')};
    size_t digits[ENGINES] = {strcspn(hex[0], " ")};
    const char *suffix = hex[0] + digits[0];
    bool secondary = false;
    while (strncmp(suffix, " engine", 7) == 0) {
        int e = suffix[7] - '0';
        if (e < 1 || e >= ENGINES || suffix[8] != '=' || hex[e]) return format_error("bad_engine");
        hex[e] = suffix + 9;
        digits[e] = strcspn(hex[e], " ");
        suffix = hex[e] + digits[e];
        secondary = true;
    }
    bool trigger = strncmp(suffix, " trigger", 8) == 0;
    bool practice = strncmp(suffix, " practice", 9) == 0;
    if (trigger) suffix += 8;
    if (practice) suffix += 9;
    uint32_t max_khz = CLOCK_SOURCE_KHZ;
    if (*suffix) {
        if (strncmp(suffix, " max_khz=", 9) != 0) return format_error("bad_program");
        const char *value = suffix + 9;
        if (*value < '0' || *value > '9') return format_error("bad_clock");
        char *end;
        unsigned long khz = strtoul(value, &end, 10);
        if (*end || khz > CLOCK_SOURCE_KHZ) return format_error("bad_clock");
        max_khz = (uint32_t)khz;
    }
    program_t programs[ENGINES] = {{0}};
    for (int e = 0; e < ENGINES; e++) {
        if (!hex[e]) continue;
        if (!parse_program(hex[e], digits[e], words[e])) return format_error("bad_program");
        programs[e] = (program_t){words[e], (int)(digits[e] / 4)};
    }
    bus_t asked = (bus_t)b;
    if (practice && (secondary || (asked != BUS_I2C && asked != BUS_SWD))) return format_error("bad_practice");
    session_result_t r = practice ? session_practice_capped(asked, programs[0].words, programs[0].count, max_khz)
                                  : session_start_engines(asked, programs, trigger, max_khz);
    if (r == SESSION_OK) {
        bus = asked;   // a refused request must not rename a running program
        return format_status();
    }
    if (r != SESSION_BAD_CLOCK) why = r;   // an invalid cap did not start or stop anything
    format_error(RESULT_NAME[r]);
}

// Stops everything if a fault, the voltage or a result byte calls for it, and keeps the reason
static void poll(void) {
    session_result_t r = session_poll();
    if (r != SESSION_OK && r != SESSION_STOPPED) why = r;
}

// "<channel> <millivolts> [run]" sets analog channel 1 or 2, "off" turns both off. With "run", the setting belongs to the
// running program: if that has stopped, nothing is turned on and the answer is the reason it stopped
static void analog(const char *args) {
    if (strcmp(args, "off") == 0) return session_analog_off(), format_status();
    long channel, mv;
    int used = 0;
    if (sscanf(args, "%ld%*[ ]%ld%n", &channel, &mv, &used) != 2 || channel < 1 || channel > ANALOG_CHANNELS || mv < 0)
        return format_error("bad_analog");
    const char *rest = args + used;
    bool during_run = strcmp(rest, " run") == 0;
    if (!during_run && rest[strspn(rest, " ")]) return format_error("bad_analog");
    if (mv > ANALOG_MAX_MV) return format_error("analog_range");
    if (during_run) {
        poll();   // a result byte or a fault may be waiting
        if (!session_running_divider()) return format_error(RESULT_NAME[why]);
    }
    session_result_t r = session_analog((int)channel, (uint32_t)mv);
    if (r == SESSION_OK) {
        // Analog alone replaces whatever stopped before, so turning it off later reports "stopped"
        if (session_analog_on() && !session_running_divider()) why = SESSION_STOPPED;
        return format_status();
    }
    if (!session_running_divider() && !session_analog_on()) why = r;   // otherwise the refusal left what is on alone
    format_error(RESULT_NAME[r]);
}

// What the lights were asked to show. measured=no: nothing on the board looks at the light itself
static void format_lights(void) {
    static const char *const SOURCE[] = {"none", "controller", "emulator"};
    lights_t l = lights_requested();
    unsigned levels = 0;
    for (int i = 0; i < 9; i++) levels |= (unsigned)io_get(PIN_UO0_MON + i) << i;
    unsigned changes = lights_line_changes();
    int pos = snprintf(reply, sizeof reply, "ok source=%s on=", SOURCE[lights_source()]);
    const char *comma = "";
    for (size_t i = 0; i < LIGHT_NAMES; i++)
        if (l.protocol & LIGHT[i].protocol || l.state & LIGHT[i].state) pos += snprintf(reply + pos, sizeof reply - (size_t)pos, "%s%s", comma, LIGHT[i].name), comma = ",";
    snprintf(reply + pos, sizeof reply - (size_t)pos, "%s frames=%u uo=%02x uo_changed=%02x uio7=%u uio7_changed=%u measured=no\n",
             *comma ? "" : "none", lights_frames(), levels & 0xFF, changes & 0xFF, levels >> 8 & 1, changes >> 8 & 1);
}

// "off", or names from LIGHT joined by commas. Only while nothing runs
static void lights(const char *args) {
    lights_t l = {0, 0};
    if (strcmp(args, "off") != 0)
        for (const char *at = args;; at++) {
            size_t length = strcspn(at, ","), i = 0;
            while (i < LIGHT_NAMES && (strlen(LIGHT[i].name) != length || strncmp(at, LIGHT[i].name, length) != 0)) i++;
            if (i == LIGHT_NAMES) return format_error("bad_lights");
            l.protocol |= LIGHT[i].protocol, l.state |= LIGHT[i].state;
            at += length;
            if (!*at) break;
        }
    if (!light_valid(l)) return format_error("bad_lights");
    if (session_running_divider() || session_analog_on()) return format_error("running");
    if (session_lights(l) != SESSION_OK) return format_error("bad_lights");
    format_lights();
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
    else if (strcmp(line, "lights") == 0) format_lights();
    else if (strncmp(line, "lights ", 7) == 0) lights(line + 7);
    else if (strcmp(line, "stop") == 0) {
        session_stop();
        why = SESSION_STOPPED;
        format_status();
    } else if (strncmp(line, "run ", 4) == 0) run(line + 4);
    else if (strncmp(line, "analog ", 7) == 0) analog(line + 7);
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
    poll();
    if (!link_ready()) sent += link_write(reply + sent, reply_size - sent);
}

void link_reset(void) {
    sent = reply_size = 0;
    session_stop();
    why = SESSION_STOPPED;
    used = 0;
    too_long = false;
}
