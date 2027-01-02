// Self-checking simulation of router.v. Prints PASS or the first failures. test_next_board.py runs it with a routes.vh that allows
// any table, so that it can reach every mode. test_guard.v and test_grants.py use the real one.
`timescale 1ns/1ps
`default_nettype none
module test;
    reg clk = 0; always #31.25 clk = !clk;
    reg out_en = 0, lock = 0; reg [7:0] uo = 0, us = 8'hff, ui = 0; reg [3:0] wrd = 4'hf;
    wire [7:0] ur, xui, duio, quio, duo, quo; wire [3:0] wen, wsel, wlow; wire txp, txn, go, alt, miso;
    reg sck = 0, mosi = 0, ss = 1; reg [7:0] got; integer errors = 0, i, k, n;
    reg [7:0] copy [0:63]; reg [7:0] f1, f2; reg [9:0] frame;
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
    router #(.SPACE_CLOCKS(64_000)) dut (clk, out_en, lock, go, uo, us, ur, xui, duio, quio, duo, quo, ui, wen, wsel, wlow, wrd, txp, txn, alt, sck, mosi, miso, ss);
    task check(input ok, input [8*40:1] what); if (!ok) begin errors = errors + 1; $display("FAIL %0s at %0t", what, $time); end endtask
    task xfer(input [15:0] w); begin
        ss = 0; #600;
        for (k = 15; k >= 0; k = k - 1) begin mosi = w[k]; #300 sck = 1; if (k < 8) got[k] = miso; #300 sck = 0; end
        #600 ss = 1; #600;
    end endtask
    task put(input [5:0] a, input [7:0] v); begin xfer({2'b10, a, v}); xfer({2'b00, a, 8'h00}); check(got === v, "readback"); copy[a] = v; end endtask
    task seal; begin
        f1 = 0; f2 = 0; for (k = 0; k < 62; k = k + 1) begin f1 = f1 + copy[k]; f2 = f2 + f1; end
        put(62, f1); put(63, f2); #10000;
    end endtask
    task on;  begin seal; check(go, "ready after the seal"); lock = 1; #70000 out_en = 1; #1000; end endtask    // after GO has named the entry
    task off; begin out_en = 0; #1000 lock = 0; #1000; end endtask
    initial begin
        for (i = 0; i < 64; i = i + 1) copy[i] = (i >= 24 && i < 40) ? 8'h1f : 8'h00;
        #2000; check(!go, "not ready before the seal");
        check(quio === 0 && quo === 0 && wen === 0 && wlow === 0 && txp === 0 && txn === 0, "everything off at start");
        check(ur === 8'hff && xui === 8'hff, "emulator inputs idle high at start");
        put(3, 8'h40 | 8);  put(32, 8'h00 | 0);                       // UIO3 pin from emulator UIO0, push-pull
        put(2, 8'h80 | 10); put(34, 2);                              // UIO2 open drain both ways
        put(8 + 5, 8'h40 | 1); put(24, 16 + 6); put(25, 24 + 1);     // UO5 from UO1, UI0 from pin UI6, UI1 from W1
        put(16, 8'h60 | 2); put(18, 8'h80 | 3); put(20, 8'h40 | 4);  // W0 inverted from UO2, W2 pull-down from UO3, TX from UO4
        check(contact[3] === 1'b1, "nothing drives before OUT_EN");
        ext_low[3] = 1; #200 check(duio[3] === 1'b0, "no contention with the shifter before OUT_EN"); ext_low[3] = 0; #200;
        seal; put(3, 8'h49); #10000 check(!go, "a changed setting breaks the seal"); put(3, 8'h48); on;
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
        check(go, "no trip in normal use, and reading does not stop the outputs");
        // W2 pulls low but the line stays high: a short to the supply
        uo[3] = 0; wrd[2] = 1; #15000 check(go, "no early trip"); #8000 check(!go, "short trips");
        uo[3] = 1; #200000 check(!go, "trip holds"); off; #100000 check(go, "trip clears after the outputs are off");
        check(contact[3] === 1'b1 && contact_o[5] === 1'b1, "contacts released");
        // W0 push-pull into a short to ground, 19 us high and 1 us low. Each match must not refill the budget
        put(16, 8'h42); uo[3] = 1; wrd[2] = 1; wrd[0] = 0; uo[2] = 0; on;
        for (n = 0; n < 100 && go; n = n + 1) begin uo[2] = 1; #19000 uo[2] = 0; #1000; end
        check(n < 4, "a pulsed short trips");
        // Turning the outputs off and on again at once does not refill it either
        uo[2] = 1; off; check(!go, "no quick retry"); #61000 check(go, "ready again once the budget is full");
        // A working pin that lags 1.5 us behind each edge of a 100 kbit/s signal never trips
        lock = 1; #70000 out_en = 1; uo[2] = 0; wrd[0] = 0; #1000;
        for (n = 0; n < 200; n = n + 1) begin uo[2] = !uo[2]; #1500 wrd[0] = uo[2]; #8500; end
        check(go, "no trip at 100 kbit/s"); off;
        // RS-232 reference: a steady low on W1, and only when allowed
        wrd[1] = 0; #300000 check(!alt, "reference not allowed by default"); put(21, 1); #2000 check(alt, "reference after a steady level");
        // 9600 baud characters, the worst one all zeros, keep it. An unplugged cable reads high and ends it
        for (n = 0; n < 6; n = n + 1) begin
            frame = {1'b1, n[0] ? 8'h00 : 8'h5a, 1'b0};
            for (i = 0; i < 10; i = i + 1) begin wrd[1] = !frame[i]; #104167; check(alt, "reference kept through a character"); end
        end
        wrd[1] = 1; #3900000 check(alt, "not lost early"); #200000 check(!alt, "reference lost when unplugged");
        wrd[1] = 0; #200000 check(!alt, "needs a full idle again"); #100000 check(alt, "reference back after idle");
        // A return follows its own pin, not the one with its number: UO0 drives pin UIO3, emulator UIO3 listens to pin UIO5
        put(3, 8'h40); put(32 + 3, 5); uo[0] = 0; on; ext_low[5] = 1; #200 check(ur[3] === 0, "low on UIO5 returned"); ext_low[5] = 0; #200 check(ur[3] === 1, "high on UIO5 returned");
        uo[0] = 1; #200 check(contact[3] === 1, "UO0 drives UIO3"); off;
        put(32 + 3, 8'h23); uo[0] = 0; on; check(ur[3] === 1, "a driven pin sends back a 1, also inverted"); off;
        // SDI-12: UO0 inverted data and UO1 enable on one pin, answered by the sensor
        put(3, 8'h00); put(0, 8'h40); put(40, 8'h81); put(24, 0); uo[1:0] = 2'b01; on;
        check(quio[0] === 0, "released before the enable");
        for (i = 0; i < 8; i = i + 1) begin uo[1:0] = {1'b1, i[0]}; #1000 check(contact[0] === i[0], "sends while enabled"); check(xui[0] === 1, "own data not returned"); end
        uo[1:0] = 2'b00; #200 check(quio[0] === 0, "lets go at the enable");
        for (i = 0; i < 8; i = i + 1) begin ext_low[0] = i[0]; #1000 check(contact[0] === !i[0] && xui[0] === !i[0], "sensor's answer received"); end
        ext_low[0] = 0; off;
        if (errors == 0) $display("PASS"); $finish;
    end
endmodule
