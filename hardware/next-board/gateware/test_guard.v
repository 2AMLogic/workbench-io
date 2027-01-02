// Self-checking simulation of guard.v with the routing logic's settings interface beside it. Prints PASS or the first failures.
`timescale 1ns/1ps
`default_nettype none
module test;
    reg clk = 0; always #83.3 clk = !clk;
    reg fclk = 0; always #31.25 fclk = !fclk;
    reg sck = 0, mosi = 0, ss = 1, fss = 1, pwr = 1, rails = 1, pd = 1, vls = 1, vll = 1, flt = 1, hvf = 1, ff = 1, win = 1, xarm = 0, aclk = 0, rsig = 0;
    reg [2:0] outside = 0; reg [6:0] fcode = 7'b0000001, wcode = 0; reg [2:0] dead = 0;       // a dead supply never comes up
    wire q, load, ick, idq, rclkp, pen, e1, e5, eh, lock, rsg, oe, oen, go; reg [31:0] stat;
    // the supplies, each up 5 us after its switch, gone 5 us after
    wire #5000 u1 = e1; wire #5000 u5 = e5; wire #5000 uh = eh;
    wire l1 = (u1 && !dead[0]) || outside[0], l5 = (u5 && !dead[1]) || outside[1], lh = (uh && !dead[2]) || outside[2];
    // two 74HC165 in a chain: the wide header's register is the last
    reg [15:0] sr; always @(negedge load or posedge ick) if (!load) sr = {1'b0, ~wcode, 1'b0, ~fcode}; else sr = {sr[14:0], 1'b0};
    always @(fcode or wcode) if (!load) sr = {1'b0, ~wcode, 1'b0, ~fcode};
    assign #20 idq = sr[15];
    guard #(.BIAS(600), .RISE(900)) dut (clk, sck, mosi, ss, q, load, ick, idq, pwr, rails, pd, vls, vll, l1, !l5, !lh, flt, hvf && uh, ff, win, xarm, aclk, go, rsig,
        rclkp, pen, e1, e5, eh, lock, rsg, oe, oen);
    wire [3:0] wen, wsel, wlow; wire miso, txp, txn, alt; wire [7:0] ur, xui, qa, qb; wire [7:0] da, db;
    router r (fclk, oe, lock, go, 8'h00, 8'hff, ur, xui, da, qa, db, qb, 8'h00, wen, wsel, wlow, 4'h0, txp, txn, alt, sck, mosi, miso, fss);
    `include "adapters.vh"
    integer errors = 0, i, c; reg known; realtime off_out, off_sup; reg watching = 0, blip = 0;
    always @(negedge oe) off_out = $realtime; always @(negedge e1) off_sup = $realtime;
    always @(posedge oe or posedge e1 or posedge e5 or posedge eh) if (watching) blip = 1;
    task check(input ok, input [8*60:1] what); if (!ok) begin errors = errors + 1; $display("FAIL %0s at %0t", what, $time); end endtask
    task shift(input [31:0] w, input integer n); for (i = n - 1; i >= 0; i = i - 1) begin mosi = w[i]; #500 sck = 1; if (i < 32) stat[i] = q; #500 sck = 0; end endtask
    task word(input [31:0] w, input integer n); begin ss = 0; #1000 shift(w, n); #1000 ss = 1; #1500; end endtask
    task status; word(32'h0, 8); endtask                                                       // 8 bits: read only, never a request
    task ask(input [6:0] f, input [6:0] w, input [2:0] s); word({f, w, s, 7'h5A, 8'h01}, 32); endtask
    task put(input [5:0] a, input [7:0] v); begin fss = 0; #600 shift({2'b10, a, v}, 16); #600 fss = 1; #600; end endtask
    task arm; begin xarm = 1; #1000 aclk = 1; #2000 aclk = 0; #8000; end endtask
    task expect_(input [3:0] why, input [8*60:1] what); begin status; check({e1, e5, eh, oe} == 0 && pen, what); check(stat[7:5] == 5 && stat[4:1] == why, what); end endtask
    task grant; begin xarm = 0; if (!pen) ask(0, 0, 0); fcode = 7'h01; wcode = 0; #150000 ask(7'h01, 0, 3'b011); #300000 check(e1 && e5 && !eh && !pen && !oe, "granted"); end endtask
    task full; begin grant; arm; check(oe && !oen && lock, "armed"); end endtask
    initial begin
        check({e1, e5, eh, oe, rclkp} == 0 && pen && oen, "everything off at start");
        // the routing table must be complete first: one pin driven, then the seal
        #200000 grant; arm; check(!oe, "no outputs without the seal"); xarm = 0;
        put(0, 8'h40); put(62, 8'h60 + 8'h00); put(63, 8'h00); #10000 check(!go, "a wrong seal is refused");
        begin : sum reg [7:0] a, b; a = 0; b = 0; for (i = 0; i < 62; i = i + 1) begin a = a + (i == 0 ? 8'h40 : (i >= 24 && i < 40) ? 8'h1f : 8'h00); b = b + a; end put(62, a); put(63, b); end
        #10000 check(go, "sealed"); arm; check(oe, "outputs on"); check(qa[0], "the pin is driven");
        // nothing changes while they are on
        put(0, 8'h00); #5000 check(qa[0] && oe, "routing held"); rsig = 1; #2000 check(!rsg, "setting latches held"); rsig = 0; #2000;
        xarm = 0; #500 check(!oe, "the computer can always stop"); #10000 rsig = 1; #2000 check(rsg, "latches free again"); rsig = 0;
        // a write that overlaps the arming stops it, whichever comes first
        xarm = 1; fss = 0; #600 shift(16'h8000, 15); aclk = 1; #500 sck = 1; #500 sck = 0; #600 fss = 1; #20000 check(!oe, "no arming during a transfer"); aclk = 0;
        put(0, 8'h40); #10000; fss = 0; #600 mosi = 0; shift(16'h4020, 15);                   // all but the last bit of a write to address 0
        fss = 1; #10000 check(go, "an unfinished write changes nothing");
        xarm = 0; #20000;
        // each fault: outputs off first, supplies after, and both stay off
        full; outside = 0; flt = 0; #10000 check(off_sup - off_out > 3000, "outputs before supplies"); expect_(9, "supply fault"); flt = 1;
        #200000 watching = 1; arm; #50000 check(!blip, "stays off until a new request"); watching = 0;
        full; fcode = 7'h03; #150000 expect_(3, "adapter changed"); full; fcode = 0; #150000 expect_(3, "adapter removed");
        full; pd = 0; #10000 expect_(7, "charger lost"); ask(7'h01, 0, 3'b001); #300000 check(e1 && !e5, "a fresh request without the charger"); ask(7'h01, 0, 0); pd = 1;
        full; ff = 0; #10000 expect_(10, "protector"); ff = 1;
        full; rails = 0; #10000 expect_(2, "protector supplies"); rails = 1;
        full; vls = 0; #10000 expect_(6, "pin supply too low for the switch"); vls = 1;
        full; dead = 1; #20000 expect_(8, "supply shorted"); dead = 0;
        full; pwr = 0; #200 check(!oe, "controller lost: outputs off without a clock"); #10000 pwr = 1; #2000 expect_(1, "controller lost");
        full; win = 0; #200 check(!oe, "reference lost"); #10000 win = 1; #20000 check(!oe, "needs a new arm"); arm; check(oe, "armed again"); xarm = 0;
        // requests that are refused
        ask(7'h01, 0, 0); #20000 status; check(stat[7:5] == 0 && !e1, "ended on request");
        outside = 1; ask(7'h01, 0, 3'b001); #200000 expect_(5, "outside voltage on VCC_IO"); outside = 0;
        #20000 ask(7'h01, 0, 3'b010); #50000 outside = 2; #20000 expect_(5, "outside voltage during the wait"); outside = 0;
        #20000 ask(7'h02, 0, 3'b001); #200000 expect_(3, "another adapter than asked");
        ask(7'h01, 0, 3'b100); #200000 expect_(4, "VCC_HV without a wide adapter");
        fcode = 0; #150000 ask(0, 0, 3'b001); #200000 expect_(4, "no adapter, no supply"); ask(0, 0, 0); #300000 status; check(stat[7:5] == 3, "pins without an adapter are allowed");
        // RJ45 only. Restore pin 0, route UO0 and UIO0 as in routes.py, then seal that table.
        win = 0; put(0, 0); put(20, 8'h40); put(22, 8'h88); put(62, 8'hb8); put(63, 8'hd8); #10000;
        check(go && !alt && !txp && txn, "Ethernet route ready without ALT_REF");
        arm; check(!oe && oen && !lock, "no TX_EN latch output without a reference");
        win = 1; #20000 check(!oe, "valid reference still needs a fresh arm");
        arm; check(oe && !oen && !e1 && !e5 && !eh, "Ethernet with external VREF and no target supplies");
        xarm = 0; #10000;
        ask(0, 0, 0); wcode = 7'b0100000; fcode = 7'h00; pd = 0; #150000 ask(0, 7'b0100000, 3'b100); #200000 expect_(7, "VCC_HV without the charger");
        pd = 1; ask(0, 7'b0100000, 3'b100); #300000 check(eh && !e1 && !e5, "VCC_HV with charger and adapter"); hvf = 0; #10000 expect_(9, "VCC_HV fault"); hvf = 1; #200000; ask(0, 0, 0); wcode = 0;
        fcode = 7'b0111000; #150000 vll = 0; ask(7'b0111000, 0, 3'b001); #200000 expect_(6, "5 V refused for a 3.3 V adapter"); vll = 1; ask(7'b0111000, 0, 3'b001); #300000 check(e1, "3.3 V allowed"); ask(0, 0, 0);
        // every code on each header, with no supply asked for. An adapter's code has an odd number of contacts, so the even ones are all
        // the codes that one bad contact can make of it. They must be refused, apart from no contact at all: nothing is fitted
        for (c = 0; c < 256; c = c + 1) begin
            {wcode, fcode} = c[7] ? {c[6:0], 7'h00} : {7'h00, c[6:0]}; #130000 ask(fcode, wcode, 0); #20000 status;
            known = c[6:0] == 0 || (c[7] ? |(allowed_wide(c[6:0])) : |(allowed_fast(c[6:0])));
            if (known) begin check(stat[7:5] == 1 && (c[6:0] == 0 || ^c[6:0]), "a listed code is accepted"); ask(0, 0, 0); end
            else begin check(stat[7:5] == 5 && stat[4:1] == 4, "an unlisted code is refused"); arm; check(!oe, "no outputs with an unlisted code"); xarm = 0; end
        end
        wcode = 0;
        // damaged words
        fcode = 1; #150000 word({7'h01, 7'h00, 3'b001, 7'h5B, 8'h01}, 32); #200000 check(!e1 && pen, "wrong key"); word({7'h01, 7'h00, 3'b001, 7'h5A, 8'h01} >> 1, 31); #200000 check(!e1 && pen, "wrong length");
        if (errors == 0) $display("PASS"); $finish;
    end
endmodule
