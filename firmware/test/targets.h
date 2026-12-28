// Simulated targets: what a device does on its two wires. They know nothing about the board or the emulator's program.
#ifndef TARGETS_H
#define TARGETS_H
#include <stdbool.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

// "none", "i2c" (a memory at address 0x50), "swd" (keeps to Arm's rules) or "swd-lenient" (answers without a proper
// connection). Returns false for any other name. Clears the target.
bool target_select(const char *name);
// Give it the levels on the wires. Returns what it does to the data wire: -1 = released, 0 or 1 = driven.
int target_step(bool clock, bool data);
uint32_t target_peek(uint32_t address);
bool target_driving(void);

#ifdef __cplusplus
}
#endif
#endif
