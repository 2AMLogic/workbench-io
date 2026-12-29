// Light microcontroller U41 (STM32C031C6T6): net, port, pin. test/check_pins.py compares this with hardware/generate_schematics.py.
#ifndef WB_LIGHT_PINS_H
#define WB_LIGHT_PINS_H

// The sixteen lines it watches, in the order of the lights. Each uses the EXTI line of its own pin number, so none share one.
// The part's own loader pulls PB6 and PB7 up, so those two drive lights and watch nothing
#define WATCHED(X) \
    X(UIO0_SENSE, B, 12) X(UIO1_SENSE, B, 13) X(UIO2_SENSE, B, 14) X(UIO3_SENSE, B, 15) \
    X(UIO4_SENSE, A, 11) X(UIO5_SENSE, B, 9) X(UIO6_SENSE, B, 10) X(UIO7_MON, B, 8) \
    X(UO0_MON, D, 0) X(UO1_MON, D, 1) X(UO2_MON, D, 2) X(UO3_RX, A, 3) \
    X(UO4_MON, B, 4) X(UO5_MON, B, 5) X(UO6_MON, A, 6) X(UO7_MON, A, 7)
#define COLUMNS(X) X(COL0, A, 2) X(COL1, A, 4) X(COL2, A, 5) X(COL3, B, 6) X(COL4, B, 7) X(COL5, B, 0) X(COL6, B, 1) X(COL7, B, 2)
#define ROWS(X) X(ROW0_G, B, 11) X(ROW1_G, A, 8) X(ROW2_G, C, 7)
#define OTHERS(X) X(PRAC_SCL, A, 9) X(PRAC_SDA, A, 10) X(LIGHT_SWDIO, A, 13) X(LIGHT_SWCLK, A, 14) X(PRAC_OFF, C, 6) X(LIGHT_NRST, F, 2)

#endif
