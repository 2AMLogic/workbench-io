// Written by hardware/next-board/generate.py from adapters.csv. Do not edit
// {3.3 V only, VCC_HV, 5V_SW, VCC_IO}. Bit n of a code is set if the adapter grounds contact n
function [3:0] allowed_fast(input [6:0] c);
    case (c)
        7'h01: allowed_fast = 4'b0011;        // Labelled breakout
        7'h04: allowed_fast = 4'b0011;        // RS-485 and RS-422
        7'h08: allowed_fast = 4'b0011;        // CAN
        7'h10: allowed_fast = 4'b0001;        // 1-Wire
        7'h64: allowed_fast = 4'b0001;        // Pmod
        7'h38: allowed_fast = 4'b1001;        // Qwiic
        7'h58: allowed_fast = 4'b0000;        // Arm debug
        7'h40: allowed_fast = 4'b0011;        // PC keyboard and mouse
        7'h07: allowed_fast = 4'b0011;        // DMX lighting
        7'h0b: allowed_fast = 4'b0011;        // MIDI
        7'h13: allowed_fast = 4'b0011;        // USB low speed
        7'h23: allowed_fast = 4'b0011;        // Infrared
        7'h43: allowed_fast = 4'b0011;        // Audio
        7'h0d: allowed_fast = 4'b0011;        // Digital audio
        7'h15: allowed_fast = 4'b0001;        // Building buses
        7'h45: allowed_fast = 4'b0011;        // GPIB
        7'h19: allowed_fast = 4'b0011;        // Parallel printer
        7'h29: allowed_fast = 4'b0011;        // LED panel
        7'h49: allowed_fast = 4'b1001;        // SD card
        7'h31: allowed_fast = 4'b0011;        // Smart card
        7'h51: allowed_fast = 4'b0011;        // Timing and pulses
        7'h61: allowed_fast = 4'b0001;        // Isolated switch
        7'h0e: allowed_fast = 4'b0001;        // Nintendo
        7'h16: allowed_fast = 4'b0011;        // 9-pin controllers and mice
        7'h26: allowed_fast = 4'b0011;        // Other consoles
        7'h46: allowed_fast = 4'b0011;        // PC game port
        7'h1a: allowed_fast = 4'b0001;        // Link cables
        7'h2a: allowed_fast = 4'b0011;        // Vintage keyboards
        7'h4a: allowed_fast = 4'b0011;        // Commodore
        7'h32: allowed_fast = 4'b0011;        // Floppy drives
        7'h52: allowed_fast = 4'b0011;        // IBM terminals
        7'h62: allowed_fast = 4'b0001;        // Measuring tools
        7'h1c: allowed_fast = 4'b0011;        // Punched card and tape
        7'h2c: allowed_fast = 4'b0011;        // HP-IL
        7'h4c: allowed_fast = 4'b0011;        // SpaceWire
        7'h34: allowed_fast = 4'b0011;        // CAMAC
        7'h54: allowed_fast = 4'b0011;        // Outside equipment
        default: allowed_fast = 4'b0000;
    endcase
endfunction
function [3:0] allowed_wide(input [6:0] c);
    case (c)
        7'h02: allowed_wide = 4'b0000;        // RS-232
        7'h20: allowed_wide = 4'b0100;        // Vehicle buses
        7'h15: allowed_wide = 4'b0100;        // Building buses
        7'h25: allowed_wide = 4'b0100;        // IO-Link
        7'h2a: allowed_wide = 4'b0000;        // Vintage keyboards
        default: allowed_wide = 4'b0000;
    endcase
endfunction
