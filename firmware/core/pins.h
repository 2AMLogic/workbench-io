// RP2350B GPIO numbers. test/check_pins.py compares this list with hardware/generate_schematics.py.
#ifndef WB_PINS_H
#define WB_PINS_H

enum {
    PIN_C_UI0 = 0, PIN_C_UI1 = 1, PIN_C_UI2 = 2, PIN_C_UI3 = 3, PIN_C_UI4 = 4, PIN_C_UI5 = 5, PIN_C_UI6 = 6, PIN_C_UI7 = 7,
    PIN_RST_N = 8, PIN_ENA = 9, PIN_SEL_RST_N = 10, PIN_SEL_INC = 11,
    PIN_ARM = 12, PIN_ARM_CLK = 13, PIN_SEL_TW = 14, PIN_UO0_MON = 15, PIN_SEL_AN = 16,
    PIN_DAC_CS_N = 17, PIN_DAC_SCK = 18, PIN_DAC_SDI = 19, PIN_SWD_PU = 20, PIN_C_CLK = 21,
    PIN_SEL_UIO0 = 22, PIN_SEL_UIO1 = 23, PIN_SEL_UIO2 = 24, PIN_SEL_UIO3 = 25,
    PIN_SEL_UIO4 = 26, PIN_SEL_UIO5 = 27, PIN_SEL_UIO6 = 28, PIN_SEL_UIO7 = 29,
    PIN_SEL_UO0 = 30, PIN_SEL_UO1 = 31, PIN_SEL_UO2 = 32,
    PIN_RXOE_UIO0 = 33, PIN_RXOE_UIO1 = 34, PIN_RXOE_UIO2 = 35, PIN_RXOE_UIO3 = 36,   // receiver enables, active low
    PIN_RXOE_UIO4 = 37, PIN_RXOE_UIO5 = 38, PIN_RXOE_UIO6 = 39, PIN_RXOE_UIO7 = 40, PIN_RXOE_UI = 41,
    PIN_OUT_EN = 42, PIN_OUT_OK = 43, PIN_VT_SENSE = 44, PIN_LED_STATUS = 45,
    PIN_COUNT = 46
};

#endif
