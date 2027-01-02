// RP2350B GPIO numbers. test/check_pins.py compares this list with hardware/generate_schematics.py.
#ifndef WB_PINS_H
#define WB_PINS_H

enum {
    PIN_UO0_MON = 0, PIN_UO1_MON = 1, PIN_UO2_MON = 2, PIN_UO3_MON = 3,               // the emulator's result byte
    PIN_UO4_MON = 4, PIN_UO5_MON = 5, PIN_UO6_MON = 6, PIN_UO7_MON = 7,
    PIN_UIO7_MON = 8,                                                                 // its strobe
    PIN_C_UI0 = 9, PIN_C_UI1 = 10, PIN_C_UI2 = 11, PIN_C_UI3 = 12, PIN_C_UI4 = 13, PIN_C_UI5 = 14, PIN_C_UI6 = 15, PIN_C_UI7 = 16,
    PIN_RST_N = 17, PIN_ENA = 18, PIN_SEL_RST_N = 19, PIN_SEL_INC = 20, PIN_C_CLK = 21,
    PIN_DAC_CS_N = 22, PIN_DAC_SCK = 23, PIN_DAC_SDI = 24, PIN_SEL_AN = 25, PIN_SWD_PU = 26,
    PIN_SEL_UIO0 = 27, PIN_SEL_UIO1 = 28, PIN_SEL_UIO2 = 29, PIN_SEL_UIO3 = 30,
    PIN_I2C_SCL = 31, PIN_SEL_UO0 = 32, PIN_SEL_UO1 = 33, PIN_SEL_UO2 = 34, PIN_I2C_SDA = 35,   // the sensing bus: docs/i2c-pullups.md
    PIN_RXOE_UIO3 = 36, PIN_RXOE_UIO2 = 37, PIN_RXOE_UIO1 = 38, PIN_RXOE_UIO0 = 39,   // receivers, active low. UIO4 to UIO7 are on the expander
    PIN_RXOE_UI = 40,
    PIN_SEL_TW = 41, PIN_OUT_EN = 42, PIN_OUT_OK = 43, PIN_VT_SENSE = 44, PIN_LED_STATUS = 45, PIN_ARM = 46, PIN_ARM_CLK = 47,
    PIN_COUNT = 48
};

#endif
