// Simulated targets: what a device does on its pins. They know nothing about the board or the emulator's program.
#ifndef TARGETS_H
#define TARGETS_H
#include <stdbool.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

// The target's pins are the connector's lines: 0-7 = UIO0-7, 8-10 = UO0-2, 11 = UI1, 12 = UI2, 13 = UI4.
#define TARGET_PINS 14
typedef int8_t target_pins_t[TARGET_PINS];   // a level, or -1 when nobody drives the pin

// "none", "i2c" (a memory at address 0x50), "swd" (keeps to Arm's rules), "swd-lenient" (answers without a proper
// connection), "spi0" to "spi3" (an SPI slave in that mode), "jtag" (one IEEE 1149.1 tap) or "uart" (8N1 at 1 Mbaud,
// receiving on UO0 and sending on UI1). Returns false for any other name. Clears the target.
bool target_select(const char *name);
// Whether the target has a pull-up on the pin, as I2C and SWD targets do on UIO2 and UIO3
bool target_pull_up(int pin);
// Give it the levels on its pins; fills in what it drives. While live is false, the emulator's clock being stopped, it
// only remembers the levels: what the board puts on the lines before a program runs is not the program's doing.
void target_step(const target_pins_t pins, target_pins_t drives, bool live);
// One emulator cycle of this length has passed
void target_cycle(double us);
// Starts a transmission where the target can: the UART sends a byte. False if it cannot, or is still sending
bool target_send(uint8_t byte);
// What the target has seen or holds. The addresses are in targets.c, by kind
uint32_t target_peek(uint32_t address);

#ifdef __cplusplus
}
#endif
#endif
