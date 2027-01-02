// Self-checking simulation of router.v. Prints PASS or the first failures.
`timescale 1ns/1ps
`default_nettype none
module test;
    reg clk = 0; always #31.25 clk = !clk;
    reg out_en = 0; reg [7:0] uo = 0, us = 8'hff, ui = 0; reg [3:0] wrd = 4'hf;
    wire [7:0] ur, xui, duio, quio, duo, quo; wire [3:0] wen, wsel, wlow; wire txp, txn, trip, alt, miso;
    reg sck = 0, mosi = 0, ss = 1; reg [7:0] got; integer errors = 0, i, k;
    // Each shifter: towards the contact while requested and enabled, otherwise it returns the contact
    reg [7:0] ext_low = 0;                                            // the target pulls low
    wire [7:0] gate = quio & {8{out_en}}, gate_o = quo & {8{out_en}};
    wire [7:0] contact, contact_o;
    genvar g;
    generate for (g = 0; g < 8; g = g + 1) begin : c
        pullup(contact[g]); pullup(contact_o[g]);
        assign contact[g] = gate[g] ? duio[g] : 1'bz;
        assign contact[g] = ext_low[g] ? 1'b0 : 1'bz;
        assign duio[g] = gate[g] ? 1'bz : contact[g];
        assign contact_o[g] = gate_o[g] ? duo[g] : 1'bz;
        assign duo[g] = gate_o[g] ? 1'bz : contact_o[g];
    end endgenerate
    router dut (clk, out_en, uo, us, ur, xui, duio, quio, duo, quo, ui, wen, wsel, wlow, wrd, txp, txn, trip, alt, sck, mosi, miso, ss);
    task check(input ok, input [8*40:1] what); if (!ok) begin errors = errors + 1; $display("FAIL %0s at %0t", what, $time); end endtask
    task xfer(input [15:0] w); begin
        ss = 0; #600;
        for (k = 15; k >= 0; k = k - 1) begin mosi = w[k]; #300 sck = 1; if (k < 8) got[k] = miso; #300 sck = 0; end
        #600 ss = 1; #600;
    end endtask
    task put(input [5:0] a, input [7:0] v); begin xfer({2'b10, a, v}); xfer({2'b00, a, 8'h00}); check(got === v, "readback"); end endtask
    initial begin
        #2000;
        check(quio === 0 && quo === 0 && wen === 0 && wlow === 0 && txp === 0 && txn === 0, "everything off at start");
        check(ur === 8'hff && xui === 8'hff, "emulator inputs idle high at start");
        put(3, 8'h40 | 8);  put(32, 8'h00 | 0);                       // UIO3 pin from emulator UIO0, push-pull
        put(2, 8'h80 | 10); put(34, 2);                              // UIO2 open drain both ways
        put(8 + 5, 8'h40 | 1); put(24, 16 + 6); put(25, 24 + 1);     // UO5 from UO1, UI0 from pin UI6, UI1 from W1
        put(16, 8'h60 | 2); put(18, 8'h80 | 3); put(20, 8'h40 | 4);  // W0 inverted from UO2, W2 pull-down from UO3, TX from UO4
        check(contact[3] === 1'b1, "nothing drives before OUT_EN");
        ext_low[3] = 1; #200 check(duio[3] === 1'b0, "no contention with the shifter before OUT_EN"); ext_low[3] = 0; #200;
        out_en = 1; #1000;
        for (i = 0; i < 64; i = i + 1) begin
            {us[2], us[0]} = i[1:0]; {uo[4:1]} = i[5:2]; ui[6] = i[3]; wrd[1] = i[4];
            wrd[0] = !uo[2]; wrd[2] = uo[3]; #200;
            check(contact[3] === us[0], "push-pull pin follows");
            check(contact[2] === us[2], "open-drain pin follows");
            check(contact_o[5] === uo[1], "UO pin follows");
            check(ur[2] === 1'b1 , "own low is not returned");
            check(xui[0] === ui[6] && xui[1] === wrd[1], "inputs routed");
            check(wsel[0] === !uo[2] && wen[0] && wlow[2] === !uo[3], "wide pins follow");
            check(txp === uo[4] && txn === !uo[4], "pair follows");
        end
        // the target pulls an open-drain line low while the emulator lets go, as in an acknowledge
        us[2] = 1; ext_low[2] = 1; #200 check(ur[2] === 0, "target low returned");
        ext_low[2] = 0; #200 check(ur[2] === 1, "line released");
        // settings are locked while the outputs are on
        xfer({2'b10, 6'd3, 8'h00}); xfer({2'b00, 6'd3, 8'h00}); check(got === 8'h48, "settings locked");
        check(!trip, "no trip in normal use");
        // W2 pulls low but the line stays high: a short to the supply
        uo[3] = 0; wrd[2] = 1; #15000 check(!trip, "no early trip"); #8000 check(trip, "short trips");
        uo[3] = 1; #5000 check(trip, "trip holds"); out_en = 0; #1000 check(!trip, "trip clears after the outputs are off");
        check(contact[3] === 1'b1 && contact_o[5] === 1'b1, "contacts released");
        // RS-232 reference: a steady low on W1, and only when allowed
        wrd[1] = 0; #300000 check(!alt, "reference not allowed by default"); put(21, 1); #2000 check(alt, "reference after a steady level");
        wrd[1] = 1; #1000 check(!alt, "reference lost");
        if (errors == 0) $display("PASS"); $finish;
    end
endmodule
