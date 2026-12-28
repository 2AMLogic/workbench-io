// The controller's side of the light line, UO3. It listens to the emulator's light frames, and sends its own while the
// emulator is in reset.
#ifndef WB_LIGHTS_H
#define WB_LIGHTS_H

#include "light_frame.h"

typedef enum { LIGHTS_FROM_NONE, LIGHTS_FROM_CONTROLLER, LIGHTS_FROM_EMULATOR } lights_source_t;

void lights_init(void);
bool lights_send(lights_t l);          // false, and nothing is driven, unless RST_N is low. Takes about 1 ms
void lights_poll(void);                // call often: reads what the emulator sent
lights_t lights_requested(void);       // the last valid frame, from either side. Nobody measures the light itself
lights_source_t lights_source(void);
unsigned lights_frames(void);          // valid frames from the emulator since start-up
uint16_t lights_line_changes(void);    // bits 0-7 = UO0-UO7, bit 8 = UIO7: changed since the last call

#endif
